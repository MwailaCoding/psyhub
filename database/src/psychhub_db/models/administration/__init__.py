"""Domain 6: Administration — Safeguarding, Support, Complaints, Moderation, Notifications & Platform Settings Models."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    String,
    Boolean,
    Integer,
    DateTime,
    Text,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from psychhub_db.core.base import Base


# ==========================================================================
# SAFEGUARDING (Strictly isolated — RLS enforced)
# ==========================================================================


class SafeguardingCase(Base):
    """Safeguarding case — strictly isolated from admin/support roles via RLS."""

    __tablename__ = "safeguarding_cases"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    case_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    affected_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    reporter_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    incident_category: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="opened", nullable=False
    )
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    assignments: Mapped[list["SafeguardingAssignment"]] = relationship(
        "SafeguardingAssignment", back_populates="case"
    )
    evidence_items: Mapped[list["SafeguardingEvidence"]] = relationship(
        "SafeguardingEvidence", back_populates="case"
    )

    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')",
            name="ck_sg_risk_level",
        ),
        CheckConstraint(
            "status IN ('opened', 'under_investigation', 'escalated', 'resolved', 'closed')",
            name="ck_sg_status",
        ),
        Index("ix_sg_cases_status", "status"),
        Index("ix_sg_cases_affected_user", "affected_user_id"),
    )


class SafeguardingAssignment(Base):
    """Assignment of a safeguarding officer to a case."""

    __tablename__ = "safeguarding_assignments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("safeguarding_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    officer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    assigned_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    role_in_case: Mapped[str] = mapped_column(
        String(32), default="lead_officer", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["SafeguardingCase"] = relationship(
        "SafeguardingCase", back_populates="assignments"
    )

    __table_args__ = (
        UniqueConstraint(
            "case_id", "officer_user_id", name="uq_sg_assign_case_officer"
        ),
    )


class SafeguardingEvidence(Base):
    """Evidence document/artifact attached to a safeguarding case."""

    __tablename__ = "safeguarding_evidence"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("safeguarding_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["SafeguardingCase"] = relationship(
        "SafeguardingCase", back_populates="evidence_items"
    )


class SafeguardingEvent(Base):
    """Immutable audit trail entry for safeguarding case actions."""

    __tablename__ = "safeguarding_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("safeguarding_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    details: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


# ==========================================================================
# SUPPORT TICKETS
# ==========================================================================


class SupportTicket(Base):
    """Support ticket raised by a user or platform staff."""

    __tablename__ = "support_tickets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticket_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    reporter_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[str] = mapped_column(
        String(16), default="medium", nullable=False
    )
    subject: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="open", nullable=False
    )
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    messages: Mapped[list["TicketMessage"]] = relationship(
        "TicketMessage", back_populates="ticket"
    )
    assignments: Mapped[list["TicketAssignment"]] = relationship(
        "TicketAssignment", back_populates="ticket"
    )

    __table_args__ = (
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name="ck_ticket_priority",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')",
            name="ck_ticket_status",
        ),
        Index("ix_tickets_reporter_status", "reporter_user_id", "status"),
        Index("ix_tickets_status_priority", "status", "priority"),
    )


class TicketMessage(Base):
    """Message within a support ticket conversation."""

    __tablename__ = "ticket_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal_note: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    ticket: Mapped["SupportTicket"] = relationship(
        "SupportTicket", back_populates="messages"
    )


class TicketAssignment(Base):
    """Assignment of a support agent to a ticket."""

    __tablename__ = "ticket_assignments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    assigned_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    ticket: Mapped["SupportTicket"] = relationship(
        "SupportTicket", back_populates="assignments"
    )


# ==========================================================================
# COMPLAINTS
# ==========================================================================


class Complaint(Base):
    """Formal complaint lodged against a user or professional."""

    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    complaint_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    complainant_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    respondent_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    complaint_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="submitted", nullable=False
    )
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    reviews: Mapped[list["ComplaintReview"]] = relationship(
        "ComplaintReview", back_populates="complaint"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')",
            name="ck_complaint_status",
        ),
        Index("ix_complaints_respondent", "respondent_user_id"),
        Index("ix_complaints_status", "status"),
    )


class ComplaintReview(Base):
    """Administrative review action on a complaint."""

    __tablename__ = "complaint_reviews"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complaints.id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    action_taken: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    complaint: Mapped["Complaint"] = relationship(
        "Complaint", back_populates="reviews"
    )


# ==========================================================================
# CONTENT MODERATION
# ==========================================================================


class ModerationCase(Base):
    """Post-publication content moderation case."""

    __tablename__ = "moderation_cases"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    case_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reported_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending_review", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    actions: Mapped[list["ModerationAction"]] = relationship(
        "ModerationAction", back_populates="case"
    )

    __table_args__ = (
        CheckConstraint(
            "content_type IN ('programme', 'lesson', 'resource', 'profile')",
            name="ck_mod_content_type",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'under_review', 'approved', 'rejected', 'removed')",
            name="ck_mod_status",
        ),
        Index("ix_mod_cases_content", "content_type", "content_id"),
        Index("ix_mod_cases_status", "status"),
    )


class ModerationAction(Base):
    """Action taken by a moderator on a moderation case."""

    __tablename__ = "moderation_actions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moderation_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    moderator_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["ModerationCase"] = relationship(
        "ModerationCase", back_populates="actions"
    )

    __table_args__ = (
        CheckConstraint(
            "action_type IN ('approve', 'reject', 'unpublish', 'warn', 'escalate')",
            name="ck_mod_action_type",
        ),
    )


# ==========================================================================
# NOTIFICATIONS
# ==========================================================================


class NotificationTemplate(Base):
    """Template defining a notification type and its default channels."""

    __tablename__ = "notification_templates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    template_code: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_template: Mapped[str] = mapped_column(String(256), nullable=False)
    body_template: Mapped[str] = mapped_column(Text, nullable=False)
    default_channels: Mapped[str] = mapped_column(
        String(128), default="in_app", nullable=False,
        doc="Comma-separated channel list: in_app,email,sms,push"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    versions: Mapped[list["NotificationTemplateVersion"]] = relationship(
        "NotificationTemplateVersion", back_populates="template"
    )


class NotificationTemplateVersion(Base):
    """Versioned snapshot of a notification template for reproducibility."""

    __tablename__ = "notification_template_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notification_templates.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    subject_template: Mapped[str] = mapped_column(String(256), nullable=False)
    body_template: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    template: Mapped["NotificationTemplate"] = relationship(
        "NotificationTemplate", back_populates="versions"
    )

    __table_args__ = (
        UniqueConstraint(
            "template_id", "version_number", name="uq_notif_tpl_version"
        ),
    )


class Notification(Base):
    """Individual notification sent to a user."""

    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    template_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("notification_templates.id"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    action_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    deliveries: Mapped[list["NotificationDelivery"]] = relationship(
        "NotificationDelivery", back_populates="notification"
    )

    __table_args__ = (
        Index("ix_notifications_user_read", "user_id", "is_read"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
    )


class NotificationDelivery(Base):
    """Delivery attempt and status for a notification across channels."""

    __tablename__ = "notification_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    notification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    delivery_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )
    provider_reference: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attempted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    notification: Mapped["Notification"] = relationship(
        "Notification", back_populates="deliveries"
    )

    __table_args__ = (
        CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'push')",
            name="ck_delivery_channel",
        ),
        CheckConstraint(
            "delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')",
            name="ck_delivery_status",
        ),
    )


# ==========================================================================
# PLATFORM SETTINGS & ADMINISTRATIVE ACTIONS
# ==========================================================================


class PlatformSetting(Base):
    """Key-value platform configuration settings."""

    __tablename__ = "platform_settings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    setting_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False
    )
    setting_value: Mapped[str] = mapped_column(Text, nullable=False)
    setting_type: Mapped[str] = mapped_column(
        String(16), default="string", nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_sensitive: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
        doc="If True, value must not be logged or exposed in APIs."
    )
    updated_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "setting_type IN ('string', 'integer', 'boolean', 'json')",
            name="ck_setting_type",
        ),
    )


class Announcement(Base):
    """Platform-wide announcement or banner message."""

    __tablename__ = "announcements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    announcement_type: Mapped[str] = mapped_column(
        String(32), default="info", nullable=False
    )
    target_audience: Mapped[str] = mapped_column(
        String(32), default="all", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ends_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "announcement_type IN ('info', 'warning', 'maintenance', 'feature')",
            name="ck_announcement_type",
        ),
        CheckConstraint(
            "target_audience IN ('all', 'professionals', 'clients', 'staff')",
            name="ck_announcement_audience",
        ),
    )


class AdministrativeAction(Base):
    """Log of administrative actions taken by platform staff."""

    __tablename__ = "administrative_actions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    admin_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, doc="JSON blob with action-specific context."
    )
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_admin_actions_admin", "admin_user_id"),
        Index("ix_admin_actions_target", "target_type", "target_id"),
    )


class NotificationPreference(Base):
    """Persisted per-user notification channel preferences by category."""

    __tablename__ = "notification_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    channels_json: Mapped[str] = mapped_column(
        Text, default="{}", server_default="{}", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("user_id", "category", name="uq_notif_pref_user_category"),
        Index("ix_notif_pref_user", "user_id"),
    )


__all__ = [
    # Safeguarding
    "SafeguardingCase",
    "SafeguardingAssignment",
    "SafeguardingEvidence",
    "SafeguardingEvent",
    # Support
    "SupportTicket",
    "TicketMessage",
    "TicketAssignment",
    # Complaints
    "Complaint",
    "ComplaintReview",
    # Moderation
    "ModerationCase",
    "ModerationAction",
    # Notifications
    "NotificationTemplate",
    "NotificationTemplateVersion",
    "Notification",
    "NotificationDelivery",
    "NotificationPreference",
    # Platform
    "PlatformSetting",
    "Announcement",
    "AdministrativeAction",
]
