"""Audit and Sensitive Access Logging Service."""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from psychhub_db.models.audit import AuditEvent, SensitiveAccessEvent
from psychhub_db.models.identity import SecurityEvent
from backend.app.core.exceptions import SensitiveAccessDeniedError


class AuditService:
    @staticmethod
    def log_security_event(
        db: Session,
        event_type: str,
        ip_address: str,
        user_id: Optional[uuid.UUID] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> SecurityEvent:
        """Logs an authentication or access boundary security event."""
        details_str = json.dumps(details) if details else None
        event = SecurityEvent(
            user_id=user_id,
            event_type=event_type,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details_str,
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(event)
        return event

    @staticmethod
    def log_audit_event(
        db: Session,
        event_type: str,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str,
        ip_address: str,
        actor_user_id: Optional[uuid.UUID] = None,
        outcome: str = "success",
        user_agent: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AuditEvent:
        """Logs a state-mutating operational audit event."""
        event = AuditEvent(
            event_type=event_type,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata_json=json.dumps(metadata) if metadata else None,
            created_at=datetime.now(timezone.utc),
        )
        db.add(event)
        return event

    @staticmethod
    def log_sensitive_access(
        db: Session,
        accessor_user_id: uuid.UUID,
        accessor_role: str,
        target_data_domain: str,
        target_record_id: uuid.UUID,
        access_reason: str,
        ip_address: str,
        action_type: str = "read",
    ) -> SensitiveAccessEvent:
        """
        Logs access to sensitive clinical or credential documents.
        Enforces min 10-char justification invariant.
        """
        if not access_reason or len(access_reason.strip()) < 10:
            raise SensitiveAccessDeniedError(
                "Access justification reason must be at least 10 characters long."
            )

        event = SensitiveAccessEvent(
            accessor_user_id=accessor_user_id,
            accessor_role=accessor_role,
            target_data_domain=target_data_domain,
            target_record_id=target_record_id,
            access_reason=access_reason.strip(),
            action_type=action_type,
            ip_address=ip_address,
            accessed_at=datetime.now(timezone.utc),
        )
        db.add(event)
        return event


audit_service = AuditService()
