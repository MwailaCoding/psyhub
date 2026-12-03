"""Contract: API Conventions & Versioning Guidelines (v1.0.0).

Defines architectural conventions for API routing, URI design, versioning,
deprecation headers, pagination calculation, and serialization standards.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, TypeVar
from uuid import UUID

from backend.app.core.contracts.v1.api import (
    CursorMeta,
    CursorPaginatedResponse,
    PaginatedResponse,
    PaginationMeta,
    ResponseMeta,
    StandardResponse,
)
from backend.app.core.logging import get_correlation_id

T = TypeVar("T")


class APIVersion(str, Enum):
    """Supported API versions across PsychHub."""

    V1 = "v1"


# Canonical API Prefix
API_V1_PREFIX = "/api/v1"
SAFEGUARDING_PREFIX = "/api/v1/safeguarding"

# Pagination Constraints
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def calculate_pagination_metadata(
    total_items: int,
    page: int,
    page_size: int,
) -> PaginationMeta:
    """
    Computes standard pagination metadata with strict boundary clamping.

    Args:
        total_items: Non-negative total items count across dataset.
        page: 1-indexed page number requested.
        page_size: Items requested per page (clamped to 1..MAX_PAGE_SIZE).

    Returns:
        PaginationMeta containing total_pages, has_next, and has_prev flags.
    """
    safe_size = max(1, min(page_size, MAX_PAGE_SIZE))
    safe_page = max(1, page)
    safe_total = max(0, total_items)

    total_pages = math.ceil(safe_total / safe_size) if safe_size > 0 else 0
    has_next = safe_page < total_pages
    has_prev = safe_page > 1 and total_pages > 0

    return PaginationMeta(
        page=safe_page,
        page_size=safe_size,
        total_items=safe_total,
        total_pages=total_pages,
        has_next=has_next,
        has_prev=has_prev,
    )


def create_deprecation_headers(
    sunset_date: Optional[datetime] = None,
    deprecation_date: Optional[datetime] = None,
    alternative_uri: Optional[str] = None,
) -> Dict[str, str]:
    """
    Constructs standard RFC 8594 Sunset and Deprecation HTTP headers.

    Args:
        sunset_date: UTC datetime when the endpoint will be permanently decommissioned.
        deprecation_date: UTC datetime when deprecation was announced.
        alternative_uri: Link to successor endpoint or migration guide.

    Returns:
        Dictionary of HTTP headers for response injection.
    """
    headers: Dict[str, str] = {}
    if deprecation_date:
        # IMF-fixdate format (e.g. "Sun, 06 Nov 1994 08:49:37 GMT")
        utc_dep = deprecation_date.astimezone(timezone.utc)
        headers["Deprecation"] = utc_dep.strftime("%a, %d %b %Y %H:%M:%S GMT")
    else:
        headers["Deprecation"] = "true"

    if sunset_date:
        utc_sunset = sunset_date.astimezone(timezone.utc)
        headers["Sunset"] = utc_sunset.strftime("%a, %d %b %Y %H:%M:%S GMT")

    if alternative_uri:
        headers["Link"] = f'<{alternative_uri}>; rel="successor-version"'

    return headers


def build_response_meta(
    status_code: int = 200,
    correlation_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
) -> ResponseMeta:
    """Builds ResponseMeta with current correlation context."""
    if correlation_id is None:
        cid_str = get_correlation_id()
        correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str

    return ResponseMeta(
        correlation_id=correlation_id,
        timestamp=datetime.now(timezone.utc),
        status_code=status_code,
        request_id=request_id,
    )


__all__ = [
    "APIVersion",
    "API_V1_PREFIX",
    "SAFEGUARDING_PREFIX",
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "calculate_pagination_metadata",
    "create_deprecation_headers",
    "build_response_meta",
]
