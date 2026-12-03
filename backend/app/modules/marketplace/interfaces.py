"""Public interfaces and contracts for the Marketplace domain module."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID


class MarketplaceReadProvider(Protocol):
    """Protocol for cross-module read-only queries into the Marketplace domain."""

    def programme_exists(self, programme_id: UUID) -> bool:
        """Check whether a programme exists."""
        ...
