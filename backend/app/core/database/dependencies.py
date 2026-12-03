"""
FastAPI Request-Scoped Database Session Dependencies & Session Provider.

Provides:
- get_db: Plain request-scoped database session dependency with safe cleanup.
- get_rls_db: RLS-scoped transactional session dependency (auto-commit on 2xx, auto-rollback on error).
- get_read_only_db: Read-only transactional session dependency ('SET TRANSACTION READ ONLY;').
- get_db_session / get_rls_db_session: Standardized dependency aliases for domain modules.
- get_async_db: Asynchronous session generator for async workflows.
- DefaultDatabaseSessionProvider: Concrete implementation of DatabaseSessionProviderProtocol.
"""

from __future__ import annotations

import logging
from typing import Any, AsyncGenerator, Generator, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.database.engine import get_async_engine
from backend.app.core.database.session import SessionLocal, transaction_context

logger = logging.getLogger(__name__)


def get_db() -> Generator[Session, None, None]:
    """
    Standard FastAPI dependency providing a request-scoped database session.
    Commits clean open transactions on handler return, rolls back uncommitted state
    on unhandled exception, and guarantees session.close() in finally:.
    """
    session = SessionLocal()
    try:
        yield session
        if session.in_transaction():
            session.commit()
    except Exception:
        if session.in_transaction():
            session.rollback()
        raise
    finally:
        session.close()


def get_rls_db(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    principal: Optional[Any] = None,
    read_only: bool = False,
) -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding an RLS-scoped transactional session.
    1. Checks out connection from pool via SessionLocal.
    2. Begins an explicit transaction.
    3. Propagates transaction-local RLS context (app.current_user_id, app.current_role, app.current_tenant_id).
    4. Commits on clean completion, or rolls back on unhandled exception.
    5. Closes session in finally:, returning connection to pool where checkin listeners run RESET ALL.
    """
    with transaction_context(
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
        principal=principal,
        read_only=read_only,
    ) as session:
        yield session


def get_read_only_db(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    principal: Optional[Any] = None,
) -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a read-only RLS-scoped transactional session.
    Enforces 'SET TRANSACTION READ ONLY;' on PostgreSQL and rolls back on exit.
    """
    with transaction_context(
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
        principal=principal,
        read_only=True,
    ) as session:
        yield session


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency alias yielding a managed request-scoped database session."""
    yield from get_db()


def get_rls_db_session(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    principal: Optional[Any] = None,
    read_only: bool = False,
) -> Generator[Session, None, None]:
    """FastAPI dependency alias yielding an RLS-scoped transactional database session."""
    yield from get_rls_db(
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
        principal=principal,
        read_only=read_only,
    )


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Asynchronous FastAPI session dependency yielding an AsyncSession
    and guaranteeing closure in finally:.
    """
    async_engine = get_async_engine()
    async_factory = async_sessionmaker(
        bind=async_engine,
        autoflush=False,
        expire_on_commit=False,
        class_=AsyncSession,
    )
    session = async_factory()
    try:
        yield session
    except Exception:
        if session.in_transaction():
            await session.rollback()
        raise
    finally:
        await session.close()


class DefaultDatabaseSessionProvider:
    """
    Concrete implementation of DatabaseSessionProviderProtocol (contracts.database.session.v1).
    """

    def __init__(self, session_factory: Optional[sessionmaker[Session]] = None) -> None:
        self._factory = session_factory or SessionLocal

    def __call__(self) -> Generator[Session, None, None]:
        yield from self.get_db()

    def get_db(self) -> Generator[Session, None, None]:
        session = self._factory()
        try:
            yield session
            if session.in_transaction():
                session.commit()
        except Exception:
            if session.in_transaction():
                session.rollback()
            raise
        finally:
            session.close()

    def get_rls_db(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        read_only: bool = False,
        principal: Optional[Any] = None,
    ) -> Generator[Session, None, None]:
        with transaction_context(
            user_id=user_id,
            role=role,
            tenant_id=tenant_id,
            principal=principal,
            read_only=read_only,
            factory=self._factory,
        ) as session:
            yield session

    async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]:
        async for session in get_async_db():
            yield session


default_session_provider = DefaultDatabaseSessionProvider()

__all__ = [
    "get_db",
    "get_rls_db",
    "get_read_only_db",
    "get_db_session",
    "get_rls_db_session",
    "get_async_db",
    "DefaultDatabaseSessionProvider",
    "default_session_provider",
]
