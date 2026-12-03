"""Professionals Domain Persistence Repository Layer (consumes psychhub_db.models.professionals)."""
from __future__ import annotations

from sqlalchemy.orm import Session


class ProfessionalsRepository:
    """Repository boundary encapsulating SQLAlchemy queries for the Professionals domain."""

    def __init__(self, session: Session) -> None:
        self.session = session
