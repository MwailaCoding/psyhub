"""Comprehensive automated tests for Specialist Agent A02: Shared Contracts & API Conventions.

Verifies:
- Serialization and validation of standard response envelopes
- Offset and cursor pagination primitives and mathematical boundaries
- Sorting parameters and direction constraints
- RFC 7807 error envelopes and field details
- Exception hierarchy, HTTP status codes, and security sanitization
- Request context propagation and telemetry
- Deprecation header generation and versioning conventions
- FastAPI dependency integration
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from uuid import UUID, uuid4
import pytest
from pydantic import BaseModel, ValidationError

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
from backend.app.core.contracts.v1.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.core.contracts.v1.context import (
    RequestContext,
    get_current_request_context,
    set_current_request_context,
)
from backend.app.core.contracts.v1.conventions import (
    API_V1_PREFIX,
    APIVersion,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    SAFEGUARDING_PREFIX,
    calculate_pagination_metadata,
    create_deprecation_headers,
)
from backend.app.core.contracts.v1.errors import (
    AuthenticationException,
    AuthorizationException,
    BusinessRuleViolationException,
    ConflictException,
    ErrorCode,
    PsychHubAPIException,
    RateLimitExceededException,
    ResourceNotFoundException,
    ServiceUnavailableException,
    ValidationException,
    map_exception_to_error_response,
)
from backend.app.api.responses import (
    action_response,
    cursor_paginated_response,
    empty_response,
    error_response,
    paginated_response,
    success_response,
)


class SampleDTO(BaseModel):
    id: UUID
    name: str
    amount: int


# =====================================================================
# 1. Standard Single-Resource Response Tests
# =====================================================================

class TestStandardResponseEnvelopes:
    def test_response_meta_defaults(self):
        meta = ResponseMeta()
        assert isinstance(meta.correlation_id, UUID)
        assert isinstance(meta.timestamp, datetime)
        assert meta.status_code == 200
        assert meta.request_id is None

    def test_standard_response_serialization(self):
        sample = SampleDTO(id=uuid4(), name="Therapy Module", amount=5000)
        resp = success_response(data=sample, status_code=201, request_id="req-99")

        dumped = resp.model_dump(mode="json")
        assert dumped["meta"]["status_code"] == 201
        assert dumped["meta"]["request_id"] == "req-99"
        assert dumped["data"]["name"] == "Therapy Module"
        assert dumped["data"]["amount"] == 5000
        assert UUID(dumped["data"]["id"]) == sample.id

    def test_empty_and_action_responses(self):
        cid = uuid4()
        empty = empty_response(status_code=204, correlation_id=cid)
        assert empty.success is True
        assert empty.meta.status_code == 204
        assert empty.meta.correlation_id == cid

        res_id = uuid4()
        action = action_response(
            message="Programme published",
            resource_id=res_id,
            success=True,
            status_code=200,
        )
        dumped = action.model_dump(mode="json")
        assert dumped["success"] is True
        assert dumped["message"] == "Programme published"
        assert UUID(dumped["resource_id"]) == res_id


# =====================================================================
# 2. Pagination Primitives & Calculation Tests
# =====================================================================

class TestPaginationPrimitives:
    def test_pagination_params_offset_math(self):
        params = PaginationParams(page=1, page_size=20)
        assert params.offset == 0
        assert params.limit == 20

        params = PaginationParams(page=3, page_size=15)
        assert params.offset == 30
        assert params.limit == 15

    def test_pagination_params_validation_constraints(self):
        # Page must be >= 1
        with pytest.raises(ValidationError):
            PaginationParams(page=0, page_size=20)
        with pytest.raises(ValidationError):
            PaginationParams(page=-5, page_size=20)

        # Page size must be between 1 and 100
        with pytest.raises(ValidationError):
            PaginationParams(page=1, page_size=0)
        with pytest.raises(ValidationError):
            PaginationParams(page=1, page_size=101)

        # Valid boundary values
        p_min = PaginationParams(page=1, page_size=1)
        assert p_min.page_size == 1
        p_max = PaginationParams(page=1, page_size=100)
        assert p_max.page_size == 100

    def test_calculate_pagination_metadata(self):
        # Exact division
        meta = calculate_pagination_metadata(total_items=100, page=1, page_size=20)
        assert meta.total_pages == 5
        assert meta.has_next is True
        assert meta.has_prev is False

        # Middle page
        meta_mid = calculate_pagination_metadata(total_items=100, page=3, page_size=20)
        assert meta_mid.has_next is True
        assert meta_mid.has_prev is True

        # Last page
        meta_last = calculate_pagination_metadata(total_items=100, page=5, page_size=20)
        assert meta_last.has_next is False
        assert meta_last.has_prev is True

        # Non-exact division (105 items / 20 = 6 pages)
        meta_rem = calculate_pagination_metadata(total_items=105, page=1, page_size=20)
        assert meta_rem.total_pages == 6

        # Zero items
        meta_zero = calculate_pagination_metadata(total_items=0, page=1, page_size=20)
        assert meta_zero.total_items == 0
        assert meta_zero.total_pages == 0
        assert meta_zero.has_next is False
        assert meta_zero.has_prev is False

    def test_paginated_response_helper(self):
        items = [SampleDTO(id=uuid4(), name=f"Item {i}", amount=i * 10) for i in range(5)]
        resp = paginated_response(
            items=items,
            total_items=45,
            page=1,
            page_size=5,
        )
        assert resp.pagination.total_items == 45
        assert resp.pagination.total_pages == 9
        assert resp.pagination.has_next is True
        assert len(resp.items) == 5

    def test_cursor_pagination_primitives(self):
        cursor_params = CursorPaginationParams(cursor="cur-xyz", page_size=50, direction="forward")
        assert cursor_params.cursor == "cur-xyz"
        assert cursor_params.page_size == 50

        # Invalid direction rejected
        with pytest.raises(ValidationError):
            CursorPaginationParams(cursor="cur-xyz", direction="sideways")

        items = ["log-1", "log-2", "log-3"]
        c_resp = cursor_paginated_response(
            items=items,
            next_cursor="cur-next",
            prev_cursor=None,
            has_more=True,
            total_items=100,
        )
        dumped = c_resp.model_dump(mode="json")
        assert dumped["cursor"]["next_cursor"] == "cur-next"
        assert dumped["cursor"]["has_more"] is True
        assert len(dumped["items"]) == 3


# =====================================================================
# 3. Sorting Parameters Tests
# =====================================================================

class TestSortingPrimitives:
    def test_sort_params_defaults_and_validation(self):
        sort = SortParams()
        assert sort.sort_by == "created_at"
        assert sort.sort_direction == "desc"
        assert sort.sort_order == "desc"
        assert sort.is_ascending is False

        sort_asc = SortParams(sort_by="price", sort_direction="asc")
        assert sort_asc.is_ascending is True
        assert sort_asc.sort_order == "asc"

        with pytest.raises(ValidationError):
            SortParams(sort_direction="diagonal")


# =====================================================================
# 4. Error Catalogue & RFC 7807 Envelope Tests
# =====================================================================

class TestErrorEnvelopesAndCatalogue:
    def test_error_response_rfc_7807_structure(self):
        detail = ErrorDetail(
            field="body.email",
            message="Must be a valid email",
            code="invalid_email",
        )
        err = error_response(
            error_code=ErrorCode.VALIDATION_ERROR.value,
            message="Input failed validation",
            status_code=422,
            details=[detail],
        )

        dumped = err.model_dump(mode="json")
        assert dumped["error_code"] == "VALIDATION_ERROR"
        assert dumped["code"] == "VALIDATION_ERROR"  # Compatibility alias
        assert dumped["message"] == "Input failed validation"
        assert len(dumped["details"]) == 1
        assert dumped["details"][0]["field"] == "body.email"

    def test_exception_hierarchy(self):
        # ResourceNotFoundException
        r_id = uuid4()
        not_found = ResourceNotFoundException(
            message="Programme not found",
            resource_type="Programme",
            resource_id=r_id,
        )
        assert not_found.status_code == 404
        assert not_found.code == ErrorCode.RESOURCE_NOT_FOUND.value
        assert not_found.details_dict["resource_id"] == str(r_id)
        assert not_found.to_error_response().error_code == "RESOURCE_NOT_FOUND"

        # ValidationException
        val_exc = ValidationException(message="Invalid format", details={"slug": "Already taken"})
        assert val_exc.status_code == 422
        assert val_exc.code == ErrorCode.VALIDATION_ERROR.value

        # ConflictException
        conf_exc = ConflictException(message="Concurrent write clash")
        assert conf_exc.status_code == 409

        # BusinessRuleViolationException
        biz_exc = BusinessRuleViolationException(
            message="Underage enrollment forbidden",
            code=ErrorCode.INELIGIBLE_AGE,
        )
        assert biz_exc.status_code == 422
        assert biz_exc.code == ErrorCode.INELIGIBLE_AGE.value

        # RateLimitExceededException
        rate_exc = RateLimitExceededException(retry_after_seconds=30)
        assert rate_exc.status_code == 429
        assert rate_exc.headers["Retry-After"] == "30"

        # ServiceUnavailableException
        serv_exc = ServiceUnavailableException(retry_after_seconds=10)
        assert serv_exc.status_code == 503
        assert serv_exc.headers["Retry-After"] == "10"

    def test_map_exception_to_error_response_sanitization(self):
        # Raw database exception with SQL string
        db_exc = RuntimeError("SELECT * FROM sensitive_table WHERE password='secret' FAILED: disk full")

        # In production: must mask internal SQL text
        prod_resp = map_exception_to_error_response(db_exc, app_env="production")
        assert prod_resp.meta.status_code == 500
        assert prod_resp.error_code == "INTERNAL_SERVER_ERROR"
        assert "password" not in prod_resp.message
        assert "sensitive_table" not in prod_resp.message
        assert prod_resp.message == "An unexpected internal server error occurred."

        # In development: allows diagnostics
        dev_resp = map_exception_to_error_response(db_exc, app_env="development")
        assert "RuntimeError" in dev_resp.message


# =====================================================================
# 5. Request Context Contract Tests
# =====================================================================

class TestRequestContextContract:
    def test_unauthenticated_request_context(self):
        cid = uuid4()
        ctx = RequestContext(
            correlation_id=cid,
            client_ip="192.168.1.1",
            user_agent="PsychHub-Test/1.0",
        )
        assert ctx.correlation_id == cid
        assert ctx.is_authenticated is False
        assert ctx.user_id is None

    def test_authenticated_request_context(self):
        user_id = uuid4()
        principal = AuthenticatedPrincipal(
            id=user_id,
            email="therapist@psychhub.co.ke",
            account_status=AccountStatusEnum.ACTIVE,
            roles=["professional", "learner"],
            permissions={"read:programmes", "write:programmes"},
        )
        ctx = RequestContext(
            principal=principal,
            client_ip="10.0.0.1",
        )
        assert ctx.is_authenticated is True
        assert ctx.user_id == user_id
        assert ctx.principal.has_role("professional") is True
        assert ctx.principal.has_permission("read:programmes") is True

    def test_contextvars_get_and_set(self):
        cid = uuid4()
        ctx = RequestContext(correlation_id=cid)
        set_current_request_context(ctx)

        retrieved = get_current_request_context()
        assert retrieved.correlation_id == cid


# =====================================================================
# 6. Versioning & Conventions Tests
# =====================================================================

class TestConventionsAndVersioning:
    def test_version_constants(self):
        assert APIVersion.V1.value == "v1"
        assert API_V1_PREFIX == "/api/v1"
        assert SAFEGUARDING_PREFIX == "/api/v1/safeguarding"
        assert DEFAULT_PAGE_SIZE == 20
        assert MAX_PAGE_SIZE == 100

    def test_deprecation_headers(self):
        sunset = datetime(2027, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        deprec = datetime(2026, 11, 1, 0, 0, 0, tzinfo=timezone.utc)
        headers = create_deprecation_headers(
            sunset_date=sunset,
            deprecation_date=deprec,
            alternative_uri="/api/v2/items",
        )

        assert "Sunset" in headers
        assert "Deprecation" in headers
        assert headers["Link"] == '</api/v2/items>; rel="successor-version"'
