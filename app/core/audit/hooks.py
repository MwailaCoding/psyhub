"""Audit Hooks for Sensitive Operations.

Provides convenience hooks and FastAPI dependencies for recording sensitive
operations (safeguarding access, intake review, credential verification)
in compliance with Kenya DPA 2019 and platform governance rules.
"""

from __future__ import annotations

import functools
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Callable, Dict, Optional
from uuid import UUID

from fastapi import Depends, Request

from app.core.audit.service import (
    AuditEventEnvelope,
    AuditOutcomeEnum,
    AuditServiceProtocol,
    DatabaseAuditService,
    SensitiveAccessEventEnvelope,
    SensitiveActionTypeEnum,
    SensitiveDataDomainEnum,
)
from app.core.security.auth import get_current_principal
from app.core.security.context import AuthenticatedPrincipal, require_security_context

logger = logging.getLogger(__name__)

# Default singleton instance
_default_audit_service: AuditServiceProtocol = DatabaseAuditService()


def get_audit_service() -> AuditServiceProtocol:
    """FastAPI dependency injecting the active AuditService."""
    return _default_audit_service


def set_audit_service(service: AuditServiceProtocol) -> None:
    """Override audit service (used in test fixtures)."""
    global _default_audit_service
    _default_audit_service = service


@asynccontextmanager
async def audit_sensitive_access_context(
    domain: SensitiveDataDomainEnum,
    target_record_id: UUID,
    access_reason: str,
    action_type: SensitiveActionTypeEnum = SensitiveActionTypeEnum.READ,
    principal: Optional[AuthenticatedPrincipal] = None,
    ip_address: str = "127.0.0.1",
    audit_service: Optional[AuditServiceProtocol] = None,
) -> AsyncGenerator[None, None]:
    """Context manager that logs sensitive access events before and after execution."""
    active_principal = principal or require_security_context()
    service = audit_service or get_audit_service()

    envelope = SensitiveAccessEventEnvelope(
        accessor_user_id=active_principal.id,
        accessor_role=active_principal.roles[0] if active_principal.roles else "unknown",
        target_data_domain=domain,
        target_record_id=target_record_id,
        access_reason=access_reason,
        action_type=action_type,
        ip_address=ip_address,
    )

    await service.log_sensitive_access(envelope)
    try:
        yield
    except Exception as exc:
        logger.warning(
            "Exception occurred during sensitive access operation %s: %s",
            envelope.id,
            exc,
        )
        raise


def audit_sensitive_operation(
    domain: SensitiveDataDomainEnum,
    action_type: SensitiveActionTypeEnum = SensitiveActionTypeEnum.READ,
    reason_param: str = "access_reason",
    resource_id_param: str = "id",
) -> Callable:
    """FastAPI decorator wrapping route handlers to record sensitive access audits."""

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            request: Optional[Request] = kwargs.get("request")
            principal = kwargs.get("principal") or (
                get_current_principal(request) if request else None
            )
            if principal is None:
                principal = require_security_context()

            target_id_raw = kwargs.get(resource_id_param)
            if not target_id_raw and request:
                target_id_raw = request.path_params.get(resource_id_param)

            target_uuid = UUID(str(target_id_raw)) if target_id_raw else UUID(int=0)
            reason = kwargs.get(reason_param, "Mandatory operational access")

            ip = "127.0.0.1"
            if request and request.client:
                ip = request.client.host

            async with audit_sensitive_access_context(
                domain=domain,
                target_record_id=target_uuid,
                access_reason=reason,
                action_type=action_type,
                principal=principal,
                ip_address=ip,
            ):
                return await func(*args, **kwargs)

        return wrapper

    return decorator
