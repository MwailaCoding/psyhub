"""
Session Management & Transaction Context Module.
Provides session factories, FastAPI dependencies, and transaction context managers
with transaction-local PostgreSQL Row-Level Security (RLS) context scoping.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Generator
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from psychhub_db.core.engine import get_engine

logger = logging.getLogger(__name__)

# Primary sessionmaker factory
# autoflush=False: prevents premature flushes before domain validations
# expire_on_commit=False: retains object state after commit for API serializers
SessionLocal = sessionmaker(
    bind=get_engine(),
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Get or configure a sessionmaker bound to the given or default engine."""
    target_engine = engine or get_engine()
    return sessionmaker(
        bind=target_engine,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )


def set_transaction_rls_context(
    session: Session,
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
) -> None:
    """
    Execute transaction-local configuration setters for Row-Level Security (RLS).
    Uses PostgreSQL's set_config(name, value, is_local=true) which:
    1. Supports secure bind parameters (no SQL injection).
    2. Enforces transaction-local scope (reverts automatically on COMMIT/ROLLBACK).
    3. Prevents context leakage across pooled database connections.
    """
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind else "postgresql"

    # Only execute set_config on PostgreSQL (or dialects supporting it)
    if dialect_name != "postgresql":
        return

    uid_str = str(user_id) if user_id is not None else ""
    role_str = str(role) if role is not None else ""
    tenant_str = str(tenant_id) if tenant_id is not None else ""

    stmt = text(
        "SELECT "
        "set_config('app.current_user_id', :user_id, true), "
        "set_config('app.current_role', :role, true), "
        "set_config('app.current_tenant_id', :tenant_id, true)"
    )

    session.execute(
        stmt,
        {
            "user_id": uid_str,
            "role": role_str,
            "tenant_id": tenant_str,
        },
    )


@contextmanager
def transaction_context(
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
    session: Session | None = None,
    read_only: bool = False,
    factory: sessionmaker[Session] | None = None,
) -> Generator[Session, None, None]:
    """
    Transactional session context manager with automatic RLS context injection.

    Features:
    - Automatically creates a new session if none is provided, ensuring it is closed on exit.
    - If an existing session is passed in, joins the transaction or creates a savepoint.
    - Sets transaction-local RLS variables ('app.current_user_id', 'app.current_role', etc.).
    - In read-only mode, enforces READ ONLY transaction and rolls back on exit.
    - In read-write mode, commits on clean exit and rolls back on unhandled exceptions.

    Yields:
        Session: The active SQLAlchemy session inside an open transaction.
    """
    created_new_session = False
    current_session = session

    if current_session is None:
        session_factory = factory or SessionLocal
        current_session = session_factory()
        created_new_session = True

    try:
        is_nested = current_session.in_transaction()
        if is_nested:
            trans_ctx = current_session.begin_nested()
        else:
            trans_ctx = current_session.begin()

        with trans_ctx:
            bind = current_session.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"

            if read_only and dialect_name == "postgresql" and not is_nested:
                current_session.execute(text("SET TRANSACTION READ ONLY;"))

            # Inject transaction-local RLS context
            set_transaction_rls_context(
                session=current_session,
                user_id=user_id,
                role=role,
                tenant_id=tenant_id,
            )

            yield current_session

            if read_only:
                # Force rollback in read-only mode to guarantee zero state mutation.
                # In nested transactions (savepoints), roll back trans_ctx (savepoint)
                # rather than the entire root transaction.
                trans_ctx.rollback()

    except Exception:
        logger.debug("Exception inside transaction_context; transaction rolled back.")
        raise
    finally:
        if created_new_session:
            current_session.close()


def get_db() -> Generator[Session, None, None]:
    """
    Standard FastAPI dependency providing a plain database session.
    Yields session and guarantees closure in finally block.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_rls_db(
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
) -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding an RLS-scoped transaction session.
    Commits on successful completion, rolls back on exception.
    """
    with transaction_context(user_id=user_id, role=role, tenant_id=tenant_id) as session:
        yield session
