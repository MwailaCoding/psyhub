"""Identity Domain Persistence Repository Layer (consumes psychhub_db.models.identity)."""
from __future__ import annotations

from sqlalchemy.orm import Session


class IdentityRepository:
    """Repository boundary encapsulating SQLAlchemy queries for the Identity domain."""

    def __init__(self, session: Session) -> None:
        self.session = session
