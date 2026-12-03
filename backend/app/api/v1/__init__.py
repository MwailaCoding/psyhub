"""API v1 router package."""
from backend.app.api.v1.api_router import (
    api_router,
    get_v1_api_router,
    register_domain_router,
)

__all__ = [
    "api_router",
    "get_v1_api_router",
    "register_domain_router",
]
