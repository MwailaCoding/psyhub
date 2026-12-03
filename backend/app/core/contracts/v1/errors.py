"""Contract: API Error Catalogue & Handlers (v1.0.0).

Authoritative error codes, exception class hierarchy, and RFC 7807 error translation
for the PsychHub backend platform.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4
from fastapi import HTTPException, status

from backend.app.core.contracts.v1.api import ErrorDetail, ErrorResponse, ResponseMeta
from backend.app.core.exceptions import PsychHubAPIException
from backend.app.core.logging import get_correlation_id


class ErrorCode(str, Enum):
    """Canonical machine-readable error codes across PsychHub domains."""

    # Standard Protocol & HTTP Errors
    BAD_REQUEST = "BAD_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    CONFLICT = "CONFLICT"
    GONE = "GONE"
    LOCKED = "LOCKED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNPROCESSABLE_ENTITY = "UNPROCESSABLE_ENTITY"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    GATEWAY_TIMEOUT = "GATEWAY_TIMEOUT"

    # Identity & Access Domain (Group B)
    INELIGIBLE_AGE = "INELIGIBLE_AGE"
    EMAIL_ALREADY_EXISTS = "EMAIL_ALREADY_EXISTS"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    ACCOUNT_INACTIVE = "ACCOUNT_INACTIVE"
    ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED"
    ACCOUNT_DEACTIVATED = "ACCOUNT_DEACTIVATED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    TOKEN_INVALID = "TOKEN_INVALID"
    UNVERIFIED_EMAIL = "UNVERIFIED_EMAIL"
    INVALID_AUDIT_JUSTIFICATION = "INVALID_AUDIT_JUSTIFICATION"

    # Marketplace & Curriculum Domain (Group C)
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    INVALID_STATE_TRANSITION = "INVALID_STATE_TRANSITION"
    PUBLISHING_VALIDATION_FAILED = "PUBLISHING_VALIDATION_FAILED"
    ALREADY_ENROLLED = "ALREADY_ENROLLED"
    ENTITLEMENT_REVOKED = "ENTITLEMENT_REVOKED"
    UNAUTHORIZED_LESSON_ACCESS = "UNAUTHORIZED_LESSON_ACCESS"
    RESOURCE_MIME_NOT_ALLOWED = "RESOURCE_MIME_NOT_ALLOWED"
    RESOURCE_SIZE_EXCEEDED = "RESOURCE_SIZE_EXCEEDED"

    # Payments & Ledger Domain (Group E)
    PAYMENT_FAILED = "PAYMENT_FAILED"
    PAYMENT_TIMEOUT = "PAYMENT_TIMEOUT"
    IDEMPOTENT_REPLAY = "IDEMPOTENT_REPLAY"
    LEDGER_IMBALANCE = "LEDGER_IMBALANCE"
    IMMUTABLE_ENTITY_MODIFICATION = "IMMUTABLE_ENTITY_MODIFICATION"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"

    # Foundation & Database Invariants (Group A)
    SLOT_ALREADY_RESERVED = "SLOT_ALREADY_RESERVED"
    DUPLICATE_RESOURCE = "DUPLICATE_RESOURCE"
    CONSENT_REQUIRED = "CONSENT_REQUIRED"
    REFERENCE_INTEGRITY_VIOLATION = "REFERENCE_INTEGRITY_VIOLATION"
    DOMAIN_VALIDATION_ERROR = "DOMAIN_VALIDATION_ERROR"
    READ_ONLY_TRANSACTION_VIOLATION = "READ_ONLY_TRANSACTION_VIOLATION"
    CONCURRENT_MODIFICATION_CONFLICT = "CONCURRENT_MODIFICATION_CONFLICT"
    DATABASE_POOL_EXHAUSTED = "DATABASE_POOL_EXHAUSTED"
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"





class ResourceNotFoundException(PsychHubAPIException):
    """Raised when a requested resource does not exist (HTTP 404)."""

    def __init__(
        self,
        message: str = "The requested resource was not found.",
        resource_type: Optional[str] = None,
        resource_id: Optional[Union[str, UUID]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        details: Dict[str, Any] = {}
        if resource_type:
            details["resource_type"] = resource_type
        if resource_id:
            details["resource_id"] = str(resource_id)

        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message=message,
            details=details,
            headers=headers,
        )


class ValidationException(PsychHubAPIException):
    """Raised when client input fails semantic or structural validation (HTTP 422)."""

    def __init__(
        self,
        message: str = "Validation error.",
        details: Optional[Union[List[ErrorDetail], Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code=ErrorCode.VALIDATION_ERROR,
            message=message,
            details=details,
            headers=headers,
        )


class ConflictException(PsychHubAPIException):
    """Raised when an operation conflicts with existing state or concurrent modification (HTTP 409)."""

    def __init__(
        self,
        message: str = "Resource conflict detected.",
        code: Union[str, ErrorCode] = ErrorCode.CONFLICT,
        details: Optional[Union[List[ErrorDetail], Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class BusinessRuleViolationException(PsychHubAPIException):
    """Raised when an action violates business domain invariants or clinical guards (HTTP 422)."""

    def __init__(
        self,
        message: str,
        code: Union[str, ErrorCode] = ErrorCode.DOMAIN_VALIDATION_ERROR,
        details: Optional[Union[List[ErrorDetail], Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class AuthenticationException(PsychHubAPIException):
    """Raised when credentials or tokens are invalid, expired, or missing (HTTP 401)."""

    def __init__(
        self,
        message: str = "Authentication required.",
        code: Union[str, ErrorCode] = ErrorCode.UNAUTHORIZED,
        headers: Optional[Dict[str, str]] = None,
    ):
        auth_headers = {"WWW-Authenticate": "Bearer"}
        if headers:
            auth_headers.update(headers)
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=code,
            message=message,
            headers=auth_headers,
        )


class AuthorizationException(PsychHubAPIException):
    """Raised when authenticated principal lacks necessary roles or permissions (HTTP 403)."""

    def __init__(
        self,
        message: str = "Access denied. Insufficient permissions.",
        code: Union[str, ErrorCode] = ErrorCode.FORBIDDEN,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code=code,
            message=message,
            headers=headers,
        )


class RateLimitExceededException(PsychHubAPIException):
    """Raised when client exceeds rate limits or request quotas (HTTP 429)."""

    def __init__(
        self,
        message: str = "Too many requests. Please slow down.",
        retry_after_seconds: int = 60,
        headers: Optional[Dict[str, str]] = None,
    ):
        rate_headers = {"Retry-After": str(retry_after_seconds)}
        if headers:
            rate_headers.update(headers)
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code=ErrorCode.RATE_LIMITED,
            message=message,
            details={"retry_after_seconds": retry_after_seconds},
            headers=rate_headers,
        )


class ServiceUnavailableException(PsychHubAPIException):
    """Raised when backend dependencies or physical infrastructure are unavailable (HTTP 503)."""

    def __init__(
        self,
        message: str = "Service temporarily unavailable. Please retry shortly.",
        retry_after_seconds: int = 5,
        headers: Optional[Dict[str, str]] = None,
    ):
        service_headers = {"Retry-After": str(retry_after_seconds)}
        if headers:
            service_headers.update(headers)
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code=ErrorCode.SERVICE_UNAVAILABLE,
            message=message,
            details={"retry_after_seconds": retry_after_seconds},
            headers=service_headers,
        )


def map_exception_to_error_response(
    exc: Exception,
    correlation_id: Optional[UUID] = None,
    app_env: str = "production",
) -> ErrorResponse:
    """
    Authoritative exception translator.
    Maps arbitrary Python exceptions to standard RFC 7807 ErrorResponse models.
    Guarantees database SQL strings and stack traces are sanitized in non-development modes.
    """
    if correlation_id is None:
        cid_str = get_correlation_id()
        correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str

    if isinstance(exc, PsychHubAPIException):
        return exc.to_error_response(correlation_id=correlation_id)

    if isinstance(exc, HTTPException):
        meta = ResponseMeta(correlation_id=correlation_id, status_code=exc.status_code)
        error_code = f"HTTP_{exc.status_code}"
        msg = str(exc.detail) if isinstance(exc.detail, str) else "HTTP Exception"
        return ErrorResponse(
            meta=meta,
            error_code=error_code,
            message=msg,
            details=[],
        )

    # General unexpected exceptions
    meta = ResponseMeta(
        correlation_id=correlation_id,
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
    if app_env.lower() == "development":
        message = f"Internal Server Error: {type(exc).__name__} - {str(exc)}"
    else:
        message = "An unexpected internal server error occurred."

    return ErrorResponse(
        meta=meta,
        error_code=ErrorCode.INTERNAL_SERVER_ERROR.value,
        message=message,
        details=[],
    )


__all__ = [
    "ErrorCode",
    "PsychHubAPIException",
    "ResourceNotFoundException",
    "ValidationException",
    "ConflictException",
    "BusinessRuleViolationException",
    "AuthenticationException",
    "AuthorizationException",
    "RateLimitExceededException",
    "ServiceUnavailableException",
    "map_exception_to_error_response",
]
