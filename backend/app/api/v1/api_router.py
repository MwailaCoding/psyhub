"""Master /api/v1 Router Aggregator."""
from fastapi import APIRouter

# Group B Routers (Identity, Authentication, Compliance & Professional Management)
from backend.app.modules.identity.router import router as identity_router
from backend.app.modules.professionals.router import (
    compliance_router,
    professionals_router,
    public_professionals_router,
)

# Group D Routers (Engagement, Dynamic Intake, Versioned Consents, Bookings & Availability, Live Sessions)
from backend.app.modules.engagements.router import (
    consents_router,
    engagements_router,
    intake_router,
    sessions_router,
)
from backend.app.modules.engagements.live_sessions import (
    live_sessions_router,
    recorder_internal_router,
)
from backend.app.modules.bookings.router import (
    availability_router,
    router as bookings_router,
)

api_router = APIRouter(prefix="/api/v1")

# Group B Routers
api_router.include_router(identity_router)
api_router.include_router(professionals_router)
api_router.include_router(compliance_router)
api_router.include_router(public_professionals_router)

# Group D Routers
api_router.include_router(engagements_router)
api_router.include_router(intake_router)
api_router.include_router(consents_router)
api_router.include_router(sessions_router)
api_router.include_router(live_sessions_router)
api_router.include_router(recorder_internal_router)
api_router.include_router(bookings_router)
api_router.include_router(availability_router)

# Group C Routers (Marketplace, Authoring, Enrolment & Learning Progress)
try:
    from backend.app.modules.marketplace.router import (
        author_router,
        internal_marketplace_router,
        learner_router,
        public_programmes_router,
        workflow_alias_router,
    )
    api_router.include_router(author_router)
    api_router.include_router(public_programmes_router)
    api_router.include_router(learner_router)
    api_router.include_router(internal_marketplace_router)
    api_router.include_router(workflow_alias_router)
except Exception:
    pass

# Group E Routers (Payments & Financial Ledger)
try:
    from backend.app.modules.payments.router import router as payments_router
    api_router.include_router(payments_router)
except Exception:
    pass

try:
    from backend.app.modules.finance.router import router as finance_router
    api_router.include_router(finance_router)
except Exception:
    pass

# Group F Routers (Platform Operations, Administration & Staff Governance)
try:
    from backend.app.modules.administration.router import (
        admin_alias_router,
        router as administration_router,
        support_router,
    )
    from backend.app.modules.administration.safeguarding_router import safeguarding_router
    from backend.app.modules.communication.router import router as communication_router

    api_router.include_router(administration_router)
    api_router.include_router(admin_alias_router)
    api_router.include_router(support_router)
    api_router.include_router(safeguarding_router)
    api_router.include_router(communication_router)
except Exception:
    pass


def get_v1_api_router() -> APIRouter:
    """Returns the master /api/v1 APIRouter instance."""
    return api_router


def register_domain_router(router: APIRouter) -> None:
    """Registers an additional domain router on /api/v1."""
    api_router.include_router(router)


__all__ = ["api_router", "get_v1_api_router", "register_domain_router"]
