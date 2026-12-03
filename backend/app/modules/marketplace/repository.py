"""Repository layer boundary for the Marketplace domain module."""
from __future__ import annotations

from sqlalchemy.orm import Session


class MarketplaceRepository:
    """Base repository wrapper for Marketplace domain database operations."""

    def __init__(self, session: Session) -> None:
        self._session = session
