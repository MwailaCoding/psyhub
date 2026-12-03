"""Background Job Service and ARQ Worker Class Definition.

Implements:
- contracts.jobs.background.v1
- ARQ Redis task enqueueing with deterministic idempotency keys
- In-memory mock service for hermetic testing
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field

from app.core.worker.settings import (
    WorkerConfig,
    get_worker_config,
    worker_shutdown,
    worker_startup,
)
from app.core.worker.tasks import TASK_REGISTRY

logger = logging.getLogger(__name__)


class JobPriorityEnum(str, Enum):
    LOW = "low"
    DEFAULT = "default"
    HIGH = "high"
    CRITICAL = "critical"


class JobRetryPolicy(BaseModel):
    """Job retry configuration."""

    max_retries: int = Field(default=3, ge=0, le=10)
    backoff_base_seconds: int = Field(default=10, ge=1)
    exponential_backoff: bool = True
    max_backoff_seconds: int = Field(default=3600)

    def calculate_delay(self, attempt: int) -> int:
        """Calculate retry delay in seconds with exponential backoff."""
        if not self.exponential_backoff:
            return min(self.backoff_base_seconds, self.max_backoff_seconds)
        delay = self.backoff_base_seconds * (2 ** max(0, attempt - 1))
        return min(delay, self.max_backoff_seconds)


class JobSubmission(BaseModel):
    """Job submission request specification."""

    job_name: str = Field(description="Unique task identifier in TASK_REGISTRY")
    job_id: Optional[str] = Field(default=None, description="Deterministic idempotency key")
    payload: Dict[str, Any] = Field(default_factory=dict)
    priority: JobPriorityEnum = JobPriorityEnum.DEFAULT
    retry_policy: JobRetryPolicy = Field(default_factory=JobRetryPolicy)
    delay: Optional[timedelta] = None
    timeout_seconds: int = Field(default=300, ge=5, le=3600)


class JobStatusEnum(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTERED = "dead_lettered"


class JobExecutionStatus(BaseModel):
    """Job lifecycle status container."""

    job_id: str
    job_name: str
    status: JobStatusEnum
    attempt_count: int = 1
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


@runtime_checkable
class BackgroundJobServiceProtocol(Protocol):
    """Protocol for enqueueing and monitoring background tasks."""

    async def enqueue(self, job: JobSubmission) -> str:
        """Enqueue job immediately or with delay. Returns assigned job_id."""
        ...

    async def get_status(self, job_id: str) -> Optional[JobExecutionStatus]:
        """Fetch current execution status and retry count."""
        ...

    async def cancel(self, job_id: str) -> bool:
        """Cancel queued job if not yet running."""
        ...


class InMemoryBackgroundJobService:
    """In-memory background job service for unit testing and local development."""

    def __init__(self):
        self._jobs: Dict[str, JobSubmission] = {}
        self._statuses: Dict[str, JobExecutionStatus] = {}

    async def enqueue(self, job: JobSubmission) -> str:
        assigned_id = job.job_id or f"job_{uuid.uuid4().hex}"

        # Idempotency check: if already enqueued, do not duplicate
        if assigned_id in self._jobs:
            logger.info("Job %s already exists in queue; returning existing ID (idempotent)", assigned_id)
            return assigned_id

        self._jobs[assigned_id] = job
        self._statuses[assigned_id] = JobExecutionStatus(
            job_id=assigned_id,
            job_name=job.job_name,
            status=JobStatusEnum.QUEUED,
            attempt_count=1,
            created_at=datetime.now(timezone.utc),
        )
        return assigned_id

    async def get_status(self, job_id: str) -> Optional[JobExecutionStatus]:
        return self._statuses.get(job_id)

    async def cancel(self, job_id: str) -> bool:
        if job_id in self._statuses and self._statuses[job_id].status == JobStatusEnum.QUEUED:
            self._statuses[job_id].status = JobStatusEnum.FAILED
            self._statuses[job_id].error_message = "Cancelled by caller"
            return True
        return False

    def mark_completed(self, job_id: str) -> None:
        if job_id in self._statuses:
            self._statuses[job_id].status = JobStatusEnum.COMPLETED
            self._statuses[job_id].completed_at = datetime.now(timezone.utc)

    def mark_failed(self, job_id: str, error: str) -> None:
        if job_id in self._statuses:
            self._statuses[job_id].status = JobStatusEnum.FAILED
            self._statuses[job_id].error_message = error


class ARQBackgroundJobService:
    """Production background job service backed by ARQ Redis pool."""

    def __init__(self, config: Optional[WorkerConfig] = None):
        self.config = config or get_worker_config()
        self._redis_pool = None

    async def _get_pool(self):
        if self._redis_pool is None:
            from arq.connections import create_pool

            self._redis_pool = await create_pool(self.config.arq_redis_settings)
        return self._redis_pool

    async def enqueue(self, job: JobSubmission) -> str:
        pool = await self._get_pool()
        assigned_id = job.job_id or f"job_{uuid.uuid4().hex}"

        # Use ARQ's built-in _job_id deduplication to enforce idempotency
        defer_by = int(job.delay.total_seconds()) if job.delay else None
        await pool.enqueue_job(
            job.job_name,
            _job_id=assigned_id,
            _defer_by=defer_by,
            _job_try=1,
            **job.payload,
        )
        return assigned_id

    async def get_status(self, job_id: str) -> Optional[JobExecutionStatus]:
        pool = await self._get_pool()
        from arq.jobs import Job

        arq_job = Job(job_id=job_id, redis=pool)
        raw_status = await arq_job.status()
        if raw_status is None:
            return None

        status_mapping = {
            "queued": JobStatusEnum.QUEUED,
            "in_progress": JobStatusEnum.RUNNING,
            "complete": JobStatusEnum.COMPLETED,
            "not_found": JobStatusEnum.FAILED,
            "deferred": JobStatusEnum.QUEUED,
        }

        return JobExecutionStatus(
            job_id=job_id,
            job_name="arq_job",
            status=status_mapping.get(raw_status.value, JobStatusEnum.RUNNING),
            attempt_count=1,
            created_at=datetime.now(timezone.utc),
        )

    async def cancel(self, job_id: str) -> bool:
        pool = await self._get_pool()
        from arq.jobs import Job

        arq_job = Job(job_id=job_id, redis=pool)
        return await arq_job.abort()


class WorkerSettings:
    """Authoritative ARQ Worker Configuration Class consumed by `arq app.core.worker.service.WorkerSettings`."""

    functions = list(TASK_REGISTRY.values())
    on_startup = worker_startup
    on_shutdown = worker_shutdown
    redis_settings = get_worker_config().arq_redis_settings
    max_jobs = get_worker_config().max_jobs
    job_timeout = get_worker_config().job_timeout_seconds
