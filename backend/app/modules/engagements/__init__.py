"""Engagements & Clinical Intake Domain Module.

Provides:
- 5-State Relationship Machine (draft/pending, active, paused, closed, reopened)
- APP-01 Relationship Creation Restriction via IRelationshipTriggerStrategy & BlockedTriggerStrategy
- Dynamic Clinical Intake Questionnaire Engine (7 question types, autosave, immutable locking)
- Versioned Informed Consent Engine (capture, verification, withdrawal)
- Collaborative Care Objectives & Non-EHR Administrative Session Summaries
"""

from backend.app.modules.engagements.interfaces import IEngagementsDomainService
from backend.app.modules.engagements.repository import (
    EngagementExtensionRepository,
    EngagementsRepository,
)
from backend.app.modules.engagements.router import (
    consents_router,
    engagements_router,
    intake_router,
    router,
    sessions_router,
)
from backend.app.modules.engagements.service import (
    ConsentService,
    EngagementsDomainService,
    EngagementService,
    IntakeService,
)
from backend.app.modules.engagements.trigger_strategy import (
    BlockedTriggerStrategy,
    IRelationshipTriggerStrategy,
    RelationshipCreationBlockedException,
)

__all__ = [
    # Routers
    "router",
    "engagements_router",
    "intake_router",
    "consents_router",
    "sessions_router",
    # Domain Interface & Implementation
    "IEngagementsDomainService",
    "EngagementsDomainService",
    # Services
    "EngagementService",
    "IntakeService",
    "ConsentService",
    # Trigger Strategy
    "IRelationshipTriggerStrategy",
    "BlockedTriggerStrategy",
    "RelationshipCreationBlockedException",
    # Repositories
    "EngagementsRepository",
    "EngagementExtensionRepository",
]
