"""Synchronous Sensitive Access Auditing & Scope Boundary Governance.

Contract: contracts.audit.sensitive.v1
Governing Specifications:
- Wave 1 Group D Deliverable 13 §1.1 & §4 (Sensitive Access Logging)
- Kenya Data Protection Act (DPA) 2019 statutory compliance
- Master Blueprint R6: Architectural Boundaries and Scope Exclusions

Guarantees:
1. Synchronous Sensitive Access Auditing:
   - Access to clinical intake responses or administrative session summaries requires
     a mandatory justification reason of at least 10 characters.
   - Records actor ID, target domain ('intake_response', 'session_summary'), target ID,
     access reason, and UTC timestamp synchronously within the transaction.
2. Mandatory Product Boundaries (R6):
   - Under-13 platform access is strictly blocked (IneligibleAgeError).
   - Adolescents ages 13-17 are subject to direct consent controls without guardian
     proxy accounts, dashboards, or guardian linking.
   - Zero EHR clinical process notes, DSM-5 diagnostic codes, or medication management.
   - Zero Jitsi/Jibri live video, room provisioning, or recording infrastructure in Batch 1.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.app.core.exceptions import (
    IneligibleAgeError,
    PermissionDeniedError,
    SensitiveAccessDeniedError,
    SessionRecordingProhibitedError,
)
from psychhub_db.models.audit import AuditEvent, SensitiveAccessEvent

logger = logging.getLogger(__name__)

# Diagnostic & Clinical EHR Patterns Strictly Prohibited from Non-EHR Records
PROHIBITED_EHR_PATTERNS = [
    re.compile(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", re.IGNORECASE),  # ICD-10 codes (e.g. F32.9, F41.1)
    re.compile(r"\bDSM-(?:IV|5|V)(?:-TR)?\b", re.IGNORECASE),
    re.compile(r"\b(?:psychotherapy process note|countertransference|psychodynamic formulation)\b", re.IGNORECASE),
    re.compile(r"\b(?:prescribe|prescription|fluoxetine|sertraline|escitalopram|lorazepam|alprazolam)\b", re.IGNORECASE),
]


class SensitiveAccessRecord(BaseModel):
    """Immutable in-memory / response model for a recorded sensitive access event."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    actor_user_id: UUID
    actor_role: str
    target_data_domain: str
    target_record_id: UUID
    access_reason: str
    accessed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    ip_address: str = "127.0.0.1"
    action_type: str = "read"


