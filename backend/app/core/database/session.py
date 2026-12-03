"""
Database Session Factory & Transactional Unit of Work Context Managers.

Provides:
- SessionLocal: Primary synchronous sessionmaker (autoflush=False, expire_on_commit=False).
- get_session_factory: Factory constructor for custom engine bindings.
- transaction_context: Transactional context manager with automatic savepoint nesting,
  read-only transaction enforcement, and transaction-local RLS context propagation.
- transactional_rls_context: Principal-aware transactional context manager.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Generator, Optional
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from psychhub_db.core.session import (
    SessionLocal,
    get_session_factory as _get_session_factory,
)
from backend.app.core.database.rls import set_session_rls_context

logger = logging.getLogger(__name__)


def get_session_factory(engine: Optional[Engine] = None) -> sessionmaker[Session]:
    """Get or configure a sessionmaker bound to the given or default engine."""
    return _get_session_factory(engine=engine)


@contextmanager
def transaction_context(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    session: Optional[Session] = None,
    read_only: bool = False,
    factory: Optional[sessionmaker[Session]] = None,
    principal: Optional[Any] = None,
    override_role: Optional[str] = None,
) -> Generator[Session, None, None]:
    """
    Transactional session context manager with automatic RLS context injection.

    Features:
    - Creates a new Session if none is provided, guaranteeing closure in finally:.
    - If an existing Session is passed in and already in a transaction, creates a
      PostgreSQL SAVEPOINT via session.begin_nested() so inner exceptions roll back
      only the savepoint without aborting the outer transaction.
    - Injects transaction-local RLS variables ('app.current_user_id', 'app.current_role',
      'app.current_tenant_id') using set_config(..., is_local=true).
    - In read-only mode (read_only=True), executes 'SET TRANSACTION READ ONLY;' on
      PostgreSQL and forces rollback on exit to guarantee zero state mutation.
    - In read-write mode, commits automatically on clean exit and rolls back on any
      unhandled exception.
    """
    created_new_session = False
    current_session = session

    if current_session is None:
        session_factory = factory or SessionLocal
        current_session = session_factory()
        created_new_session = True

    try:
        is_nested = current_session.in_transaction()
        trans_ctx = current_session.begin_nested() if is_nested else current_session.begin()

        with trans_ctx:
            bind = current_session.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"

            if read_only and dialect_name == "postgresql" and not is_nested:
                current_session.execute(text("SET TRANSACTION READ ONLY;"))

            set_session_rls_context(
                session=current_session,
                principal=principal,
                override_role=override_role,
                user_id=user_id,
                role=role,
                tenant_id=tenant_id,
            )

            yield current_session

            if read_only:
                trans_ctx.rollback()

    except Exception:
        logger.debug("Exception inside transaction_context; transaction rolled back.")
        raise
    finally:
        if created_new_session and current_session is not None:
            current_session.close()


@contextmanager
def transactional_rls_context(
    principal: Optional[Any] = None,
    session: Optional[Session] = None,
    override_role: Optional[str] = None,
    read_only: bool = False,
) -> Generator[Session, None, None]:
    """Principal-aware transactional context manager for service-layer workflows."""
    with transaction_context(
        principal=principal,
        session=session,
        override_role=override_role,
        read_only=read_only,
    ) as active_session:
        yield active_session


__all__ = [
    "SessionLocal",
    "get_session_factory",
    "transaction_context",
    "transactional_rls_context",
]
