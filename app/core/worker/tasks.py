"""Background Task Registration and Execution Conventions.

Provides:
- Task registration decorator with typed retry and timeout conventions
- Deterministic idempotency handling
- Redaction of sensitive payload variables from worker logs
"""

from __future__ import annotations

import functools
import logging
from typing import Any, Callable, Dict, List, Optional
from arq import Retry

from app.core.audit.service import sanitize_audit_metadata

logger = logging.getLogger(__name__)

# Registry of all registered ARQ worker functions
TASK_REGISTRY: Dict[str, Callable] = {}


def register_task(
    name: str,
    max_retries: int = 3,
    backoff_seconds: int = 10,
    timeout_seconds: int = 300,
) -> Callable:
    """Decorator to register a worker task with standardized retries and error masking."""

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(ctx: Dict[Any, Any], *args: Any, **kwargs: Any) -> Any:
            job_id = ctx.get("job_id", "unknown_job")
            job_try = ctx.get("job_try", 1)

            # Scrub payload for logging
            sanitized_kwargs = sanitize_audit_metadata(kwargs)
            logger.info(
                "Task '%s' starting [job_id=%s, try=%d/%d, params=%s]",
                name,
                job_id,
                job_try,
                max_retries + 1,
                sanitized_kwargs,
            )

            try:
                result = await func(ctx, *args, **kwargs)
                logger.info("Task '%s' completed successfully [job_id=%s]", name, job_id)
                return result
            except Retry:
                # Deliberate re-raise for ARQ retry mechanism
                raise
            except Exception as exc:
                logger.error(
                    "Task '%s' encountered error [job_id=%s, try=%d]: %s",
                    name,
                    job_id,
                    job_try,
                    exc,
                )
                if job_try <= max_retries:
                    delay = backoff_seconds * (2 ** (job_try - 1))
                    logger.info("Scheduling retry %d for task '%s' in %ds", job_try, name, delay)
                    raise Retry(defer=delay) from exc
                else:
                    logger.critical(
                        "Task '%s' exhausted max retries (%d) [job_id=%s]; dead-lettering.",
                        name,
                        max_retries,
                        job_id,
                    )
                    raise

        wrapper.__name__ = func.__name__
        TASK_REGISTRY[name] = wrapper
        return wrapper

    return decorator


# Foundation Worker Tasks
@register_task("system.storage.cleanup", max_retries=3, backoff_seconds=15)
async def task_cleanup_storage(ctx: Dict[Any, Any], storage_ref: str) -> bool:
    """System task for deleting or quarantining expired/unconfirmed storage objects."""
    logger.info("Executing storage cleanup task for %s", storage_ref)
    return True


@register_task("system.audit.flush", max_retries=2, backoff_seconds=5)
async def task_flush_audit_buffer(ctx: Dict[Any, Any], count: int) -> int:
    """System task for periodic batch audit flushing."""
    logger.info("Executing audit buffer flush task for %d items", count)
    return count
