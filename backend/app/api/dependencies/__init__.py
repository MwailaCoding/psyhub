"""FastAPI reusable dependency injections."""
from backend.app.api.dependencies.auth import (
    get_current_principal,
    get_optional_principal,
    require_active_principal,
    require_permissions,
    require_roles,
)
from backend.app.api.dependencies.common import (
    CursorPaginationParams,
    PaginationParams,
    RequestContext,
    SortParams,
    get_app_settings,
    get_cursor_pagination_params,
    get_pagination_params,
    get_request_context,
    get_sort_params,
)
from backend.app.api.dependencies.database import (
    get_db,
    get_db_session,
    get_rls_db,
    get_rls_db_session,
    transaction_context,
)
from backend.app.api.dependencies.storage import get_storage_provider

__all__ = [
    "get_current_principal",
    "get_optional_principal",
    "require_active_principal",
    "require_roles",
    "require_permissions",
    "get_db",
    "get_rls_db",
    "get_db_session",
    "get_rls_db_session",
    "transaction_context",
    "get_storage_provider",
    "get_app_settings",
    "get_pagination_params",
    "get_sort_params",
    "get_cursor_pagination_params",
    "get_request_context",
    "PaginationParams",
    "CursorPaginationParams",
    "SortParams",
    "RequestContext",
]
