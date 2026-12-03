# BRIEFING — 2026-11-11T22:42:00Z

## Mission
Investigate Milestone M2: Moderation & Platform Governance (Feature 14: Professional Practice Suspension Decoupling, Feature 15: Non-Clinical and Non-Financial Guardrails, APP-01/APP-02 compliance) and produce an implementation recommendation report.

## 🔒 My Identity
- Archetype: explorer
- Roles: explorer, analyst, synthesizer
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_3
- Original parent: c1b7292d-af3a-465a-be26-dc7d9ac1ffc2
- Milestone: M2

## 🔒 Key Constraints
- Read-only investigation — do NOT implement
- Do NOT write or modify code
- Preserve professional practice suspension decoupling invariant (User.account_status remains 'active' when ProfessionalProfile practice is suspended/revoked is_published=False)
- Guardrails: Non-clinical and non-financial guardrails, ModerationAction cannot alter clinical/medical records or direct ledger, must emit RefundRecommendedSignal

## Current Parent
- Conversation ID: c1b7292d-af3a-465a-be26-dc7d9ac1ffc2
- Updated: not yet

## Investigation State
- **Explored paths**:
  - `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md` (§1.3, §1.5, §2.4, §3)
  - `docs/specifications/wave1_group_f/05_Support_and_Complaints_Lifecycle.md` (§4.4)
  - `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md` (§3.2, §4.1, §4.2)
  - `docs/specifications/wave1_group_f/16_Test_Scenarios_and_Acceptance_Criteria.md` (TC-MOD-01)
  - `database/src/psychhub_db/models/professionals/__init__.py` (`ProfessionalProfile`, `ProfessionalAuthorization`)
  - `database/src/psychhub_db/models/identity/__init__.py` (`User`, `UserRole`, `AuthSession`)
  - `database/src/psychhub_db/models/administration/__init__.py` (`ModerationCase`, `ModerationAction`, `AdministrativeAction`)
  - `database/src/psychhub_db/models/finance/__init__.py` (`LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout`)
  - `database/src/psychhub_db/models/engagements/__init__.py` (`ClientProfessionalRelationship`, `IntakeSubmission`)
  - `database/src/psychhub_db/models/bookings/__init__.py` (`Booking`, `SessionModel`, `VideoMeeting`, `RecordingMetadata`)
  - `backend/app/modules/administration/` (`interfaces.py`, `schemas.py`, `service.py`, `router.py`)
  - `backend/app/modules/professionals/` (`service.py`, `router.py`)
  - `backend/tests/e2e/test_group_f_e2e.py` (Tier 1: `test_f14_...`, `test_f15_...`; Tier 3: `test_tier3_05_...`, `test_tier3_06_...`)
  - `database/tests/e2e/test_workflow_02_professional_verification.py`
- **Key findings**:
  - Decoupling Invariant confirmed: Suspension/revocation affects `ProfessionalAuthorization.authorization_status = 'suspended'/'revoked'` and `ProfessionalProfile.is_published = False`. Underlying `User.account_status` strictly remains `'active'` to preserve learner/student access to courses and client access to personal therapy.
  - Non-Clinical Guardrail: Moderation cases strictly restricted by DB check constraint `ck_mod_content_type` to `programme`, `lesson`, `resource`, `profile`. Cannot target clinical records/sessions. Under APP-01, moderation never creates `ClientProfessionalRelationship`.
  - Non-Financial Guardrail: Administrative roles have zero `finance:ledger:write` permissions. Financial remedies from complaints/moderation emit `RefundRecommendedSignal` via transactional outbox to Group E, never directly mutating ledger. Under APP-02, commercial tariffs remain inactive.
- **Unexplored areas**: None within M2 Feature 14/15 scope.

## Key Decisions Made
- Fully mapped service methods, schemas, route endpoints, and unit test assertions for `test_f02_moderation.py`.

## Artifact Index
- DISPATCH.md — Initial dispatch message
- BRIEFING.md — Situational awareness
- progress.md — Liveness heartbeat
- handoff.md — Comprehensive implementation recommendation report
