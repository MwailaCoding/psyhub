"""
Authoritative Audit and Sensitive Access Event Logging Service.

Contract: contracts.events.audit.v1 (Contract 5 / B1-CON-05)
Governing Specifications:
- Wave 1 Group B Deliverable 02 §6 (Secure Document Inspection & Sensitive Audit)
- Shared Contract Catalogue §10.5
- Kenya Data Protection Act 2019 statutory compliance

Security Invariants:
- Mandatory Justification: Every access to credential documents, safeguarding cases,
  intake disclosures, or recordings requires a justification >= 10 characters.
- HMAC Stripping: Presigned URL HMAC signature tokens (X-Amz-Signature, token, etc.)
  must be stripped before logging to prevent token leakage in audit repositories.
- Immutable Log Append: Events map directly to database tables audit_events and
  sensitive_access_events.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, Optional, Protocol, Union, runtime_checkable
import urllib.parse
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from backend.app.core.exceptions import SensitiveAccessDeniedError
from backend.app.core.logging import get_correlation_id
from psychhub_db.models.audit import AuditEvent, SensitiveAccessEvent

logger = logging.getLogger(__name__)

# Sensitive query parameter keys prohibited from audit storage
SENSITIVE_URL_QUERY_KEYS: frozenset[str] = frozenset({
    "x-amz-signature",
    "x-amz-credential",
    "x-amz-security-token",
    "signature",
    "sig",
    "token",
    "hmac",
    "auth",
    "key",
})


def strip_hmac_tokens(url_or_ref: str) -> str:
    """
    Remove cryptographic HMAC signatures, security tokens, and signed parameters
    from presigned URLs or storage references.

    Args:
        url_or_ref: The raw URL or storage reference string.

    Returns:
        Sanitized URL string with sensitive security tokens stripped.
    """
    if not url_or_ref or "?" not in url_or_ref:
        return url_or_ref

    try:
        parsed = urllib.parse.urlsplit(url_or_ref)
        if not parsed.query:
            return url_or_ref

        query_params = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        filtered_params = [
            (k, v) for k, v in query_params if k.lower().strip() not in SENSITIVE_URL_QUERY_KEYS
        ]
        new_query = urllib.parse.urlencode(filtered_params)
        return urllib.parse.urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment)
        )
    except Exception:
        # Fallback regex strip if URL parsing encounters atypical schemes
        return url_or_ref.split("?")[0]


def sanitize_audit_metadata(metadata: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Recursively strip HMAC tokens and sensitive credential references from audit metadata dictionaries.
    """
    if not metadata:
        return None

    sanitized: Dict[str, Any] = {}
    for k, v in metadata.items():
        if isinstance(v, str):
            sanitized[k] = strip_hmac_tokens(v) if "?" in v else v
        elif isinstance(v, dict):
            sanitized[k] = sanitize_audit_metadata(v)
        elif isinstance(v, list):
            sanitized[k] = [
                strip_hmac_tokens(item) if isinstance(item, str) and "?" in item else item
                for item in v
            ]
        else:
            sanitized[k] = v
    return sanitized


