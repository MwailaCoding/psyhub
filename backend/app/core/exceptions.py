"""PsychHub Core Domain Exceptions and RFC 7807 Problem Details."""

from typing import Any, Dict, List, Optional, Union
from uuid import UUID
from fastapi import HTTPException, status


class PsychHubAPIException(HTTPException):
    """Base API exception supporting RFC 7807 problem details serialization."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Optional[Union[List[Any], Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
        error_uri: Optional[str] = None,
    ):
        self.code = code.value if hasattr(code, "value") else str(code)
        self.message = message
        self.headers = headers
        self.error_uri = error_uri

        self.details_list: List[Any] = []
        if details is None:
            self.details = {}
            self.details_dict = {}
        elif isinstance(details, dict):
            self.details = details
            self.details_dict = details
        elif isinstance(details, list):
            self.details_list = details
            self.details_dict = {
                (getattr(d, "field", None) or f"error_{i}"): getattr(d, "message", str(d))
                for i, d in enumerate(details)
            }
            self.details = self.details_dict
        else:
            self.details = {}
            self.details_dict = {}

        detail_payload = {
            "code": self.code,
            "message": message,
            **self.details_dict,
        }
        super().__init__(status_code=status_code, detail=detail_payload, headers=headers)

    def to_error_response(self, correlation_id: Optional[UUID] = None) -> Any:
        from backend.app.core.contracts.v1.api import ErrorDetail, ErrorResponse, ResponseMeta
        from backend.app.core.logging import get_correlation_id

        if correlation_id is None:
            cid_str = get_correlation_id()
            correlation_id = UUID(cid_str) if isinstance(cid_str, str) else cid_str

        meta = ResponseMeta(
            correlation_id=correlation_id,
            status_code=self.status_code,
        )
        detail_models = []
        for d in self.details_list:
            if hasattr(d, "field"):
                detail_models.append(d)
            elif isinstance(d, dict):
                detail_models.append(ErrorDetail(**d))
        for k, v in self.details_dict.items():
            if not any(getattr(dm, "field", None) == k for dm in detail_models):
                detail_models.append(ErrorDetail(field=k, message=str(v), code=self.code))

        return ErrorResponse(
            meta=meta,
            error_code=self.code,
            message=self.message,
            details=detail_models,
            error_uri=self.error_uri,
        )


DomainException = PsychHubAPIException


class AuthenticationError(DomainException):
    def __init__(
        self,
        message: str = "Authentication required or invalid credentials.",
        code: str = "AUTHENTICATION_FAILED",
        details: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class AuthorizationError(DomainException):
    def __init__(
        self,
        message: str = "Access denied. Insufficient permissions.",
        code: str = "FORBIDDEN",
        details: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class NotFoundError(DomainException):
    def __init__(
        self,
        message: str = "Requested resource was not found.",
        code: str = "NOT_FOUND",
        details: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class ConflictError(DomainException):
    def __init__(
        self,
        message: str = "Resource conflict detected.",
        code: str = "CONFLICT",
        details: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class ValidationError(DomainException):
    def __init__(
        self,
        message: str = "Validation failed for supplied data.",
        code: str = "VALIDATION_ERROR",
        details: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code=code,
            message=message,
            details=details,
            headers=headers,
        )


class IneligibleAgeError(ValidationError):
    def __init__(
        self,
        message: str = "Users under 13 are not eligible to register.",
        code: str = "INELIGIBLE_AGE",
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            code=code,
            details=details,
        )


class UnderageRegistrationError(IneligibleAgeError):
    def __init__(self, message: str = "Users under 13 are not eligible to register."):
        super().__init__(message=message)


class EmailAlreadyExistsError(ConflictError):
    def __init__(self, message: str = "An account with that email already exists."):
        super().__init__(
            message=message,
            code="EMAIL_ALREADY_EXISTS",
        )


class InvalidCredentialsError(AuthenticationError):
    def __init__(self, message: str = "Invalid email or password."):
        super().__init__(
            message=message,
            code="INVALID_CREDENTIALS",
        )


class AccountLockedError(DomainException):
    def __init__(self, retry_after_seconds: int = 900):
        super().__init__(
            status_code=status.HTTP_423_LOCKED,
            code="ACCOUNT_LOCKED",
            message="Account locked due to consecutive failed attempts.",
            details={"retry_after_seconds": retry_after_seconds},
            headers={"Retry-After": str(retry_after_seconds)},
        )


class AccountStatusError(DomainException):
    def __init__(self, status_name: str):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code=f"ACCOUNT_{status_name.upper()}",
            message=f"Account is currently {status_name}.",
        )


class TokenInvalidOrExpiredError(DomainException):
    def __init__(self, code: str = "TOKEN_EXPIRED", message: str = "Token is invalid or expired."):
        status_code = status.HTTP_410_GONE if "EXPIRED" in code else status.HTTP_400_BAD_REQUEST
        super().__init__(
            status_code=status_code,
            code=code,
            message=message,
        )


class ResourceNotFoundError(NotFoundError):
    def __init__(self, resource: str, identifier: str):
        super().__init__(
            code="RESOURCE_NOT_FOUND",
            message=f"{resource} '{identifier}' was not found.",
        )


class PermissionDeniedError(AuthorizationError):
    def __init__(self, message: str = "Access denied. Insufficient permissions."):
        super().__init__(
            code="FORBIDDEN",
            message=message,
        )


class StateTransitionError(ConflictError):
    def __init__(self, message: str = "Invalid state transition for entity."):
        super().__init__(
            code="INVALID_STATE_TRANSITION",
            message=message,
        )


class SensitiveAccessDeniedError(DomainException):
    def __init__(self, message: str = "Sensitive document inspection requires a valid justification of at least 10 characters."):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_AUDIT_JUSTIFICATION",
            message=message,
        )


PsychHubBaseError = DomainException


class ConfigurationError(ValueError, DomainException):
    """
    Configuration Error.
    Raised when configuration parameters fail validation, are missing,
    or violate environmental security invariants.

    Security Invariant:
    Guarantees raw secret values are never included in exception messages.
    """

    def __init__(
        self,
        message: str,
        invalid_fields: Optional[list[str]] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.invalid_fields = invalid_fields or []
        err_details = dict(details) if details else {}
        if self.invalid_fields:
            err_details["invalid_fields"] = self.invalid_fields
        DomainException.__init__(
            self,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="CONFIGURATION_ERROR",
            message=message,
            details=err_details,
        )
        ValueError.__init__(self, message)

    def __repr__(self) -> str:
        fields_str = f" invalid_fields={self.invalid_fields}" if self.invalid_fields else ""
        return f"<ConfigurationError: {self.message}{fields_str}>"


class SlotUnavailableConflictError(DomainException):
    """Raised when a PostgreSQL GiST exclusion constraint (23P01) detects overlapping booking slots."""

    def __init__(self, message: str = "The requested time slot is already reserved or unavailable."):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SLOT_ALREADY_RESERVED",
            message=message,
        )


class DuplicateResourceConflictError(DomainException):
    """Raised when a PostgreSQL unique constraint (23505) detects a duplicate resource or idempotency key."""

    def __init__(self, message: str = "Resource or transaction already exists.", constraint_name: Optional[str] = None):
        details = {"constraint": constraint_name} if constraint_name else None
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_RESOURCE",
            message=message,
            details=details,
        )


class LedgerImbalanceError(DomainException):
    """Raised when PostgreSQL trigger trg_ledger_transaction_balance rejects an unbalanced posting."""

    def __init__(self, message: str = "Journal transaction debits and credits do not balance."):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="LEDGER_IMBALANCE",
            message=message,
        )


class ImmutableEntityModificationError(DomainException):
    """Raised when PostgreSQL trigger trg_ledger_entry_immutable blocks mutation of a posted ledger entry."""

    def __init__(self, message: str = "Posted ledger entries are immutable and cannot be modified or deleted."):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="IMMUTABLE_ENTITY_MODIFICATION",
            message=message,
        )


class ConsentRequiredError(DomainException):
    """Raised when PostgreSQL trigger trg_check_recording_consent blocks recording without valid consent."""

    def __init__(self, message: str = "Explicit active participant consent is required before recording."):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="CONSENT_REQUIRED",
            message=message,
        )


class SessionRecordingProhibitedError(DomainException):
    """Raised when any attempt is made to initiate, consent to, or manage therapy session recordings."""

    def __init__(self, message: str = "Therapy session recording is strictly prohibited on PsychHub under clinical confidentiality and partner safety policies."):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="RECORDING_PROHIBITED",
            message=message,
        )


RecordingProhibitedError = SessionRecordingProhibitedError


class ReferenceIntegrityError(DomainException):
    """Raised when a PostgreSQL foreign key constraint (23503) is violated."""

    def __init__(self, message: str = "Referenced entity does not exist or cannot be modified."):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="REFERENCE_INTEGRITY_VIOLATION",
            message=message,
        )


class DatabaseCheckConstraintError(DomainException):
    """Raised when a PostgreSQL check constraint (23514) is violated."""

    def __init__(self, message: str = "Database domain validation constraint violated."):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="DOMAIN_VALIDATION_ERROR",
            message=message,
        )


class ReadOnlyTransactionError(DomainException):
    """Raised when a write operation is attempted inside a read-only transaction (25006)."""

    def __init__(self, message: str = "Write operations are prohibited inside a read-only transaction."):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="READ_ONLY_TRANSACTION_VIOLATION",
            message=message,
        )


class ConcurrentModificationError(DomainException):
    """Raised when a transaction serialization or deadlock conflict (40001/40P01) occurs."""

    def __init__(self, message: str = "Concurrent modification conflict detected. Please retry."):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="CONCURRENT_MODIFICATION_CONFLICT",
            message=message,
        )


class DatabasePoolExhaustedError(DomainException):
    """Raised when the SQLAlchemy QueuePool exhausts available connections beyond pool_timeout."""

    def __init__(
        self,
        message: str = "Database connection pool exhausted. Please retry shortly.",
        retry_after_seconds: int = 5,
    ):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="DATABASE_POOL_EXHAUSTED",
            message=message,
            details={"retry_after_seconds": retry_after_seconds},
            headers={"Retry-After": str(retry_after_seconds)},
        )


# Standard aliases matching specification taxonomy
SlotUnavailableConflictException = SlotUnavailableConflictError
IdempotentDuplicateException = DuplicateResourceConflictError
LedgerImbalanceException = LedgerImbalanceError
ImmutableEntityModificationException = ImmutableEntityModificationError
ConsentRequiredException = ConsentRequiredError
ReferenceIntegrityException = ReferenceIntegrityError
DomainValidationException = DatabaseCheckConstraintError
ConcurrentModificationException = ConcurrentModificationError
DatabasePoolExhaustedException = DatabasePoolExhaustedError

__all__ = [
    "DomainException",
    "PsychHubAPIException",
    "PsychHubBaseError",
    "AuthenticationError",
    "AuthorizationError",
    "NotFoundError",
    "ConflictError",
    "ValidationError",
    "IneligibleAgeError",
    "UnderageRegistrationError",
    "EmailAlreadyExistsError",
    "InvalidCredentialsError",
    "AccountLockedError",
    "AccountStatusError",
    "TokenInvalidOrExpiredError",
    "ResourceNotFoundError",
    "PermissionDeniedError",
    "StateTransitionError",
    "SensitiveAccessDeniedError",
    "ConfigurationError",
    "SlotUnavailableConflictError",
    "DuplicateResourceConflictError",
    "LedgerImbalanceError",
    "ImmutableEntityModificationError",
    "ConsentRequiredError",
    "SessionRecordingProhibitedError",
    "RecordingProhibitedError",
    "ReferenceIntegrityError",
    "DatabaseCheckConstraintError",
    "ReadOnlyTransactionError",
    "ConcurrentModificationError",
    "DatabasePoolExhaustedError",
    "SlotUnavailableConflictException",
    "IdempotentDuplicateException",
    "LedgerImbalanceException",
    "ImmutableEntityModificationException",
    "ConsentRequiredException",
    "ReferenceIntegrityException",
    "DomainValidationException",
    "ConcurrentModificationException",
    "DatabasePoolExhaustedException",
]