class SensitiveAccessAuditor:
    """Synchronous auditor for confidential clinical access and security boundary enforcement."""

    _access_log: List[SensitiveAccessRecord] = []

    @classmethod
    def record_sensitive_access(
        cls,
        db: Session,
        actor_user_id: UUID,
        actor_role: str,
        target_data_domain: str,
        target_record_id: UUID,
        access_reason: str,
        ip_address: str = "127.0.0.1",
        action_type: str = "read",
    ) -> SensitiveAccessRecord:
        """Records sensitive access with mandatory >= 10 character clinical justification.

        Args:
            db: Active SQLAlchemy database session.
            actor_user_id: User accessing the confidential record.
            actor_role: System role under which access is executed.
            target_data_domain: Data domain ('intake_response', 'session_summary', 'intake').
            target_record_id: UUID of accessed sensitive entity.
            access_reason: Clinical justification (must be >= 10 non-whitespace chars).
            ip_address: Client IPv4/IPv6 address.
            action_type: Access verb ('read', 'download', 'export', 'delete').

        Returns:
            SensitiveAccessRecord: Persisted audit record.

        Raises:
            SensitiveAccessDeniedError: If access_reason is missing or < 10 characters.
        """
        if not access_reason or len(access_reason.strip()) < 10:
            raise SensitiveAccessDeniedError(
                "Sensitive access justification must be at least 10 characters in length."
            )

        now_utc = datetime.now(timezone.utc)
        record_id = uuid4()
        clean_reason = access_reason.strip()

        record = SensitiveAccessRecord(
            id=record_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            target_data_domain=target_data_domain,
            target_record_id=target_record_id,
            access_reason=clean_reason,
            accessed_at=now_utc,
            ip_address=ip_address,
            action_type=action_type,
        )

        # Synchronously persist to database
        norm_domain = target_data_domain.lower().strip()
        if norm_domain in ("intake", "intake_response", "intake_submission"):
            # Table sensitive_access_events check constraint permits 'intake'
            event = SensitiveAccessEvent(
                id=record_id,
                accessor_user_id=actor_user_id,
                accessor_role=actor_role[:64],
                target_data_domain="intake",
                target_record_id=target_record_id,
                access_reason=clean_reason,
                action_type=action_type[:32],
                ip_address=ip_address[:45],
                accessed_at=now_utc,
            )
            db.add(event)
        else:
            # Table audit_events records session summaries and general sensitive accesses
            audit_event = AuditEvent(
                id=record_id,
                event_type="engagements.sensitive_access",
                actor_user_id=actor_user_id,
                actor_role=actor_role[:64],
                action=f"SENSITIVE_{action_type.upper()}"[:64],
                resource_type=target_data_domain[:64],
                resource_id=str(target_record_id)[:128],
                outcome="success",
                ip_address=ip_address[:45],
                metadata_json=json.dumps({
                    "access_reason": clean_reason,
                    "target_data_domain": target_data_domain,
                }),
                created_at=now_utc,
            )
            db.add(audit_event)

        # Retain in session and auditor registry
        session_log = db.info.setdefault("sensitive_access_events", [])
        session_log.append(record)
        cls._access_log.append(record)

        logger.info(
            "Sensitive access recorded: user=%s domain=%s record=%s reason='%s'",
            actor_user_id,
            target_data_domain,
            target_record_id,
            clean_reason,
        )

        return record

    @classmethod
    def get_recorded_events(cls, session: Optional[Session] = None) -> List[SensitiveAccessRecord]:
        """Returns recorded sensitive access events for session or global registry."""
        if session and "sensitive_access_events" in session.info:
            return list(session.info["sensitive_access_events"])
        return list(cls._access_log)

    @classmethod
    def clear_recorded_events(cls, session: Optional[Session] = None) -> None:
        """Clears logged sensitive access events."""
        if session and "sensitive_access_events" in session.info:
            session.info["sensitive_access_events"].clear()
        cls._access_log.clear()


# =============================================================================
# SCOPE BOUNDARY VERIFICATION GUARDS (R6)
# =============================================================================

def verify_age_boundary(birth_date: Union[date, datetime, str]) -> Dict[str, Any]:
    """Enforces mandatory platform age boundaries per requirement R6.

    Rules:
    - Minors under 13: Strictly prohibited from platform registration and direct access.
    - Adolescents ages 13-17: Permitted with affirmative consent controls; NO guardian
      proxy accounts, proxy dashboards, or proxy linking.
    - Adults (18+): Standard consent controls.

    Args:
        birth_date: Date of birth (date, datetime, or ISO YYYY-MM-DD string).

    Returns:
        Dict[str, Any]: Boundary verification decision metadata.

    Raises:
        IneligibleAgeError: If user is under 13 years of age.
    """
    if isinstance(birth_date, str):
        parsed_date = date.fromisoformat(birth_date.split("T")[0])
    elif isinstance(birth_date, datetime):
        parsed_date = birth_date.date()
    else:
        parsed_date = birth_date

    today = date.today()
    age = today.year - parsed_date.year - ((today.month, today.day) < (parsed_date.month, parsed_date.day))

    if age < 13:
        logger.warning("Age boundary violation: age %d is under the mandatory minimum of 13.", age)
        raise IneligibleAgeError(
            message=f"Platform access is strictly prohibited for individuals under 13 years of age (detected age: {age}).",
            code="UNDER_13_ACCESS_PROHIBITED",
        )

    is_minor = 13 <= age < 18
    return {
        "age": age,
        "is_minor": is_minor,
        "consent_controls_applicable": is_minor,
        "guardian_proxy_permitted": False,
        "status": "eligible",
    }


def assert_no_guardian_proxy(payload: Dict[str, Any]) -> None:
    """Verifies that no guardian proxy accounts, dashboards, or linking are introduced.

    Per R6: Do NOT create guardian accounts, dashboards, or guardian linking.

    Raises:
        PermissionDeniedError: If any guardian proxy linkage is attempted.
    """
    prohibited_keys = {
        "guardian_id",
        "guardian_user_id",
        "proxy_user_id",
        "guardian_dashboard",
        "guardian_email",
        "is_guardian_proxy",
    }
    detected = [k for k in prohibited_keys if k in payload and payload[k] is not None]
    if detected:
        logger.warning("Guardian proxy boundary violation: detected prohibited keys %s", detected)
        raise PermissionDeniedError(
            f"Guardian proxy accounts and dashboards are strictly excluded from scope. Prohibited parameters: {', '.join(detected)}"
        )


