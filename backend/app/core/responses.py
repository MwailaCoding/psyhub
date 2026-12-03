"""
PsychHub API Response Conventions and RFC 7807 Error Models.

Contract: contracts.api.response_conventions.v1 (Contract 3 / B1-CON-03)
Governing Specification: Deliverable 10 §10.3 & Deliverable 11 §1

Provides:
- Standard single-resource envelope: StandardResponse[T] (alias APIResponse[T])
- Standard paginated collection envelope: PaginatedResponse[T]
- Standard error envelope: ErrorResponse and APIError (ErrorDetail)
- Pagination, cursor, and sorting parameters: PaginationParams, CursorPaginationParams, SortParams
- Helper constructor functions: success_response, paginated_response, error_response
- RFC 7807 Problem Details serialization
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any, Dict, Generic, List, Optional, TypeVar
from uuid import UUID

from backend.app.core.contracts.v1.api import (
    ActionResponse,
    CursorMeta,
    CursorPaginatedResponse,
    CursorPaginationParams,
    EmptyResponse,
    ErrorDetail,
    ErrorResponse,
    PaginatedResponse,
    PaginationMeta,
    PaginationParams,
    ResponseMeta,
    SortParams,
    StandardResponse,
)
from backend.app.core.logging import get_correlation_id

T = TypeVar("T")

# Canonical Aliases
APIResponse = StandardResponse
APIError = ErrorDetail


def calculate_pagination_metadata(
    total_items: int,
    page: int,
    page_size: int,
) -> PaginationMeta:
    """Computes standard pagination navigation metrics deterministically."""
    total_items = max(0, total_items)
    page_size = max(1, page_size)
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    page = max(1, page)

    return PaginationMeta(
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1 and total_pages > 0,
    )


def success_response(
    data: T,
    status_code: int = 200,
    correlation_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
) -> StandardResponse[T]:
    """Helper to construct StandardResponse with active correlation ID."""
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str
        except (ValueError, TypeError):
            correlation_id = None

    meta = ResponseMeta(
        correlation_id=correlation_id or ResponseMeta().correlation_id,
        status_code=status_code,
        request_id=request_id,
    )
    return StandardResponse(meta=meta, data=data)


def paginated_response(
    items: List[T],
    total_items: int,
    page: int,
    page_size: int,
    status_code: int = 200,
    correlation_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
) -> PaginatedResponse[T]:
    """Helper to construct PaginatedResponse with computed pagination metadata."""
    pagination = calculate_pagination_metadata(
        total_items=total_items,
        page=page,
        page_size=page_size,
    )
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str
        except (ValueError, TypeError):
            correlation_id = None

    meta = ResponseMeta(
        correlation_id=correlation_id or ResponseMeta().correlation_id,
        status_code=status_code,
        request_id=request_id,
    )
    return PaginatedResponse(meta=meta, pagination=pagination, items=items)


def cursor_paginated_response(
    items: List[T],
    next_cursor: Optional[str] = None,
    prev_cursor: Optional[str] = None,
    has_more: bool = False,
    total_items: Optional[int] = None,
    status_code: int = 200,
    correlation_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
) -> CursorPaginatedResponse[T]:
    """Helper to construct CursorPaginatedResponse for large or dynamic collections."""
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str
        except (ValueError, TypeError):
            correlation_id = None

    meta = ResponseMeta(
        correlation_id=correlation_id or ResponseMeta().correlation_id,
        status_code=status_code,
        request_id=request_id,
    )
    cursor = CursorMeta(
        next_cursor=next_cursor,
        prev_cursor=prev_cursor,
        has_more=has_more,
        total_items=total_items,
    )
    return CursorPaginatedResponse(meta=meta, cursor=cursor, items=items)


def empty_response(
    status_code: int = 200,
    correlation_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
) -> EmptyResponse:
    """Helper to construct an empty success acknowledgement."""
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str
        except (ValueError, TypeError):
            correlation_id = None

    meta = ResponseMeta(
        correlation_id=correlation_id or ResponseMeta().correlation_id,
        status_code=status_code,
        request_id=request_id,
    )
    return EmptyResponse(meta=meta, success=True)


def action_response(
    message: str = "Operation completed successfully",
    resource_id: Optional[UUID] = None,
    success: bool = True,
    status_code: int = 200,
    correlation_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
) -> ActionResponse:
    """Helper to construct an action status envelope."""
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str
        except (ValueError, TypeError):
            correlation_id = None

    meta = ResponseMeta(
        correlation_id=correlation_id or ResponseMeta().correlation_id,
        status_code=status_code,
        request_id=request_id,
    )
    return ActionResponse(
        meta=meta,
        success=success,
        message=message,
        resource_id=resource_id,
    )


def error_response(
    error_code: str,
    message: str,
    status_code: int = 400,
    details: Optional[List[ErrorDetail]] = None,
    correlation_id: Optional[UUID] = None,
    error_uri: Optional[str] = None,
) -> ErrorResponse:
    """Helper to construct canonical RFC 7807 ErrorResponse."""
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str
        except (ValueError, TypeError):
            correlation_id = None

    meta = ResponseMeta(
        correlation_id=correlation_id or ResponseMeta().correlation_id,
        status_code=status_code,
    )
    return ErrorResponse(
        meta=meta,
        error_code=error_code,
        message=message,
        details=details or [],
        error_uri=error_uri,
    )


__all__ = [
    "ResponseMeta",
    "StandardResponse",
    "APIResponse",
    "PaginationMeta",
    "PaginatedResponse",
    "CursorMeta",
    "CursorPaginatedResponse",
    "ErrorDetail",
    "APIError",
    "ErrorResponse",
    "PaginationParams",
    "CursorPaginationParams",
    "SortParams",
    "EmptyResponse",
    "ActionResponse",
    "calculate_pagination_metadata",
    "success_response",
    "paginated_response",
    "cursor_paginated_response",
    "empty_response",
    "action_response",
    "error_response",
]
