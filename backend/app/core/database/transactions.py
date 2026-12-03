"""
Transaction Boundary Decorators, Savepoint Helpers & PostgreSQL Error Translation.

Provides:
- @transactional: Declarative transaction boundary decorator for sync and async functions.
- savepoint: Explicit PostgreSQL SAVEPOINT helper for partial rollback within a Unit of Work.
- translate_db_exception / db_error_boundary: Maps PostgreSQL SQLSTATE codes and
  trigger/constraint violations (23P01, 23505, 23503, 23514, 25006, 40001, P0001,
  QueuePool TimeoutError) into standardized PsychHub DomainException subclasses.
"""

from __future__ import annotations

import inspect
from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, Generator, Optional, TypeVar
from uuid import UUID

from sqlalchemy.exc import (
    DBAPIError,
    IntegrityError,
    OperationalError,
    ProgrammingError,
    TimeoutError as SQLAlchemyTimeoutError,
)
from sqlalchemy.orm import Session

from backend.app.core.database.session import transaction_context
from backend.app.core.exceptions import (
    ConcurrentModificationError,
    ConsentRequiredError,
    DatabaseCheckConstraintError,
    DatabasePoolExhaustedError,
    DuplicateResourceConflictError,
    ImmutableEntityModificationError,
    LedgerImbalanceError,
    ReadOnlyTransactionError,
    ReferenceIntegrityError,
    SlotUnavailableConflictError,
)

F = TypeVar("F", bound=Callable[..., Any])


def _extract_pg_sqlstate_and_message(exc: Exception) -> tuple[Optional[str], str, Optional[str]]:
    """Extract PostgreSQL SQLSTATE (pgcode), error message, and constraint name from a DB exception."""
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    constraint_name = None
    diag = getattr(orig, "diag", None)
    if diag is not None:
        constraint_name = getattr(diag, "constraint_name", None)
    msg = str(orig if orig is not None else exc)
    return sqlstate, msg, constraint_name


def translate_db_exception(exc: Exception) -> Exception:
    """
    Translate SQLAlchemy / PostgreSQL exceptions into standardized DomainExceptions
    per DEL-04 Database Integration Architecture §4.6.
    """
    if isinstance(exc, SQLAlchemyTimeoutError):
        return DatabasePoolExhaustedError()

    if isinstance(exc, (IntegrityError, OperationalError, ProgrammingError, DBAPIError)):
        sqlstate, msg, constraint_name = _extract_pg_sqlstate_and_message(exc)
        msg_lower = msg.lower()

        # 1. GiST Exclusion Constraint (23P01) - Overlapping booking slots
        if sqlstate == "23P01" or "ex_slot_reservations_no_overlap" in msg_lower or "exclusion constraint" in msg_lower:
            return SlotUnavailableConflictError()

        # 2. Unique Violation (23505) - Duplicate resource / idempotency key
        if sqlstate == "23505" or "unique constraint" in msg_lower or "duplicate key" in msg_lower:
            return DuplicateResourceConflictError(constraint_name=constraint_name)

        # 3. Foreign Key Violation (23503)
        if sqlstate == "23503" or "foreign key constraint" in msg_lower:
            return ReferenceIntegrityError()

        # 4. Check Constraint Violation (23514)
        if sqlstate == "23514" or "check constraint" in msg_lower:
            return DatabaseCheckConstraintError()

        # 5. Read-Only Transaction Violation (25006)
        if sqlstate == "25006" or "read-only transaction" in msg_lower:
            return ReadOnlyTransactionError()

        # 6. Serialization / Deadlock Failure (40001 / 40P01)
        if sqlstate in ("40001", "40P01") or "could not serialize access" in msg_lower or "deadlock detected" in msg_lower:
            return ConcurrentModificationError()

        # 7. Custom PostgreSQL Trigger Exceptions (P0001)
        if sqlstate == "P0001" or "trg_" in msg_lower or "unbalanced" in msg_lower or "immutable" in msg_lower:
            if "trg_ledger_transaction_balance" in msg_lower or "unbalanced" in msg_lower or "debit" in msg_lower:
                return LedgerImbalanceError()
            if "trg_ledger_entry_immutable" in msg_lower or "immutable" in msg_lower:
                return ImmutableEntityModificationError()
            if "trg_check_recording_consent" in msg_lower or "consent" in msg_lower:
                return ConsentRequiredError()

    return exc