def log_audit_event(
    db: Session,
    event_type: str,
    actor_user_id: Optional[UUID],
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: Union[str, UUID],
    outcome: str = "success",
    ip_address: str = "127.0.0.1",
    user_agent: Optional[str] = None,
    metadata_json: Optional[Dict[str, Any]] = None,
    correlation_id: Optional[UUID] = None,
) -> AuditEvent:
    """
    Synchronously persist an immutable security audit event into the audit_events table.

    Args:
        db: Active SQLAlchemy database session.
        event_type: Dot-notated event identifier (e.g. 'auth.login.success').
        actor_user_id: UUID of user triggering action (or None for anonymous).
        actor_role: Active role context of the actor.
        action: Verb characterizing operation ('CREATE', 'UPDATE', 'DELETE', 'EXECUTE').
        resource_type: Domain model identifier (e.g. 'user', 'credential_document').
        resource_id: Primary key string of target resource.
        outcome: Outcome category: 'success', 'failure', 'denied', or 'error'.
        ip_address: Client IPv4 or IPv6 address.
        user_agent: Optional client user-agent string.
        metadata_json: Optional structured dictionary of contextual attributes.
        correlation_id: Optional correlation UUID. Defaults to active request correlation ID.

    Returns:
        The instantiated and persisted AuditEvent record.
    """
    if correlation_id is None:
        cid_str = get_correlation_id()
        try:
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else uuid4()
        except (ValueError, TypeError):
            correlation_id = uuid4()

    sanitized_meta = sanitize_audit_metadata(metadata_json)
    metadata_str = json.dumps(sanitized_meta) if sanitized_meta else None

    # Enforce outcome domain constraint
    valid_outcomes = {"success", "failure", "denied", "error"}
    norm_outcome = outcome.lower().strip() if outcome else "success"
    if norm_outcome not in valid_outcomes:
        norm_outcome = "success"

    event = AuditEvent(
        event_type=event_type[:64],
        actor_user_id=actor_user_id,
        actor_role=actor_role[:64],
        action=action.upper()[:64],
        resource_type=resource_type[:64],
        resource_id=str(resource_id)[:128],
        outcome=norm_outcome,
        correlation_id=correlation_id,
        ip_address=ip_address[:45],
        user_agent=user_agent,
        metadata_json=metadata_str,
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
    Synchronously persist a sensitive access event into sensitive_access_events table.
    Enforces the statutory rule that access_reason must be >= 10 characters.

    Args:
        db: Active SQLAlchemy database session.
        accessor_user_id: User accessing the confidential record.
        accessor_role: Role under which access is executed.
        target_data_domain: Domain category ('credential_document', 'safeguarding', 'intake', 'recording').
        target_record_id: UUID of accessed sensitive entity.
        access_reason: Mandatory justification explanation (>= 10 characters).
        ip_address: Client IPv4/IPv6 address.
        action_type: Access verb ('read', 'download', 'export', 'delete').

    Raises:
        SensitiveAccessDeniedError: If access_reason is missing or < 10 characters.

    Returns:
        The instantiated and persisted SensitiveAccessEvent record.
    """
    if not access_reason or len(access_reason.strip()) < 10:
        raise SensitiveAccessDeniedError(
            "Sensitive document inspection requires a valid justification of at least 10 characters."
        )

    # Validate target_data_domain constraint
    valid_domains = {"credential_document", "safeguarding", "intake", "recording"}
    norm_domain = target_data_domain.lower().strip()
    if norm_domain not in valid_domains:
        norm_domain = "credential_document"

    # Validate action_type constraint
    valid_actions = {"read", "download", "export", "delete"}
    norm_action = action_type.lower().strip()
    if norm_action not in valid_actions:
        norm_action = "read"

    event = SensitiveAccessEvent(
        accessor_user_id=accessor_user_id,
        accessor_role=accessor_role[:64],
        target_data_domain=norm_domain,
        target_record_id=target_record_id,
        access_reason=access_reason.strip(),
        action_type=norm_action,
        ip_address=ip_address[:45],
        accessed_at=datetime.now(timezone.utc),
    )
    db.add(event)
    return event


@runtime_checkable
class AuditServiceProtocol(Protocol):
    """Protocol for recording system audit and sensitive access events."""

    def log_audit(
        self,
        db: Session,
        event_type: str,
        actor_user_id: Optional[UUID],
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: Union[str, UUID],
        outcome: str = "success",
        ip_address: str = "127.0.0.1",
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> AuditEvent: ...

    def log_sensitive_access(
        self,
        db: Session,
        accessor_user_id: UUID,
        accessor_role: str,
        target_data_domain: str,
        target_record_id: UUID,
        access_reason: str,
        ip_address: str = "127.0.0.1",
        action_type: str = "read",
    ) -> SensitiveAccessEvent: ...


class AuditLogger(AuditServiceProtocol):
    """Concrete implementation of AuditServiceProtocol."""

    def log_audit(
        self,
        db: Session,
        event_type: str,
        actor_user_id: Optional[UUID],
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: Union[str, UUID],
        outcome: str = "success",
        ip_address: str = "127.0.0.1",
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> AuditEvent:
        return log_audit_event(
            db=db,
            event_type=event_type,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            ip_address=ip_address,
            metadata_json=metadata_json,
        )

    def log_sensitive_access(
        self,
        db: Session,
        accessor_user_id: UUID,
        accessor_role: str,
        target_data_domain: str,
        target_record_id: UUID,
        access_reason: str,
        ip_address: str = "127.0.0.1",
        action_type: str = "read",
    ) -> SensitiveAccessEvent:
        return log_sensitive_access_event(
            db=db,
            accessor_user_id=accessor_user_id,
            accessor_role=accessor_role,
            target_data_domain=target_data_domain,
            target_record_id=target_record_id,
            access_reason=access_reason,
            ip_address=ip_address,
            action_type=action_type,
        )


_audit_logger_singleton = AuditLogger()


def get_audit_logger() -> AuditServiceProtocol:
    """FastAPI dependency yielding AuditServiceProtocol instance."""
    return _audit_logger_singleton


__all__ = [
    "strip_hmac_tokens",
    "sanitize_audit_metadata",
    "log_audit_event",
    "log_sensitive_access_event",
    "AuditServiceProtocol",
    "AuditLogger",
    "get_audit_logger",
]
