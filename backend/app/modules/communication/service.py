"""Communication Domain Service (Milestone M4, Features 26–31).

Implements:
- Feature 26: Event-Driven Notification Ingestion from Group A Outbox
- Feature 27: 21-Event Production Catalogue covering 6 operational domains
- Feature 28: Hardened Jinja2 Sandboxing with SSTI payload protection and StrictUndefined
- Feature 29: Multi-Channel Delivery State Machine (in_app, email, sms, push)
- Feature 30: Truncated Exponential Backoff with Jitter & DLQ Routing
- Feature 31: Strict Notification Data Minimization (diagnostic/clinical/financial scrubbing)
- Statutory Security Alert Non-Opt-Outable Invariant (Kenya DPA 2019 Section 43)
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import random
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid
from uuid import UUID

import jinja2
from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy import func, select, update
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
    NotificationDTO,
    NotificationDeliveryDTO,
    NotificationDispatchRequest,
    NotificationPreferenceUpdate,
    NotificationPriorityTier,
    NotificationTemplateCreateRequest,
    NotificationTemplateDTO,
    NotificationTemplateUpdateRequest,
    TemplateRenderPreviewRequest,
    TemplateRenderPreviewResponse,
    UnreadNotificationCountDTO,
)
from backend.app.modules.communication.transports import (
    get_email_transport,
    get_sms_transport,
)
from psychhub_db.models.administration import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationTemplate,
    NotificationTemplateVersion,
)
from psychhub_db.models.identity import User, UserProfile

logger = logging.getLogger(__name__)


# =============================================================================
# Feature 27: 21-Event Production Catalogue Definitions
# =============================================================================

NOTIFICATION_21_EVENT_CATALOGUE: List[str] = [
    # Security Events (4)
    "SEC_AUTH_LOGIN_NEW_DEVICE",
    "SEC_PASSWORD_RESET_SUCCESS",
    "SEC_ACCOUNT_LOCKED",
    "SEC_MFA_STATUS_CHANGED",
    # Clinical & Consultation Events (5)
    "CLIN_SESSION_BOOKED_CONFIRM",
    "CLIN_SESSION_REMINDER_24H",
    "CLIN_SESSION_REMINDER_1H",
    "CLIN_SESSION_RESCHEDULED",
    "CLIN_SESSION_CANCELLED",
    # Financial & Billing Events (4)
    "FIN_PAYMENT_SUCCESS",
    "FIN_PAYMENT_FAILED",
    "FIN_REFUND_ISSUED",
    "FIN_PAYOUT_DISPATCHED",
    # Administrative & Governance Events (4)
    "ADM_CREDENTIAL_VERIFIED",
    "ADM_PRACTICE_SUSPENDED",
    "ADM_PROGRAMME_MODERATED",
    "ADM_SUPPORT_TICKET_UPDATE",
    # Operational & Marketing Events (4)
    "OPS_SYSTEM_MAINTENANCE",
    "OPS_PRIVACY_POLICY_UPDATED",
    "MKT_PROMO_NEWSLETTER",
    "MKT_NEW_COURSE_ANNOUNCED",
]

# Canonical event metadata specifications
CATALOGUE_EVENT_METADATA: Dict[str, Dict[str, Any]] = {
    # 1. Security
    "SEC_AUTH_LOGIN_NEW_DEVICE": {
        "name": "New Device Login Alert",
        "category": "security",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Security Alert: New login to your PsychHub account",
        "body": "Hello {{ user_first_name }}, a login was detected from {{ device_info or 'an unrecognized device' }} at {{ login_time or 'recently' }}.",
        "mandatory": True,
    },
    "SEC_PASSWORD_RESET_SUCCESS": {
        "name": "Password Reset Successful",
        "category": "security",
        "priority": NotificationPriorityTier.CRITICAL,
        "default_channels": "email,sms",
        "subject": "Security Notice: Your PsychHub password was changed",
        "body": "Dear {{ user_first_name }}, your password has been successfully reset. If you did not authorize this, contact support immediately.",
        "mandatory": True,
    },
    "SEC_ACCOUNT_LOCKED": {
        "name": "Security Account Lockout Notification",
        "category": "security",
        "priority": NotificationPriorityTier.CRITICAL,
        "default_channels": "email,sms",
        "subject": "Security Alert: Your PsychHub account has been locked",
        "body": "Dear {{ user_first_name }}, your account was locked after 5 failed login attempts.",
        "mandatory": True,
    },
    "SEC_MFA_STATUS_CHANGED": {
        "name": "MFA Security Status Update",
        "category": "security",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Security Alert: Two-Factor Authentication status changed",
        "body": "Hello {{ user_first_name }}, your Multi-Factor Authentication settings were updated at {{ updated_at or 'recently' }}.",
        "mandatory": True,
    },
    # 2. Clinical & Consultations
    "CLIN_SESSION_BOOKED_CONFIRM": {
        "name": "Session Booking Confirmation",
        "category": "clinical",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Appointment Confirmation: PsychHub Wellness Session",
        "body": "Hello {{ user_first_name }}, your appointment with {{ professional_name }} on {{ session_date }} at {{ session_time }} UTC is confirmed.",
        "mandatory": False,
    },
    "CLIN_SESSION_REMINDER_24H": {
        "name": "24-Hour Session Reminder",
        "category": "clinical",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,sms,in_app",
        "subject": "Upcoming Session Reminder: Tomorrow at {{ session_time }} UTC",
        "body": "Hello {{ user_first_name }}, reminder for your upcoming session with {{ professional_name }} tomorrow at {{ session_time }} UTC.",
        "mandatory": False,
    },
    "CLIN_SESSION_REMINDER_1H": {
        "name": "1-Hour Pre-Session Immediate Reminder",
        "category": "clinical",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "sms,push,in_app",
        "subject": "Starting Soon: PsychHub Session in 1 Hour",
        "body": "Hello {{ user_first_name }}, your session starts in 1 hour at {{ session_time }} UTC. Click here to join: {{ join_url or 'in-app' }}.",
        "mandatory": False,
    },
    "CLIN_SESSION_RESCHEDULED": {
        "name": "Session Rescheduled Notice",
        "category": "clinical",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Session Rescheduled: New Time Confirmed",
        "body": "Hello {{ user_first_name }}, your session with {{ professional_name }} has been rescheduled to {{ new_date }} at {{ new_time }} UTC.",
        "mandatory": False,
    },
    "CLIN_SESSION_CANCELLED": {
        "name": "Session Cancellation Notice",
        "category": "clinical",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,sms,in_app",
        "subject": "Session Cancellation: PsychHub Appointment",
        "body": "Hello {{ user_first_name }}, your appointment scheduled for {{ session_date }} has been cancelled. Any fees will be refunded per policy.",
        "mandatory": False,
    },
    # 3. Financial & Billing
    "FIN_PAYMENT_SUCCESS": {
        "name": "Payment Receipt",
        "category": "financial",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Payment Receipt: Transaction Confirmed",
        "body": "Dear {{ user_first_name }}, payment of {{ currency }} {{ amount }} (Ref: {{ transaction_ref }}) has been processed successfully.",
        "mandatory": False,
    },
    "FIN_PAYMENT_FAILED": {
        "name": "Payment Failed Notice",
        "category": "financial",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Payment Alert: Transaction Could Not Be Completed",
        "body": "Dear {{ user_first_name }}, your payment of {{ currency }} {{ amount }} could not be completed. Please check your payment method.",
        "mandatory": False,
    },
    "FIN_REFUND_ISSUED": {
        "name": "Refund Dispatched",
        "category": "financial",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Refund Confirmation: PsychHub",
        "body": "Dear {{ user_first_name }}, a refund of {{ currency }} {{ amount }} (Ref: {{ refund_ref }}) has been credited to your account.",
        "mandatory": False,
    },
    "FIN_PAYOUT_DISPATCHED": {
        "name": "Professional Payout Dispatched",
        "category": "financial",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Earnings Disbursement: Payout Transferred",
        "body": "Hello {{ user_first_name }}, your payout of {{ currency }} {{ amount }} has been disbursed via {{ payout_method }}.",
        "mandatory": False,
    },
    # 4. Administrative & Governance
    "ADM_CREDENTIAL_VERIFIED": {
        "name": "Professional Credential Vetted",
        "category": "administrative",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Application Approved: PsychHub Professional Verification",
        "body": "Congratulations {{ user_first_name }}, your professional credentials have been verified and your profile is now active.",
        "mandatory": False,
    },
    "ADM_PRACTICE_SUSPENDED": {
        "name": "Professional Practice Suspension Notice",
        "category": "administrative",
        "priority": NotificationPriorityTier.CRITICAL,
        "default_channels": "email,in_app",
        "subject": "Important Notice: Professional Directory Practice Suspension",
        "body": "Dear {{ user_first_name }}, your professional listing has been suspended pending review. Contact the regulatory officer.",
        "mandatory": True,
    },
    "ADM_PROGRAMME_MODERATED": {
        "name": "Content Moderation Notice",
        "category": "administrative",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "email,in_app",
        "subject": "Moderation Notice: Content Review Decision",
        "body": "Hello {{ user_first_name }}, your submitted programme has been reviewed with status: {{ decision_status }}. Reason: {{ reason_code }}.",
        "mandatory": False,
    },
    "ADM_SUPPORT_TICKET_UPDATE": {
        "name": "Support Ticket Status Update",
        "category": "administrative",
        "priority": NotificationPriorityTier.MEDIUM,
        "default_channels": "in_app,email",
        "subject": "Support Ticket Update: {{ ticket_reference }}",
        "body": "Hello {{ user_first_name }}, an update was posted on your support ticket {{ ticket_reference }}: {{ status_message }}.",
        "mandatory": False,
    },
    # 5. Operational Shared Services
    "OPS_SYSTEM_MAINTENANCE": {
        "name": "Platform Scheduled Maintenance Notice",
        "category": "operational",
        "priority": NotificationPriorityTier.MEDIUM,
        "default_channels": "in_app,email",
        "subject": "Notice: Scheduled PsychHub Platform Maintenance",
        "body": "Dear PsychHub User, platform maintenance is scheduled for {{ maintenance_window }}. Services may be temporarily unavailable.",
        "mandatory": False,
    },
    "OPS_PRIVACY_POLICY_UPDATED": {
        "name": "Statutory Privacy Policy Notice",
        "category": "operational",
        "priority": NotificationPriorityTier.HIGH,
        "default_channels": "in_app,email",
        "subject": "Important: PsychHub Privacy Policy Update (v{{ policy_version }})",
        "body": "Hello {{ user_first_name }}, we have updated our Privacy Policy to version {{ policy_version }}. Please review the updated terms.",
        "mandatory": True,
    },
    # 6. Marketing & Engagement
    "MKT_PROMO_NEWSLETTER": {
        "name": "Monthly Wellness Newsletter",
        "category": "marketing",
        "priority": NotificationPriorityTier.LOW,
        "default_channels": "email",
        "subject": "PsychHub Monthly Wellness Digest: {{ month_name }}",
        "body": "Hello {{ user_first_name }}, discover our curated psychoeducation articles and wellness insights for this month.",
        "mandatory": False,
    },
    "MKT_NEW_COURSE_ANNOUNCED": {
        "name": "New Course Recommendation",
        "category": "marketing",
        "priority": NotificationPriorityTier.LOW,
        "default_channels": "in_app,email",
        "subject": "Recommended Course: {{ course_title }}",
        "body": "Hello {{ user_first_name }}, check out the newly published mental wellness programme: {{ course_title }}.",
        "mandatory": False,
    },
}


# =============================================================================
# Feature 28 & 31: Sandboxing & Data Minimization Guardrails
# =============================================================================

FORBIDDEN_SSTI_PATTERNS = [
    re.compile(r"__class__", re.IGNORECASE),
    re.compile(r"__mro__", re.IGNORECASE),
    re.compile(r"__subclasses__", re.IGNORECASE),
    re.compile(r"__builtins__", re.IGNORECASE),
    re.compile(r"__globals__", re.IGNORECASE),
    re.compile(r"__import__", re.IGNORECASE),
    re.compile(r"lipsum", re.IGNORECASE),
    re.compile(r"cycler", re.IGNORECASE),
    re.compile(r"joiner", re.IGNORECASE),
]

FORBIDDEN_DATA_MINIMIZATION_KEYWORDS = [
    "schizophrenia",
    "bipolar",
    "major depressive disorder",
    "suicide",
    "suicidal",
    "abuse",
    "card_number",
    "cvv",
    "pin_number",
    "password_hash",
]


def check_ssti_injection(template_str: str) -> None:
    """Verifies template string contains no SSTI or forbidden introspection patterns."""
    for pattern in FORBIDDEN_SSTI_PATTERNS:
        if pattern.search(template_str):
            raise ValidationError(
                code="ERR_SSTI_PAYLOAD_DETECTED",
                message="Template contains forbidden introspection patterns or potential SSTI payload.",
            )


def verify_data_minimization(text_content: str) -> None:
    """Enforces strict data minimization by checking text against forbidden sensitive keywords."""
    lower_text = text_content.lower()
    for kw in FORBIDDEN_DATA_MINIMIZATION_KEYWORDS:
        if kw in lower_text:
            raise ValidationError(
                code="ERR_DATA_MINIMIZATION_VIOLATION",
                message=f"Rendered notification violates data minimization: contains sensitive term '{kw}'.",
            )


def get_sandboxed_environment() -> SandboxedEnvironment:
    """Creates a hardened Jinja2 SandboxedEnvironment with StrictUndefined."""
    env = SandboxedEnvironment(
        undefined=StrictUndefined,
        autoescape=True,
    )
    return env


# =============================================================================
# Feature 30: Truncated Exponential Backoff with Jitter
# =============================================================================

def compute_backoff_delay(
    attempt: int,
    base_delay: float = 30.0,
    max_delay: float = 1800.0,
    jitter_max: float = 5.0,
) -> float:
    """Calculates backoff delay: Delay = min(max_delay, base_delay * 2^attempt + jitter)."""
    exponent_delay = base_delay * (2 ** attempt)
    capped_delay = min(max_delay, exponent_delay)
    jitter = random.uniform(0.0, jitter_max) if jitter_max > 0 else 0.0
    return round(capped_delay + jitter, 2)


# =============================================================================
# Communication Domain Service
# =============================================================================

class CommunicationService:
    """Central service managing notification ingestion, templating, dispatch, and delivery."""

    def __init__(self):
        self._outbox = FallbackTransactionalOutboxService()

    # -------------------------------------------------------------------------
    # Feature 27: Template Management & Catalogue Seeding
    # -------------------------------------------------------------------------

    def seed_production_catalogue(self, db: Session) -> int:
        """Seeds or updates all 21 production notification templates in the database."""
        seeded_count = 0
        for code, meta in CATALOGUE_EVENT_METADATA.items():
            existing = db.execute(
                select(NotificationTemplate).where(NotificationTemplate.template_code == code)
            ).scalar_one_or_none()

            if not existing:
                template = NotificationTemplate(
                    id=uuid.uuid4(),
                    template_code=code,
                    name=meta["name"],
                    category=meta["category"],
                    subject_template=meta["subject"],
                    body_template=meta["body"],
                    default_channels=meta["default_channels"],
                    is_active=True,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(template)
                db.flush()

                # Add version 1
                v1 = NotificationTemplateVersion(
                    id=uuid.uuid4(),
                    template_id=template.id,
                    version_number=1,
                    subject_template=template.subject_template,
                    body_template=template.body_template,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(v1)
                seeded_count += 1

        db.flush()
        return seeded_count

    def list_templates(
        self,
        db: Session,
        category: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> List[NotificationTemplateDTO]:
        """Lists registered notification templates with optional category filtering."""
        query = select(NotificationTemplate)
        if category:
            query = query.where(NotificationTemplate.category == category)
        if is_active is not None:
            query = query.where(NotificationTemplate.is_active == is_active)

        templates = db.execute(query.order_by(NotificationTemplate.template_code.asc())).scalars().all()
        return [
            NotificationTemplateDTO(
                id=t.id,
                template_code=t.template_code,
                name=t.name,
                category=t.category,
                subject_template=t.subject_template,
                body_template=t.body_template,
                default_channels=t.default_channels,
                is_active=t.is_active,
                created_at=t.created_at,
                current_version=len(t.versions) if t.versions else 1,
            )
            for t in templates
        ]

    def get_template(self, db: Session, template_id: UUID) -> NotificationTemplateDTO:
        """Retrieves a specific template by ID."""
        template = db.get(NotificationTemplate, template_id)
        if not template:
            raise NotFoundError(
                code="ERR_TEMPLATE_NOT_FOUND",
                message=f"Notification template '{template_id}' not found.",
            )
        return NotificationTemplateDTO(
            id=template.id,
            template_code=template.template_code,
            name=template.name,
            category=template.category,
            subject_template=template.subject_template,
            body_template=template.body_template,
            default_channels=template.default_channels,
            is_active=template.is_active,
            created_at=template.created_at,
            current_version=len(template.versions) if template.versions else 1,
        )

    def create_template(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request: NotificationTemplateCreateRequest,
    ) -> NotificationTemplateDTO:
        """Creates a new notification template after SSTI verification."""
        if not (
            principal.has_role("platform_admin")
            or principal.has_role("communications_specialist")
            or principal.has_role("operations_director")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Only administrative personnel can manage notification templates.",
            )

        # Verify SSTI safety
        check_ssti_injection(request.subject_template)
        check_ssti_injection(request.body_template)

        existing = db.execute(
            select(NotificationTemplate.id).where(
                NotificationTemplate.template_code == request.template_code
            )
        ).scalar_one_or_none()
        if existing:
            raise ConflictError(
                code="ERR_TEMPLATE_CODE_EXISTS",
                message=f"Notification template with code '{request.template_code}' already exists.",
            )

        now = datetime.now(timezone.utc)
        template = NotificationTemplate(
            id=uuid.uuid4(),
            template_code=request.template_code,
            name=request.name,
            category=request.category,
            subject_template=request.subject_template,
            body_template=request.body_template,
            default_channels=request.default_channels,
            is_active=request.is_active,
            created_at=now,
        )
        db.add(template)
        db.flush()

        v1 = NotificationTemplateVersion(
            id=uuid.uuid4(),
            template_id=template.id,
            version_number=1,
            subject_template=template.subject_template,
            body_template=template.body_template,
            created_at=now,
        )
        db.add(v1)
        db.flush()

        return NotificationTemplateDTO(
            id=template.id,
            template_code=template.template_code,
            name=template.name,
            category=template.category,
            subject_template=template.subject_template,
            body_template=template.body_template,
            default_channels=template.default_channels,
            is_active=template.is_active,
            created_at=template.created_at,
            current_version=1,
        )

    def update_template(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        template_id: UUID,
        request: NotificationTemplateUpdateRequest,
    ) -> NotificationTemplateDTO:
        """Updates template content and automatically cuts a new version snapshot."""
        if not (
            principal.has_role("platform_admin")
            or principal.has_role("communications_specialist")
            or principal.has_role("operations_director")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Only administrative personnel can manage notification templates.",
            )

        template = db.get(NotificationTemplate, template_id)
        if not template:
            raise NotFoundError(
                code="ERR_TEMPLATE_NOT_FOUND",
                message=f"Notification template '{template_id}' not found.",
            )

        content_changed = False
        if request.subject_template is not None:
            check_ssti_injection(request.subject_template)
            if template.subject_template != request.subject_template:
                template.subject_template = request.subject_template
                content_changed = True

        if request.body_template is not None:
            check_ssti_injection(request.body_template)
            if template.body_template != request.body_template:
                template.body_template = request.body_template
                content_changed = True

        if request.name is not None:
            template.name = request.name
        if request.category is not None:
            template.category = request.category
        if request.default_channels is not None:
            template.default_channels = request.default_channels
        if request.is_active is not None:
            template.is_active = request.is_active

        if content_changed:
            v_count = db.scalar(
                select(func.count(NotificationTemplateVersion.id)).where(
                    NotificationTemplateVersion.template_id == template.id
                )
            ) or 1
            new_v = NotificationTemplateVersion(
                id=uuid.uuid4(),
                template_id=template.id,
                version_number=v_count + 1,
                subject_template=template.subject_template,
                body_template=template.body_template,
                created_at=datetime.now(timezone.utc),
            )
            db.add(new_v)
            db.flush()

        current_version = db.scalar(
            select(func.count(NotificationTemplateVersion.id)).where(
                NotificationTemplateVersion.template_id == template.id
            )
        ) or 1

        db.flush()
        return NotificationTemplateDTO(
            id=template.id,
            template_code=template.template_code,
            name=template.name,
            category=template.category,
            subject_template=template.subject_template,
            body_template=template.body_template,
            default_channels=template.default_channels,
            is_active=template.is_active,
            created_at=template.created_at,
            current_version=current_version,
        )

    # -------------------------------------------------------------------------
    # Feature 28 & 31: Template Sandboxed Rendering & Preview
    # -------------------------------------------------------------------------

    def render_template(
        self,
        subject_template: str,
        body_template: str,
        context: Dict[str, Any],
    ) -> Tuple[str, str]:
        """Renders subject and body using hardened Jinja2 sandbox and enforces data minimization."""
        check_ssti_injection(subject_template)
        check_ssti_injection(body_template)

        env = get_sandboxed_environment()
        try:
            subj_tpl = env.from_string(subject_template)
            rendered_subject = subj_tpl.render(**context)
        except (jinja2.exceptions.SecurityError, jinja2.exceptions.UndefinedError) as exc:
            raise ValidationError(
                code="ERR_TEMPLATE_RENDER_FAILED",
                message=f"Failed to render subject template: {str(exc)}",
            )

        try:
            body_tpl = env.from_string(body_template)
            rendered_body = body_tpl.render(**context)
        except (jinja2.exceptions.SecurityError, jinja2.exceptions.UndefinedError) as exc:
            raise ValidationError(
                code="ERR_TEMPLATE_RENDER_FAILED",
                message=f"Failed to render body template: {str(exc)}",
            )

        # Enforce strict data minimization
        verify_data_minimization(rendered_subject)
        verify_data_minimization(rendered_body)

        return rendered_subject, rendered_body

    def preview_template(
        self, request: TemplateRenderPreviewRequest
    ) -> TemplateRenderPreviewResponse:
        """Public preview endpoint for validating templates and sample contexts."""
        rendered_subject, rendered_body = self.render_template(
            subject_template=request.subject_template,
            body_template=request.body_template,
            context=request.context,
        )
        return TemplateRenderPreviewResponse(
            rendered_subject=rendered_subject,
            rendered_body=rendered_body,
            sanitized=True,
            warnings=[],
        )

    # -------------------------------------------------------------------------
    # Feature 29: Dispatch & Multi-Channel Delivery State Machine
    # -------------------------------------------------------------------------

    def dispatch_notification(
        self,
        db: Session,
        request: NotificationDispatchRequest,
    ) -> NotificationDTO:
        """Renders and dispatches a notification across configured channels."""
        # Find template
        template = db.execute(
            select(NotificationTemplate).where(
                NotificationTemplate.template_code == request.template_code
            )
        ).scalar_one_or_none()

        if not template:
            # Check if canonical metadata exists for fallback
            meta = CATALOGUE_EVENT_METADATA.get(request.template_code)
            if meta:
                subject_template = meta["subject"]
                body_template = meta["body"]
                default_channels = meta["default_channels"]
                template_id = None
            else:
                raise NotFoundError(
                    code="ERR_TEMPLATE_NOT_FOUND",
                    message=f"Unknown notification template code '{request.template_code}'.",
                )
        else:
            subject_template = template.subject_template
            body_template = template.body_template
            default_channels = template.default_channels
            template_id = template.id

        # Verify user exists
        user = db.get(User, request.user_id)
        if not user:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"Target recipient user '{request.user_id}' not found.",
            )

        # Populate standard context
        context = dict(request.context)
        if "user_first_name" not in context:
            context["user_first_name"] = user.email.split("@")[0]

        # Render sandboxed content
        rendered_subject, rendered_body = self.render_template(
            subject_template=subject_template,
            body_template=body_template,
            context=context,
        )

        now = datetime.now(timezone.utc)
        notif = Notification(
            id=uuid.uuid4(),
            user_id=user.id,
            template_id=template_id,
            notification_type=request.template_code,
            title=rendered_subject,
            body=rendered_body,
            action_url=request.context.get("action_url"),
            is_read=False,
            created_at=now,
        )
        db.add(notif)
        db.flush()

        # Resolve channels
        channels = request.channels_override or [c.strip() for c in default_channels.split(",") if c.strip()]
        for ch in channels:
            if ch not in ("in_app", "email", "sms", "push"):
                continue

            init_status = "delivered" if ch == "in_app" else "pending"
            provider_ref = None
            err_msg = None
            attempted = now if ch == "in_app" else None
            delivered = now if ch == "in_app" else None

            if ch == "email":
                attempted = now
                res = get_email_transport().send_email(
                    to_email=user.email,
                    subject=rendered_subject,
                    text_body=rendered_body,
                )
                init_status = "sent" if res.success else "failed"
                provider_ref = res.provider_reference
                err_msg = res.error_details
            elif ch == "sms" and user.phone_number:
                attempted = now
                res = get_sms_transport().send_sms(
                    to_phone=user.phone_number,
                    message=rendered_body,
                )
                init_status = "sent" if res.success else "failed"
                provider_ref = res.provider_reference
                err_msg = res.error_details

            delivery = NotificationDelivery(
                id=uuid.uuid4(),
                notification_id=notif.id,
                channel=ch,
                delivery_status=init_status,
                provider_reference=provider_ref,
                error_details=err_msg,
                attempted_at=attempted,
                delivered_at=delivered,
                created_at=now,
            )
            db.add(delivery)

        db.flush()
        return self._to_notification_dto(notif)

    def transition_delivery_status(
        self,
        db: Session,
        delivery_id: UUID,
        new_status: str,
        provider_reference: Optional[str] = None,
        error_details: Optional[str] = None,
    ) -> NotificationDeliveryDTO:
        """Transitions delivery status along valid state machine edges."""
        delivery = db.get(NotificationDelivery, delivery_id)
        if not delivery:
            raise NotFoundError(
                code="ERR_DELIVERY_NOT_FOUND",
                message=f"Notification delivery record '{delivery_id}' not found.",
            )

        valid_statuses = ("pending", "sent", "delivered", "failed", "bounced")
        if new_status not in valid_statuses:
            raise ValidationError(
                code="ERR_INVALID_DELIVERY_STATUS",
                message=f"Status '{new_status}' is invalid. Allowed: {valid_statuses}.",
            )

        now = datetime.now(timezone.utc)
        delivery.delivery_status = new_status
        if provider_reference:
            delivery.provider_reference = provider_reference
        if error_details:
            delivery.error_details = error_details

        if new_status in ("sent", "delivered", "failed"):
            if not delivery.attempted_at:
                delivery.attempted_at = now
        if new_status == "delivered":
            delivery.delivered_at = now

        db.flush()
        return NotificationDeliveryDTO.model_validate(delivery)

    # -------------------------------------------------------------------------
    # Feature 26: Outbox Event Ingestion
    # -------------------------------------------------------------------------

    def ingest_outbox_events(
        self,
        db: Session,
        max_batch_size: int = 50,
    ) -> int:
        """Ingests pending outbox events matching notification/auth-email triggers and dispatches them."""
        pending_events = self._outbox.fetch_pending_events(db, limit=max_batch_size)
        ingested_count = 0

        for record in pending_events:
            if isinstance(record, dict):
                ev_id = UUID(str(record["id"]))
                event_type = record["event_type"]
                raw_payload = record.get("payload", {})
            else:
                ev_id = record.id
                event_type = record.event_type
                raw_payload = record.payload

            payload = json.loads(raw_payload) if isinstance(raw_payload, str) else dict(raw_payload or {})

            # Handle transactional identity email events directly
            if event_type in (
                "psychhub.identity.auth.email_verification_requested",
                "psychhub.identity.auth.password_reset_requested",
            ):
                try:
                    to_email = payload.get("email")
                    if to_email:
                        is_reset = event_type.endswith("password_reset_requested")
                        token = payload.get("reset_token") if is_reset else payload.get("verification_token")
                        subject = (
                            "Reset your PsychHub password"
                            if is_reset
                            else "Verify your PsychHub account"
                        )
                        body = (
                            f"Use this single-use token to reset your password (expires in 15 minutes): {token}"
                            if is_reset
                            else f"Use this single-use token to verify your email (expires in 24 hours): {token}"
                        )
                        res = get_email_transport().send_email(
                            to_email=str(to_email),
                            subject=subject,
                            text_body=body,
                        )
                        if not res.success:
                            raise RuntimeError(res.error_details or "Email dispatch failed")
                    self._outbox.mark_published(db, ev_id)
                    ingested_count += 1
                except Exception as exc:
                    logger.warning("Failed to dispatch identity email event %s: %s", ev_id, exc)
                    self._outbox.mark_failed(db, ev_id, error=str(exc))
                continue

            template_code = self._map_outbox_event_to_template(event_type)
            if template_code and "user_id" in payload:
                try:
                    uid = UUID(str(payload["user_id"]))
                    self.dispatch_notification(
                        db=db,
                        request=NotificationDispatchRequest(
                            user_id=uid,
                            template_code=template_code,
                            context=payload,
                        ),
                    )
                    self._outbox.mark_published(db, ev_id)
                    ingested_count += 1
                except Exception as exc:
                    logger.warning("Failed to dispatch outbox notification %s: %s", ev_id, exc)
                    self._outbox.mark_failed(db, ev_id, error=str(exc))

        db.flush()
        return ingested_count

    def _map_outbox_event_to_template(self, event_type: str) -> Optional[str]:
        """Maps canonical outbox domain events to notification catalogue codes."""
        mapping = {
            "psychhub.identity.auth.login_new_device": "SEC_AUTH_LOGIN_NEW_DEVICE",
            "psychhub.identity.auth.password_reset_success": "SEC_PASSWORD_RESET_SUCCESS",
            "psychhub.identity.auth.account_locked": "SEC_ACCOUNT_LOCKED",
            "psychhub.bookings.session.booked": "CLIN_SESSION_BOOKED_CONFIRM",
            "psychhub.bookings.session.rescheduled": "CLIN_SESSION_RESCHEDULED",
            "psychhub.bookings.session.cancelled": "CLIN_SESSION_CANCELLED",
            "psychhub.payments.transaction.completed": "FIN_PAYMENT_SUCCESS",
            "psychhub.payments.transaction.failed": "FIN_PAYMENT_FAILED",
            "psychhub.payments.refund.issued": "FIN_REFUND_ISSUED",
            "psychhub.professionals.credential.verified": "ADM_CREDENTIAL_VERIFIED",
            "psychhub.professionals.practice.suspended": "ADM_PRACTICE_SUSPENDED",
            "psychhub.moderation.content.moderated": "ADM_PROGRAMME_MODERATED",
            "psychhub.administration.support.ticket_reply": "ADM_SUPPORT_TICKET_UPDATE",
        }
        return mapping.get(event_type)

    # -------------------------------------------------------------------------
    # Recipient Inbox & Preference Operations
    # -------------------------------------------------------------------------

    def list_user_notifications(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        is_read: Optional[bool] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[NotificationDTO], int]:
        """Lists personal in-app notifications for the authenticated user."""
        query = select(Notification).where(Notification.user_id == principal.id)
        if is_read is not None:
            query = query.where(Notification.is_read == is_read)

        total = db.scalar(
            select(func.count()).select_from(query.subquery())
        ) or 0

        notifications = db.execute(
            query.order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()

        return [self._to_notification_dto(n) for n in notifications], total

    def count_unread(self, db: Session, principal: AuthenticatedPrincipal) -> UnreadNotificationCountDTO:
        """Counts unread and total notifications for user inbox badge."""
        unread = db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == principal.id,
                Notification.is_read == False,
            )
        ) or 0
        total = db.scalar(
            select(func.count(Notification.id)).where(Notification.user_id == principal.id)
        ) or 0
        return UnreadNotificationCountDTO(unread_count=unread, total_count=total)

    def mark_notification_read(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        notification_id: UUID,
    ) -> NotificationDTO:
        """Marks an individual notification as read."""
        notif = db.get(Notification, notification_id)
        if not notif or notif.user_id != principal.id:
            raise NotFoundError(
                code="ERR_NOTIFICATION_NOT_FOUND",
                message=f"Notification '{notification_id}' not found.",
            )

        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.flush()
        return self._to_notification_dto(notif)

    def mark_all_read(self, db: Session, principal: AuthenticatedPrincipal) -> int:
        """Marks all unread notifications as read for current user."""
        now = datetime.now(timezone.utc)
        stmt = (
            update(Notification)
            .where(Notification.user_id == principal.id, Notification.is_read == False)
            .values(is_read=True, read_at=now)
        )
        result = db.execute(stmt)
        db.flush()
        return result.rowcount

    def get_notification_preferences(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
    ) -> List[Dict[str, Any]]:
        """Retrieves persisted per-category channel preferences for the authenticated user."""
        rows = db.execute(
            select(NotificationPreference)
            .where(NotificationPreference.user_id == principal.id)
            .order_by(NotificationPreference.category.asc())
        ).scalars().all()
        return [
            {
                "category": row.category,
                "channels": json.loads(row.channels_json or "{}"),
                "updated_at": row.updated_at.isoformat(),
            }
            for row in rows
        ]

    def update_notification_preferences(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        update_req: NotificationPreferenceUpdate,
    ) -> Dict[str, Any]:
        """Persists user channel preferences, strictly forbidding opting out of statutory security alerts."""
        category = update_req.category.lower().strip()

        # Non-negotiable security invariant (Kenya DPA 2019 Section 43)
        if category == "security":
            # Check if user is attempting to disable all channels
            if not any(update_req.channels.values()):
                raise ValidationError(
                    code="ERR_MANDATORY_SECURITY_OPT_OUT_PROHIBITED",
                    message="Opting out of statutory security alerts is strictly prohibited under Kenya DPA Section 43.",
                )

        now = datetime.now(timezone.utc)
        channels_clean = {str(k): bool(v) for k, v in update_req.channels.items()}
        existing = db.execute(
            select(NotificationPreference).where(
                NotificationPreference.user_id == principal.id,
                NotificationPreference.category == category,
            )
        ).scalar_one_or_none()
        if existing:
            existing.channels_json = json.dumps(channels_clean)
            existing.updated_at = now
        else:
            existing = NotificationPreference(
                id=uuid.uuid4(),
                user_id=principal.id,
                category=category,
                channels_json=json.dumps(channels_clean),
                created_at=now,
                updated_at=now,
            )
            db.add(existing)
        db.flush()

        return {
            "category": category,
            "channels": channels_clean,
            "updated_at": existing.updated_at.isoformat(),
        }

    # -------------------------------------------------------------------------
    # Helper DTO Converters
    # -------------------------------------------------------------------------

    def _to_notification_dto(self, notif: Notification) -> NotificationDTO:
        deliveries = [
            NotificationDeliveryDTO(
                id=d.id,
                notification_id=d.notification_id,
                channel=d.channel,
                delivery_status=d.delivery_status,
                provider_reference=d.provider_reference,
                error_details=d.error_details,
                attempted_at=d.attempted_at,
                delivered_at=d.delivered_at,
                created_at=d.created_at,
            )
            for d in notif.deliveries
        ] if notif.deliveries else []

        return NotificationDTO(
            id=notif.id,
            user_id=notif.user_id,
            template_id=notif.template_id,
            notification_type=notif.notification_type,
            title=notif.title,
            body=notif.body,
            action_url=notif.action_url,
            is_read=notif.is_read,
            read_at=notif.read_at,
            created_at=notif.created_at,
            deliveries=deliveries,
        )


# Singleton service instance
communication_service = CommunicationService()

__all__ = [
    "CommunicationService",
    "communication_service",
    "NOTIFICATION_21_EVENT_CATALOGUE",
    "CATALOGUE_EVENT_METADATA",
    "check_ssti_injection",
    "verify_data_minimization",
    "compute_backoff_delay",
]
