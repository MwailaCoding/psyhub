"""
PsychHub Database Session Provider & Transaction Boundary Module.

Contract: contracts.database.session.v1 (Contract 1 / B1-CON-01)
Integrates psychhub_db.core.session providing:
- get_db(): Plain SQLAlchemy session dependency
- get_rls_db(): Transaction-scoped session with automatic PostgreSQL RLS context injection
- set_transaction_rls_context(): Transaction-local GUC configuration injector
- transactional(): Transaction boundary decorator and context manager helper
- transaction_context(): Programmatic transactional context manager
"""

from __future__ import annotations

from typing import Any, Callable, Generator, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from psychhub_db.core.session import (
    SessionLocal,
    get_db as db_pkg_get_db,
    get_rls_db as db_pkg_get_rls_db,
    set_transaction_rls_context as db_pkg_set_transaction_rls_context,
    transaction_context as db_pkg_transaction_context,
)
from backend.app.core.database.transactions import transactional as core_transactional
from backend.app.core.database.engine import get_backend_engine


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a clean database session.
    Guarantees session closure upon request lifecycle termination.
    """
    yield from db_pkg_get_db()


def get_rls_db(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
) -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding an atomic transactional session with RLS context injection.
    Commits on clean route exit; automatically rolls back on unhandled exceptions.
    """
    yield from db_pkg_get_rls_db(user_id=user_id, role=role, tenant_id=tenant_id)


def set_transaction_rls_context(
    session: Session,
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
) -> None:
    """
    Inject transaction-local PostgreSQL Row-Level Security (RLS) context variables.
    Executes SELECT set_config(name, value, true) with transaction-local scope.
    """
    db_pkg_set_transaction_rls_context(
        session=session,
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
    )


def transaction_context(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    session: Optional[Session] = None,
    read_only: bool = False,
) -> Any:
    """
    Context manager establishing an explicit transactional boundary with RLS injection.
    """
    return db_pkg_transaction_context(
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
        session=session,
        read_only=read_only,
    )


# Transaction boundary decorator helper
transactional = core_transactional

__all__ = [
    "SessionLocal",
    "get_db",
    "get_rls_db",
    "set_transaction_rls_context",
    "transaction_context",
    "transactional",
    "get_backend_engine",
]
