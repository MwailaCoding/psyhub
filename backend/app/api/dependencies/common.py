"""
PsychHub Composable Request Parameter & Configuration Dependencies.

Provides query parameters for pagination, sorting, and application settings injection.
"""

from __future__ import annotations

from typing import Optional
from fastapi import Query, Request

from backend.app.core.config import ValidatedAppSettings, get_settings
from backend.app.core.contracts.v1.api import (
    CursorPaginationParams,
    PaginationParams,
    SortParams,
)
from backend.app.core.contracts.v1.context import RequestContext, get_request_context


def get_app_settings(request: Request) -> ValidatedAppSettings:
    """
    FastAPI dependency returning the active AppSettings instance attached
    to app.state.settings, or falling back to get_settings().
    Can be overridden via app.dependency_overrides[get_app_settings] in tests.
    """
    state_settings = getattr(request.app.state, "settings", None)
    if state_settings is not None:
        return state_settings
    return get_settings()


def get_pagination_params(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (max 100)"),
) -> PaginationParams:
    """Dependency extracting pagination parameters."""
    return PaginationParams(page=page, page_size=page_size)


def get_sort_params(
    sort_by: str = Query(default="created_at", description="Field to sort by"),
    sort_direction: Optional[str] = Query(default=None, pattern="^(asc|desc)$", description="Sort direction"),
    sort_order: Optional[str] = Query(default=None, pattern="^(asc|desc)$", description="Sort order alias"),
) -> SortParams:
    """Dependency extracting sorting parameters."""
    resolved_direction = sort_direction or sort_order or "desc"
    return SortParams(sort_by=sort_by, sort_direction=resolved_direction)


def get_cursor_pagination_params(
    cursor: Optional[str] = Query(default=None, description="Opaque pagination cursor"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (max 100)"),
    direction: str = Query(default="forward", pattern="^(forward|backward)$", description="Cursor traversal direction"),
) -> CursorPaginationParams:
    """Dependency extracting cursor pagination parameters."""
    return CursorPaginationParams(cursor=cursor, page_size=page_size, direction=direction)


__all__ = [
    "get_app_settings",
    "get_pagination_params",
    "get_sort_params",
    "get_cursor_pagination_params",
    "get_request_context",
    "PaginationParams",
    "CursorPaginationParams",
    "SortParams",
    "RequestContext",
]
