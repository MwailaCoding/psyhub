## 2026-11-10T22:54:09Z
You are worker_d_m2, an implementation specialist (teamwork_worker) for Milestone 2: Availability, Concurrency & Booking Management Module.
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_d_m2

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
- `backend/app/modules/bookings/__init__.py`
- `backend/app/modules/bookings/interfaces.py`
- `backend/app/modules/bookings/schemas.py`
- `backend/app/modules/bookings/repository.py`
- `backend/app/modules/bookings/service.py`
- `backend/app/modules/bookings/router.py`
- `backend/tests/unit/test_d02_bookings.py`
DO NOT touch any files in `backend/app/modules/engagements/` or `database/`.

SPECIFIC IMPLEMENTATION REQUIREMENTS:
1. Pydantic v2 Schemas (`schemas.py`):
   - Availability: `WeeklyScheduleBlockDTO`, `ScheduleOverrideDTO`, `AvailabilityRulesDTO`, `AvailableSlotDTO`, `AvailableSlotsResponseDTO`.
   - Slot Reservations: `ReservationCreateDTO`, `ReservationHoldDTO`.
   - Bookings: `DirectBookingCreateDTO`, `BookingRequestCreateDTO`, `BookingSummaryDTO`, `BookingDetailDTO`, `BookingConfirmDTO`, `BookingAcceptDTO`, `BookingRejectDTO`, `BookingCounterProposeDTO`, `BookingRescheduleDTO`, `BookingCancelDTO`, `BookingAttendanceDTO`.
2. Dynamic Availability & Interval Math (`service.py`):
   - Note: Phase 5 has NO physical tables for schedules or working hours. Dynamic calculation occurs from configuration metadata.
   - Combine service duration $D_S$ and post-session buffer $B_P$ into committed interval $[t_{\text{start}}, t_{\text{start}} + D_S + B_P)$ so buffers are physically protected by the exclusion constraint.
   - Timezone correctness: calculate in therapist's timezone, normalize to UTC `TIMESTAMPTZ` for storage and query.
   - Candidate slot generation: filter out existing active holds (`status IN ('reserved', 'confirmed')`) where `status = 'confirmed' OR (status = 'reserved' AND expires_at >= NOW())`.
3. 15-Minute Slot Hold & Concurrency Control (`service.py` & `repository.py`):
   - `reserve_slot`: Inserts `SlotReservation` with `status='reserved'` and `expires_at = NOW() + 15m`.
   - Enforce database-level GiST exclusion constraint `ex_slot_reservations_no_overlap`. Intercept PostgreSQL `23P01` / `IntegrityError` and raise `SlotUnavailableConflictError` mapped to RFC 7807 HTTP 409 Conflict with suggested alternative slots.
   - Idempotency support: check `X-Idempotency-Key` to safely replay duplicate requests.
4. Unified Booking Lifecycle:
   - Direct booking: creates reservation hold, booking status `pending_payment`, locks price snapshot (`price_snapshot`, `currency_snapshot`).
   - Booking request: booking status `pending_acceptance`, `slot_reservation_id = None`. Booking requests are NEVER automatically treated as confirmed!
   - Negotiation protocol:
     * `accept`: assigns 15m slot hold, transitions status to `approved`.
     * `reject`: transitions status to `rejected`, records reason.
     * `counter-propose`: proposes alternative time, status `counter_proposed`.
     * Client accept/decline counter-proposal.
   - Confirmation: upon payment settlement, status transitions to `confirmed`, `SlotReservation.status` transitions to `'confirmed'`.
5. Cancellation & Rescheduling:
   - Rescheduling: atomic transaction reserving new slot, releasing old slot (`status='released'`), updating booking times. Enforces 24-hour cutoff window.
   - Cancellation: transitions booking to `cancelled`, releases slot (`SlotReservation.status = 'released'`). Requires cancellation reason $\ge 10$ characters. DO NOT invent cancellation fees, penalties, or refunds (preserve Group E authority).
   - Attendance: `attended`, `client_no_show`, `pro_no_show`.
6. Router Layer (`router.py`):
   - FastAPI `APIRouter(prefix="/bookings", tags=["Bookings"])` and sub-router `/availability` per `api_endpoint_catalogue.md`.
   - Dependency injection: `get_current_principal` for auth and role checks; `get_db` / `get_rls_db`.
   - Wrap in Group A standard response envelopes.
7. Automated Unit Tests (`backend/tests/unit/test_d02_bookings.py`):
   - Test availability slot calculation, buffer interval inclusion, and timezone handling.
   - Test 15-minute slot reservation hold creation and expiry filtering.
   - Test GiST exclusion collision handling (HTTP 409 Conflict).
   - Test direct booking vs booking request lifecycle (confirming request is not automatically confirmed).
   - Test 3-way negotiation transitions (accept, reject, counter-propose).
   - Test atomic rescheduling (with 24h cutoff enforcement) and cancellation (with slot release and reason validation).
   - Test attendance recording.
   - Run tests using:
     `& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/unit/test_d02_bookings.py -v`
   - Ensure 100% pass rate.

OUTPUT REQUIREMENTS:
- Update progress.md in your working directory after each step.
- Document exact files created, test commands, and test output in `handoff.md`.
- Send completion message to orchestrator via send_message when done.