@contextmanager
def db_error_boundary() -> Generator[None, None, None]:
    """Context manager that catches SQLAlchemy / PostgreSQL exceptions and raises DomainExceptions."""
    try:
        yield
    except Exception as exc:
        translated = translate_db_exception(exc)
        if translated is not exc:
            raise translated from exc
        raise


@contextmanager
def savepoint(session: Session) -> Generator[Session, None, None]:
    """
    Create a nested PostgreSQL SAVEPOINT inside an active transaction.
    If an exception occurs inside the block, only the savepoint is rolled back,
    leaving the enclosing outer transaction intact.
    """
    with session.begin_nested():
        yield session


def transactional(
    read_only: bool = False,
    translate_errors: bool = False,
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
) -> Callable[[F], F]:
    """
    Declarative transaction boundary decorator for synchronous and asynchronous service/route functions.

    - Inspects bound arguments for a Session ('db' or 'session') and optional 'principal'.
    - Wraps execution in transaction_context(read_only=read_only, ...).
    - Commits automatically on clean return; rolls back automatically on unhandled exceptions.
    - If no Session argument is passed, creates and closes a managed session when the function
      accepts 'db' or 'session'.
    """
    def decorator(fn: F) -> F:
        sig = inspect.signature(fn)

        def _locate_session_and_principal(bound_args: inspect.BoundArguments) -> tuple[Optional[str], Optional[Session], Optional[Any]]:
            session_param_name: Optional[str] = None
            session_obj: Optional[Session] = None
            principal_obj: Optional[Any] = None

            for k, v in bound_args.arguments.items():
                if isinstance(v, Session):
                    session_param_name = k
                    session_obj = v
                elif k in ("db", "session") and session_param_name is None:
                    session_param_name = k
                    if isinstance(v, Session):
                        session_obj = v
                elif k in ("principal", "current_user", "actor") and principal_obj is None:
                    principal_obj = v

            if session_param_name is None:
                for candidate in ("db", "session"):
                    if candidate in sig.parameters:
                        session_param_name = candidate
                        break

            return session_param_name, session_obj, principal_obj

        if inspect.iscoroutinefunction(fn):
            @wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                bound = sig.bind_partial(*args, **kwargs)
                bound.apply_defaults()
                param_name, sess, principal = _locate_session_and_principal(bound)

                try:
                    with transaction_context(
                        user_id=user_id,
                        role=role,
                        tenant_id=tenant_id,
                        principal=principal,
                        session=sess,
                        read_only=read_only,
                    ) as tx_session:
                        if param_name is not None:
                            bound.arguments[param_name] = tx_session
                        return await fn(*bound.args, **bound.kwargs)
                except Exception as exc:
                    if translate_errors:
                        translated = translate_db_exception(exc)
                        if translated is not exc:
                            raise translated from exc
                    raise

            return async_wrapper  # type: ignore[return-value]

        @wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            bound = sig.bind_partial(*args, **kwargs)
            bound.apply_defaults()
            param_name, sess, principal = _locate_session_and_principal(bound)

            try:
                with transaction_context(
                    user_id=user_id,
                    role=role,
                    tenant_id=tenant_id,
                    principal=principal,
                    session=sess,
                    read_only=read_only,
                ) as tx_session:
                    if param_name is not None:
                        bound.arguments[param_name] = tx_session
                    return fn(*bound.args, **bound.kwargs)
            except Exception as exc:
                if translate_errors:
                    translated = translate_db_exception(exc)
                    if translated is not exc:
                        raise translated from exc
                raise

        return sync_wrapper  # type: ignore[return-value]

    return decorator


__all__ = [
    "transactional",
    "savepoint",
    "translate_db_exception",
    "db_error_boundary",
]
