"""
PsychHub Audit & Compliance Subsystem Package.

Submodules:
- logger: Audit event and sensitive access event logging with statutory justification checks
"""

from __future__ import annotations

from backend.app.core.audit.logger import (
    AuditLogger,
    AuditServiceProtocol,
    get_audit_logger,
    log_audit_event,
    log_sensitive_access_event,
    sanitize_audit_metadata,
    strip_hmac_tokens,
)

__all__ = [
    "strip_hmac_tokens",
    "sanitize_audit_metadata",
    "log_audit_event",
    "log_sensitive_access_event",
    "AuditServiceProtocol",
    "AuditLogger",
    "get_audit_logger",
]
