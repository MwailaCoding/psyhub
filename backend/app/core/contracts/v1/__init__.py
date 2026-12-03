"""PsychHub Authoritative Shared Contracts v1.0.0.

Provides standard protocols and models for:
- Database Session & Transactions (Contract 1)
- Authenticated Principal & Authorization (Contract 2)
- API Envelopes, Errors & Pagination (Contract 3)
- Request Context & Telemetry (Contract Context)
- Error Catalogue & Exception Mapping (Contract Errors)
- API Conventions & Versioning (Contract Conventions)
"""

from backend.app.core.contracts.v1.api import (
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
from backend.app.core.contracts.v1.auth import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    IAuthorizationService,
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
    build_response_meta,
    calculate_pagination_metadata,
    create_deprecation_headers,
)
from backend.app.core.contracts.v1.database import (
    DatabaseSessionProviderProtocol,
    TransactionContextProtocol,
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
    # Auth & Identity
    "AccountStatusEnum",
    "AuthenticatedPrincipal",
    "IAuthorizationService",
    # Database
    "DatabaseSessionProviderProtocol",
    "TransactionContextProtocol",
    # API Envelopes
    "ResponseMeta",
    "StandardResponse",
    "PaginatedResponse",
    "CursorPaginatedResponse",
    "EmptyResponse",
    "ActionResponse",
    # Pagination & Sorting
    "PaginationMeta",
    "PaginationParams",
    "CursorMeta",
    "CursorPaginationParams",
    "SortParams",
    # Error Envelopes & Catalogue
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
    "build_response_meta",
]
