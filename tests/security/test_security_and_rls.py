"""Comprehensive Unit and Integration Tests for A05:
Security Context, PostgreSQL RLS Propagation, Pool Sanitization, and Audit Hooks.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Dict, List, Tuple
from unittest.mock import MagicMock

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.core.audit import (
    AuditEventEnvelope,
    AuditOutcomeEnum,
    DatabaseAuditService,
    InMemoryAuditService,
    SensitiveAccessEventEnvelope,
    SensitiveActionTypeEnum,
    SensitiveDataDomainEnum,
    audit_sensitive_access_context,
    audit_sensitive_operation,
    sanitize_audit_metadata,
    set_audit_service,
)
from app.core.database import (
    GUC_ROLE,
    GUC_TENANT_ID,
    GUC_USER_ID,
    clear_session_rls_context,
    get_current_rls_gucs,
    get_rls_db,
    set_session_rls_context,
    transactional_rls_context,
)
from app.core.security import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    MockPrincipalProvider,
    SecurityContextMiddleware,
    clear_security_context,
    get_current_principal,
    get_security_context,
    require_active_principal,
    require_permissions,
    require_resource_ownership,
    require_roles,
    require_security_context,
    scoped_security_context,
)
from psychhub_db.core.base import Base
from psychhub_db.core.engine import register_pool_listeners
from psychhub_db.models.audit import AuditEvent, SensitiveAccessEvent


# =====================================================================
# 1. REQUEST-SCOPED SECURITY CONTEXT & CONCURRENCY ISOLATION TESTS
# =====================================================================


def test_security_context_default_deny():
    """Verify missing security context defaults to None and raises 401 when required."""
    clear_security_context()
    assert get_security_context() is None

    with pytest.raises(Exception) as exc_info:
        require_security_context()
    assert getattr(exc_info.value, "status_code", None) == 401


def test_security_context_scoping_and_reset():
    """Verify scoped_security_context binds principal and cleanly resets on exit."""
    clear_security_context()
    principal = MockPrincipalProvider.create(roles=["professional"])

    with scoped_security_context(principal) as active:
        assert active.id == principal.id
        assert get_security_context() == principal
        assert require_security_context().has_role("professional")

    # Must revert to None after exiting block
    assert get_security_context() is None


def test_security_context_resets_on_exception():
    """Verify security context cannot leak even if an unhandled exception occurs."""
    clear_security_context()
    principal = MockPrincipalProvider.create(roles=["client"])

    with pytest.raises(RuntimeError):
        with scoped_security_context(principal):
            assert get_security_context() == principal
            raise RuntimeError("Simulated request crash")

    assert get_security_context() is None


def test_concurrent_async_requests_cannot_leak_identity():
    """Verify concurrent async tasks maintain isolated ContextVar states with zero cross-request leakage."""

    async def _run_concurrent_tasks():
        user_a = MockPrincipalProvider.create(email="alice@psychhub.example", roles=["client"])
        user_b = MockPrincipalProvider.create(email="bob@psychhub.example", roles=["professional"])
        results: Dict[str, Tuple[uuid.UUID, List[str]]] = {}

        async def worker_task(name: str, principal: AuthenticatedPrincipal, delay: float):
            with scoped_security_context(principal):
                await asyncio.sleep(delay)
                current = require_security_context()
                results[name] = (current.id, current.roles)
                await asyncio.sleep(delay)
                assert get_security_context() == principal

        await asyncio.gather(
            worker_task("alice", user_a, 0.02),
            worker_task("bob", user_b, 0.01),
        )

        assert results["alice"] == (user_a.id, ["client"])
        assert results["bob"] == (user_b.id, ["professional"])
        assert get_security_context() is None

    asyncio.run(_run_concurrent_tasks())


# =====================================================================
# 2. FASTAPI MIDDLEWARE & AUTHORIZATION GUARD TESTS
# =====================================================================


def test_fastapi_security_middleware_and_guards():
    """Test default-deny route guards, role checks, permission checks, and ownership checks."""
    app = FastAPI()
    app.add_middleware(SecurityContextMiddleware)

    owner_uuid = uuid.uuid4()
    other_uuid = uuid.uuid4()
    resource_uuid = uuid.uuid4()

    @app.middleware("http")
    async def inject_test_principal(request: Request, call_next):
        role_header = request.headers.get("X-Test-Role")
        status_header = request.headers.get("X-Test-Status", "active")
        uid_header = request.headers.get("X-Test-User-Id")
        perm_header = request.headers.get("X-Test-Permissions", "")

        if role_header:
            uid = uuid.UUID(uid_header) if uid_header else owner_uuid
            perms = {p.strip() for p in perm_header.split(",") if p.strip()}
            request.state.principal = MockPrincipalProvider.create(
                user_id=uid,
                account_status=AccountStatusEnum(status_header),
                roles=[role_header],
                permissions=perms,
            )
        return await call_next(request)

    @app.get("/protected")
    def protected_route(principal: AuthenticatedPrincipal = Depends(require_active_principal)):
        return {"user_id": str(principal.id)}

    @app.get("/safeguarding-only")
    def safeguarding_route(
        principal: AuthenticatedPrincipal = Depends(require_roles(["safeguarding_officer"])),
    ):
        return {"role": principal.roles[0]}

    @app.get("/perm-protected")
    def permission_route(
        principal: AuthenticatedPrincipal = Depends(require_permissions(["finance:ApprovePayout"])),
    ):
        return {"ok": True}

    def lookup_owner(res_id: uuid.UUID, req: Any):
        if res_id == resource_uuid:
            return owner_uuid
        return None

    @app.get("/resources/{resource_id}")
    def resource_route(
        resource_id: str,
        principal: AuthenticatedPrincipal = Depends(
            require_resource_ownership(
                resource_id_param="resource_id",
                lookup_callable=lookup_owner,
                override_roles=["compliance_officer"],
            )
        ),
    ):
        return {"resource_id": resource_id, "accessed_by": str(principal.id)}

    client = TestClient(app)

    # 1. Missing authentication -> 401 Unauthorized
    resp = client.get("/protected")
    assert resp.status_code == 401

    # 2. Suspended account -> 403 Forbidden
    resp = client.get(
        "/protected",
        headers={"X-Test-Role": "client", "X-Test-Status": "suspended"},
    )
    assert resp.status_code == 403

    # 3. Role mismatch -> 403 Forbidden
    resp = client.get("/safeguarding-only", headers={"X-Test-Role": "client"})
    assert resp.status_code == 403

    # 4. Matching role -> 200 OK
    resp = client.get("/safeguarding-only", headers={"X-Test-Role": "safeguarding_officer"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "safeguarding_officer"

    # 5. Missing permission -> 403 Forbidden
    resp = client.get("/perm-protected", headers={"X-Test-Role": "professional"})
    assert resp.status_code == 403

    # 6. Matching permission -> 200 OK
    resp = client.get(
        "/perm-protected",
        headers={"X-Test-Role": "financial_controller", "X-Test-Permissions": "finance:ApprovePayout"},
    )
    assert resp.status_code == 200

    # 7. Resource ownership: owner succeeds -> 200 OK
    resp = client.get(
        f"/resources/{resource_uuid}",
        headers={"X-Test-Role": "client", "X-Test-User-Id": str(owner_uuid)},
    )
    assert resp.status_code == 200

    # 8. Resource ownership: non-owner denied -> 403 Forbidden
    resp = client.get(
        f"/resources/{resource_uuid}",
        headers={"X-Test-Role": "client", "X-Test-User-Id": str(other_uuid)},
    )
    assert resp.status_code == 403

    # 9. Resource ownership: override role succeeds -> 200 OK
    resp = client.get(
        f"/resources/{resource_uuid}",
        headers={"X-Test-Role": "compliance_officer", "X-Test-User-Id": str(other_uuid)},
    )
    assert resp.status_code == 200


# =====================================================================
# 3. POSTGRESQL RLS CONTEXT PROPAGATION & POOL SANITIZATION TESTS
# =====================================================================


def test_rls_set_config_transaction_local_sql_generation():
    """Verify set_session_rls_context executes parameterized transaction-local set_config calls."""
    mock_session = MagicMock(spec=Session)
    mock_bind = MagicMock()
    mock_bind.dialect.name = "postgresql"
    mock_session.get_bind.return_value = mock_bind

    user_id = uuid.uuid4()
    tenant_id = uuid.uuid4()
    principal = MockPrincipalProvider.create(
        user_id=user_id,
        roles=["safeguarding_officer"],
        tenant_id=tenant_id,
    )

    set_session_rls_context(mock_session, principal=principal)

    assert mock_session.execute.called
    call_args = mock_session.execute.call_args
    sql_text = str(call_args[0][0])
    params = call_args[0][1]

    # Verify exact GUC names from psychhub_db/security/apply_rls.py
    assert f"set_config('{GUC_USER_ID}', :user_id, true)" in sql_text
    assert f"set_config('{GUC_ROLE}', :role, true)" in sql_text
    assert f"set_config('{GUC_TENANT_ID}', :tenant_id, true)" in sql_text
    assert params == {
        "user_id": str(user_id),
        "role": "safeguarding_officer",
        "tenant_id": str(tenant_id),
    }


def test_rls_missing_principal_sets_empty_default_deny_gucs():
    """Verify unauthenticated session sets empty strings so RLS policies default-deny."""
    mock_session = MagicMock(spec=Session)
    mock_bind = MagicMock()
    mock_bind.dialect.name = "postgresql"
    mock_session.get_bind.return_value = mock_bind

    set_session_rls_context(mock_session, principal=None)

    params = mock_session.execute.call_args[0][1]
    assert params == {"user_id": "", "role": "", "tenant_id": ""}


def test_connection_pool_checkin_sanitization_prevents_identity_leakage():
    """Verify pool checkin listener executes RESET ALL and clears GUCs when connection returns to pool."""
    executed_sql: List[str] = []

    class FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql: str, *args):
            executed_sql.append(sql)

    class FakeDBAPIConnection:
        def __init__(self):
            self.autocommit = False
            self.rolled_back = False

        def cursor(self):
            return FakeCursor()

        def rollback(self):
            self.rolled_back = True

    engine = create_engine("sqlite:///:memory:", poolclass=QueuePool, pool_size=1)
    register_pool_listeners(engine)

    fake_conn = FakeDBAPIConnection()
    fake_record = MagicMock()

    # Trigger the pool 'checkin' listener registered by register_pool_listeners
    engine.pool.dispatch.checkin(fake_conn, fake_record)

    assert fake_conn.rolled_back is True
    assert any("RESET ALL" in stmt for stmt in executed_sql)
    assert any("set_config('app.current_user_id', '', false)" in stmt for stmt in executed_sql)
    assert any("set_config('app.current_role', '', false)" in stmt for stmt in executed_sql)
    assert any("set_config('app.current_tenant_id', '', false)" in stmt for stmt in executed_sql)


# =====================================================================
# 4. AUDIT HOOKS, PERSISTENCE & REDACTION TESTS
# =====================================================================


def test_audit_metadata_redaction_strips_credentials():
    """Verify sensitive keys are redacted before audit logging or persistence."""
    raw_metadata = {
        "ip": "192.168.1.10",
        "user_password": "SuperSecretPassword123!",
        "access_token": "eyJhbGciOiJIUzI1Ni...",
        "nested": {
            "client_secret": "top_secret_key",
            "phone_msisdn": "+254700000000",
            "safe_field": "allowed_value",
        },
    }

    sanitized = sanitize_audit_metadata(raw_metadata)
    assert sanitized is not None
    assert sanitized["ip"] == "192.168.1.10"
    assert sanitized["user_password"] == "***REDACTED***"
    assert sanitized["access_token"] == "***REDACTED***"
    assert sanitized["nested"]["client_secret"] == "***REDACTED***"
    assert sanitized["nested"]["phone_msisdn"] == "***REDACTED***"
    assert sanitized["nested"]["safe_field"] == "allowed_value"


def test_database_audit_service_persists_to_sqlalchemy_models():
    """Verify DatabaseAuditService persists AuditEvent and SensitiveAccessEvent rows accurately."""
    engine = create_engine("sqlite:///:memory:")
    AuditEvent.__table__.create(bind=engine)
    SensitiveAccessEvent.__table__.create(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    service = DatabaseAuditService(session_factory=TestingSession)
    actor_id = uuid.uuid4()
    record_id = uuid.uuid4()

    async def _run():
        # 1. Standard Audit Event with sensitive key redaction
        audit_env = AuditEventEnvelope(
            event_type="auth.login.success",
            actor_user_id=actor_id,
            actor_role="professional",
            action="EXECUTE",
            resource_type="session",
            resource_id="sess_123",
            outcome=AuditOutcomeEnum.SUCCESS,
            metadata_json={"password": "leaked_password", "browser": "Firefox"},
        )
        await service.log_audit_event(audit_env)

        # 2. Sensitive Access Event
        sens_env = SensitiveAccessEventEnvelope(
            accessor_user_id=actor_id,
            accessor_role="safeguarding_officer",
            target_data_domain=SensitiveDataDomainEnum.SAFEGUARDING,
            target_record_id=record_id,
            access_reason="Assigned safeguarding review for case escalation",
            action_type=SensitiveActionTypeEnum.READ,
        )
        await service.log_sensitive_access(sens_env)

    asyncio.run(_run())

    with TestingSession() as sess:
        persisted_audit = sess.query(AuditEvent).filter_by(actor_user_id=actor_id).one()
        assert persisted_audit.event_type == "auth.login.success"
        meta = json.loads(persisted_audit.metadata_json)
        assert meta["password"] == "***REDACTED***"
        assert meta["browser"] == "Firefox"

        persisted_sens = sess.query(SensitiveAccessEvent).filter_by(accessor_user_id=actor_id).one()
        assert persisted_sens.target_data_domain == "safeguarding"
        assert persisted_sens.target_record_id == record_id
        assert "Assigned safeguarding review" in persisted_sens.access_reason


def test_audit_sensitive_access_context_and_decorator():
    """Verify audit_sensitive_access_context and @audit_sensitive_operation trigger audit records."""
    in_memory_audit = InMemoryAuditService()
    set_audit_service(in_memory_audit)

    principal = MockPrincipalProvider.create(roles=["safeguarding_officer"])
    target_id = uuid.uuid4()

    @audit_sensitive_operation(
        domain=SensitiveDataDomainEnum.SAFEGUARDING,
        action_type=SensitiveActionTypeEnum.DOWNLOAD,
        reason_param="access_reason",
        resource_id_param="case_id",
    )
    async def download_case_evidence(case_id: uuid.UUID, access_reason: str):
        return {"downloaded": str(case_id)}

    async def _run():
        with scoped_security_context(principal):
            res = await download_case_evidence(
                case_id=target_id,
                access_reason="Official safeguarding investigation evidence check",
            )
            assert res["downloaded"] == str(target_id)

    asyncio.run(_run())

    assert len(in_memory_audit.sensitive_access_events) == 1
    ev = in_memory_audit.sensitive_access_events[0]
    assert ev.accessor_user_id == principal.id
    assert ev.target_data_domain == SensitiveDataDomainEnum.SAFEGUARDING
    assert ev.action_type == SensitiveActionTypeEnum.DOWNLOAD
    assert ev.target_record_id == target_id
