"""ARQ Background Worker Configuration and Settings.

Implements:
- ARQ worker bootstrap and lifecycle hooks (on_startup, on_shutdown)
- Redis connection parameters with fail-safe defaults
- Concurrency and task execution timeouts
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from arq.connections import RedisSettings

logger = logging.getLogger(__name__)


class WorkerConfig(BaseSettings):
    """Background worker configuration."""

    model_config = SettingsConfigDict(
        env_prefix="WORKER_",
        env_file=".env",
        extra="ignore",
    )

    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    redis_database: int = Field(default=0)
    redis_password: Optional[str] = Field(default=None)
    queue_name: str = Field(default="psychhub_jobs")
    max_jobs: int = Field(default=20, ge=1, le=100)
    job_timeout_seconds: int = Field(default=300, ge=5, le=3600)
    health_check_interval: int = Field(default=30)

    @property
    def arq_redis_settings(self) -> RedisSettings:
        return RedisSettings(
            host=self.redis_host,
            port=self.redis_port,
            database=self.redis_database,
            password=self.redis_password,
        )


_worker_config: Optional[WorkerConfig] = None


def get_worker_config() -> WorkerConfig:
    global _worker_config
    if _worker_config is None:
        _worker_config = WorkerConfig()
    return _worker_config


async def worker_startup(ctx: Dict[Any, Any]) -> None:
    """Worker startup lifecycle hook."""
    logger.info("Initializing PsychHub background worker...")
    ctx["started_at"] = True
    logger.info("Background worker initialized and ready to consume jobs.")


async def worker_shutdown(ctx: Dict[Any, Any]) -> None:
    """Worker shutdown lifecycle hook."""
    logger.info("Gracefully shutting down PsychHub background worker...")
    ctx.clear()
    logger.info("Background worker shutdown complete.")
