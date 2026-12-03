"""Public contract interface exposed by the Administration domain module."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy.orm import Session
from psychhub_db.models.administration import AdministrativeAction


class IAdministrationDomainService(ABC):
    """Abstract interface for cross-domain administrative queries and operations."""

    @abstractmethod
    def get_setting(self, db: Session, setting_key: str, default: Optional[str] = None) -> Optional[str]:
        """Retrieve a platform setting value by key."""
        pass

    @abstractmethod
    def is_setting_enabled(self, db: Session, setting_key: str, default: bool = False) -> bool:
        """Check if a boolean platform setting is enabled."""
        pass

    @abstractmethod
    def record_administrative_action(
        self,
        db: Session,
        admin_user_id: UUID,
        action_type: str,
        target_type: str,
        target_id: str,
        description: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AdministrativeAction:
        """Record an immutable administrative action audit log entry."""
        pass

    @abstractmethod
    def is_user_staff(self, db: Session, user_id: UUID) -> bool:
        """Determine whether a user possesses at least one operational staff role."""
        pass

    @abstractmethod
    def has_active_retention_hold(self, db: Session, user_id: UUID) -> bool:
        """Check whether an active legal or safeguarding retention hold blocks actions for user."""
        pass
