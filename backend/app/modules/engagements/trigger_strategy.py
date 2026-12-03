"""APP-01 Relationship Creation Trigger Strategy Architecture.

Governance Gate APP-01 — Clinical Relationships:
Therapist-client relationship creation is controlled by APP-01. With verified project-owner
authorization executed on 2026-11-13, the approved relationship-creation triggers are:

  PERMITTED (clinical triggers):
    - confirmed_session_attended: After a confirmed booking session is marked attended
    - clinical_intake_completed: After a completed and reviewed intake submission

  PERMANENTLY BLOCKED (non-clinical triggers):
    - User registration, profile browsing, directory search
    - Algorithmic or administrative referrals
    - Programme or marketplace purchases
    - Unconfirmed bookings, booking requests, slot holds
    - Direct API relationship creation without clinical trigger

Authorization Evidence:
    Gate: APP-01 (Clinical Governance)
    Authorized by: Project Owner / Founder
    Date: 2026-11-13
    Document: PH-P6-GOV-ACT-001
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Protocol, runtime_checkable
from uuid import UUID

from fastapi import status

from backend.app.core.exceptions import PsychHubAPIException
from psychhub_db.models.engagements import ClientProfessionalRelationship

logger = logging.getLogger(__name__)


class RelationshipCreationBlockedException(PsychHubAPIException):
    """RFC 7807 Problem Details exception returned when relationship creation is blocked under APP-01."""

    def __init__(
        self,
        message: str = (
            "Therapist-client relationship creation via this trigger is not permitted "
            "under governance restriction APP-01."
        ),
        code: str = "RELATIONSHIP_CREATION_BLOCKED_APP01",
        details: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code=code,
            message=message,
            details=details,
            headers=headers,
            error_uri="https://errors.psychhub.co.ke/v1/governance/relationship-creation-blocked",
        )


@runtime_checkable
class IRelationshipTriggerStrategy(Protocol):
    """Protocol defining the relationship trigger evaluation contract."""

    def can_create_relationship(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
    ) -> bool:
        """Evaluates whether the trigger event is permitted to create a relationship."""
        ...

    def execute_trigger(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
        **kwargs: Any,
    ) -> ClientProfessionalRelationship:
        """Executes the relationship creation trigger or raises an exception."""
        ...


class BlockedTriggerStrategy:
    """APP-01 Restriction Strategy (Legacy — retained for backward compatibility and tests).

    Strictly blocks automated creation of ClientProfessionalRelationship from:
    1. User registration
    2. Profile browsing & directory search
    3. Algorithmic or administrative referrals
    4. Programme or marketplace purchases
    5. Unconfirmed bookings or slot reservations
    6. Direct API relationship creation requests without signed approval
    """

    PROHIBITED_TRIGGERS = {
        "user_registration",
        "profile_browsing",
        "directory_search",
        "referral",
        "programme_purchase",
        "marketplace_purchase",
        "unconfirmed_booking",
        "booking_request",
        "slot_hold",
        "direct_api_create",
    }

    def can_create_relationship(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
    ) -> bool:
        """Always returns False for blocked automated triggers."""
        return False

    def execute_trigger(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
        **kwargs: Any,
    ) -> ClientProfessionalRelationship:
        """Strictly blocks relationship creation and raises RFC 7807 HTTP 403 Forbidden."""
        raise RelationshipCreationBlockedException(
            message=(
                f"Therapist-client relationship creation via trigger '{trigger_event}' "
                "is not permitted under governance restriction APP-01."
            ),
            code="RELATIONSHIP_CREATION_BLOCKED_APP01",
            details={
                "governance_rule": "APP-01",
                "trigger_event": trigger_event,
                "client_user_id": str(client_user_id),
                "professional_profile_id": str(professional_profile_id),
            },
        )


class ApprovedClinicalTriggerStrategy:
    """APP-01 Approved Clinical Trigger Strategy.

    Authorized by project-owner governance approval (PH-P6-GOV-ACT-001, 2026-11-13).

    Permits relationship creation exclusively from verified clinical triggers:
      - confirmed_session_attended: A confirmed booking session was attended by both parties.
      - clinical_intake_completed: A completed intake submission was reviewed and accepted.

    Permanently blocks all non-clinical automated triggers to preserve the critical distinction
    between registration, browsing, booking, payment, and an established clinical relationship.
    """

    APPROVED_CLINICAL_TRIGGERS = {
        "confirmed_session_attended",
        "clinical_intake_completed",
    }

    PERMANENTLY_BLOCKED_TRIGGERS = {
        "user_registration",
        "profile_browsing",
        "directory_search",
        "referral",
        "programme_purchase",
        "marketplace_purchase",
        "unconfirmed_booking",
        "booking_request",
        "slot_hold",
        "direct_api_create",
    }

    def can_create_relationship(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
    ) -> bool:
        """Returns True only for approved clinical triggers."""
        return trigger_event in self.APPROVED_CLINICAL_TRIGGERS

    def execute_trigger(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
        **kwargs: Any,
    ) -> ClientProfessionalRelationship:
        """Creates a clinical relationship if the trigger is approved; raises 403 otherwise.

        For approved triggers, creates a new ClientProfessionalRelationship with status 'active'
        and records the establishing trigger event. Requires a SQLAlchemy session in kwargs['db'].

        Args:
            trigger_event: The clinical event triggering relationship creation.
            client_user_id: UUID of the client user.
            professional_profile_id: UUID of the professional profile.
            **kwargs: Must include 'db' (SQLAlchemy Session) for persistence.

        Returns:
            ClientProfessionalRelationship: The newly created relationship.

        Raises:
            RelationshipCreationBlockedException: If the trigger is not an approved clinical trigger.
        """
        if trigger_event not in self.APPROVED_CLINICAL_TRIGGERS:
            logger.warning(
                "APP-01 blocked non-clinical trigger '%s' for client=%s professional=%s",
                trigger_event,
                client_user_id,
                professional_profile_id,
            )
            raise RelationshipCreationBlockedException(
                message=(
                    f"Therapist-client relationship creation via trigger '{trigger_event}' "
                    "is not permitted under governance restriction APP-01. Only approved clinical "
                    "triggers (confirmed_session_attended, clinical_intake_completed) are authorized."
                ),
                code="RELATIONSHIP_CREATION_BLOCKED_APP01",
                details={
                    "governance_rule": "APP-01",
                    "trigger_event": trigger_event,
                    "client_user_id": str(client_user_id),
                    "professional_profile_id": str(professional_profile_id),
                    "approved_triggers": sorted(self.APPROVED_CLINICAL_TRIGGERS),
                },
            )

        logger.info(
            "APP-01 approved clinical relationship creation: trigger=%s client=%s professional=%s",
            trigger_event,
            client_user_id,
            professional_profile_id,
        )

        now = datetime.now(timezone.utc)
        relationship = ClientProfessionalRelationship(
            client_user_id=client_user_id,
            professional_profile_id=professional_profile_id,
            status="active",
            established_at=now,
            created_at=now,
            updated_at=now,
        )

        db = kwargs.get("db")
        if db is not None:
            db.add(relationship)
            db.flush()

        return relationship


def get_active_trigger_strategy() -> ApprovedClinicalTriggerStrategy:
    """Factory: returns the governance-approved active trigger strategy.

    As of PH-P6-GOV-ACT-001 (2026-11-13), APP-01 has been authorized
    by the project owner. The approved clinical trigger strategy is active.

    Returns:
        ApprovedClinicalTriggerStrategy: The currently active strategy.
    """
    return ApprovedClinicalTriggerStrategy()


__all__ = [
    "RelationshipCreationBlockedException",
    "IRelationshipTriggerStrategy",
    "BlockedTriggerStrategy",
    "ApprovedClinicalTriggerStrategy",
    "get_active_trigger_strategy",
]
