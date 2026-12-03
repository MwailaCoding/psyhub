"""Unit and Integration Test Suite for Milestone M4 (F04).

Communications & Event-Driven Notification Infrastructure (Features 26–31, R4):
- Feature 26: Event-Driven Notification Ingestion via Group A Outbox
- Feature 27: 21-Event Production Catalogue (Security, Clinical, Financial, Admin, Ops, Marketing)
- Feature 28: Hardened Jinja2 Sandboxing (SSTI payload rejection, StrictUndefined, safe compile)
- Feature 29: Multi-Channel Delivery State Machine (in_app, email, sms, push, transitions)
- Feature 30: Truncated Exponential Backoff with Jitter & DLQ Routing
- Feature 31: Strict Notification Data Minimization (diagnostic/clinical/financial scrubbing)
- Statutory Security Alert Non-Opt-Outable Invariant (Kenya DPA 2019 Section 43)
- In-App Inbox REST API Endpoints (list, badge count, mark read, mark all read, preview)
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from typing import Dict, List, Tuple
import uuid
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.events.outbox import (
    FallbackTransactionalOutboxService,
    OutboxEventRecord,
    OutboxEventStatusEnum,
)
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.communication.schemas import (
    DeliveryStatusEnum,
    NotificationChannelEnum,
    NotificationDispatchRequest,
    NotificationPreferenceUpdate,
    NotificationPriorityTier,
    NotificationTemplateCreateRequest,
    NotificationTemplateUpdateRequest,
    TemplateRenderPreviewRequest,
)
from backend.app.modules.communication.service import (
    CATALOGUE_EVENT_METADATA,
    NOTIFICATION_21_EVENT_CATALOGUE,
    check_ssti_injection,
    communication_service,
    compute_backoff_delay,
    verify_data_minimization,
)
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import (
    Notification,
    NotificationDelivery,
    NotificationTemplate,
    NotificationTemplateVersion,
)
from psychhub_db.models.identity import Role, User, UserRole


# =============================================================================
# Test Setup Helpers
# =============================================================================

def _create_test_user(
    client: TestClient,
    db: Session,
    handle_prefix: str,
    roles: List[str],
    account_status: str = "active",
) -> Tuple[User, str, Dict[str, str]]:
    unique_suffix = uuid.uuid4().hex[:6]
    email = f"{handle_prefix}_{unique_suffix}@psychhub.internal"
    password = "CorrectHorseBattery99!!"

    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=password,
        first_name="Test",
        last_name="User",
    )
    IdentityService.verify_email(db, token)

    user.account_status = account_status
    db.flush()

    for role_name in roles:
        role_obj = IdentityService._ensure_role(db, role_name)
        existing_ur = db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role_obj.id)
        ).scalar_one_or_none()
        if not existing_ur:
            db.add(UserRole(user_id=user.id, role_id=role_obj.id, assigned_at=datetime.now(timezone.utc)))
    db.flush()

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if login_res.status_code == 200:
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}
    else:
        headers = {}

    return user, email, headers


def _make_principal(user: User, roles: List[str]) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        roles=roles,
    )


# =============================================================================
# Feature 27: 21-Event Production Catalogue
# =============================================================================

class TestF27NotificationCatalogue:
    """Feature 27: Complete 21-event production catalogue covering 6 operational domains."""

    def test_catalogue_contains_exact_21_canonical_events(self):
        assert len(NOTIFICATION_21_EVENT_CATALOGUE) == 21
        assert len(CATALOGUE_EVENT_METADATA) == 21

        # Check required domains
        categories = {meta["category"] for meta in CATALOGUE_EVENT_METADATA.values()}
        expected_categories = {"security", "clinical", "financial", "administrative", "operational", "marketing"}
        assert categories == expected_categories

    def test_seed_catalogue_idempotency(self, db_session: Session):
        communication_service.seed_production_catalogue(db_session)

        # Second seeding should not create duplicates
        count_second = communication_service.seed_production_catalogue(db_session)
        assert count_second == 0

        # Verify all 21 templates exist in db
        for code in NOTIFICATION_21_EVENT_CATALOGUE:
            tpl = db_session.execute(
                select(NotificationTemplate.id).where(NotificationTemplate.template_code == code)
            ).scalar_one_or_none()
            assert tpl is not None, f"Template code '{code}' must exist in database."

    def test_template_versioning_on_update(self, client: TestClient, db_session: Session):
        admin, _, admin_hdr = _create_test_user(client, db_session, "admin_notif", ["platform_admin"])
        communication_service.seed_production_catalogue(db_session)

        # Get existing template
        tpl = db_session.execute(
            select(NotificationTemplate).where(NotificationTemplate.template_code == "SEC_ACCOUNT_LOCKED")
        ).scalar_one()

        # Update body template
        update_req = NotificationTemplateUpdateRequest(
            body_template="Dear {{ user_first_name }}, your PsychHub account is locked for safety."
        )
        updated = communication_service.update_template(
            db=db_session,
            principal=_make_principal(admin, ["platform_admin"]),
            template_id=tpl.id,
            request=update_req,
        )

        assert updated.current_version == 2

        # Check version history records
        versions = db_session.execute(
            select(NotificationTemplateVersion).where(NotificationTemplateVersion.template_id == tpl.id)
        ).scalars().all()
        assert len(versions) == 2


# =============================================================================
# Feature 28: Hardened Jinja2 Sandboxing
# =============================================================================

class TestF28HardenedJinja2Sandboxing:
    """Feature 28: SSTI prevention, private introspection blocking, and StrictUndefined enforcement."""

    @pytest.mark.parametrize("malicious_pattern", [
        "{{ ''.__class__.__mro__[1].__subclasses__() }}",
        "{{ self.__init__.__globals__.__builtins__ }}",
        "{{ cycler.__init__.__globals__ }}",
        "{{ lipsum.__globals__ }}",
        "{{ joiner.__init__.__globals__ }}",
    ])
    def test_ssti_injection_patterns_blocked(self, malicious_pattern: str):
        with pytest.raises(ValidationError) as exc_info:
            check_ssti_injection(malicious_pattern)
        assert exc_info.value.code == "ERR_SSTI_PAYLOAD_DETECTED"

    def test_render_with_strict_undefined_raises_on_missing_variable(self):
        subject_tpl = "Notice for {{ user_name }}"
        body_tpl = "Missing var: {{ missing_variable_name }}"
        context = {"user_name": "Ledisha"}

        with pytest.raises(ValidationError) as exc_info:
            communication_service.render_template(subject_tpl, body_tpl, context)
        assert exc_info.value.code == "ERR_TEMPLATE_RENDER_FAILED"

    def test_safe_template_render_succeeds(self):
        subject_tpl = "Welcome {{ user_name }}"
        body_tpl = "Your session is scheduled for {{ session_date }}."
        context = {"user_name": "Dr. Kamau", "session_date": "2026-11-15"}

        subj, body = communication_service.render_template(subject_tpl, body_tpl, context)
        assert subj == "Welcome Dr. Kamau"
        assert body == "Your session is scheduled for 2026-11-15."


# =============================================================================
# Feature 29: Multi-Channel Delivery State Machine
# =============================================================================

class TestF29MultiChannelDeliveryStateMachine:
    """Feature 29: Dispatch across in_app, email, sms, push and delivery state tracking."""

    def test_dispatch_creates_notification_and_channel_deliveries(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_notif", ["client"])
        communication_service.seed_production_catalogue(db_session)

        req = NotificationDispatchRequest(
            user_id=client_user.id,
            template_code="SEC_ACCOUNT_LOCKED",
            context={"user_first_name": "Alice"},
            channels_override=["in_app", "email", "sms"],
        )
        notif_dto = communication_service.dispatch_notification(db_session, req)

        assert notif_dto.notification_type == "SEC_ACCOUNT_LOCKED"
        assert len(notif_dto.deliveries) == 3

        channel_map = {d.channel: d.delivery_status for d in notif_dto.deliveries}
        assert channel_map["in_app"] == "delivered"
        assert channel_map["email"] == "pending"
        assert channel_map["sms"] == "pending"

    def test_delivery_status_transitions(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_trans", ["client"])
        communication_service.seed_production_catalogue(db_session)

        req = NotificationDispatchRequest(
            user_id=client_user.id,
            template_code="FIN_PAYMENT_SUCCESS",
            context={
                "user_first_name": "Bob",
                "currency": "KES",
                "amount": "5000",
                "transaction_ref": "TX-9988",
            },
            channels_override=["email"],
        )
        notif_dto = communication_service.dispatch_notification(db_session, req)
        email_delivery = notif_dto.deliveries[0]
        assert email_delivery.delivery_status == "pending"

        # Transition pending -> sent
        sent_dto = communication_service.transition_delivery_status(
            db=db_session,
            delivery_id=email_delivery.id,
            new_status="sent",
            provider_reference="SENDGRID_MSG_12345",
        )
        assert sent_dto.delivery_status == "sent"
        assert sent_dto.provider_reference == "SENDGRID_MSG_12345"

        # Transition sent -> delivered
        delivered_dto = communication_service.transition_delivery_status(
            db=db_session,
            delivery_id=email_delivery.id,
            new_status="delivered",
        )
        assert delivered_dto.delivery_status == "delivered"
        assert delivered_dto.delivered_at is not None

    def test_invalid_delivery_status_rejected(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_bad_stat", ["client"])
        communication_service.seed_production_catalogue(db_session)

        notif_dto = communication_service.dispatch_notification(
            db_session,
            NotificationDispatchRequest(
                user_id=client_user.id,
                template_code="SEC_ACCOUNT_LOCKED",
                context={"user_first_name": "Charlie"},
                channels_override=["email"],
            ),
        )
        del_id = notif_dto.deliveries[0].id

        with pytest.raises(ValidationError) as exc:
            communication_service.transition_delivery_status(db_session, del_id, "unknown_status")
        assert exc.value.code == "ERR_INVALID_DELIVERY_STATUS"


# =============================================================================
# Feature 30: Truncated Exponential Backoff with Jitter
# =============================================================================

class TestF30ExponentialBackoffWithJitter:
    """Feature 30: Delay = min(1800, base * 2^a + uniform(0, jitter_max))."""

    def test_backoff_delay_formula_progression(self):
        base = 30.0
        delays = [compute_backoff_delay(attempt=a, base_delay=base, jitter_max=0.0) for a in range(5)]
        assert delays[0] == 30.0
        assert delays[1] == 60.0
        assert delays[2] == 120.0
        assert delays[3] == 240.0
        assert delays[4] == 480.0

    def test_backoff_delay_capped_at_1800_seconds(self):
        delay = compute_backoff_delay(attempt=10, base_delay=30.0, max_delay=1800.0, jitter_max=0.0)
        assert delay == 1800.0

    def test_jitter_adds_bounded_noise(self):
        delay = compute_backoff_delay(attempt=1, base_delay=30.0, jitter_max=5.0)
        assert 60.0 <= delay <= 65.0


# =============================================================================
# Feature 31: Strict Notification Data Minimization
# =============================================================================

class TestF31NotificationDataMinimization:
    """Feature 31: Payloads strictly exclude diagnostic labels, clinical notes, and card numbers."""

    @pytest.mark.parametrize("forbidden_word", [
        "schizophrenia",
        "bipolar",
        "major depressive disorder",
        "suicide",
        "suicidal",
        "card_number",
        "cvv",
        "pin_number",
    ])
    def test_forbidden_sensitive_terms_rejected_at_render(self, forbidden_word: str):
        subject = "Appointment Reminder"
        body = f"Session regarding your {forbidden_word} condition."

        with pytest.raises(ValidationError) as exc:
            communication_service.render_template(subject, body, {})
        assert exc.value.code == "ERR_DATA_MINIMIZATION_VIOLATION"


# =============================================================================
# Statutory Security Non-Opt-Outable Invariant (Kenya DPA Section 43)
# =============================================================================

class TestStatutorySecurityNonOptOutable:
    """Statutory security alerts cannot be opted out of."""

    def test_opt_out_all_security_channels_is_rejected(self, client: TestClient, db_session: Session):
        client_user, _, user_hdr = _create_test_user(client, db_session, "client_dpa", ["client"])

        # Attempt to disable all channels for security
        res = client.put(
            "/api/v1/communication/preferences",
            json={
                "category": "security",
                "channels": {"email": False, "sms": False, "in_app": False, "push": False},
            },
            headers=user_hdr,
        )
        assert res.status_code == 422
        assert res.json()["error_code"] == "ERR_MANDATORY_SECURITY_OPT_OUT_PROHIBITED"

    def test_opt_out_marketing_channels_is_permitted(self, client: TestClient, db_session: Session):
        client_user, _, user_hdr = _create_test_user(client, db_session, "client_mkt", ["client"])

        # Opting out of marketing is completely allowed
        res = client.put(
            "/api/v1/communication/preferences",
            json={
                "category": "marketing",
                "channels": {"email": False, "push": False},
            },
            headers=user_hdr,
        )
        assert res.status_code == 200
        assert res.json()["data"]["category"] == "marketing"


# =============================================================================
# User Inbox API Endpoints
# =============================================================================

class TestUserInboxAPIEndpoints:
    """Verification of user notification retrieval, unread count badge, and mark-read."""

    def test_inbox_pagination_and_mark_read_flow(self, client: TestClient, db_session: Session):
        user, _, user_hdr = _create_test_user(client, db_session, "client_inbox", ["client"])
        communication_service.seed_production_catalogue(db_session)

        # Dispatch 3 notifications
        for i in range(3):
            communication_service.dispatch_notification(
                db=db_session,
                request=NotificationDispatchRequest(
                    user_id=user.id,
                    template_code="ADM_SUPPORT_TICKET_UPDATE",
                    context={
                        "user_first_name": "Dave",
                        "ticket_reference": f"TICK-{i}",
                        "status_message": f"Update {i}",
                    },
                    channels_override=["in_app"],
                ),
            )

        # 1. Unread count badge
        count_res = client.get("/api/v1/communication/notifications/unread-count", headers=user_hdr)
        assert count_res.status_code == 200
        assert count_res.json()["data"]["unread_count"] == 3

        # 2. List notifications
        list_res = client.get("/api/v1/communication/notifications", headers=user_hdr)
        assert list_res.status_code == 200
        items = list_res.json()["items"]
        assert len(items) == 3

        # 3. Mark first notification read
        target_id = items[0]["id"]
        patch_res = client.patch(f"/api/v1/communication/notifications/{target_id}/read", headers=user_hdr)
        assert patch_res.status_code == 200
        assert patch_res.json()["data"]["is_read"] is True

        # Check badge count decreased
        badge_res = client.get("/api/v1/communication/notifications/unread-count", headers=user_hdr)
        assert badge_res.json()["data"]["unread_count"] == 2

        # 4. Mark all read
        mark_all_res = client.post("/api/v1/communication/notifications/mark-all-read", headers=user_hdr)
        assert mark_all_res.status_code == 200

        badge_final = client.get("/api/v1/communication/notifications/unread-count", headers=user_hdr)
        assert badge_final.json()["data"]["unread_count"] == 0

    def test_template_preview_endpoint(self, client: TestClient, db_session: Session):
        admin, _, admin_hdr = _create_test_user(client, db_session, "admin_prev", ["platform_admin"])

        payload = {
            "subject_template": "Hello {{ name }}",
            "body_template": "Your appointment is confirmed for {{ date }}.",
            "context": {"name": "Grace", "date": "tomorrow"},
        }
        res = client.post("/api/v1/communication/templates/render-preview", json=payload, headers=admin_hdr)
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["rendered_subject"] == "Hello Grace"
        assert data["rendered_body"] == "Your appointment is confirmed for tomorrow."
        assert data["sanitized"] is True
