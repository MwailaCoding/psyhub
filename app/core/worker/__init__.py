"""Background Worker package public interfaces."""

from app.core.worker.service import (
    ARQBackgroundJobService,
    BackgroundJobServiceProtocol,
    InMemoryBackgroundJobService,
    JobExecutionStatus,
    JobPriorityEnum,
    JobRetryPolicy,
    JobStatusEnum,
    JobSubmission,
    WorkerSettings,
)
from app.core.worker.settings import WorkerConfig, get_worker_config
from app.core.worker.tasks import TASK_REGISTRY, register_task

_default_job_service: BackgroundJobServiceProtocol | None = None


def get_job_service() -> BackgroundJobServiceProtocol:
    """Dependency accessor returning active job service (ARQ or in-memory mock)."""
    global _default_job_service
    if _default_job_service is None:
        _default_job_service = InMemoryBackgroundJobService()
    return _default_job_service


def set_job_service(service: BackgroundJobServiceProtocol) -> None:
    """Inject a job service instance (used in tests or production initialization)."""
    global _default_job_service
    _default_job_service = service
