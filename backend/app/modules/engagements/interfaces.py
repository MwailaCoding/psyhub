"""Public contract interface exposed by the Engagements domain module."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional
from uuid import UUID

from psychhub_db.models.engagements import ClientProfessionalRelationship


class IEngagementsDomainService(ABC):
    """Abstract interface for cross-domain engagement queries and operations."""

    @abstractmethod
    def verify_relationship_active(
        self, client_user_id: UUID, professional_profile_id: UUID
    ) -> bool:
        """Verify whether an active therapeutic relationship exists between client and professional."""
        raise NotImplementedError

    @abstractmethod
    def get_client_consent_status(
        self, client_user_id: UUID, consent_type_code: str
    ) -> bool:
        """Check if client has granted active affirmative consent for the specified consent type."""
        raise NotImplementedError

    @abstractmethod
    def execute_relationship_trigger(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
        **kwargs: Any,
    ) -> Optional[ClientProfessionalRelationship]:
        """Execute a relationship trigger event.

        Under governance restriction APP-01, automated triggers remain strictly blocked.
        """
        raise NotImplementedError

    @abstractmethod
    def get_relationship_by_id(
        self, relationship_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Fetch relationship entity by its UUID."""
        raise NotImplementedError
