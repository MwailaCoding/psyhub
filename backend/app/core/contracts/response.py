"""Contract 3: API Errors & Response Conventions (v1.0.0).

Backward-compatible re-export module routing to backend.app.core.contracts.v1.api.
"""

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
