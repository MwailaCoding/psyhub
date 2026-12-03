## 2026-11-10T22:53:47Z
You are worker_d_m1, an implementation specialist (teamwork_worker) for Milestone 1: Engagement, Intake & Consent Module.
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_d_m1

CRITICAL FIRST STEP:
Read ORIGINAL_REQUEST.md located at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Also read PROJECT.md located at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
Also read survey findings at:
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_d_specs\handoff.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_d_db\handoff.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_d_backend\handoff.md`

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE FILE WRITE BOUNDARIES:
You own and may ONLY write to the following files:
- `backend/app/modules/engagements/__init__.py`
- `backend/app/modules/engagements/interfaces.py`
- `backend/app/modules/engagements/schemas.py`
- `backend/app/modules/engagements/repository.py`
- `backend/app/modules/engagements/trigger_strategy.py`
- `backend/app/modules/engagements/service.py`
- `backend/app/modules/engagements/router.py`
- `backend/tests/unit/test_d01_engagements.py`
DO NOT touch any files in `backend/app/modules/bookings/` or `database/`.

SPECIFIC IMPLEMENTATION REQUIREMENTS:
1. Pydantic v2 Schemas (`schemas.py`):
   - Relationships: `RelationshipSummaryDTO`, `RelationshipDetailDTO`, `RelationshipCreateDTO`, `RelationshipStatusUpdateDTO`.
   - Dynamic Intake: `IntakeFormSummaryDTO`, `IntakeFormDetailDTO`, `IntakeQuestionDTO`, `IntakeSubmissionCreateDTO`, `IntakeAnswerDTO`, `IntakeSubmissionDTO`, `IntakeSubmissionDetailDTO`. Support 7 question types (`text`, `textarea`, `boolean`, `single_choice`, `multi_choice`, `likert_scale`, `number`, `date`).
   - Informed Consent: `ConsentTypeDTO`, `ConsentVersionDTO`, `ConsentRecordCreateDTO`, `ConsentRecordDTO`, `ConsentVerificationDTO`.
   - Collaborative Objectives: `ObjectiveCreateDTO`, `ObjectiveUpdateDTO`, `ObjectiveDTO`.
   - Administrative Session Summaries: `AdminSummaryCreateDTO`, `AdminSummaryDTO` (captures attendance, operational action items; strictly non-EHR, no clinical process notes or diagnostic codes).
   - Follow-up Activities: `FollowUpActivityCreateDTO`, `FollowUpActivityUpdateDTO`, `FollowUpActivityDTO`.
2. APP-01 Restriction & Trigger Strategy (`trigger_strategy.py`):
   - Define `IRelationshipTriggerStrategy` protocol.
   - Implement `BlockedTriggerStrategy`: strictly blocks automated creation of `ClientProfessionalRelationship` from registration, profile browsing, referrals, programme purchases, and unconfirmed bookings.
   - In API endpoints attempting direct relationship creation without signed approval, return RFC 7807 HTTP 403 Forbidden with error code `RELATIONSHIP_CREATION_BLOCKED_APP01` and descriptive message referencing governance restriction APP-01.
3. Repository Layer (`repository.py`):
   - Consumes existing models from `psychhub_db.models.engagements` (`ClientProfessionalRelationship`, `IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, `IntakeResponse`, `ConsentType`, `ConsentVersion`, `ConsentRecord`).
   - Clean queries using SQLAlchemy 2.x `select`, with savepoint transaction boundaries and proper exception handling.
   - Enforce unique constraint `uq_intake_resp_sub_q` and submission locking.
4. Service Layer (`service.py`):
   - `EngagementService`: 5-state machine (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`), participant ownership verification.
   - `IntakeService`: Dynamic questionnaire validation against question schema, immutable locking upon `submit` (prevents edits to submitted forms).
   - `ConsentService`: Versioned consent capture with IP address, user agent, and UTC timestamp; consent withdrawal handling.
   - Objectives & Summaries: Co-viewing for relationship participants; non-EHR validation (rejects diagnostic clinical notes).
5. Router Layer (`router.py`):
   - FastAPI `APIRouter(prefix="/engagements", tags=["Engagements"])`, plus sub-routers for `/intake` and `/consents`.
   - Use Group B `get_current_principal` dependency for authentication and role checking (`client`, `professional`, `admin`).
   - Use Group A `get_db` / `get_rls_db` for database sessions.
   - Wrap responses in Group A standard envelopes (`success_response`, `paginated_response`, `error_response`).
6. Automated Unit Tests (`backend/tests/unit/test_d01_engagements.py`):
   - Write thorough unit tests covering:
     * APP-01 blocked relationship creation (assert HTTP 403 / `RELATIONSHIP_CREATION_BLOCKED_APP01`).
     * 5-state relationship transitions (pause, close, reopen, invalid transitions rejected).
     * Dynamic intake forms, submission, answer validation, and immutable post-submission locking.
     * Versioned informed consent recording and withdrawal.
     * Administrative session summaries and non-EHR validation.
     * Ownership guards (unrelated users denied access with 403).
   - Run tests using:
     `& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/unit/test_d01_engagements.py -v`
   - Ensure 100% pass rate.

OUTPUT REQUIREMENTS:
- Update progress.md in your working directory after each step.
- Document exact files created, test commands, and test output in `handoff.md`.
- Send completion message to orchestrator via send_message when done.
