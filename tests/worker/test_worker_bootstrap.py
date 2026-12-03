"""Tests for A06 Background Worker Bootstrap, Task Registration, Retries, and Idempotency."""

from __future__ import annotations

import asyncio
from arq import Retry
import pytest

from app.core.worker import (
    TASK_REGISTRY,
    BackgroundJobServiceProtocol,
    InMemoryBackgroundJobService,
    JobPriorityEnum,
    JobRetryPolicy,
    JobStatusEnum,
    JobSubmission,
    WorkerSettings,
    register_task,
)
from app.core.worker.settings import worker_shutdown, worker_startup


def test_worker_bootstrap_settings():
    """Verify WorkerSettings exposes registered functions, startup/shutdown hooks, and timeouts."""
    assert len(WorkerSettings.functions) >= 2
    assert WorkerSettings.on_startup is worker_startup
    assert WorkerSettings.on_shutdown is worker_shutdown
    assert WorkerSettings.job_timeout == 300
    assert WorkerSettings.max_jobs == 20


def test_worker_lifecycle_hooks():
    """Verify worker startup and shutdown hooks initialize and clean context."""
    ctx = {}
    asyncio.run(worker_startup(ctx))
    assert ctx.get("started_at") is True

    asyncio.run(worker_shutdown(ctx))
    assert len(ctx) == 0


def test_retry_policy_exponential_backoff():
    """Verify exponential backoff delay calculation and max_backoff cap."""
    policy = JobRetryPolicy(
        max_retries=4,
        backoff_base_seconds=10,
        exponential_backoff=True,
        max_backoff_seconds=50,
    )
    assert policy.calculate_delay(1) == 10
    assert policy.calculate_delay(2) == 20
    assert policy.calculate_delay(3) == 40
    assert policy.calculate_delay(4) == 50  # capped at max_backoff_seconds


def test_task_registration_and_retry_behavior():
    """Verify @register_task schedules ARQ Retry with exponential backoff and dead-letters after max_retries."""
    call_counter = {"count": 0}

    @register_task("test.flaky.operation", max_retries=2, backoff_seconds=5)
    async def flaky_task(ctx, value: str):
        call_counter["count"] += 1
        if call_counter["count"] < 3:
            raise ValueError("Transient network failure")
        return f"processed:{value}"

    assert "test.flaky.operation" in TASK_REGISTRY

    # Attempt 1 -> fails and raises ARQ Retry(defer=5)
    with pytest.raises(Retry) as retry_exc_1:
        asyncio.run(flaky_task({"job_id": "j1", "job_try": 1}, value="test"))
    assert retry_exc_1.value.defer_score == 5_000  # ARQ stores defer in ms

    # Attempt 2 -> fails and raises ARQ Retry(defer=10)
    with pytest.raises(Retry) as retry_exc_2:
        asyncio.run(flaky_task({"job_id": "j1", "job_try": 2}, value="test"))
    assert retry_exc_2.value.defer_score == 10_000

    # Attempt 3 -> succeeds
    res = asyncio.run(flaky_task({"job_id": "j1", "job_try": 3}, value="test"))
    assert res == "processed:test"


def test_task_exhausts_retries_and_dead_letters():
    """Verify task raises underlying exception once job_try > max_retries."""

    @register_task("test.permanent.failure", max_retries=1, backoff_seconds=5)
    async def permanent_fail_task(ctx):
        raise RuntimeError("Unrecoverable error")

    # Try 1 <= max_retries (1) -> raises Retry
    with pytest.raises(Retry):
        asyncio.run(permanent_fail_task({"job_id": "j_fail", "job_try": 1}))

    # Try 2 > max_retries (1) -> raises RuntimeError (dead-lettered)
    with pytest.raises(RuntimeError, match="Unrecoverable error"):
        asyncio.run(permanent_fail_task({"job_id": "j_fail", "job_try": 2}))


def test_duplicate_task_idempotency_and_lifecycle():
    """Verify duplicate job submissions with identical job_id are deduplicated."""
    svc = InMemoryBackgroundJobService()
    assert isinstance(svc, BackgroundJobServiceProtocol)

    async def _run():
        sub1 = JobSubmission(
            job_name="system.storage.cleanup",
            job_id="idemp_key_001",
            payload={"storage_ref": "r2://bucket/doc.pdf"},
            priority=JobPriorityEnum.HIGH,
        )
        sub2 = JobSubmission(
            job_name="system.storage.cleanup",
            job_id="idemp_key_001",
            payload={"storage_ref": "r2://bucket/doc.pdf"},
        )

        id1 = await svc.enqueue(sub1)
        id2 = await svc.enqueue(sub2)
        assert id1 == "idemp_key_001"
        assert id2 == "idemp_key_001"
        assert len(svc._jobs) == 1

        status = await svc.get_status(id1)
        assert status is not None
        assert status.status == JobStatusEnum.QUEUED

        # Cancel job
        cancelled = await svc.cancel(id1)
        assert cancelled is True
        status_after = await svc.get_status(id1)
        assert status_after.status == JobStatusEnum.FAILED

    asyncio.run(_run())
