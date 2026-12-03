"""Audit Hook Service and Event Envelopes.

Implements:
- contracts.events.audit.v1
- Immutable append-only audit persistence to psychhub_db.models.audit
- Sanitization of sensitive data from metadata payloads
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from psychhub_db.core.session import SessionLocal
from psychhub_db.models.audit import AuditEvent, SensitiveAccessEvent

logger = logging.getLogger(__name__)

# Keys that must NEVER be persisted in metadata_json
SENSITIVE_METADATA_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "client_secret",
    "pin",
    "national_id",
    "msisdn",
    "phone",
    "card_number",
    "cvv",
}


def sanitize_audit_metadata(metadata: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Sanitize metadata dict, redacting sensitive credentials and personal data."""
    if metadata is None:
        return None

    sanitized: Dict[str, Any] = {}
    for key, value in metadata.items():
        if any(sens in key.lower() for sens in SENSITIVE_METADATA_KEYS):
            sanitized[key] = "***REDACTED***"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_audit_metadata(value)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_audit_metadata(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            sanitized[key] = value

    return sanitized


class AuditOutcomeEnum(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"
    ERROR = "error"


class SensitiveDataDomainEnum(str, Enum):
    SAFEGUARDING = "safeguarding"
    INTAKE = "intake"
    RECORDING = "recording"
    CREDENTIAL_DOCUMENT = "credential_document"


class SensitiveActionTypeEnum(str, Enum):
    READ = "read"
    DOWNLOAD = "download"
    EXPORT = "export"
    DELETE = "delete"


class AuditEventEnvelope(BaseModel):
    """Canonical model mapping directly to database table audit_events."""

    id: UUID = Field(default_factory=uuid4)
    event_type: str = Field(max_length=64, description="Dot-notated name, e.g. auth.login.success")
    actor_user_id: Optional[UUID] = None
    actor_role: str = Field(max_length=64)
    action: str = Field(max_length=64, description="CREATE, UPDATE, DELETE, EXECUTE")
    resource_type: str = Field(max_length=64, description="Target domain model")
    resource_id: str = Field(max_length=128)
    outcome: AuditOutcomeEnum = AuditOutcomeEnum.SUCCESS
    correlation_id: UUID = Field(default_factory=uuid4)
    ip_address: str = Field(default="127.0.0.1", max_length=45)
    user_agent: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SensitiveAccessEventEnvelope(BaseModel):
    """Canonical model mapping directly to database table sensitive_access_events."""

    id: UUID = Field(default_factory=uuid4)
    accessor_user_id: UUID
    accessor_role: str = Field(max_length=64)
    target_data_domain: SensitiveDataDomainEnum
    target_record_id: UUID
    access_reason: str = Field(min_length=10, description="Mandatory audit justification reason")
    action_type: SensitiveActionTypeEnum = SensitiveActionTypeEnum.READ
    ip_address: str = Field(default="127.0.0.1", max_length=45)
    accessed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@runtime_checkable
class AuditServiceProtocol(Protocol):
    """Protocol for recording system audit and sensitive access events."""

    async def log_audit_event(self, envelope: AuditEventEnvelope) -> None:
        """Record standard audit event."""
        ...

    async def log_sensitive_access(self, envelope: SensitiveAccessEventEnvelope) -> None:
        """Record sensitive data access event."""
        ...


class DatabaseAuditService:
    """Concrete audit service persisting events directly into PostgreSQL tables."""

    def __init__(self, session_factory=SessionLocal):
        self.session_factory = session_factory

    async def log_audit_event(
        self, envelope: AuditEventEnvelope, session: Optional[Session] = None
    ) -> None:
        """Persist AuditEventEnvelope into audit_events table."""
        sanitized_meta = sanitize_audit_metadata(envelope.metadata_json)
        meta_json_str = json.dumps(sanitized_meta) if sanitized_meta is not None else None

        record = AuditEvent(
            id=envelope.id,
            event_type=envelope.event_type,
            actor_user_id=envelope.actor_user_id,
            actor_role=envelope.actor_role,
            action=envelope.action,
            resource_type=envelope.resource_type,
            resource_id=envelope.resource_id,
            outcome=envelope.outcome.value,
            correlation_id=envelope.correlation_id,
            ip_address=envelope.ip_address,
            user_agent=envelope.user_agent,
            metadata_json=meta_json_str,
            created_at=envelope.created_at,
        )

        if session is not None:
            session.add(record)
            session.flush()
        else:
            with self.session_factory() as sess:
                sess.add(record)
                sess.commit()

        logger.info(
            "Audit event recorded: type=%s, action=%s, actor=%s, outcome=%s",
            envelope.event_type,
            envelope.action,
            envelope.actor_user_id,
            envelope.outcome.value,
        )

    async def log_sensitive_access(
        self, envelope: SensitiveAccessEventEnvelope, session: Optional[Session] = None
    ) -> None:
        """Persist SensitiveAccessEventEnvelope into sensitive_access_events table."""
        record = SensitiveAccessEvent(
            id=envelope.id,
            accessor_user_id=envelope.accessor_user_id,
            accessor_role=envelope.accessor_role,
            target_data_domain=envelope.target_data_domain.value,
            target_record_id=envelope.target_record_id,
            access_reason=envelope.access_reason,
            action_type=envelope.action_type.value,
            ip_address=envelope.ip_address,
            accessed_at=envelope.accessed_at,
        )

        if session is not None:
            session.add(record)
            session.flush()
        else:
            with self.session_factory() as sess:
                sess.add(record)
                sess.commit()

        logger.info(
            "Sensitive access recorded: domain=%s, target=%s, accessor=%s, reason=%s",
            envelope.target_data_domain.value,
            envelope.target_record_id,
            envelope.accessor_user_id,
            envelope.access_reason,
        )


class InMemoryAuditService:
    """In-memory audit service for testing and isolation."""

    def __init__(self):
        self.audit_events: List[AuditEventEnvelope] = []
        self.sensitive_access_events: List[SensitiveAccessEventEnvelope] = []

    async def log_audit_event(self, envelope: AuditEventEnvelope) -> None:
        envelope.metadata_json = sanitize_audit_metadata(envelope.metadata_json)
        self.audit_events.append(envelope)

    async def log_sensitive_access(self, envelope: SensitiveAccessEventEnvelope) -> None:
        self.sensitive_access_events.append(envelope)

    def clear(self) -> None:
        self.audit_events.clear()
        self.sensitive_access_events.clear()
