"""
PsychHub Operational Health & Diagnostic Probes.

Provides:
- GET /health/live: Process liveness probe.
- GET /health/ready: Dependency readiness probe.
"""

from __future__ import annotations

import logging
from typing import Any, Dict
from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text

logger = logging.getLogger(__name__)

router = APIRouter(tags=["System Health & Observability"])


@router.get("/health/live", summary="Liveness probe")
async def health_live(request: Request) -> Dict[str, Any]:
    """Lightweight probe asserting the ASGI server process is responsive."""
    return {"status": "alive"}


@router.get("/health/ready", summary="Readiness probe")
async def health_ready(request: Request, response: Response) -> Dict[str, Any]:
    """
    Readiness probe asserting database connectivity and application readiness.
    Returns HTTP 200 when ready, HTTP 503 when draining or dependency is unavailable.
    """
    app = request.app
    is_ready = getattr(app.state, "is_ready", False)

    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unready",
            "detail": "Application is not ready to serve traffic",
            "checks": {"application": "unready"},
        }

    # If engine is attached, verify connectivity
    db_engine = getattr(app.state, "db_engine", None)
    if db_engine is not None:
        try:
            with db_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            logger.warning("Database readiness check failed: %s", exc)
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {
                "status": "unready",
                "detail": "Database connectivity check failed.",
                "checks": {"database": "failed"},
            }

    return {
        "status": "ready",
        "checks": {"database": "ok"},
    }


# Aliases for Kubernetes readiness/liveness conventions
@router.get("/healthz", include_in_schema=False)
async def healthz(request: Request) -> Dict[str, Any]:
    return await health_live(request)


@router.get("/readyz", include_in_schema=False)
async def readyz(request: Request, response: Response) -> Dict[str, Any]:
    return await health_ready(request, response)
