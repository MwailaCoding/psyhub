"""
Database Session & Transaction Dependencies for FastAPI Route Handlers.

Exposes request-scoped session generators, RLS-aware transactional dependencies,
and Unit of Work helpers for domain modules across Groups B through F.
"""

from __future__ import annotations

from typing import Any, Generator, Optional
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from backend.app.core.database import (
    DefaultDatabaseSessionProvider,
    SessionLocal,
    db_error_boundary,
    default_session_provider,
    get_async_db,
    get_db,
    get_db_session,
    get_read_only_db,
    get_rls_db,
    get_rls_db_session,
    savepoint,
    set_session_rls_context,
    set_transaction_rls_context,
    transaction_context,
    transactional,
    transactional_rls_context,
    translate_db_exception,
)


def get_authenticated_rls_db(
    request: Request,
    authorization: Optional[str] = Header(None),
) -> Generator[Session, None, None]:
    """
    FastAPI route dependency that authenticates the caller via A05's get_current_principal
    and yields a request-scoped RLS transactional session.
    Commits on 2xx response, rolls back on unhandled exception, and closes session in finally:.
    """
    from backend.app.api.dependencies.auth import get_current_principal

    with transaction_context() as session:
        principal = get_current_principal(request=request, authorization=authorization, db=session)
        set_session_rls_context(session=session, principal=principal)
        yield session


def get_optional_rls_db(
    request: Request,
    authorization: Optional[str] = Header(None),
) -> Generator[Session, None, None]:
    """
    FastAPI route dependency that resolves an optional principal (or None for anonymous callers)
    and yields a request-scoped RLS transactional session with default-deny empty GUCs when anonymous.
    """
    from backend.app.api.dependencies.auth import get_optional_principal

    with transaction_context() as session:
        principal = get_optional_principal(request=request, authorization=authorization, db=session)
        set_session_rls_context(session=session, principal=principal)
        yield session


__all__ = [
    "SessionLocal",
    "get_db",
    "get_rls_db",
    "get_read_only_db",
    "get_db_session",
    "get_rls_db_session",
    "get_async_db",
    "get_authenticated_rls_db",
    "get_optional_rls_db",
    "transaction_context",
    "transactional_rls_context",
    "transactional",
    "savepoint",
    "db_error_boundary",
    "translate_db_exception",
    "set_session_rls_context",
    "set_transaction_rls_context",
    "DefaultDatabaseSessionProvider",
    "default_session_provider",
]
