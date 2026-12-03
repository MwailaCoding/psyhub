"""
Contract 1: Database Session & Transaction Access Protocol (v1.0.0)
Contract Identifier: contracts.database.session.v1 / B1-CON-08
Owner: Specialist Agent A03 (Database Integration)
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, AsyncGenerator, Generator, Optional, Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


@runtime_checkable
class TransactionContextProtocol(Protocol):
    """Protocol for programmatic transaction boundaries supporting RLS."""

    @contextmanager
    def __call__(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        session: Optional[Session] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Yield an active transactional session with scoped RLS context."""
        ...


@runtime_checkable
class DatabaseSessionProviderProtocol(Protocol):
    """Protocol for FastAPI database session dependencies (contracts.database.session.v1)."""

    def __call__(self) -> Generator[Session, None, None]:
        """Callable session dependency yielding a plain session."""
        ...

    def get_db(self) -> Generator[Session, None, None]:
        """Provide a plain session without explicit transaction commit/rollback."""
        ...

    def get_rls_db(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Provide an atomic transactional session with automatic RLS injection and commit/rollback."""
        ...

    async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]:
        """Provide an asynchronous database session."""
        ...


def __getattr__(name: str) -> Any:
    """Lazy export of concrete database implementation objects to break circular import cycles."""
    import backend.app.core.database as _core_db

    if hasattr(_core_db, name):
        return getattr(_core_db, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "TransactionContextProtocol",
    "DatabaseSessionProviderProtocol",
    "DefaultDatabaseSessionProvider",
    "default_session_provider",
    "SessionLocal",
    "get_db",
    "get_rls_db",
    "get_read_only_db",
    "get_db_session",
    "get_rls_db_session",
    "get_async_db",
    "transaction_context",
    "transactional_rls_context",
    "transactional",
    "savepoint",
    "set_transaction_rls_context",
    "set_session_rls_context",
    "db_error_boundary",
    "translate_db_exception",
]
