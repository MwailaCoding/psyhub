## 2026-11-10T23:08:57Z
You are worker_d_m3, an implementation specialist (teamwork_worker) for Milestone 3: Cross-Group Integration, Routing & Security Boundaries.
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_d_m3

CRITICAL FIRST STEP:
Read ORIGINAL_REQUEST.md located at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Also read PROJECT.md located at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
Also read survey findings and previous worker handoffs at:
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_d_specs\handoff.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_d_db\handoff.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_d_backend\handoff.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_d_m1\handoff.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_d_m2\handoff.md`

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE FILE WRITE BOUNDARIES:
You own and may ONLY write to the following files:
- `backend/app/api/v1/api_router.py`
- `backend/app/modules/bookings/outbox.py`
- `backend/app/modules/bookings/payment_integration.py`
- `backend/app/modules/engagements/audit.py`
- `backend/tests/unit/test_d03_integration.py`

SPECIFIC IMPLEMENTATION REQUIREMENTS:
1. Router Mounting (`backend/app/api/v1/api_router.py`):
   - Mount Group D routers under `/api/v1`:
     * From `backend.app.modules.engagements`: mount `engagements_router`, `intake_router`, `consents_router`, `sessions_router` (or the aggregate router).
     * From `backend.app.modules.bookings`: mount `router` (`/bookings`) and `availability_router` (`/availability`).
   - Ensure clean imports, preserve existing mounts (Group B identity, professionals, compliance; Group C; Group E), with zero circular dependencies.
2. Transactional Outbox Integration (`backend/app/modules/bookings/outbox.py`):
   - Implement `OutboxPublisher` / `publish_domain_event`: persists domain events into the database within the current transaction session so state change and event emission are atomic.
   - Emits standardized events:
     * `psychhub.clinical.booking.confirmed` (triggers session provisioning / notifications)
     * `psychhub.clinical.booking.cancelled` (notifies participants / triggers slot release)
     * `psychhub.clinical.booking.rescheduled`
     * `psychhub.clinical.booking.expired_payment_conflict` (for late payment refund routing)
3. Payment Integration & Late Payment Race Handling (`backend/app/modules/bookings/payment_integration.py`):
   - Payment fulfillment callback handler: consumes `payment.fulfilled` event from Group E.
   - Late payment conflict resolution: if payment arrives after the 15-minute hold has expired:
     * Case A: Slot is still free -> re-acquires reservation with `status = 'confirmed'`, confirms booking, provisions session.
     * Case B: Slot was claimed by another client -> refrains from double-booking! Marks payment as unallocated, emits `expired_payment_conflict` event for Group E automated refund, and updates booking.
4. Synchronous Sensitive Access Auditing (`backend/app/modules/engagements/audit.py`):
   - Records sensitive access events when intake responses or session summaries are accessed.
   - Captures actor ID, target domain (`intake_response`, `session_summary`), target ID, access reason, and UTC timestamp.
5. Scope Boundary Verification:
   - Ensure age check: under-13 access blocked.
   - Ensure ages 13-17 subject to consent controls without guardian proxy accounts/dashboards.
   - Ensure zero EHR clinical notes or diagnostic codes.
   - Ensure Jitsi/Jibri live video/recording infrastructure is completely excluded.
6. Automated Unit Tests (`backend/tests/unit/test_d03_integration.py`):
   - Test master router mounting: verify `/api/v1/engagements`, `/api/v1/intake`, `/api/v1/consents`, `/api/v1/bookings`, `/api/v1/availability` routes are mounted on the FastAPI application.
   - Test outbox event emission on booking confirmation and cancellation.
   - Test late payment race conditions (Case A free slot re-acquired, Case B occupied slot routes to refund without double-booking).
   - Test sensitive access audit logging.
   - Test under-13 boundary rejection.
   - Run tests using:
     `& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/unit/test_d03_integration.py -v`
   - Run full backend unit suite to ensure 100% pass rate and zero regressions:
     `& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/unit/ -v`

OUTPUT REQUIREMENTS:
- Update progress.md in your working directory after each step.
- Document exact files created, test commands, and test output in `handoff.md`.
- Send completion message to orchestrator via send_message when done.
