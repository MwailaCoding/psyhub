"""
Comprehensive Unit Tests for PsychHub Core Foundation Modules.

Milestone: M0 Foundation Backend
Verifies:
1. config.py (AppSettings / Settings, SecretStr masking, fail-closed environment validation)
2. exceptions.py (Domain exceptions: AuthenticationError, AuthorizationError, NotFoundError,
   ConflictError, ValidationError, IneligibleAgeError, RFC 7807 format)
3. responses.py (StandardResponse, PaginatedResponse, APIError, ErrorResponse, PaginationParams, SortParams)
4. database.py (Session provider, RLS context injection, transactional decorator)
5. auth/password.py (OWASP Argon2id parameters, verification, dummy hash timing attack defense)
6. auth/permissions.py (11 canonical roles, ROLE_PERMISSIONS_MAP, permission union resolution)
7. auth/dependencies.py (AuthenticatedPrincipal, require_authenticated_user, require_roles, require_permissions)
8. storage/provider.py & storage/mock.py (StorageProviderProtocol, MIME validation, 20MB ceiling, 15-min TTL)
9. audit/logger.py (log_audit_event, log_sensitive_access_event with >=10 char check, HMAC stripping)
10. main.py (create_app factory, correlation ID middleware, security headers, RFC 7807 error handlers)
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from typing import Any, Dict
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, status
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

# Core Imports
from backend.app.core.config import (
    AppEnvironment,
    AppSettings,
    DatabaseConfig,
    SecurityConfig,
    Settings,
    StorageConfig,
    WorkerConfig,
    clear_settings_cache,
    get_settings,
)
from backend.app.core.exceptions import (
    AccountLockedError,
    AccountStatusError,
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    ConflictError,
    DomainException,
    EmailAlreadyExistsError,
    IneligibleAgeError,
    InvalidCredentialsError,
    NotFoundError,
    PermissionDeniedError,
    ResourceNotFoundError,
    SensitiveAccessDeniedError,
    UnderageRegistrationError,
    ValidationError,
)
from backend.app.core.responses import (
    APIError,
    APIResponse,
    ErrorDetail,
    ErrorResponse,
    PaginatedResponse,
    PaginationMeta,
    PaginationParams,
    ResponseMeta,
    SortParams,
    StandardResponse,
    calculate_pagination_metadata,
    error_response,
    paginated_response,
    success_response,
)
from backend.app.core.database import (
    get_db,
    get_rls_db,
    set_transaction_rls_context,
    transactional,
)
from backend.app.core.auth.password import (
    ARGON2_HASH_LEN,
    ARGON2_MEMORY_COST_KIB,
    ARGON2_PARALLELISM,
    ARGON2_SALT_LEN,
    ARGON2_TIME_COST,
    DUMMY_ARGON2_HASH,
    calculate_dummy_hash,
    hash_password,
    needs_rehash,
    verify_password,
)
from backend.app.core.auth.permissions import (
    CANONICAL_ROLES,
    ROLE_PERMISSIONS_MAP,
    SystemRole,
    has_permission,
    has_role,
    resolve_permissions_for_roles,
)
from backend.app.core.auth.dependencies import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    get_current_principal,
    get_optional_principal,
    require_authenticated_user,
    require_permissions,
    require_roles,
)
from backend.app.core.storage.provider import (
    ALLOWED_CREDENTIAL_MIME_TYPES,
    MAX_CREDENTIAL_FILE_SIZE_BYTES,
    PRESIGNED_URL_TTL_SECONDS,
    PresignedDownloadRequest,
    PresignedUploadRequest,
    StorageClassificationEnum,
    StorageProviderProtocol,
    validate_credential_upload,
)
from backend.app.core.storage.mock import MockStorageProvider, get_storage_provider
from backend.app.core.audit.logger import (
    AuditLogger,
    AuditServiceProtocol,
    get_audit_logger,
    log_audit_event,
    log_sensitive_access_event,
    strip_hmac_tokens,
)
from backend.app.main import create_app


# ==============================================================================
# 1. AppSettings & Configuration Tests
# ==============================================================================
class TestCoreConfig:
    """Verifies typed configuration models and security invariants."""

    def test_settings_alias_and_singleton(self):
        """Settings is an alias to AppSettings and get_settings returns singleton."""
        assert Settings is AppSettings
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2
        assert isinstance(s1, AppSettings)

    def test_secrets_masked_in_repr(self):
        """SecretStr parameters mask plain text in repr and string outputs."""
        settings = AppSettings(
            security=SecurityConfig(
                app_secret_key="my_super_secret_cryptographic_key_32_chars"
            )
        )
        repr_output = repr(settings.security)
        assert "my_super_secret_cryptographic_key_32_chars" not in repr_output
        assert "**********" in repr_output

    def test_production_fails_if_debug_enabled(self, monkeypatch):
        """Fail-closed invariant: app_debug=True in production raises ConfigurationError."""
        clear_settings_cache()
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("APP_DEBUG", "true")
        monkeypatch.setenv("APP_SECRET_KEY", "ultra_strong_random_secret_32_chars_long_prod")
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@db.prod:5432/db")
        monkeypatch.setenv("REDIS_URL", "redis://redis.prod:6379/0")

        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        assert "APP_DEBUG must be False" in str(exc_info.value)
        clear_settings_cache()

    def test_production_fails_on_insecure_placeholder_secret(self, monkeypatch):
        """Fail-closed invariant: blacklisted or weak APP_SECRET_KEY raises ConfigurationError."""
        clear_settings_cache()
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("APP_DEBUG", "false")
        monkeypatch.setenv("APP_SECRET_KEY", "changeme")
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@db.prod:5432/db")
        monkeypatch.setenv("REDIS_URL", "redis://redis.prod:6379/0")

        with pytest.raises(ConfigurationError) as exc_info:
            get_settings()
        assert "APP_SECRET_KEY contains a blacklisted placeholder" in str(exc_info.value)
        clear_settings_cache()


# ==============================================================================
# 2. Domain Exceptions & RFC 7807 Tests
# ==============================================================================
class TestCoreExceptions:
    """Verifies domain exception hierarchy and RFC 7807 attributes."""

    def test_domain_exception_hierarchy(self):
        """All domain exceptions inherit from DomainException and produce RFC 7807 attributes."""
        auth_err = AuthenticationError("Auth failed", code="UNAUTHORIZED")
        assert auth_err.status_code == 401
        assert auth_err.code == "UNAUTHORIZED"
        assert auth_err.message == "Auth failed"

        perm_err = AuthorizationError("Forbidden", code="FORBIDDEN")
        assert perm_err.status_code == 403
        assert perm_err.code == "FORBIDDEN"

        not_found = NotFoundError("Item not found", code="NOT_FOUND")
        assert not_found.status_code == 404

        conflict = ConflictError("Resource exists", code="CONFLICT")
        assert conflict.status_code == 409

        val_err = ValidationError("Bad payload", code="VALIDATION_ERROR")
        assert val_err.status_code == 422

        age_err = IneligibleAgeError("Under 13 prohibited")
        assert age_err.status_code == 422
        assert age_err.code == "INELIGIBLE_AGE"
        assert isinstance(age_err, ValidationError)

    def test_specialized_exception_subclasses(self):
        """Specialized exceptions inherit from canonical domain categories."""
        cred_err = InvalidCredentialsError()
        assert isinstance(cred_err, AuthenticationError)
        assert cred_err.status_code == 401
        assert cred_err.code == "INVALID_CREDENTIALS"

        email_err = EmailAlreadyExistsError()
        assert isinstance(email_err, ConflictError)
        assert email_err.status_code == 409
        assert email_err.code == "EMAIL_ALREADY_EXISTS"

        res_err = ResourceNotFoundError("User", "usr_123")
        assert isinstance(res_err, NotFoundError)
        assert res_err.status_code == 404
        assert "usr_123" in res_err.message

        underage = UnderageRegistrationError()
        assert isinstance(underage, IneligibleAgeError)
        assert underage.status_code == 422

        locked = AccountLockedError(retry_after_seconds=300)
        assert locked.status_code == 423
        assert locked.headers.get("Retry-After") == "300"

    def test_to_error_response_serialization(self):
        """to_error_response converts domain exception to canonical ErrorResponse envelope."""
        err = DomainException(
            status_code=400,
            code="BAD_INPUT",
            message="Input data was malformed",
            details={"field": "email", "reason": "invalid format"},
        )
        res = err.to_error_response(correlation_id=UUID("00000000-0000-0000-0000-000000000001"))
        assert isinstance(res, ErrorResponse)
        assert res.error_code == "BAD_INPUT"
        assert res.meta.status_code == 400
        assert str(res.meta.correlation_id) == "00000000-0000-0000-0000-000000000001"


# ==============================================================================
# 3. Response Conventions & Envelopes Tests
# ==============================================================================
class TestCoreResponses:
    """Verifies response envelopes, pagination calculations, and error models."""

    def test_standard_response_envelope(self):
        """StandardResponse wraps data and attaches ResponseMeta."""
        resp = success_response(data={"id": "item_1", "name": "Counseling"}, status_code=200)
        assert isinstance(resp, StandardResponse)
        assert resp.data["id"] == "item_1"
        assert resp.meta.status_code == 200
        assert isinstance(resp.meta.correlation_id, UUID)
        assert isinstance(resp.meta.timestamp, datetime)

    def test_paginated_response_envelope_and_math(self):
        """calculate_pagination_metadata computes pages, boundaries, and navigation flags."""
        meta = calculate_pagination_metadata(total_items=105, page=1, page_size=20)
        assert meta.total_items == 105
        assert meta.total_pages == 6
        assert meta.has_next is True
        assert meta.has_prev is False

        # Last page
        meta_last = calculate_pagination_metadata(total_items=105, page=6, page_size=20)
        assert meta_last.has_next is False
        assert meta_last.has_prev is True

        # Paginated response construction
        p_resp = paginated_response(items=[1, 2, 3], total_items=105, page=1, page_size=20)
        assert isinstance(p_resp, PaginatedResponse)
        assert len(p_resp.items) == 3
        assert p_resp.pagination.total_pages == 6

    def test_pagination_params_offset(self):
        """PaginationParams translates 1-indexed page and page_size into SQL offset/limit."""
        params = PaginationParams(page=3, page_size=25)
        assert params.offset == 50
        assert params.limit == 25

    def test_sort_params_direction(self):
        """SortParams validates sorting directions and supplies is_ascending flag."""
        sort_asc = SortParams(sort_by="price", sort_direction="asc")
        assert sort_asc.is_ascending is True

        sort_desc = SortParams(sort_by="created_at", sort_direction="desc")
        assert sort_desc.is_ascending is False

    def test_error_response_and_api_error(self):
        """ErrorResponse and APIError (ErrorDetail) serialize RFC 7807 details."""
        err_detail = APIError(field="email", message="Email format invalid", code="INVALID_EMAIL")
        assert err_detail.field == "email"
        assert isinstance(err_detail, ErrorDetail)

        err_resp = error_response(
            error_code="VALIDATION_FAILED",
            message="Data validation failed",
            status_code=422,
            details=[err_detail],
        )
        assert isinstance(err_resp, ErrorResponse)
        assert err_resp.error_code == "VALIDATION_FAILED"
        assert len(err_resp.details) == 1
        assert err_resp.details[0].field == "email"


# ==============================================================================
# 4. Database Session Provider & RLS Injection Tests
# ==============================================================================
class TestCoreDatabase:
    """Verifies database dependencies and transaction-local RLS context."""

    def test_get_db_yields_session(self):
        """get_db yields a session and ensures clean closure."""
        session_gen = get_db()
        session = next(session_gen)
        assert isinstance(session, Session)
        # Finalize generator
        try:
            next(session_gen)
        except StopIteration:
            pass

    def test_set_transaction_rls_context_execution(self, db_session: Session):
        """set_transaction_rls_context executes on session without SQL syntax errors."""
        test_uid = uuid4()
        set_transaction_rls_context(
            session=db_session,
            user_id=test_uid,
            role="client",
            tenant_id=None,
        )
        if db_session.bind and db_session.bind.dialect.name == "postgresql":
            val = db_session.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
            assert val == str(test_uid)

    def test_transactional_decorator_commit(self, db_session: Session):
        """@transactional decorator establishes transaction boundary and commits on success."""
        @transactional()
        def operation(db: Session) -> str:
            return "success_result"

        res = operation(db_session)
        assert res == "success_result"


# ==============================================================================
# 5. Password Hashing (Argon2id) & Anti-Timing Defense Tests
# ==============================================================================
class TestCoreAuthPassword:
    """Verifies OWASP Argon2id password hashing parameters and anti-timing attack defense."""

    def test_argon2id_parameters_match_owasp(self):
        """Validates parameter constants match OWASP recommendations."""
        assert ARGON2_MEMORY_COST_KIB == 65536  # 64 MiB
        assert ARGON2_TIME_COST == 3           # 3 iterations
        assert ARGON2_PARALLELISM == 4         # 4 threads
        assert ARGON2_SALT_LEN == 16           # 16 bytes
        assert ARGON2_HASH_LEN == 32           # 32 bytes

    def test_hash_and_verify_password(self):
        """hash_password creates a valid $argon2id$ hash and verify_password verifies correctly."""
        raw_password = "SecurePassword2026!#"
        hashed = hash_password(raw_password)

        assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
        assert verify_password(raw_password, hashed) is True
        assert verify_password("WrongPassword123", hashed) is False
        assert verify_password("", hashed) is False

    def test_calculate_dummy_hash_timing_defense(self):
        """calculate_dummy_hash executes valid Argon2 verification and always returns False."""
        res = calculate_dummy_hash("random_user_password_attempt")
        assert res is False

    def test_needs_rehash_detection(self):
        """needs_rehash returns False for current parameters, True for outdated hashes."""
        current_hash = hash_password("ValidPassword123")
        assert needs_rehash(current_hash) is False
        # Old weak MD5 / dummy string
        assert needs_rehash("$1$weak$dummy") is True


# ==============================================================================
# 6. Canonical Roles & Granular RBAC Permissions Tests
# ==============================================================================
class TestCoreAuthPermissions:
    """Verifies canonical 11 roles, ROLE_PERMISSIONS_MAP, and permission union resolution."""

    def test_canonical_roles_inventory(self):
        """Platform defines exactly 11 canonical system roles."""
        assert len(CANONICAL_ROLES) == 11
        expected_roles = {
            "client", "professional", "support_agent", "moderator",
            "compliance_officer", "clinical_director", "safeguarding_officer",
            "safeguarding_lead", "financial_controller", "platform_admin", "super_admin"
        }
        assert CANONICAL_ROLES == expected_roles

    def test_role_permissions_map_coverage(self):
        """Every canonical role exists in ROLE_PERMISSIONS_MAP with granted permissions."""
        for role in CANONICAL_ROLES:
            assert role in ROLE_PERMISSIONS_MAP
            assert len(ROLE_PERMISSIONS_MAP[role]) > 0

    def test_multi_role_permission_union(self):
        """Multi-role users possess the algebraic union of permissions across all their roles."""
        # Client + Moderator
        perms = resolve_permissions_for_roles(["client", "moderator"])
        assert "booking:create:self" in perms  # From client
        assert "forum:moderate" in perms       # From moderator
        assert "pro_auth:grant" not in perms   # Clinical director only

    def test_super_admin_wildcard_permission(self):
        """super_admin role or 'admin:all' permission satisfies any authorization check."""
        assert has_role(["super_admin"], ["clinical_director"]) is True
        assert has_permission(["admin:all"], "any:domain:action") is True
        assert has_permission(["identity:read:self"], "pro_auth:grant") is False


# ==============================================================================
# 7. Authorization Dependencies & Guards Tests
# ==============================================================================
class TestCoreAuthDependencies:
    """Verifies AuthenticatedPrincipal and route guards (require_roles, require_permissions)."""

    def test_authenticated_principal_attributes(self):
        """AuthenticatedPrincipal exposes id, email, user_id, is_active, and permission checks."""
        uid = uuid4()
        principal = AuthenticatedPrincipal(
            id=uid,
            email="test@psychhub.ke",
            account_status=AccountStatusEnum.ACTIVE,
            roles=["client"],
        )
        assert principal.user_id == uid
        assert principal.is_active is True
        assert principal.has_role("client") is True
        assert principal.has_role("super_admin") is False
        assert principal.has_permission("booking:create:self") is True

    @pytest.mark.anyio
    async def test_require_authenticated_user_active_check(self):
        """require_authenticated_user rejects suspended or deactivated users with AccountStatusError."""
        active_user = AuthenticatedPrincipal(
            id=uuid4(),
            email="active@psychhub.ke",
            account_status=AccountStatusEnum.ACTIVE,
            roles=["client"],
        )
        checked = await require_authenticated_user(active_user)
        assert checked is active_user

        suspended_user = AuthenticatedPrincipal(
            id=uuid4(),
            email="suspended@psychhub.ke",
            account_status=AccountStatusEnum.SUSPENDED,
            roles=["client"],
        )
        with pytest.raises(AccountStatusError) as exc_info:
            await require_authenticated_user(suspended_user)
        assert exc_info.value.status_code == 403

    @pytest.mark.anyio
    async def test_require_roles_guard(self):
        """require_roles allows matching roles and raises AuthorizationError otherwise."""
        guard = require_roles("compliance_officer", "clinical_director")

        officer = AuthenticatedPrincipal(
            id=uuid4(), email="officer@psychhub.ke", roles=["compliance_officer"]
        )
        res = await guard(officer)
        assert res is officer

        client = AuthenticatedPrincipal(
            id=uuid4(), email="client@psychhub.ke", roles=["client"]
        )
        with pytest.raises(AuthorizationError) as exc_info:
            await guard(client)
        assert exc_info.value.status_code == 403

    @pytest.mark.anyio
    async def test_require_permissions_guard(self):
        """require_permissions allows callers with all required permissions and raises AuthorizationError if missing."""
        guard = require_permissions("pro_app:read:all", "pro_app:review")

        officer = AuthenticatedPrincipal(
            id=uuid4(), email="officer@psychhub.ke", roles=["compliance_officer"]
        )
        res = await guard(officer)
        assert res is officer

        client = AuthenticatedPrincipal(
            id=uuid4(), email="client@psychhub.ke", roles=["client"]
        )
        with pytest.raises(AuthorizationError) as exc_info:
            await guard(client)
        assert exc_info.value.status_code == 403


# ==============================================================================
# 8. Storage Provider Protocol, Mock & Validation Tests
# ==============================================================================
class TestCoreStorage:
    """Verifies StorageProviderProtocol, MIME validation, 20MB ceiling, and MockStorageProvider."""

    def test_storage_provider_protocol_compliance(self):
        """MockStorageProvider satisfies StorageProviderProtocol runtime check."""
        provider = MockStorageProvider()
        assert isinstance(provider, StorageProviderProtocol)

    def test_validate_credential_upload_mime_types(self):
        """validate_credential_upload accepts PDF, JPEG, PNG, and rejects unsupported types."""
        # Valid MIME types
        validate_credential_upload("application/pdf", 1024)
        validate_credential_upload("image/jpeg", 1024)
        validate_credential_upload("image/png", 1024)

        # Disallowed MIME types
        with pytest.raises(ValidationError) as exc1:
            validate_credential_upload("application/x-msdownload", 1024)
        assert exc1.value.code == "UNSUPPORTED_MEDIA_TYPE"

        with pytest.raises(ValidationError) as exc2:
            validate_credential_upload("text/plain", 1024)
        assert exc2.value.code == "UNSUPPORTED_MEDIA_TYPE"

    def test_validate_credential_upload_20mb_ceiling(self):
        """validate_credential_upload enforces 20MB ceiling (20,971,520 bytes)."""
        # Exactly 20 MB -> Allowed
        validate_credential_upload("application/pdf", 20 * 1024 * 1024)

        # 20 MB + 1 byte -> Exceeds ceiling
        with pytest.raises(ValidationError) as exc:
            validate_credential_upload("application/pdf", (20 * 1024 * 1024) + 1)
        assert exc.value.code == "FILE_TOO_LARGE"

    @pytest.mark.anyio
    async def test_mock_storage_presigned_upload_and_download(self):
        """MockStorageProvider creates presigned upload and download URLs with 15-min TTL."""
        provider = MockStorageProvider(bucket_name="psychhub-test-bucket")
        uid = uuid4()
        checksum = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

        upload_req = PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name="license.pdf",
            content_type="application/pdf",
            file_size_bytes=500_000,
            sha256_checksum=checksum,
            owner_user_id=uid,
        )
        upload_resp = await provider.generate_presigned_upload(upload_req)
        assert upload_resp.storage_ref.startswith("r2://psychhub-test-bucket/credential_document/")
        assert "X-Amz-Expires=900" in upload_resp.upload_url
        assert upload_resp.required_headers["x-amz-checksum-sha256"] == checksum

        # Download URL
        download_req = PresignedDownloadRequest(
            storage_ref=upload_resp.storage_ref,
            requester_user_id=uid,
            purpose_reason="Verification review",
        )
        download_resp = await provider.generate_presigned_download(download_req)
        assert "storage.psychhub.internal" in download_resp.download_url
        assert "X-Amz-Expires=900" in download_resp.download_url


# ==============================================================================
# 9. Audit Event & Sensitive Access Logging Tests
# ==============================================================================
class TestCoreAuditLogger:
    """Verifies audit logging, >=10 char justification guard, and HMAC token stripping."""

    def test_strip_hmac_tokens(self):
        """strip_hmac_tokens strips signature and security tokens from presigned URLs."""
        raw_url = (
            "https://bucket.r2.cloudflarestorage.com/credentials/doc.pdf"
            "?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            "&X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20261110%2Fauto%2Fs3%2Faws4_request"
            "&X-Amz-Date=20261110T220000Z"
            "&X-Amz-Expires=900"
            "&X-Amz-Signature=d41d8cd98f00b204e9800998ecf8427e"
            "&versionId=3"
        )
        sanitized = strip_hmac_tokens(raw_url)
        assert "d41d8cd98f00b204e9800998ecf8427e" not in sanitized
        assert "X-Amz-Signature" not in sanitized
        assert "AKIAIOSFODNN7EXAMPLE" not in sanitized
        assert "versionId=3" in sanitized

    def test_sensitive_access_rejects_reason_under_10_chars(self, db_session: Session):
        """log_sensitive_access_event raises SensitiveAccessDeniedError if reason is < 10 characters."""
        with pytest.raises(SensitiveAccessDeniedError) as exc:
            log_sensitive_access_event(
                db=db_session,
                accessor_user_id=uuid4(),
                accessor_role="compliance_officer",
                target_data_domain="credential_document",
                target_record_id=uuid4(),
                access_reason="audit",  # 5 characters -> Must reject
            )
        assert exc.value.status_code in (400, 422)

    def test_log_audit_event_persists(self, db_session: Session):
        """log_audit_event records AuditEvent in session."""
        actor_id = uuid4()
        event = log_audit_event(
            db=db_session,
            event_type="auth.login.success",
            actor_user_id=actor_id,
            actor_role="client",
            action="EXECUTE",
            resource_type="auth_session",
            resource_id="session_123",
            outcome="success",
            ip_address="192.168.1.10",
            metadata_json={"method": "password"},
        )
        assert event.event_type == "auth.login.success"
        assert event.actor_user_id == actor_id
        assert event.outcome == "success"
        assert "method" in event.metadata_json


# ==============================================================================
# 10. FastAPI Factory & Global Middleware Tests
# ==============================================================================
class TestCoreMainApp:
    """Verifies create_app factory, correlation ID, security headers, and error handlers."""

    def test_create_app_factory_instance(self):
        """create_app creates an isolated FastAPI instance configured with state and routes."""
        test_app = create_app()
        assert isinstance(test_app, FastAPI)
        assert hasattr(test_app.state, "settings")
        assert hasattr(test_app.state, "is_alive")

    def test_correlation_id_and_security_headers_middleware(self):
        """Middleware pipeline sets X-Correlation-ID and security headers."""
        test_app = create_app()

        @test_app.get("/test/probe")
        def _probe():
            return {"status": "ok"}

        with TestClient(test_app) as client:
            resp = client.get("/test/probe")
            assert resp.status_code == 200
            assert "X-Correlation-ID" in resp.headers
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            assert resp.headers.get("X-Frame-Options") == "DENY"

    def test_global_rfc7807_exception_handler(self):
        """Global exception handler formats domain exceptions into RFC 7807 ErrorResponse JSON."""
        test_app = create_app()

        @test_app.get("/test/raise-domain-error")
        def _raise_error():
            raise UnderageRegistrationError("Under-13 self-registration is barred.")

        with TestClient(test_app) as client:
            resp = client.get("/test/raise-domain-error")
            assert resp.status_code == 422
            body = resp.json()
            assert body["error_code"] == "INELIGIBLE_AGE"
            assert "Under-13" in body["message"]
