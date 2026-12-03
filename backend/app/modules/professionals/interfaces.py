"""Public contract interface exposed by the Professionals domain module."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID
from pydantic import BaseModel


class ProfessionalSummaryDTO(BaseModel):
    """Cross-domain professional profile summary transfer object."""

    id: UUID
    user_id: UUID
    professional_title: str
    is_published: bool
    authorization_status: str


class IProfessionalsDomainService(ABC):
    """Abstract interface for cross-domain professional verification and profile lookup."""

    @abstractmethod
    async def get_professional_summary(self, profile_id: UUID) -> Optional[ProfessionalSummaryDTO]:
        """Return lightweight professional summary for downstream modules."""
        raise NotImplementedError
