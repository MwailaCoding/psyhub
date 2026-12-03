"""Contract 5: Audit Event Envelope Contract (v1.0.0)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID, uuid4
from sqlalchemy.orm import Session
from psychhub_db.models.audit import AuditEvent, SensitiveAccessEvent


def log_audit_event(
    db: Session,
    event_type: str,
    actor_user_id: Optional[UUID],
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str = "success",
    ip_address: str = "127.0.0.1",
    user_agent: Optional[str] = None,
    metadata_json: Optional[Dict[str, Any]] = None,
    correlation_id: Optional[UUID] = None,
) -> AuditEvent:
    """Synchronously creates and persists an immutable audit event."""
    event = AuditEvent(
        event_type=event_type,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        outcome=outcome,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_json=json.dumps(metadata_json) if metadata_json else None,
        correlation_id=correlation_id or uuid4(),
        created_at=datetime.now(timezone.utc),
    )
    db.add(event)
    return event


def log_sensitive_access_event(
    db: Session,
    accessor_user_id: UUID,
    accessor_role: str,
    target_data_domain: str,
    target_record_id: UUID,
    access_reason: str,
    ip_address: str = "127.0.0.1",
    action_type: str = "read",
) -> SensitiveAccessEvent:
    """
    Synchronously creates and persists a sensitive access log entry.
    Requires access_reason >= 10 characters.
    """
    if not access_reason or len(access_reason.strip()) < 10:
        raise ValueError("Sensitive access reason must be at least 10 characters.")
    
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
