"""Identity & Authentication Domain Module."""
from backend.app.modules.identity.router import router as identity_router
from backend.app.modules.identity.service import IdentityService

__all__ = ["identity_router", "IdentityService"]
