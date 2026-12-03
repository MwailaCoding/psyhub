"""Public contract interface exposed by the Identity domain module."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID
from pydantic import BaseModel


class IdentitySummaryDTO(BaseModel):
    """Cross-domain identity summary transfer object."""

    id: UUID
    email: str
    account_status: str
    email_verified: bool


class IIdentityDomainService(ABC):
    """Abstract interface for cross-domain identity queries."""

    @abstractmethod
    async def get_identity_summary(self, user_id: UUID) -> Optional[IdentitySummaryDTO]:
        """Return lightweight user summary without exposing internal ORM entities."""
        raise NotImplementedError
