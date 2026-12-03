"""Communication & Notifications Domain Module."""
from backend.app.modules.communication.router import require_comm_staff, router
from backend.app.modules.communication.service import (
    CATALOGUE_EVENT_METADATA,
    NOTIFICATION_21_EVENT_CATALOGUE,
    CommunicationService,
    communication_service,
    compute_backoff_delay,
    verify_data_minimization,
)

__all__ = [
    "router",
    "require_comm_staff",
    "communication_service",
    "CommunicationService",
    "NOTIFICATION_21_EVENT_CATALOGUE",
    "CATALOGUE_EVENT_METADATA",
    "compute_backoff_delay",
    "verify_data_minimization",
]
