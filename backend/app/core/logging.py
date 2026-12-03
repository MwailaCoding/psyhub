"""
PsychHub Structured JSON Logging & Correlation Tracing.

Provides:
- Context-aware structured JSON logging.
- Correlation ID propagation via contextvars.
- Redaction of sensitive fields (passwords, tokens, keys).
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

# Context variable for request correlation tracking
correlation_id_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "correlation_id", default=None
)


def get_correlation_id() -> str:
    """Retrieve current correlation ID or generate a new UUIDv4."""
    cid = correlation_id_ctx.get()
    if not cid:
        cid = str(uuid4())
        correlation_id_ctx.set(cid)
    return cid


def set_correlation_id(correlation_id: str | UUID) -> None:
    """Set the active correlation ID in contextvars."""
    correlation_id_ctx.set(str(correlation_id))


class CorrelationFilter(logging.Filter):
    """Logging filter attaching correlation_id to log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_ctx.get() or "system"
        return True


class JSONLogFormatter(logging.Formatter):
    """Structured JSON formatter with sensitive data scrubbing."""

    SENSITIVE_KEYS = {
        "password",
        "secret",
        "token",
        "authorization",
        "cookie",
        "api_key",
        "access_token",
        "refresh_token",
    }

    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "system"),
            "location": f"{record.filename}:{record.lineno}",
        }

        if hasattr(record, "props") and isinstance(record.props, dict):
            sanitized_props = {
                k: "******" if k.lower() in self.SENSITIVE_KEYS else v
                for k, v in record.props.items()
            }
            log_entry["props"] = sanitized_props

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


def setup_logging(level: str = "INFO", json_logs: bool = True) -> logging.Logger:
    """Configure platform-wide structured logging."""
    logger = logging.getLogger("psychhub")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Remove existing handlers to prevent duplicate lines
    logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(CorrelationFilter())

    if json_logs:
        handler.setFormatter(JSONLogFormatter())
    else:
        fmt = logging.Formatter(
            "[%(asctime)s] [%(levelname)s] [%(correlation_id)s] %(name)s: %(message)s"
        )
        handler.setFormatter(fmt)

    logger.addHandler(handler)
    logger.propagate = False
    return logger


# Default logger instance
logger = setup_logging()
