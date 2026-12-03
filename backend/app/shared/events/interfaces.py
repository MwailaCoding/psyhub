"""Domain Event Bus Abstract Interface."""
from abc import ABC, abstractmethod
from typing import Any, Callable


class IDomainEventBus(ABC):
    """Contract for in-process domain event publishing and subscription."""

    @abstractmethod
    async def publish(self, event_type: str, payload: Any) -> None:
        raise NotImplementedError

    @abstractmethod
    def subscribe(self, event_type: str, handler: Callable[[Any], Any]) -> None:
        raise NotImplementedError
