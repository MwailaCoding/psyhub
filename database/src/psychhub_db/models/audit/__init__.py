"""Domain 7: Audit, Privacy, Sensitive Access & Governance Models."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    String,
    Boolean,
    Integer,
    DateTime,
    Date,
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
# AUDIT LOGGING (Immutable, append-only security logs)
# ==========================================================================


class AuditEvent(Base):
    """Central append-only system audit log entry."""

    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), default="success", nullable=False)
    correlation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, nullable=False
    )
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, doc="JSON context payload for event."
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "outcome IN ('success', 'failure', 'denied', 'error')",
            name="ck_audit_outcome",
        ),
        Index("ix_audit_events_actor", "actor_user_id", "created_at"),
        Index("ix_audit_events_resource", "resource_type", "resource_id"),
        Index("ix_audit_events_correlation", "correlation_id"),
    )


class SensitiveAccessEvent(Base):
    """Specialized access log for highly confidential clinical and safeguarding data."""

    __tablename__ = "sensitive_access_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    accessor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    accessor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    target_data_domain: Mapped[str] = mapped_column(String(32), nullable=False)
    target_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    access_reason: Mapped[str] = mapped_column(Text, nullable=False)
    action_type: Mapped[str] = mapped_column(
        String(32), default="read", nullable=False
    )
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "target_data_domain IN ('safeguarding', 'intake', 'recording', 'credential_document')",
            name="ck_sensitive_data_domain",
        ),
        CheckConstraint(
            "action_type IN ('read', 'download', 'export', 'delete')",
            name="ck_sensitive_action_type",
        ),
        Index("ix_sensitive_access_target", "target_data_domain", "target_record_id"),
        Index("ix_sensitive_access_accessor", "accessor_user_id", "accessed_at"),
    )


# ==========================================================================
# PRIVACY NOTICES & ACKNOWLEDGEMENTS
# ==========================================================================


class PrivacyNoticeVersion(Base):
    """Platform privacy policy versions that users acknowledge."""

    __tablename__ = "privacy_notice_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    version_label: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    effective_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    acknowledgements: Mapped[list["PrivacyAcknowledgement"]] = relationship(
        "PrivacyAcknowledgement", back_populates="notice_version"
    )


class PrivacyAcknowledgement(Base):
    """User acknowledgement of a specific privacy policy version."""

    __tablename__ = "privacy_acknowledgements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    notice_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("privacy_notice_versions.id"),
        nullable=False,
    )
    acknowledged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)

    notice_version: Mapped["PrivacyNoticeVersion"] = relationship(
        "PrivacyNoticeVersion", back_populates="acknowledgements"
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "notice_version_id", name="uq_privacy_ack_user_version"
        ),
    )


# ==========================================================================
# RETENTION HOLDS & DATA SUBJECT REQUESTS (GDPR / Data Protection)
# ==========================================================================


class DataRetentionHold(Base):
    """Legal or safeguarding hold preventing automated or requested data deletion."""

    __tablename__ = "data_retention_holds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    hold_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    hold_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    placed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    placed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    released_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    released_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')",
            name="ck_hold_type",
        ),
        Index("ix_retention_holds_target", "target_entity_type", "target_entity_id"),
        Index("ix_retention_holds_active", "is_active"),
    )


class DataSubjectRequest(Base):
    """Data Subject Rights Request (access, erasure, rectification under DPA/GDPR)."""

    __tablename__ = "data_subject_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    request_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    request_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="received", nullable=False
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deadline_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    events: Mapped[list["DataSubjectRequestEvent"]] = relationship(
        "DataSubjectRequestEvent", back_populates="request"
    )

    __table_args__ = (
        CheckConstraint(
            "request_type IN ('access', 'erasure', 'rectification', 'restriction', 'portability')",
            name="ck_dsr_type",
        ),
        CheckConstraint(
            "status IN ('received', 'verifying_identity', 'in_progress', 'completed', 'rejected')",
            name="ck_dsr_status",
        ),
        Index("ix_dsr_user_status", "user_id", "status"),
    )


class DataSubjectRequestEvent(Base):
    """Timeline event for processing a Data Subject Request."""

    __tablename__ = "data_subject_request_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("data_subject_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    request: Mapped["DataSubjectRequest"] = relationship(
        "DataSubjectRequest", back_populates="events"
    )


class DataLifecycleEvent(Base):
    """Automated or manual data archival, anonymization, and purge events."""

    __tablename__ = "data_lifecycle_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    lifecycle_action: Mapped[str] = mapped_column(String(32), nullable=False)
    policy_rule: Mapped[str] = mapped_column(String(64), nullable=False)
    executed_by: Mapped[str] = mapped_column(
        String(64), default="system_automated", nullable=False
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "lifecycle_action IN ('archived', 'anonymized', 'purged', 'retention_extended')",
            name="ck_lifecycle_action",
        ),
        Index("ix_lifecycle_entity", "entity_type", "entity_id"),
    )


__all__ = [
    "AuditEvent",
    "SensitiveAccessEvent",
    "PrivacyNoticeVersion",
    "PrivacyAcknowledgement",
    "DataRetentionHold",
    "DataSubjectRequest",
    "DataSubjectRequestEvent",
    "DataLifecycleEvent",
]
