"""Background Job Queue Abstract Interface."""
from abc import ABC, abstractmethod
from typing import Any, Dict


class IBackgroundJobEngine(ABC):
    """Contract for durable asynchronous task enqueueing."""

    @abstractmethod
    async def enqueue(self, task_name: str, payload: Dict[str, Any]) -> str:
        raise NotImplementedError
