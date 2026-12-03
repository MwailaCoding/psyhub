"""Contract 3: API Errors & Response Conventions (v1.0.0).

Authoritative typed request/response envelopes, pagination primitives,
and RFC 7807 problem details models for the PsychHub backend modular monolith.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Generic, List, Optional, TypeVar
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

T = TypeVar("T")


class ResponseMeta(BaseModel):
    """Metadata included on all API responses for telemetry and request correlation."""

    correlation_id: UUID = Field(default_factory=uuid4, description="Unique correlation ID tracing request across tiers")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="UTC timestamp of response creation")
    status_code: int = Field(default=200, description="HTTP status code")
    request_id: Optional[str] = Field(default=None, description="Optional upstream request identifier")


class StandardResponse(BaseModel, Generic[T]):
    """Uniform envelope for single-resource responses."""

    meta: ResponseMeta
    data: T


class PaginationMeta(BaseModel):
    """Pagination metadata for collection responses."""

    page: int = Field(ge=1, description="Current page number (1-indexed)")
    page_size: int = Field(ge=1, le=100, description="Items per page (max 100)")
    total_items: int = Field(ge=0, description="Total matching items across all pages")
    total_pages: int = Field(ge=0, description="Total pages available")
    has_next: bool = Field(description="True if subsequent page exists")
    has_prev: bool = Field(description="True if preceding page exists")


class PaginatedResponse(BaseModel, Generic[T]):
    """Uniform envelope for collection responses."""

    meta: ResponseMeta
    pagination: PaginationMeta
    items: List[T]


class CursorMeta(BaseModel):
    """Cursor-based pagination metadata for high-scale or streaming feeds."""

    next_cursor: Optional[str] = Field(default=None, description="Opaque cursor token for next page")
    prev_cursor: Optional[str] = Field(default=None, description="Opaque cursor token for previous page")
    has_more: bool = Field(default=False, description="True if more items are available")
    total_items: Optional[int] = Field(default=None, description="Optional total items if calculated")


class CursorPaginatedResponse(BaseModel, Generic[T]):
    """Uniform envelope for cursor-based collection responses."""

    meta: ResponseMeta
    cursor: CursorMeta
    items: List[T]


class ErrorDetail(BaseModel):
    """Field-specific or contextual error information adhering to RFC 7807."""

    field: Optional[str] = Field(default=None, description="JSON path or parameter name causing validation error")
    message: str = Field(description="Human-readable explanation of specific error")
    code: str = Field(description="Machine-readable error classification code")
    context: Optional[Dict[str, Any]] = Field(default=None, description="Optional structured metadata for error debugging")


class ErrorResponse(BaseModel):
    """Canonical RFC 7807 Problem Details error payload returned for 4xx and 5xx responses."""

    meta: ResponseMeta
    error_code: str = Field(description="Authoritative machine-readable error classification")
    message: str = Field(description="Human-readable error summary")
    details: List[ErrorDetail] = Field(default_factory=list, description="Granular field-level errors")
    code: Optional[str] = Field(default=None, description="Backward-compatible alias for error_code")
    error_uri: Optional[str] = Field(default=None, description="Documentation URI for error resolution")

    def model_post_init(self, __context: Any) -> None:
        if self.code is None:
            self.code = self.error_code


class PaginationParams(BaseModel):
    """Query parameters for offset-based pagination."""

    page: int = Field(1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(20, ge=1, le=100, description="Items per page (1-100, default 20)")

    @property
    def offset(self) -> int:
        """Calculates SQL offset based on 1-indexed page and page_size."""
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        """Calculates SQL limit (page_size)."""
        return self.page_size


class CursorPaginationParams(BaseModel):
    """Query parameters for cursor-based pagination."""

    cursor: Optional[str] = Field(default=None, description="Opaque cursor token")
    page_size: int = Field(default=20, ge=1, le=100, description="Items to fetch (1-100)")
    direction: str = Field(default="forward", pattern="^(forward|backward)$", description="Pagination traversal direction")


class SortParams(BaseModel):
    """Query parameters for sorting results."""

    sort_by: str = Field("created_at", description="Field to sort by")
    sort_direction: str = Field("desc", pattern="^(asc|desc)$", description="Sort direction ('asc' or 'desc')")

    @property
    def sort_order(self) -> str:
        """Alias for sort_direction for compatibility."""
        return self.sort_direction

    @property
    def is_ascending(self) -> bool:
        """True if sort_direction is ascending."""
        return self.sort_direction.lower() == "asc"


class EmptyResponse(BaseModel):
    """Standard empty response envelope acknowledging successful operations without payload."""

    meta: ResponseMeta
    success: bool = Field(default=True, description="Indicates operation success")


class ActionResponse(BaseModel):
    """Standard status envelope for state-mutating commands."""

    meta: ResponseMeta
    success: bool = Field(default=True, description="Indicates command outcome")
    message: str = Field(default="Operation completed successfully", description="Descriptive outcome message")
    resource_id: Optional[UUID] = Field(default=None, description="ID of created or modified resource if applicable")


__all__ = [
    "ResponseMeta",
    "StandardResponse",
    "PaginationMeta",
    "PaginatedResponse",
    "CursorMeta",
    "CursorPaginatedResponse",
    "ErrorDetail",
    "ErrorResponse",
    "PaginationParams",
    "CursorPaginationParams",
    "SortParams",
    "EmptyResponse",
    "ActionResponse",
]
