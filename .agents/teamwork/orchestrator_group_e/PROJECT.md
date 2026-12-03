# Project: PsychHub Phase 6 Group E — Payments, Subscriptions, Commissions, Ledger & Payouts

## Architecture Overview
Group E is responsible for the financial backbone of PsychHub. It defines the technical and business-rule-aware specifications for:
1. **BE-WS10 Payments & Transaction Processing**: Financial obligations, payment initiation, Safaricom M-Pesa integration (Daraja API, C2B, STK Push, B2C, B2B, status queries), callback verification, payment state management, idempotency, duplicate callback handling, payment allocation, fulfilment signals, refunds, failed and pending payments, reconciliation inputs, and audit records.
2. **BE-WS11 Subscriptions, Commissions & Payouts**: Professional subscription tiers, subscription lifecycle, billing periods, invoice synthesis (without modifying database schema), commission calculation, processing-fee treatment, double-entry balanced ledger integration (8 canonical accounts, immutable posted entries, zero-sum balancing), professional earnings, payout batches, payout status lifecycle, adjustments, refund accounting, and reconciliation.
3. **Cross-Group Contracts & Commercial Reconciliation**: Stable contracts with Groups A, B, C, D, F; reconciliation between Phase 3 commercial working proposals and Phase 5 database seeds; mapping to Phase 5 SQLAlchemy models and PostgreSQL constraints; financial invariants test matrix; unresolved decision register for PO/Finance sign-off; and acceptance criteria.

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Financial Obligations & Payment Initiation | Creation, validation, status lifecycle of obligations prior to payment; payer linking; amount validation | M1 | BE-WS10 §R1 |
| 2 | M-Pesa Integration Architecture | Safaricom Daraja API adapter architecture, OAuth 2.0 token caching, STK Push, C2B Paybill, B2C disbursements, B2B, Status Query | M1 | BE-WS10 §R1 |
| 3 | Callback Verification & Webhook Ingress | IP whitelisting (`196.201.214.0/24`), TLS 1.2+, payload signature/secret validation, sub-3000ms provider ACK | M1 | BE-WS10 §R1 |
| 4 | Payment State Management & Domain Separation | Decoupled state machine (`INITIATED`, `PENDING`, `SETTLED`, `FAILED`, `CANCELLED`, `EXPIRED`, `REFUNDED`); strict separation from booking/enrolment state | M1 | BE-WS10 §R1 |
| 5 | Idempotency & Duplicate Callback Protection | Multi-tier idempotency defense; `provider_events.idempotency_key` unique constraint; duplicate callback suppression; row-level locking | M1 | BE-WS10 §R1 |
| 6 | Payment Allocation & Fulfilment Signals | Splitting payment across obligations; issuing verified fulfilment events (`payment.fulfilled`); prohibition of browser redirect fulfilment | M1 | BE-WS10 §R1 |
| 7 | Refunds & Failure Handling | Partial/full refund state flow; refund ceiling enforcement (`refunded_amount <= settled_amount`); terminal failure notification | M1 | BE-WS10 §R1 |
| 8 | Professional Subscription Plans & Lifecycle | 3 seeded tiers (Basic KES 2,500, Standard KES 5,000, Premium KES 9,000); status lifecycle (`ACTIVE`, `GRACE_PERIOD`, `PAST_DUE`, `CANCELLED`, `EXPIRED`) | M2 | BE-WS11 §R2 |
| 9 | Billing Periods & Invoice Synthesis | Subscription renewal schedules, billing periods, synthesizing invoice documents from obligations/allocations without adding DB tables | M2 | BE-WS11 §R2 |
| 10 | Commission Calculation Engine | Tiered rules: Standard Sessions 10%, Programmes 15%, Premium Sessions 7%; parameterizable for PO/Finance approval | M2 | BE-WS11 §R2 |
| 11 | Processing-Fee Treatment & Net Earnings | Net earning formula `net = gross - comm - fee`; resolution of fee absorption between professional and platform (COA 5000) | M2 | BE-WS11 §R2 |
| 12 | Double-Entry General Ledger Integration | 8 canonical accounts (1000, 1100, 2000, 2100, 4000, 4100, 5000, 5100); zero-sum debit/credit balance trigger; posted immutability trigger | M2 | BE-WS11 §R2 |
| 13 | Professional Earnings & Payout Batches | Accumulation of earnings; minimum payout constraint (KES 1,000); payout batch generation; approval and execution lifecycle | M2 | BE-WS11 §R2 |
| 14 | Refund Accounting & Financial Adjustments | Reversal ledger entries; adjustment transactions; clawback and negative balance handling; audit trail | M2 | BE-WS11 §R2 |
| 15 | Daily & Monthly Financial Reconciliation | Three-way matching (Provider statement vs PsychHub Payment records vs General Ledger); discrepancy detection and resolution | M2 | BE-WS11 §R2 |
| 16 | Cross-Group API & Event Contracts | Stable contracts for Groups A, B, C, D, F defining schemas, envelopes, payloads, and error codes | M3 | Cross-Group §R3 |
| 17 | Database Entity Mapping to Phase 5 | 16 tables across `payments` and `finance`, column types, constraints, enums, triggers, and migrations | M3 | R4 Deliverable 13 |
| 18 | Financial Invariants & Test Matrix | Database and application invariants (zero-sum, non-negative, refund limits, payout min); unit & integration test matrix | M3 | R4 Deliverable 14 |
| 19 | Commercial Discrepancy Register | Catalog of 8 discrepancies between Phase 3 proposal and Phase 5 seeds (plans, commissions, fees, COA) | M3 | R4 Deliverable 15 |
| 20 | Unresolved Decision Register | 6 decision items (DEC-COMM-01 through 06) for Product Owner & Finance sign-off | M3 | R4 Deliverable 16 |
| 21 | Acceptance Criteria Matrix | Complete verification matrix mapping all requirements, deliverables, and controls to acceptance standards | M3 | R4 Deliverable 17 |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | BE-WS10 Payments & Transaction Processing | Deliverables 1, 3, 4, 5, 6 | Survey complete | PLANNED |
| M2 | BE-WS11 Subscriptions, Commissions, Ledger, Earnings & Payouts | Deliverables 2, 7, 8, 9, 10, 11 | Survey complete | PLANNED |
| M3 | Contracts, Discrepancies, Mappings & Invariants | Deliverables 12, 13, 14, 15, 16, 17 | Survey complete | PLANNED |
| M4 | Independent Review, Challenge, Forensic Audit & Financial QA | Quality Gate, Audit, QA Sign-Off | M1, M2, M3 | PLANNED |

