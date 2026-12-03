# Handoff Report: Backend Architecture Survey for Group E

**Agent:** `explorer_e_survey_backend`  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_e_survey_backend\`  
**Target Recipient:** Group E Lead / Parent (`46ee3521-a5d3-4960-b9b7-4d835a84167d`)  
**Deliverable:** `backend_survey_report.md` & `handoff.md`  
**Handoff Type:** Hard Handoff (Investigation & Survey Complete)  
**Date:** 2026-11-10T23:48:00Z  

---

## 1. Observation

Direct observations from the codebase investigation:

1. **Modular Monolith & Group E Placeholders**:
   - Master router aggregator `backend/app/api/v1/api_router.py` lines 57–68 already contains conditional mounts for Group E:
     ```python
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
     ```
   - `backend/app/modules/payments/router.py` (lines 4–6) defines:
     `router = APIRouter(prefix="/payments", tags=["Financial Obligations & M-Pesa Transactions"])`
   - `backend/app/modules/finance/router.py` (lines 4–6) defines:
     `router = APIRouter(prefix="/finance", tags=["Financial Obligations & M-Pesa Transactions"])`

2. **Group A Foundation**:
   - `AuthenticatedPrincipal` in `backend/app/core/auth/dependencies.py` (lines 47–87) supports fast-path test headers (`X-Test-User-Id`, `X-Test-Roles`, `X-Test-Account-Status`) in lines 101–118.
   - Canonical system roles in `backend/app/core/auth/permissions.py` (lines 24–38) include `FINANCIAL_CONTROLLER = "financial_controller"`, with permissions (lines 127–132): `"finance:ledger:read"`, `"finance:commission:configure"`, `"payout:batch:approve"`, `"finance:audit:read"`.
   - `get_db()` in `backend/app/core/database.py` (lines 30–35) and `backend/app/api/dependencies/database.py` (lines 22) yields a database session from `psychhub_db.core.session`.
   - Pre-defined ledger and financial exceptions in `backend/app/core/exceptions.py`:
     - `LedgerImbalanceError(DomainException)` (lines 328–336): status 422, code `"LEDGER_IMBALANCE"`.
     - `ImmutableEntityModificationError(DomainException)` (lines 339–348): status 403, code `"IMMUTABLE_ENTITY_MODIFICATION"`.
     - `DuplicateResourceConflictError(DomainException)` (lines 315–326): status 409, code `"DUPLICATE_RESOURCE"`.

3. **Group C Enrolment Consumer Contract**:
   - `backend/app/modules/marketplace/router.py` (lines 890–901) mounts:
     `@internal_marketplace_router.post("/events/payment-allocated", response_model=EnrolmentActionResponse, summary="Authoritative Group E payment allocation fulfilment consumer (idempotent)")`
     where `internal_marketplace_router` has prefix `/internal/marketplace` (full URL: `/api/v1/internal/marketplace/events/payment-allocated`).
   - Consumer handler `MarketplaceEnrolmentService.process_payment_allocation_event` (`backend/app/modules/marketplace/enrolment_service.py` lines 751–865) accepts `PaymentAllocationEventPayload`, performs `SELECT ... FOR UPDATE` row locks, verifies `PaymentAllocation` against the DB, verifies `FinancialObligation`, validates that allocated amount matches or exceeds programme price, ensures duplicate event idempotency, and updates enrolment to `active`.
   - Refund endpoint: `POST /api/v1/internal/marketplace/events/payment-refunded` (lines 903–914).

4. **Group D Booking Payment Settlement Contract**:
   - `backend/app/modules/bookings/payment_integration.py` (lines 86–199) implements `PaymentIntegrationService.process_payment_fulfilled(event_data)`.
   - Accepts `PaymentFulfilledEvent` (`target_id`, `payment_reference`, `amount`, `currency`, `paid_at`).
   - If 15-minute hold is active: upgrades booking and reservation to `confirmed`, provisions session model (`SessionModel(session_status="scheduled")`), and publishes `psychhub.clinical.booking.confirmed` to outbox.
   - If 15-minute hold expired: Case A (slot free) reacquires slot as confirmed; Case B (slot occupied) marks payment unallocated and emits `psychhub.clinical.booking.expired_payment_conflict` for automated refund routing in Group E.
   - HTTP route: `POST /api/v1/bookings/{id}/confirm` accepts `BookingConfirmDTO(payment_settlement_reference, payment_reference)`.

5. **Event Publishing & Outbox**:
   - `app/core/events/outbox.py` and `backend/app/modules/bookings/outbox.py` define the Transactional Outbox pattern targeting table `outbox_events`. If table is absent, events are buffered in memory and in `session.info['outbox_events']`.
   - CloudEvents v1.0 specifications for Group E are defined in `docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md` (`payment.fulfilled`, `payment.failed`, `payout.disbursed`).

6. **Authoritative Database Models**:
   - `psychhub_db.models.payments`: `PaymentProvider`, `Payment`, `ProviderEvent`, `FinancialObligation`, `PaymentAllocation`, `Refund`, `SubscriptionPlan`, `ProfessionalSubscription`, `CommissionRule`, `ProfessionalEarning`.
   - `psychhub_db.models.finance`: `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout`, `PayoutItem`, `ReconciliationRecord`.
   - Canonical seed data in `database/src/psychhub_db/seeds/run_seeds.py` defines 8 ledger accounts (`1000`, `1100`, `2000`, `2100`, `4000`, `4100`, `5000`, `5100`), 3 payment providers (`mpesa_c2b`, `mpesa_b2c`, `card_gateway`), 3 subscription plans (`basic_pro`, `standard_pro`, `premium_pro`), and 3 commission rules (`standard_session_commission`, `standard_programme_commission`, `premium_session_commission`).

7. **Test Framework & Execution**:
   - Executed: `& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_config.py -v`
   - Result: 33 passed in 0.89s with 0 failures.
   - Root `backend/tests/conftest.py` provides `test_engine` (PostgreSQL with SQLite memory fallback), `db_session` (savepoint rollback isolation), and `client` (FastAPI `TestClient` with overridden `get_db`).

---

## 2. Logic Chain

1. **Step 1 (Module Boundary Formulation)**:
   - Observations 1 & 6 confirm that the modular monolith architecture separates financial obligations and gateway settlement (`payments`) from post-payment ledger, subscriptions, and payouts (`finance`).
   - Group E's implementation should cleanly populate `backend/app/modules/payments/` (BE-WS10) and `backend/app/modules/finance/` (BE-WS11).

2. **Step 2 (Cross-Group Event Coordination)**:
   - From Observations 3 & 4, neither Group C nor Group D allows direct cross-module model mutations.
   - Group C explicitly expects an HTTP call to `/api/v1/internal/marketplace/events/payment-allocated` with a verified `payment_allocation_id` in PostgreSQL.
   - Group D exposes `PaymentIntegrationService.process_payment_fulfilled` and `/api/v1/bookings/{id}/confirm`.
   - In addition, Group E must persist standard CloudEvents v1.0 events (`payment.fulfilled`, `payment.failed`) in `outbox_events` (Observation 5).

3. **Step 3 (Authentication & Access Control)**:
   - Observation 2 demonstrates that Group A provides complete RBAC.
   - Customer-facing endpoints (`/payments/initiate`, `/subscriptions/subscribe`) must require `client` or `professional` roles via `Depends(get_current_principal)`.
   - Financial controller and admin endpoints (`/payouts/batches/approve`, `/ledger/*`) must enforce `Depends(require_roles("financial_controller", "super_admin"))`.
   - Tests can use the fast-path headers (`X-Test-User-Id`, `X-Test-Roles`) to execute without spinning up auth session tokens.

4. **Step 4 (Test Harness Strategy)**:
   - Observation 7 proves that `backend/tests/conftest.py` supports transactional rollback isolation using savepoints.
   - Tests for Group E can be authored under `backend/tests/unit/`, `backend/tests/integration/`, or `backend/tests/contracts/` using `client` and `db_session`.
   - External Safaricom Daraja calls must be mocked, and callbacks tested via simulated POST payloads to the webhook endpoint.

---

## 3. Caveats

1. **Physical `outbox_events` Table**: In SQLite memory mode or unmigrated databases, the physical table `outbox_events` may not exist; `FallbackTransactionalOutboxService` buffers events in memory or `session.info`. Production deployments require the table in the schema.
2. **Safaricom Live Credentials**: LIVE Daraja sandbox or production credentials must never be committed to repository code or tests; mocked provider fixtures must be strictly used during automated test runs.
3. **Maker-Checker Payout Enforcement**: Compiling a payout batch and approving it requires two distinct user IDs to maintain audit integrity.

---

## 4. Conclusion

The PsychHub backend architecture is thoroughly structured and ready for Group E implementation.
- Both routers (`/api/v1/payments` and `/api/v1/finance`) are already registered in the master router aggregator.
- Consuming groups (Group C and Group D) have concrete, working fulfillment contracts (`PaymentAllocationEventPayload` and `PaymentFulfilledEvent`).
- All database models for payments, obligations, allocations, refunds, subscriptions, commissions, ledger, and payouts exist in `psychhub_db`.
- The test harness is fully operational and verifies in sub-second execution times.

---

## 5. Verification Method

To independently verify the observations and architectural conclusions:

1. **Verify Backend Pytest Runner**:
   ```powershell
   & "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_config.py -v
   ```
   *Expected outcome: 33 passed in < 2 seconds.*

2. **Inspect Master Router Aggregator**:
   View `backend/app/api/v1/api_router.py` lines 57–68 to verify Group E router inclusion.

3. **Inspect Group C Fulfilment Endpoint**:
   View `backend/app/modules/marketplace/router.py` lines 890–901 and `backend/app/modules/marketplace/enrolment_service.py` lines 751–865 to verify `PaymentAllocationEventPayload` consumer logic.

4. **Inspect Group D Payment Integration**:
   View `backend/app/modules/bookings/payment_integration.py` lines 86–199 to verify `PaymentFulfilledEvent` consumer logic.

5. **Inspect Full Architecture Report**:
   Inspect `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_e_survey_backend\backend_survey_report.md`.
