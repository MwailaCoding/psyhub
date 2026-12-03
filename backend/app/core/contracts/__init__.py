"""PsychHub Core Shared Contracts."""

from backend.app.core.contracts.audit import (
    log_audit_event,
    log_sensitive_access_event,
)
from backend.app.core.contracts.auth import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    IAuthorizationService,
)
from backend.app.core.contracts.response import (
    ActionResponse,
    CursorMeta,
    CursorPaginatedResponse,
    CursorPaginationParams,
    EmptyResponse,
    ErrorDetail,
    ErrorResponse,
    PaginatedResponse,
    PaginationMeta,
    PaginationParams,
    ResponseMeta,
    SortParams,
    StandardResponse,
)
from backend.app.core.contracts.storage import (
    MockStorageService,
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageClassificationEnum,
    StorageProviderProtocol,
)
from backend.app.core.contracts.v1.context import (
    RequestContext,
    get_current_request_context,
    get_request_context,
    set_current_request_context,
)
from backend.app.core.contracts.v1.conventions import (
    API_V1_PREFIX,
    APIVersion,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    SAFEGUARDING_PREFIX,
    calculate_pagination_metadata,
    create_deprecation_headers,
)
from backend.app.core.contracts.v1.errors import (
    AuthenticationException,
    AuthorizationException,
    BusinessRuleViolationException,
    ConflictException,
    ErrorCode,
    PsychHubAPIException,
    RateLimitExceededException,
    ResourceNotFoundException,
    ServiceUnavailableException,
    ValidationException,
    map_exception_to_error_response,
)

__all__ = [
    # Auth
    "AccountStatusEnum",
    "AuthenticatedPrincipal",
    "IAuthorizationService",
    # Response envelopes & pagination
    "ResponseMeta",
    "StandardResponse",
    "PaginatedResponse",
    "CursorPaginatedResponse",
    "EmptyResponse",
    "ActionResponse",
    "PaginationMeta",
    "PaginationParams",
    "CursorMeta",
    "CursorPaginationParams",
    "SortParams",
    # Errors
    "ErrorDetail",
    "ErrorResponse",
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
    # Storage & Audit
    "MockStorageService",
    "PresignedDownloadRequest",
    "PresignedDownloadResponse",
    "PresignedUploadRequest",
    "PresignedUploadResponse",
    "StorageClassificationEnum",
    "StorageProviderProtocol",
    "log_audit_event",
    "log_sensitive_access_event",
    # Context
    "RequestContext",
    "get_current_request_context",
    "set_current_request_context",
    "get_request_context",
    # Conventions
    "APIVersion",
    "API_V1_PREFIX",
    "SAFEGUARDING_PREFIX",
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "calculate_pagination_metadata",
    "create_deprecation_headers",
]