## Interface Contracts
### Group A (Foundation) ↔ Group E (Payments/Finance)
- Database session: `AsyncSession` scoped to FastAPI request or worker job.
- RLS context: Financial tables do not use PostgreSQL RLS; application service must set RLS context via `set_transaction_rls_context` for cross-domain queries.
- Errors: Unified RFC 7807 problem details envelope (`title`, `status`, `detail`, `code`, `errors`).
- Domain Events: CloudEvents v1.0 compliant JSON schema (`id`, `source`, `type`, `time`, `data`, `datacontenttype`).
- Audit Events: Structured audit envelope (`actor_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `ip_address`, `timestamp`, `details`).

### Group B (Identity) ↔ Group E (Payments/Finance)
- Payer identity: `payer_user_id` mapped to `users.id` (UUID v4).
- Professional identity: `professional_profile_id` mapped to `professional_profiles.id` (UUID v4).
- Phone normalization: E.164 format normalized to Safaricom standard `2547XXXXXXXX` / `2541XXXXXXXX`.

### Group C (Programmes) ↔ Group E (Payments/Finance)
- Purchase obligation: Group C requests `POST /api/v1/payments/obligations` with `obligation_type='programme_purchase'`, `amount`, `currency='KES'`, `metadata={'programme_id': UUID, 'enrolment_id': UUID}`.
- Enrolment fulfilment: Group E publishes domain event `payment.fulfilled` when allocation settles; Group C consumes event and transitions enrolment to `ACTIVE`.
- Refund signal: Group C or Admin initiates refund; Group E validates refund ceiling, settles refund, publishes `payment.refunded`; Group C revokes enrolment.

### Group D (Bookings) ↔ Group E (Payments/Finance)
- Booking obligation: Group D requests obligation with `obligation_type='session_booking'`, `amount`, `metadata={'booking_id': UUID, 'session_time': ISO8601}` with 15-minute reservation TTL.
- Booking fulfilment: Group E publishes `payment.fulfilled`; Group D confirms booking and notifies professional.
- Cancellation refund: Group D applies cancellation policy (e.g., >24h notice 100% refund, <24h penalty); Group E executes approved refund or credit.

### Group F (Notifications/Admin) ↔ Group E (Payments/Finance)
- Payment events: Group F consumes `payment.fulfilled`, `payment.failed`, `payout.disbursed`, `payout.failed` to dispatch SMS/Email/In-App receipts.
- Clinical privacy: Financial notifications MUST NOT disclose clinical diagnoses, session notes, or therapy specializations in payment descriptions or SMS.
- Admin review: Group F administrative UI surfaces flagged transactions, failed webhooks, payout batches pending approval, and ledger reconciliation variances.

## Code Layout (Target Deliverables Directory)
All deliverables are placed in `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e\`:
- `be_ws10_detailed_engineering_specification.md` (Deliverable 1)
- `be_ws11_detailed_engineering_specification.md` (Deliverable 2)
- `payment_lifecycle_diagram.md` (Deliverable 3)
- `mpesa_integration_architecture.md` (Deliverable 4)
- `callback_verification_and_idempotency_design.md` (Deliverable 5)
- `financial_obligation_and_allocation_model.md` (Deliverable 6)
- `subscription_lifecycle_diagram.md` (Deliverable 7)
- `commission_calculation_specification.md` (Deliverable 8)
- `ledger_posting_architecture.md` (Deliverable 9)
- `professional_earnings_and_payout_lifecycle.md` (Deliverable 10)
- `reconciliation_architecture.md` (Deliverable 11)
- `api_and_event_contract_catalogue.md` (Deliverable 12)
- `database_entity_mapping_to_phase5.md` (Deliverable 13)
- `financial_invariants_and_test_matrix.md` (Deliverable 14)
- `commercial_discrepancy_register.md` (Deliverable 15)
- `unresolved_decision_register.md` (Deliverable 16)
- `acceptance_criteria.md` (Deliverable 17)

## Mandatory Financial Controls (Wave 1 Restrictions)
1. DO NOT implement live payment checkout code.
2. DO NOT modify database schema or Alembic migrations.
3. DO NOT select a card provider without approval.
4. DO NOT finalize tariffs, commissions, processing-fee allocation, refund policy, or payout policy without PO/Finance sign-off (parameterize instead).
5. NEVER invent payment success: fulfilment requires cryptographic or verified provider confirmation.
6. DO NOT expose provider secrets in specifications, logs, or error responses.
7. Double-entry ledger integration specifies zero-sum balancing per currency across debits and credits and enforces immutability for posted entries.
8. Fulfilment rules prohibit any fulfilment based solely on browser redirects.