def assert_no_ehr_clinical_notes(content: str) -> None:
    """Verifies that content contains zero EHR clinical notes, diagnostic codes, or prescriptions.

    Per R6: Do NOT introduce EHR functionality, clinical process notes, or automated diagnoses.

    Raises:
        PermissionDeniedError: If prohibited clinical EHR content is detected.
    """
    if not content:
        return

    for pattern in PROHIBITED_EHR_PATTERNS:
        match = pattern.search(content)
        if match:
            logger.warning("EHR boundary violation: detected prohibited clinical content '%s'", match.group(0))
            raise PermissionDeniedError(
                f"Clinical diagnostic codes, process notes, and prescriptions are strictly prohibited in non-EHR records (matched: '{match.group(0)}')."
            )


def assert_jitsi_jibri_excluded(feature_name: str = "live_video_meeting") -> None:
    """Enforces the strict exclusion of Jitsi and Jibri live video and recording infrastructure in Batch 1.

    Per R6: Jitsi and Jibri are strictly excluded from Batch 1 scope.

    Raises:
        PermissionDeniedError: Always raises to prevent meeting-room provisioning or recording orchestration.
    """
    logger.warning("Scope exclusion enforcement: feature '%s' is strictly excluded from Batch 1.", feature_name)
    raise PermissionDeniedError(
        f"Feature '{feature_name}' (Jitsi WebRTC rooms and Jibri recording orchestration) is strictly excluded from Phase 6 Batch 1."
    )


def verify_live_telehealth_authorized(
    session_obj: Any,
    user_id: UUID,
) -> None:
    """APP-04 Controlled Telehealth Activation Guard.

    Authorizes live telehealth session joining:
    1. Caller must be an authorized clinical participant (client or professional).
    2. Session status must be 'scheduled' or 'active' (blocks cancelled/completed/no_show).

    Raises:
        PermissionDeniedError: If caller is not authorized or session is inactive/cancelled.
    """
    if getattr(session_obj, "client_user_id", None) != user_id and getattr(session_obj, "professional_user_id", None) != user_id:
        logger.warning(
            "Telehealth access violation: user %s is not a participant of session %s",
            user_id,
            getattr(session_obj, "id", None),
        )
        raise PermissionDeniedError(
            f"User {user_id} is not an authorized participant in clinical teleconsultation session {getattr(session_obj, 'id', None)}."
        )

    session_status = getattr(session_obj, "session_status", "scheduled")
    if session_status not in ("scheduled", "active"):
        raise PermissionDeniedError(
            f"Live teleconsultation session cannot be joined in status '{session_status}'."
        )


def assert_recording_strictly_prohibited() -> None:
    """Enforces the strict, unconditional platform-wide ban on session recording."""
    logger.warning("Session recording attempt blocked: prohibited by clinical confidentiality and partner requirements.")
    raise SessionRecordingProhibitedError()


def verify_recording_dual_consent(
    session_id: UUID,
    client_user_id: UUID,
    professional_user_id: UUID,
    db: Session,
) -> bool:
    """Session recording is strictly prohibited under approved partner requirements.

    Unconditionally fails closed to preserve clinical confidentiality and partner safety policies.
    """
    logger.warning("Recording attempt blocked for session %s: recording is prohibited by platform policy.", session_id)
    raise SessionRecordingProhibitedError()


# Functional alias for sensitive access recording
record_sensitive_access = SensitiveAccessAuditor.record_sensitive_access

__all__ = [
    "SensitiveAccessRecord",
    "SensitiveAccessAuditor",
    "record_sensitive_access",
    "verify_age_boundary",
    "assert_no_guardian_proxy",
    "assert_no_ehr_clinical_notes",
    "assert_jitsi_jibri_excluded",
    "assert_recording_strictly_prohibited",
    "verify_live_telehealth_authorized",
    "verify_recording_dual_consent",
]
