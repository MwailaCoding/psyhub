"""Administration, Staff Governance & Safeguarding Domain Module."""
from backend.app.modules.administration.interfaces import IAdministrationDomainService
from backend.app.modules.administration.moderation_service import (
    ModerationService,
    moderation_service,
)
from backend.app.modules.administration.privacy_service import (
    PrivacyAndAuditService,
    privacy_service,
)
from backend.app.modules.administration.router import (
    admin_alias_router,
    router,
)
from backend.app.modules.administration.safeguarding_router import (
    require_safeguarding_access,
    require_safeguarding_lead,
    safeguarding_router,
)
from backend.app.modules.administration.safeguarding_service import (
    SafeguardingService,
    safeguarding_service,
)
from backend.app.modules.administration.service import (
    AdministrationService,
    administration_service,
)

__all__ = [
    "router",
    "admin_alias_router",
    "safeguarding_router",
    "require_safeguarding_access",
    "require_safeguarding_lead",
    "AdministrationService",
    "administration_service",
    "ModerationService",
    "moderation_service",
    "SafeguardingService",
    "safeguarding_service",
    "PrivacyAndAuditService",
    "privacy_service",
    "IAdministrationDomainService",
]
