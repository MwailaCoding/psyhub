"""FastAPI Database Dependencies with RLS Context Propagation.

Coordinates with psychhub_db to provide:
- get_db: Plain database session dependency
- get_rls_db: Request-scoped RLS-propagated transaction session dependency
- get_read_only_db: Read-only RLS-propagated transaction session dependency
- get_db_session / get_rls_db_session: Standardized dependency aliases
- get_async_db: Asynchronous session generator
- transaction_context / transactional_rls_context: Standalone context managers for service layers
- transactional: Declarative transaction boundary decorator
"""

from __future__ import annotations

import inspect
import logging
from contextlib import contextmanager
from functools import wraps
from typing import Any, AsyncGenerator, Callable, Generator, Optional, Protocol, TypeVar, runtime_checkable
from uuid import UUID

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database.rls import set_session_rls_context
from app.core.security.auth import get_current_principal
from app.core.security.context import AuthenticatedPrincipal
from psychhub_db.core.config import get_settings as get_db_package_settings
from psychhub_db.core.session import SessionLocal, set_transaction_rls_context

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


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
        ...


@runtime_checkable
class DatabaseSessionProviderProtocol(Protocol):
    """Protocol for FastAPI database session dependencies."""

    def __call__(self) -> Generator[Session, None, None]:
        ...

    def get_db(self) -> Generator[Session, None, None]:
        ...

    def get_rls_db(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        ...

    async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]:
        ...


def get_db() -> Generator[Session, None, None]:
    """Standard FastAPI dependency yielding a database session."""
    session = SessionLocal()
    try:
        yield session
    except Exception:
        if session.in_transaction():
            session.rollback()
        raise
    finally:
        session.close()


def get_rls_db(
    principal: Optional[AuthenticatedPrincipal] = Depends(get_current_principal),
) -> Generator[Session, None, None]:
    """FastAPI dependency yielding an RLS-scoped transaction session.

    1. Checks out connection from pool.
    2. Begins an explicit transaction.
    3. Sets transaction-local RLS variables (app.current_user_id, app.current_role, etc.).
    4. Commits on successful exit, or rolls back on unhandled error.
    5. Returns connection to pool where pool listeners sanitize state via RESET ALL.
    """
    session = SessionLocal()
    try:
        with session.begin():
            set_session_rls_context(session, principal=principal)
            yield session
    except Exception:
        logger.debug("Exception in RLS request transaction; rolling back.")
        raise
    finally:
        session.close()


@contextmanager
def transactional_rls_context(
    principal: Optional[AuthenticatedPrincipal] = None,
    session: Optional[Session] = None,
    override_role: Optional[str] = None,
    read_only: bool = False,
) -> Generator[Session, None, None]:
    """Context manager for service layer workflows requiring RLS context scoping."""
    created_new = False
    active_session = session

    if active_session is None:
        active_session = SessionLocal()
        created_new = True

    try:
        is_nested = active_session.in_transaction()
        tx = active_session.begin_nested() if is_nested else active_session.begin()
        with tx:
            bind = active_session.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"
            if read_only and dialect_name == "postgresql" and not is_nested:
                active_session.execute(text("SET TRANSACTION READ ONLY;"))

            set_session_rls_context(
                active_session, principal=principal, override_role=override_role
            )
            yield active_session

            if read_only:
                tx.rollback()
    finally:
        if created_new and active_session is not None:
            active_session.close()


@contextmanager
def transaction_context(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    session: Optional[Session] = None,
    read_only: bool = False,
    factory: Optional[sessionmaker[Session]] = None,
    principal: Optional[AuthenticatedPrincipal] = None,
    override_role: Optional[str] = None,
) -> Generator[Session, None, None]:
    """Unified transactional session context manager supporting both principal and explicit RLS claims."""
    created_new = False
    active_session = session

    if active_session is None:
        session_factory = factory or SessionLocal
        active_session = session_factory()
        created_new = True

    try:
        is_nested = active_session.in_transaction()
        tx = active_session.begin_nested() if is_nested else active_session.begin()
        with tx:
            bind = active_session.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"
            if read_only and dialect_name == "postgresql" and not is_nested:
                active_session.execute(text("SET TRANSACTION READ ONLY;"))

            if principal is not None:
                set_session_rls_context(
                    active_session, principal=principal, override_role=override_role
                )
            else:
                set_transaction_rls_context(
                    session=active_session,
                    user_id=user_id,
                    role=role,
                    tenant_id=tenant_id,
                )

            yield active_session

            if read_only:
                tx.rollback()
    finally:
        if created_new and active_session is not None:
            active_session.close()


def get_db_session() -> Generator[Session, None, None]:
    """Standard FastAPI dependency alias yielding a managed database session."""
    yield from get_db()


def get_read_only_db(
    principal: Optional[AuthenticatedPrincipal] = Depends(get_current_principal),
) -> Generator[Session, None, None]:
    """FastAPI dependency yielding a read-only RLS-scoped transaction session."""
    with transactional_rls_context(principal=principal, read_only=True) as session:
        yield session


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """Asynchronous FastAPI session dependency."""
    db_settings = get_db_package_settings()
    async_engine = create_async_engine(
        db_settings.get_async_url(),
        echo=db_settings.echo,
        pool_pre_ping=db_settings.pool_pre_ping,
    )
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
        await async_engine.dispose()


def transactional(read_only: bool = False) -> Callable[[F], F]:
    """Declarative transaction boundary decorator for sync and async service/route methods."""
    def decorator(fn: F) -> F:
        sig = inspect.signature(fn)

        if inspect.iscoroutinefunction(fn):
            @wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                bound = sig.bind_partial(*args, **kwargs)
                bound.apply_defaults()
                sess = bound.arguments.get("db") or bound.arguments.get("session")
                principal = bound.arguments.get("principal")
                with transaction_context(
                    session=sess if isinstance(sess, Session) else None,
                    principal=principal,
                    read_only=read_only,
                ) as tx_sess:
                    if "db" in sig.parameters:
                        bound.arguments["db"] = tx_sess
                    elif "session" in sig.parameters:
                        bound.arguments["session"] = tx_sess
                    return await fn(*bound.args, **bound.kwargs)

            return async_wrapper  # type: ignore[return-value]

        @wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            bound = sig.bind_partial(*args, **kwargs)
            bound.apply_defaults()
            sess = bound.arguments.get("db") or bound.arguments.get("session")
            principal = bound.arguments.get("principal")
            with transaction_context(
                session=sess if isinstance(sess, Session) else None,
                principal=principal,
                read_only=read_only,
            ) as tx_sess:
                if "db" in sig.parameters:
                    bound.arguments["db"] = tx_sess
                elif "session" in sig.parameters:
                    bound.arguments["session"] = tx_sess
                return fn(*bound.args, **bound.kwargs)

        return sync_wrapper  # type: ignore[return-value]

    return decorator
