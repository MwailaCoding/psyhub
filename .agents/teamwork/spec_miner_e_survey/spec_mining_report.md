# PsychHub Phase 6 Group E: Comprehensive Specification Mining Report
**Finance, Payments, Subscriptions, Ledger, and Payouts**

**Document Identifier:** `PSYCHHUB-P6-GROUP-E-SPEC-MINING-REPORT-v1.0`  
**Mining Agent:** `spec_miner_e_survey`  
**Authoritative Input Source:** `docs/specifications/phase6/group_e/` (18 Specification Documents)  
**Governing Workstreams:** BE-WS10 (Payments & Transaction Processing) & BE-WS11 (Subscriptions, Commissions & Payouts)  
**Repository Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub`  
**Timestamp:** 2026-11-10T23:45:00Z  
**Compliance Standard:** 100% Extraction Completeness, Zero Implementation (Read-Only Specification Mining)

---

## 1. Executive Summary & Specification Document Manifest

This specification mining report delivers a comprehensive, systematic extraction of all requirements, domain models, constraints, database invariants, REST API contracts, CloudEvents event schemas, finite state machines, failure recovery protocols, commercial discrepancies, and acceptance criteria governing **Group E (Finance, Payments, Subscriptions, Ledger & Payouts)** for PsychHub Phase 6 Batch 1.

The authoritative technical baseline comprises **18 engineering specifications and architectural manifests** located in `docs/specifications/phase6/group_e/`. All 18 documents have been thoroughly inspected, cross-referenced with the standalone database package `psychhub_db` (Phase 5 migration baseline `031e6e8c762e_initial_schema.py` and seeds `run_seeds.py`), and forensic test suites under `database/tests/finance/`.

### Complete 18-Document Source Register

| # | Document File | Primary Focus & Domain Coverage | Size (Bytes) |
|---|---|---|---|
| 1 | `README.md` | Master Package Overview, Manifest, Cross-Group Integration Matrix, Wave 1 Compliance | 10,777 |
| 2 | `acceptance_criteria.md` | Acceptance Criteria, Mandatory Financial Controls (FC-01–09), QA Sign-Off Rubric | 8,056 |
| 3 | `api_and_event_contract_catalogue.md` | OpenAPI 3.1 REST Schemas, RFC 7807 Error Envelopes, CloudEvents v1.0, Clinical Privacy | 11,025 |
| 4 | `be_ws10_detailed_engineering_specification.md` | BE-WS10 Master Spec: Obligations, STK Push, C2B Paybill, Ingress Security, State Machine, Allocation, Refunds | 52,001 |
| 5 | `be_ws11_detailed_engineering_specification.md` | BE-WS11 Master Spec: Subscriptions, Commissions, Double-Entry Ledger, Payout Batches, Daily Recon | 22,358 |
| 6 | `callback_verification_and_idempotency_design.md` | Sub-3000ms SLA Webhook Ingress, 4-Tier Idempotency Defense, Pessimistic Locking, Provider Events | 13,152 |
| 7 | `commercial_discrepancy_register.md` | Forensic Reconciliation of Phase 3 Working Proposals vs Phase 5 Database Seeds (8 Discrepancies) | 8,062 |
| 8 | `commission_calculation_specification.md` | Platform Commission Rules (10% sessions, 15% programmes, 7% premium), Net Earning Math, Rounding | 8,359 |
| 9 | `database_entity_mapping_to_phase5.md` | Physical-to-Logical Mapping for all 16 Tables across `payments` and `finance`, Dynamic Invoices | 22,101 |
| 10 | `financial_invariants_and_test_matrix.md` | 10 Mandatory Financial Invariants (INV-01 to INV-10), QA Verification Test Matrix, Pytest Baseline | 9,554 |
| 11 | `financial_obligation_and_allocation_model.md` | Pre-Payment Liabilities, 1:1, 1:N, N:1 Allocation Topologies, Under/Overpayments, Reservation TTL | 11,624 |
| 12 | `ledger_posting_architecture.md` | 8 Canonical Accounts (COA), Zero-Sum Balance Trigger, Posted Immutability Trigger, 6 Journal Templates | 11,005 |
| 13 | `mpesa_integration_architecture.md` | Safaricom Daraja 2.0 REST API: STK Push, C2B Paybill, B2C Payouts, OAuth Cache, CIDR Filter | 15,499 |
| 14 | `payment_lifecycle_diagram.md` | Decoupled Payment FSM (`initiated`, `pending`, `completed`, `failed`, `cancelled`, `refunded`), Timeouts | 12,773 |
| 15 | `professional_earnings_and_payout_lifecycle.md` | Accruals, KES 1,000 Minimum Floor, Maker-Checker Dual Control, B2C Disbursement Lifecycle | 8,193 |
| 16 | `reconciliation_architecture.md` | Automated 3-Way Reconciliation (Gateway Statement vs Internal Store vs GL Account 1000), Resolution | 8,045 |
| 17 | `subscription_lifecycle_diagram.md` | Practitioner Subscriptions FSM (`active`, `past_due`, `cancelled`, `expired`), 7-Day Dunning, Proration | 8,004 |
| 18 | `unresolved_decision_register.md` | 6 Actionable Commercial Decision Packages (DEC-COMM-01 through DEC-COMM-06) for PO/CFO Sign-off | 7,655 |

---

## 2. Features Discovered

The table below enumerates all functional capabilities, integration adapters, state machines, financial controls, and background workers discovered across the Group E specification baseline.

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|---|---|---|---|---|---|---|
| 1 | Payment Processing | MSISDN Normalization | Strips non-digits, validates Kenyan telecom regex (`^(?:254\|\+254\|0)?([71][0-9]{8})$`), normalizes to 12-digit E.164 (`2547XXXXXXXX` or `2541XXXXXXXX`). | Raw phone string (e.g. `0712345678`, `+254712345678`) | Canonical 12-digit string | HTTP 422 Problem Details (`INVALID_PHONE_NUMBER_FORMAT`) | `mpesa_integration_architecture.md` §6, `be_ws10` §5.1 |
| 2 | Payment Processing | Payment Initiation (STK Push) | Dispatches Safaricom Lipa Na M-Pesa Online prompt to payer's mobile handset for PIN entry against an active obligation. | `obligation_id`, `provider_code`, `phone_number`, `amount`, `currency` | HTTP 202 Accepted with `payment_id`, `payment_reference`, `checkout_request_id`, instructions | HTTP 400 (Invalid phone/obligation), HTTP 502 (Provider communication failure) | `api_and_event_contract_catalogue.md` §3.1, `be_ws10` §5.2 |
| 3 | Payment Processing | Real-Time Payment Status Polling | Allows authenticated clients to poll the settlement status of an initiated payment. | `payment_id`, Bearer JWT | JSON data: `status`, `amount`, `currency`, `provider_code`, `receipt_number`, `settled_at` | HTTP 404 (Not Found), HTTP 403 (Unauthorized) | `api_and_event_contract_catalogue.md` §3.2 |
| 4 | Payment Processing | Active Polling Fallback (STK Query) | Background sweep worker sweeps payments in `pending` for >90 seconds and queries `/mpesa/stkpushquery/v1/query`. | Background cron trigger, `CheckoutRequestID` | Settles payment if ResultCode 0; fails payment if ResultCode 1037/2001 | Leaves pending if still processing (up to 5 min cap); logs telecom errors | `be_ws10` §12.2, `payment_lifecycle_diagram.md` §4.3 |
| 5 | Payment Processing | C2B Paybill URL Registration | Registers PsychHub's ValidationURL and ConfirmationURL with Safaricom Daraja C2B gateway. | `ShortCode`, `ResponseType`, `ConfirmationURL`, `ValidationURL` | Safaricom HTTP 200 registration ACK | Startup/Admin error logged if registration rejected | `mpesa_integration_architecture.md` §4.1 |
| 6 | Payment Processing | C2B Validation Webhook | Real-time query from Safaricom validating account number and amount before debiting user's Paybill transfer. Responds within 2,000ms. | `BusinessShortCode`, `BillRefNumber`, `TransAmount`, `MSISDN` | `{ResultCode: 0, ResultDesc: "Accepted"}` or rejection | Returns `{ResultCode: "C2B00011", ResultDesc: "Invalid Reference"}` to reject cash | `mpesa_integration_architecture.md` §4.2, `be_ws10` §5.3 |
| 7 | Payment Processing | C2B Confirmation Webhook | Asynchronous notification from Safaricom upon successful Paybill transfer. Records payment, allocates funds, posts ledger. | `TransID`, `BillRefNumber`, `TransAmount`, `MSISDN`, `TransTime` | Immediate HTTP 200 ACK `{ResultCode: 0, ResultDesc: "Success"}` | Replays detected via `uq_provider_events_idempotency_key` and bypassed | `mpesa_integration_architecture.md` §4.3, `be_ws10` §5.3 |
| 8 | Payment Processing | Safe Customer Refund Execution | Issues approved partial or full refund against settled allocation, subject to cumulative ceiling. Dispatches Safaricom Reversal or B2C. | `payment_id`, `payment_allocation_id`, `amount`, `currency`, `refund_type`, `reason` | HTTP 200 with `refund_id`, `refund_reference`, `status` | HTTP 422 (`REFUND_EXCEEDS_PAYMENT`), HTTP 403 (Maker-Checker required if >10k) | `api_and_event_contract_catalogue.md` §3.4, `be_ws10` §11 |
| 9 | Ingress Security | Network CIDR IP Whitelisting | Drops inbound webhook requests whose source IP is outside approved Safaricom production subnets (`196.201.214.0/24`, `196.201.213.114`). | Inbound HTTP request client IP | Allows request through to router | HTTP 403 Forbidden; logged in `security_events` | `callback_verification_and_idempotency_design.md` §5, `mpesa_integration_architecture.md` §2.1 |
| 10 | Ingress Security | Sub-3000ms SLA Two-Stage Ingress | Decouples fast raw payload persistence (<500ms) from heavy settlement/ledger computation to avoid gateway retry storms. | Raw webhook payload | HTTP 200 `{ResultCode: 0, ResultDesc: "Accepted"}` within 3,000ms | Payload parsing error stored in `error_details` with `status='failed'` | `callback_verification_and_idempotency_design.md` §2, `be_ws10` §7.4 |
| 11 | Ingress Security | Webhook Secret Signature Verification | Compares query secret (`?secret=...`) against `MPESA_WEBHOOK_SECRET` using constant-time `hmac.compare_digest`. | Inbound query parameter `secret` | Execution permitted | HTTP 401 Unauthorized (`INVALID_WEBHOOK_SIGNATURE`) | `be_ws10` §7.3 |
| 12 | Ingress Security | Provider Secrets Segregation | Secrets (consumer keys, passkeys, B2C initiator passwords) injected via vault/env vars; database stores opaque references only. | `configuration_ref` string | Decrypted credentials in ephemeral memory | Application aborts on missing vault secrets; zero secrets in DB | `mpesa_integration_architecture.md` §2.2, `acceptance_criteria.md` (FC-09) |
| 13 | Idempotency | Deterministic Idempotency Key Generation | Derives cryptographic SHA256 key from provider code, request identifiers, and transaction references prior to processing. | Provider code, `MerchantRequestID`, `CheckoutRequestID`, `ResultCode` | Deterministic 64-char hex string | Failure to parse mandatory fields marks event `failed` | `callback_verification_and_idempotency_design.md` §3.1 |
| 14 | Idempotency | Ingress Relational Unique Barrier | PostgreSQL unique constraint `uq_provider_events_idempotency_key` rejects identical callback insertions. | `provider_events(idempotency_key)` | Row inserted (new event) | `IntegrityError` caught; duplicate logged; HTTP 200 echo returned | `callback_verification_and_idempotency_design.md` §3.2, INV-07 |
| 15 | Idempotency | Row-Level Pessimistic Locking | Asynchronous settlement worker executes `SELECT ... FOR UPDATE` on `payments` and `financial_obligations` to serialize concurrent workers. | `payment_reference`, `obligation_id` | Exclusive row lock acquired | Concurrent threads queue; second thread observes `completed` and exits cleanly | `callback_verification_and_idempotency_design.md` §3.3, `be_ws10` §9.2 |
| 16 | Idempotency | Domain 1:1 Constraints & Ledger Uniqueness | Enforces single earning per allocation (`uq_professional_earnings_allocation_id`) and single journal per receipt (`uq_ledger_transactions_transaction_reference`). | Entity IDs, `MpesaReceiptNumber` | Unique record committed | SQL `IntegrityError` aborts duplicate credit attempts | `callback_verification_and_idempotency_design.md` §3.2, INV-08 |
| 17 | Financial Obligations | Pre-Payment Obligation Tracking | Tracks liabilities owed by debtor users for platform products before checkout, decoupling intent from payment attempts. | `debtor_user_id`, `obligation_type`, `target_type`, `target_id`, `amount_due`, `due_date` | `FinancialObligation` record (`status='pending'`, `amount_paid=0.00`) | Rejected if `amount_due <= 0` (`ck_obligation_positive_amount`) | `financial_obligation_and_allocation_model.md` §1–3 |
| 18 | Financial Obligations | Reservation TTL Expiry Daemon | Background sweep worker runs every 60s cancelling pending obligations whose `due_date` has elapsed (e.g. 15-min booking window). | Periodic cron trigger, `NOW()` | Pending expired obligations marked `status='cancelled'` | Does not cancel `paid` or `partially_paid` obligations | `financial_obligation_and_allocation_model.md` §5.3, `be_ws10` §4.4 |
| 19 | Allocation Engine | Standard 1:1 Payment Allocation | Maps a single payment cleanly to satisfy a single target obligation; marks obligation `paid` and triggers fulfilment. | `payment_id`, `obligation_id`, `amount` | `PaymentAllocation` row; obligation `status='paid'`; `payment.fulfilled` emitted | Rejected if allocation exceeds balance due | `financial_obligation_and_allocation_model.md` §4.1 |
| 20 | Allocation Engine | 1:N Split Basket Allocation | Allocates a single combined payment across multiple distinct obligations (e.g. course plus consultation sessions). | `payment_id`, list of `{obligation_id, allocated_amount}` | Multiple `PaymentAllocation` rows; obligations marked `paid` | Rejected if $\sum \text{allocated\_amount} > \text{payment.amount}$ | `financial_obligation_and_allocation_model.md` §4.2 |
| 21 | Allocation Engine | N:1 Partial Installment Allocation | Records partial payment against an obligation; updates `amount_paid` and marks `partially_paid`; withholds fulfilment until fully paid. | `payment_id`, `obligation_id`, partial amount | `PaymentAllocation` row; obligation `status='partially_paid'` | No `payment.fulfilled` emitted until final installment | `financial_obligation_and_allocation_model.md` §4.3 |
| 22 | Allocation Engine | Overpayment Credit Clearing | Handles excess payments (e.g. customer sends KES 3,500 for KES 3,000 obligation); allocates target and routes excess to client escrow credit. | Overpaid payment record, target obligation | Target marked `paid`; remainder credited to Account 2100 / wallet | Overpayment is never discarded; finance alert triggered | `financial_obligation_and_allocation_model.md` §5.2 |
| 23 | Allocation Engine | Stale / Expired Payment Arrival Handling | Catches payments arriving after reservation TTL expiry; completes payment, flags `unallocated_payment`, routes to clearing variance queue. | Callback on cancelled obligation | Payment `completed`; unallocated variance logged | Automated refund via B2C or slot restoration if vacant | `financial_obligation_and_allocation_model.md` §5.3 |
| 24 | Subscriptions | Tiered Subscription Provisioning | Provisions practitioner subscriptions across 3 tiers (`basic_pro` KES 2,500, `standard_pro` KES 5,000, `premium_pro` KES 9,000). | `professional_profile_id`, `plan_id`, payment settlement | `ProfessionalSubscription` (`status='active'`, `current_period_end = NOW() + 1mo`) | Rejected if `current_period_end <= current_period_start` | `be_ws11` §2.1, `subscription_lifecycle_diagram.md` §2 |
| 25 | Subscriptions | Automated Renewal Pre-Generation | Background worker generates renewal `FinancialObligation` 3 days prior to `current_period_end` with due date matching cycle end. | Cron trigger, subscriptions expiring in $\le 3$ days | `FinancialObligation(type='subscription_payment')` | Duplicate obligations suppressed by idempotency checks | `subscription_lifecycle_diagram.md` §4, `be_ws11` §2.3 |
| 26 | Subscriptions | Automated 7-Day Dunning Lifecycle | Manages failed renewal retries (Day 0 initial, Day 2 retry #1, Day 5 retry #2, Day 7 suspension/expiry) with practitioner alerts. | Failed renewal callback, cron triggers | Subscription enters `past_due`; transitions to `expired` on Day 7 | Directory listing de-indexed; booking calendars suspended | `subscription_lifecycle_diagram.md` §3–4 |
| 27 | Subscriptions | Mid-Cycle Prorated Plan Upgrade | Computes unused credit on current tier, calculates prorated charge for higher tier, issues immediate STK push, applies new tariff. | `professional_profile_id`, new `plan_id` | Prorated obligation created; upon settlement, `plan_id` updated | Rejected if downgrading mid-cycle (downgrades deferred to term end) | `subscription_lifecycle_diagram.md` §5 |
| 28 | Subscriptions | Dynamic Invoice Synthesis | Dynamically synthesizes compliant invoices/receipts joining obligations, payments, and allocations without a physical `invoices` table. | `obligation_id` | Rendered PDF/HTML invoice stream, cached in object storage | HTTP 404 if obligation not found | `database_entity_mapping_to_phase5.md` §3, `be_ws11` §2.4 |
| 29 | Commission Engine | Rule-Based Commission Calculation | Evaluates `commission_rules` to determine platform fee: 10% standard session, 15% programme, 7% premium session. | Target type, gross amount, practitioner subscription tier | Quantized Decimal commission amount | Net earning $< 0` aborts with `ERR_COMMISSION_EXCEEDS_GROSS` | `commission_calculation_specification.md` §2–4 |
| 30 | Commission Engine | Decimal Precision & Half-Up Rounding | Enforces `decimal.Decimal` arithmetic with `ROUND_HALF_UP` to 2 decimal places. Floating-point arithmetic strictly forbidden. | Fixed-point numeric amounts | Exact two-decimal currency figures | Binary float inputs rejected by type validators | `commission_calculation_specification.md` §3.3 |
| 31 | Commission Engine | Gateway Fee Treatment Parameterization | Parameterizes fee absorption: Platform absorbs fee (`processing_fee=0.00`, booked to Account 5000) or deducts from professional. | Operational flag `PLATFORM_ABSORBS_GATEWAY_FEES` | `professional_earnings` record with consistent net calculation | Net check constraint `net = gross - comm - fee` strictly enforced | `commission_calculation_specification.md` §4, `be_ws11` §3.2 |
| 32 | General Ledger | Double-Entry Balancing Enforcement | PostgreSQL trigger `trg_ledger_transaction_balance` validates that posted transactions have $\ge 2$ entries and $\sum \text{Debits} = \sum \text{Credits}$. | `UPDATE ledger_transactions SET is_posted = True` | Transaction successfully posted (`posted_at` recorded) | SQL exception aborts transaction if unbalanced | `ledger_posting_architecture.md` §1–3, INV-01 |
| 33 | General Ledger | Posted Entry Immutability Enforcement | PostgreSQL trigger `trg_ledger_entry_immutable` blocks any `UPDATE` or `DELETE` on entries belonging to a posted transaction. | DML statement on `ledger_entries` | Modification accepted only if `is_posted = False` | SQL exception: `Cannot update or delete ledger entry belonging to posted transaction` | `ledger_posting_architecture.md` §3, INV-02 |
| 34 | General Ledger | Canonical Chart of Accounts (COA) | Manages 8 standard accounts (1000 Cash, 1100 AR, 2000 AP Profs, 2100 Escrow, 4000 Comm Rev, 4100 Sub Rev, 5000 Fees, 5100 Refunds). | Account codes, debit/credit entries | Balanced general ledger state | Unknown account codes rejected by foreign key constraint | `ledger_posting_architecture.md` §2 |
| 35 | General Ledger | Canonical Accounting Journal Templates | Automates standard journals: (1) Escrow deposit, (2) Service delivery recognition, (3) Sub revenue, (4) Payout disbursement, (5) Refund reversal. | Business event triggers and amounts | Inserted balanced draft transaction; posted atomically | Incomplete journal legs cause trigger rollback | `ledger_posting_architecture.md` §4 |
| 36 | General Ledger | Full Accounting Reversal Workflow | Reverses voided transactions by generating offsetting entries with flipped polarities and linking `voided_by_transaction_id`. | Original `transaction_id`, reversal reason | New posted reversal transaction; original marked `voided_at` | Cannot modify original posted rows directly | `ledger_posting_architecture.md` §5 |
| 37 | Professional Earnings | Earning Accrual on Payment Allocation | Automatically creates `professional_earnings` record upon payment allocation (`status='accrued'`); linked 1:1 via unique constraint. | `allocation_id`, gross amount, commission rate | Earning record created with `net_earning = gross - comm - fee` | Mathematical drift rejected by database check constraint | `professional_earnings_and_payout_lifecycle.md` §2 |
| 38 | Professional Earnings | Delivery Unlock to Available Balance | Unlocks accrued earnings to `status='available'` when Group D confirms consultation delivery or Group C confirms enrolment access. | Service delivery confirmation event | Earning `status='available'` | If booking cancelled pre-delivery, earning transitions to `reversed` | `professional_earnings_and_payout_lifecycle.md` §2 |
| 39 | Payout Engine | Payout Batch Aggregation (Maker) | Aggregates available earnings by professional; enforces KES 1,000 minimum threshold; creates draft batch (`status='scheduled'`). | `cutoff_date`, currency (`'KES'`) | `Payout` record and `PayoutItem` line items; earnings set to `in_payout` | Check constraint `ck_payout_minimum_amount` rejects batch $< 1000.00$ | `professional_earnings_and_payout_lifecycle.md` §3–4 |
| 40 | Payout Engine | Maker-Checker Batch Authorization | Mandates dual authorization: Finance Controller (Checker) must approve batch; checker cannot be the same user who compiled it. | `payout_id`, checker JWT token | Payout transitions to `processing`; dispatched to Daraja B2C | HTTP 403 Forbidden if `checker_id == maker_id` | `professional_earnings_and_payout_lifecycle.md` §4, `api_and_event_contract_catalogue.md` §3.6 |
| 41 | Payout Engine | Safaricom B2C Disbursement Dispatch | Dispatches authenticated B2C `BusinessPayment` requests to Safaricom Daraja using RSA-2048 encrypted initiator credentials. | Practitioner MSISDN, batch amount, shortcode | Daraja synchronous acceptance (`ConversationID`) | Provider error transitions batch to `failed`; earnings reverted to `available` | `mpesa_integration_architecture.md` §5.1 |
| 42 | Payout Engine | B2C Result Webhook Handling | Asynchronous settlement of B2C payouts; on ResultCode 0, updates payout `completed`, earnings `paid_out`, posts GL Dr 2000 Cr 1000. | `ResultCode`, `TransactionID`, `ConversationID` | Payout `completed`, SMS notification sent to practitioner | ResultCode != 0 fails payout, reverts earnings, alerts finance | `mpesa_integration_architecture.md` §5.2 |
| 43 | Payout Engine | Anti-Fraud Profile Cooling-Off Hold | Imposes 48-hour automated payout hold (`payout_hold = True`) if a practitioner updates their registered payout phone number or bank details. | Profile update event from Group B | Payouts blocked for 48 hours pending manual verification | Prevents automated liquidation during SIM-swap hijacking | `professional_earnings_and_payout_lifecycle.md` §5.3 |
| 44 | Payout Engine | Compensating Debt Obligation Recovery | Intercepts future earnings to recover funds if a post-payout clinical dispute results in a patient refund for already-disbursed funds. | Dispute refund event, debtor practitioner profile | `FinancialObligation(type='refund_clawback')` created | Offsets against subsequent payout batches before net disbursement | `professional_earnings_and_payout_lifecycle.md` §6 |
| 45 | Reconciliation | Daily Three-Way Automated Reconciliation | Executes nightly matching at 01:00 EAT across: (A) Safaricom statement, (B) PsychHub `payments`/`payouts`, (C) GL Account 1000. | Start and end timestamps of previous 24h cycle | `ReconciliationRecord` (`status='balanced'` or `'discrepancy_found'`) | Discrepancies $\ge \text{KES } 100$ flag P1 alert to finance | `reconciliation_architecture.md` §2–5 |
| 46 | Reconciliation | Variance Taxonomy & Auto-Healing | Identifies discrepancy categories (missing callback, timing boundary, chargeback, rounding, fraud); triggers automated repair. | Discrepancy details | Auto-healing completes stalled payments; adjustments balance roundings | Fraud or unexplained credits parked in Account 2100 suspense sub-ledger | `reconciliation_architecture.md` §4 |
| 47 | Reconciliation | Electronic Reconciliation Sign-Off | Provides formal audit workflow for Finance Manager to review reconciliation records and sign off variances. | `reconciliation_id`, corrective journal notes, manager JWT | `ReconciliationRecord.status = 'resolved'` | Records retained immutably for 7 years per regulatory standards | `reconciliation_architecture.md` §6 |
| 48 | Domain Events | CloudEvents Domain Publication | Publishes versioned, schema-validated CloudEvents v1.0 messages (`payment.fulfilled`, `payment.failed`, `payout.disbursed`, etc.). | Internal state transitions | JSON event dispatched to message broker / transactional outbox | Consumer crashes do not affect payment settlement state | `api_and_event_contract_catalogue.md` §4 |
| 49 | Clinical Privacy | Sensitive Clinical Data Redaction | Redacts session notes, clinical diagnoses (DSM-5/ICD-11), and psychotherapy categories from payment narratives, receipts, and logs. | Billing line item inputs | Sanitized generalized descriptions (e.g. "Psychological Consultation - 50 Min") | Direct exposure of clinical diagnoses strictly prohibited | `api_and_event_contract_catalogue.md` §5, `be_ws10` §13.2 |
| 50 | Invariant Defense | Anti-Redirect Entitlement Lock | Strict architectural rule rejecting any client-side claim of payment success without cryptographically verified provider evidence. | Client browser redirect or return URL parameters | Visual polling screen only; backend entitlement strictly blocked | Client attempts to force entitlement return HTTP 403 / 422 | `acceptance_criteria.md` (FC-01), INV-10 |

---

## 3. Edge Cases & Defensive Invariants

The table below catalogs the forensic edge cases, boundary anomalies, failure conditions, and observable system behaviors discovered across the Group E specifications and Phase 5 integration tests.

| # | Feature | Input / Trigger Condition | Observed & Enforced Behavior | Discovered Via |
|---|---|---|---|---|
| 1 | Idempotent Ingress | Duplicate provider webhook arriving within 1 ms (concurrent race condition). | First thread inserts `provider_events` and locks payment row; second thread hits `uq_provider_events_idempotency_key` unique constraint, catches error, and returns cached HTTP 200 echo. Exactly one allocation and one ledger entry created. | `financial_invariants_and_test_matrix.md` §2.2 (PAY-01), `callback_verification_and_idempotency_design.md` §3 |
| 2 | Anti-Fraud Gate | Client invokes confirmation endpoint with spoofed return URL (`?status=success`). | Endpoint rejects client-side state mutation with HTTP 403/422. Payment remains in `pending` awaiting authentic provider evidence. No entitlement granted. | `financial_invariants_and_test_matrix.md` §2.2 (PAY-02), FC-01, INV-10 |
| 3 | General Ledger | Attempt to post an unbalanced transaction ($\sum \text{Debits} = 3000$, $\sum \text{Credits} = 2500$). | PostgreSQL trigger `trg_ledger_transaction_balance` raises exception: `Ledger transaction does not balance: total debits (3000.00) <> total credits (2500.00)`. Transaction aborts and rolls back completely. | `financial_invariants_and_test_matrix.md` §2.1 (GL-01), `ledger_posting_architecture.md` §3, INV-01 |
| 4 | General Ledger | Attempt to post a transaction with only 1 entry line item. | PostgreSQL trigger `trg_ledger_transaction_balance` raises exception: `Posted ledger transaction must have at least 2 entries (found 1)`. Posting fails. | `financial_invariants_and_test_matrix.md` §2.1 (GL-02) |
| 5 | General Ledger | Attempt to execute `UPDATE` or `DELETE` on a ledger entry belonging to a posted transaction (`is_posted = True`). | PostgreSQL trigger `trg_ledger_entry_immutable` raises exception: `Cannot update or delete ledger entry belonging to posted transaction`. Zero rows modified or deleted. | `financial_invariants_and_test_matrix.md` §2.1 (GL-03), `ledger_posting_architecture.md` §3, INV-02 |
| 6 | General Ledger | Multi-currency transaction where total Debits equal total Credits across different currencies (e.g. Dr 100 USD vs Cr 13,000 KES). | Rejected. Ledger invariant requires zero-sum balance *independently per currency code*. Cross-currency entries without currency clearing accounts fail balance assertion. | `tests/finance/test_ledger_balancing.py`:111–138, `ledger_posting_architecture.md` §6 |
| 7 | Commission Engine | Earning record inserted with mathematical drift ($\text{gross}=3000, \text{comm}=300, \text{fee}=0, \text{net}=2600 \ne 2700$). | PostgreSQL check constraint `ck_professional_earnings_ck_earning_net_calculation` raises check violation. Row insertion rejected at the database engine level. | `financial_invariants_and_test_matrix.md` §2.3 (EARN-01), INV-05 |
| 8 | Payout Batching | Payout batch compiled totaling KES 999.50 (below minimum threshold). | PostgreSQL check constraint `ck_payouts_ck_payout_minimum_amount` raises exception: `Check violation: total_amount >= 1000.00`. Batch creation rejected. Balance rolls over to subsequent cycle. | `financial_invariants_and_test_matrix.md` §2.3 (PAYOUT-01), INV-04 |
| 9 | Payout Batching | Attempt to include an earning record in Batch B when already assigned to Batch A. | PostgreSQL unique constraint `uq_payout_items_earning_id` raises duplicate key violation. Transaction rolls back; double-disbursement is physically impossible. | `financial_invariants_and_test_matrix.md` §2.3 (PAYOUT-02), INV-09 |
| 10 | Refund Processing | Cumulative refunds against an allocation exceed allocated payment (Refund KES 1,500 after KES 1,500 already refunded on KES 2,500 payment). | Service layer detects $\sum \text{Refunds} + \text{New} > \text{Allocated}$; request aborted with HTTP 422 Problem Details (`REFUND_EXCEEDS_PAYMENT`). Zero database mutations. | `financial_invariants_and_test_matrix.md` §2.4 (REF-01), INV-06 |
| 11 | Obligation Handling | Client executes Paybill transfer for less than `amount_due` (e.g. sends KES 1,800 for KES 2,000 obligation). | Allocation recorded for KES 1,800. Obligation transitions to `partially_paid`. `payment.fulfilled` event is **withheld**. Slot reservation grace period starts (30m) before release if unpaid. | `financial_obligation_and_allocation_model.md` §5.1, `be_ws10` §10.1 |
| 12 | Obligation Handling | Client executes Paybill transfer for more than `amount_due` (e.g. sends KES 3,500 for KES 3,000 obligation). | Target obligation allocated KES 3,000 and marked `paid`; entitlement emitted. Remaining KES 500 credited to Account 2100 (Customer Escrow / Wallet Credit) with admin alert and SMS receipt. | `financial_obligation_and_allocation_model.md` §5.2 |
| 13 | Obligation Handling | Payment callback arrives for an obligation that expired and transitioned to `cancelled` due to TTL. | Payment marked `completed` (funds were legitimately received). Allocation to cancelled obligation is blocked. Payment flagged `unallocated_payment`; automated B2C refund or slot restoration triggered. | `financial_obligation_and_allocation_model.md` §5.3 |
| 14 | Telecom Interruption | Safaricom webhook drops or is delayed beyond 90 seconds. | Background polling worker detects payment in `pending` for >90s; queries `/mpesa/stkpushquery/v1/query`. If ResultCode 0, settles payment identical to webhook; if ResultCode 1037, marks `failed`. | `be_ws10` §12.2, `payment_lifecycle_diagram.md` §4.3 |
| 15 | Handset Cancellation | User presses "Cancel" on Safaricom STK Push handset prompt. | Daraja returns callback with `ResultCode: 1032`. Payment status transitions to `cancelled` (`failure_reason = 'USER_CANCELLED_ON_HANDSET'`). Obligation unlocked for user retry. | `payment_lifecycle_diagram.md` §3, `mpesa_integration_architecture.md` §3.3 |
| 16 | Payout Governance | Finance Analyst who compiled a payout batch attempts to approve and disburse it. | Maker-Checker assertion checks `checker_user_id != maker_user_id`. Request aborted with HTTP 403 Forbidden (`DUAL_AUTHORIZATION_REQUIRED`). | `professional_earnings_and_payout_lifecycle.md` §4, `api_and_event_contract_catalogue.md` §3.6 |
| 17 | Account Security | Professional updates their payout M-Pesa phone number or bank details. | Profile cooling-off rule activates: automated payouts frozen for 48 hours (`payout_hold = True`). Security verification required by Group B/F to defeat SIM-swap fraud. | `professional_earnings_and_payout_lifecycle.md` §5.3 |
| 18 | Post-Payout Dispute | Patient dispute granted for a session whose earnings were already disbursed (`paid_out`) to the therapist. | Earning cannot be reversed from `paid_out`. System generates a `FinancialObligation(type='refund_clawback')` against therapist profile; intercepts future earnings in subsequent payout batches. | `professional_earnings_and_payout_lifecycle.md` §6 |
| 19 | Phone Normalization | Payer enters phone number formatted as `0712-345-678` or `+254 712 345 678`. | Regex strips formatting, verifies valid Kenyan prefix (Safaricom 7XX or 1XX), and outputs canonical `254712345678`. Numbers with invalid digits or non-Kenyan codes rejected before provider dispatch. | `mpesa_integration_architecture.md` §6, `be_ws10` §5.1 |
| 20 | Reconciliation | Discrepancy $|\Delta| \le \text{KES } 0.05$ detected between daily gateway total and internal total. | Classified as immaterial rounding variance. Auto-adjusted by booking difference to Account `5100 Refunds & Adjustments Expense`. Record marked `balanced`. | `reconciliation_architecture.md` §4 (Category 4) |

---

## 4. Domain Architecture & Relational Entity Catalogue

The Phase 5 database package (`psychhub_db.models.payments` and `psychhub_db.models.finance`) establishes **16 authoritative tables** governed by PostgreSQL triggers, check constraints, foreign keys, and indexes. All 16 tables are catalogued below:

### 4.1 Payments Domain Entities (`psychhub_db.models.payments`)

1. **`payment_providers` (`PaymentProvider`)**
   - **Primary Key:** `id` (`UUID`)
   - **Columns:** `code` (`String(32)`, Unique), `name` (`String(128)`), `provider_type` (`String(32)`), `configuration_ref` (`String(256)`), `is_active` (`Boolean`), `created_at` (`DateTime(tz=True)`).
   - **Constraints:** `ck_payment_providers_ck_provider_type` (`provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`), `uq_payment_providers_code`.
   - **Security Invariant:** Opaque vault references only in `configuration_ref`; zero raw secrets stored in database.

2. **`payments` (`Payment`)**
   - **Primary Key:** `id` (`UUID`)
   - **Foreign Keys:** `provider_id` $\rightarrow$ `payment_providers.id` (RESTRICT), `payer_user_id` $\rightarrow$ `users.id` (RESTRICT).
   - **Columns:** `payment_reference` (`String(64)`, Unique), `amount` (`Numeric(12, 2)`), `currency` (`String(3)`), `payment_purpose` (`String(32)`), `status` (`String(32)`), `failure_reason` (`Text`), `created_at`, `updated_at`.
   - **Constraints:** `ck_payments_ck_payment_positive_amount` (`amount > 0`), `ck_payments_ck_payment_status` (`status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`), `ck_payments_ck_payment_purpose` (`payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`), `uq_payments_payment_reference`.
   - **Indexes:** `ix_payments_payer_status (payer_user_id, status)`, `ix_payments_created_at`.

3. **`provider_events` (`ProviderEvent`)**
   - **Primary Key:** `id` (`UUID`)
   - **Foreign Keys:** `provider_id` $\rightarrow$ `payment_providers.id` (RESTRICT).
   - **Columns:** `event_id` (`String(128)`), `idempotency_key` (`String(128)`, Unique), `event_type` (`String(64)`), `payload` (`Text`), `processing_status` (`String(32)`), `error_details` (`Text`), `processed_at`, `created_at`.
   - **Constraints:** `ck_provider_events_ck_provider_event_status` (`processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`), `uq_provider_events_idempotency_key`.

4. **`financial_obligations` (`FinancialObligation`)**
   - **Primary Key:** `id` (`UUID`)
   - **Foreign Keys:** `debtor_user_id` $\rightarrow$ `users.id` (RESTRICT).
   - **Columns:** `obligation_type` (`String(32)`), `target_type` (`String(32)`), `target_id` (`UUID`), `amount_due` (`Numeric(12, 2)`), `amount_paid` (`Numeric(12, 2)`), `currency` (`String(3)`), `status` (`String(32)`), `due_date` (`DateTime(tz=True)`), `created_at`, `updated_at`.
   - **Constraints:** `ck_financial_obligations_ck_obligation_positive_amount` (`amount_due > 0`), `ck_financial_obligations_ck_obligation_paid_non_negative` (`amount_paid >= 0`), `ck_financial_obligations_ck_obligation_status` (`status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`).
   - **Indexes:** `ix_obligations_debtor_status (debtor_user_id, status)`.

5. **`payment_allocations` (`PaymentAllocation`)**
   - **Primary Key:** `id` (`UUID`)
   - **Foreign Keys:** `payment_id` $\rightarrow$ `payments.id` (RESTRICT), `obligation_id` $\rightarrow$ `financial_obligations.id` (RESTRICT).
   - **Columns:** `allocated_amount` (`Numeric(12, 2)`), `currency` (`String(3)`), `allocated_at` (`DateTime(tz=True)`).
   - **Constraints:** `ck_payment_allocations_ck_alloc_positive_amount` (`allocated_amount > 0`).

6. **`refunds` (`Refund`)**
   - **Primary Key:** `id` (`UUID`)
   - **Foreign Keys:** `payment_id` $\rightarrow$ `payments.id` (RESTRICT), `payment_allocation_id` $\rightarrow$ `payment_allocations.id` (RESTRICT), `requested_by_user_id` $\rightarrow$ `users.id` (RESTRICT), `approved_by_user_id` $\rightarrow$ `users.id` (Nullable, RESTRICT).
   - **Columns:** `refund_reference` (`String(64)`, Unique), `amount` (`Numeric(12, 2)`), `currency` (`String(3)`), `refund_type` (`String(16)`), `status` (`String(32)`), `reason` (`Text`), `provider_refund_reference` (`String(128)`), `created_at`, `processed_at`.
   - **Constraints:** `ck_refunds_ck_refund_positive_amount` (`amount > 0`), `ck_refunds_ck_refund_type` (`refund_type IN ('full', 'partial')`), `ck_refunds_ck_refund_status` (`status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`), `uq_refunds_refund_reference`.

7. **`subscription_plans` (`SubscriptionPlan`)**
   - **Primary Key:** `id` (`UUID`)
   - **Columns:** `plan_code` (`String(32)`, Unique), `name` (`String(128)`), `description` (`Text`), `billing_interval` (`String(16)`), `price` (`Numeric(12, 2)`), `currency` (`String(3)`), `features` (`Text`), `is_active` (`Boolean`), `created_at`.
   - **Constraints:** `ck_subscription_plans_ck_plan_non_negative_price` (`price >= 0`), `ck_subscription_plans_ck_plan_billing_interval` (`billing_interval IN ('monthly', 'quarterly', 'annual')`), `uq_subscription_plans_plan_code`.

8. **`professional_subscriptions` (`ProfessionalSubscription`)**
   - **Primary Key:** `id` (`UUID`)
   - **Foreign Keys:** `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT), `plan_id` $\rightarrow$ `subscription_plans.id` (RESTRICT).
   - **Columns:** `status` (`String(32)`), `current_period_start`, `current_period_end`, `cancel_at_period_end` (`Boolean`), `cancelled_at`, `created_at`, `updated_at`.
   - **Constraints:** `ck_professional_subscriptions_ck_subscription_status` (`status IN ('active', 'past_due', 'cancelled', 'expired')`), `ck_professional_subscriptions_ck_subscription_period_order` (`current_period_end > current_period_start`).
   - **Indexes:** `ix_prof_subscriptions_profile_status (professional_profile_id, status)`.

9. **`commission_rules` (`CommissionRule`)**
   - **Primary Key:** `id` (`UUID`)
   - **Columns:** `rule_name` (`String(128)`), `target_type` (`String(32)`), `percentage_rate` (`Numeric(5, 2)`), `fixed_fee` (`Numeric(12, 2)`), `currency` (`String(3)`), `effective_from`, `effective_to`, `is_active` (`Boolean`), `created_at`.
   - **Constraints:** `ck_commission_rules_ck_comm_rate_range` (`percentage_rate >= 0 AND percentage_rate <= 100`), `ck_commission_rules_ck_comm_fixed_fee_non_negative` (`fixed_fee >= 0`), `ck_commission_rules_ck_comm_target_type` (`target_type IN ('session', 'programme')`).

10. **`professional_earnings` (`ProfessionalEarning`)**
    - **Primary Key:** `id` (`UUID`)
    - **Foreign Keys:** `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT), `allocation_id` $\rightarrow$ `payment_allocations.id` (UNIQUE, RESTRICT), `commission_rule_id` $\rightarrow$ `commission_rules.id` (Nullable, RESTRICT).
    - **Columns:** `source_type` (`String(32)`), `source_id` (`UUID`), `gross_amount` (`Numeric(12, 2)`), `platform_commission` (`Numeric(12, 2)`), `processing_fee` (`Numeric(12, 2)`), `net_earning` (`Numeric(12, 2)`), `currency` (`String(3)`), `status` (`String(32)`), `created_at`.
    - **Constraints:** `ck_professional_earnings_ck_earning_positive_gross` (`gross_amount > 0`), `ck_professional_earnings_ck_earning_commission_non_negative` (`platform_commission >= 0`), `ck_professional_earnings_ck_earning_fee_non_negative` (`processing_fee >= 0`), `ck_professional_earnings_ck_earning_net_calculation` (`net_earning = gross_amount - platform_commission - processing_fee`), `ck_professional_earnings_ck_earning_status` (`status IN ('accrued', 'available', 'paid_out', 'reversed')`), `ck_professional_earnings_ck_earning_source_type` (`source_type IN ('session', 'programme')`), `uq_professional_earnings_allocation_id`.

### 4.2 Financial Ledger Domain Entities (`psychhub_db.models.finance`)

11. **`ledger_accounts` (`LedgerAccount`)**
    - **Primary Key:** `id` (`UUID`)
    - **Columns:** `account_code` (`String(64)`, Unique), `account_name` (`String(128)`), `account_type` (`String(32)`), `normal_balance` (`String(16)`), `currency` (`String(3)`), `parent_account_id` (FK to `ledger_accounts.id`, Nullable), `is_active` (`Boolean`), `created_at`.
    - **Constraints:** `ck_ledger_accounts_ck_ledger_account_type` (`account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')`), `ck_ledger_accounts_ck_ledger_normal_balance` (`normal_balance IN ('debit', 'credit')`), `uq_ledger_accounts_account_code`.

12. **`ledger_transactions` (`LedgerTransaction`)**
    - **Primary Key:** `id` (`UUID`)
    - **Columns:** `transaction_reference` (`String(64)`, Unique), `transaction_type` (`String(32)`), `description` (`Text`), `source_document_type` (`String(64)`), `source_document_id` (`UUID`), `is_posted` (`Boolean`), `posted_at`, `voided_at`, `voided_by_transaction_id` (FK to `ledger_transactions.id`, Nullable), `created_at`.
    - **Constraints:** `ck_ledger_transactions_ck_ledger_txn_type` (`transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')`), `uq_ledger_transactions_transaction_reference`.
    - **PostgreSQL Trigger:** `trg_ledger_transaction_balance` (BEFORE UPDATE) enforces $\text{COUNT} \ge 2$ and $\sum \text{Debits} = \sum \text{Credits}$.

13. **`ledger_entries` (`LedgerEntry`)**
    - **Primary Key:** `id` (`UUID`)
    - **Foreign Keys:** `transaction_id` $\rightarrow$ `ledger_transactions.id` (RESTRICT), `account_id` $\rightarrow$ `ledger_accounts.id` (RESTRICT).
    - **Columns:** `entry_type` (`String(16)`), `amount` (`Numeric(12, 2)`), `currency` (`String(3)`), `description` (`Text`), `sequence_order` (`Integer`), `created_at`.
    - **Constraints:** `ck_ledger_entries_ck_entry_positive_amount` (`amount > 0`), `ck_ledger_entries_ck_entry_type` (`entry_type IN ('debit', 'credit')`).
    - **PostgreSQL Trigger:** `trg_ledger_entry_immutable` (BEFORE UPDATE OR DELETE) blocks mutation/deletion if parent transaction `is_posted = True`.

14. **`payouts` (`Payout`)**
    - **Primary Key:** `id` (`UUID`)
    - **Foreign Keys:** `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT).
    - **Columns:** `payout_reference` (`String(64)`, Unique), `total_amount` (`Numeric(12, 2)`), `currency` (`String(3)`), `payout_provider` (`String(32)`), `provider_payout_reference` (`String(128)`), `status` (`String(32)`), `failure_reason` (`Text`), `initiated_at`, `completed_at`, `created_at`.
    - **Constraints:** `ck_payouts_ck_payout_minimum_amount` (`total_amount >= 1000.00`), `ck_payouts_ck_payout_status` (`status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')`), `uq_payouts_payout_reference`.

15. **`payout_items` (`PayoutItem`)**
    - **Primary Key:** `id` (`UUID`)
    - **Foreign Keys:** `payout_id` $\rightarrow$ `payouts.id` (CASCADE), `earning_id` $\rightarrow$ `professional_earnings.id` (UNIQUE, RESTRICT).
    - **Columns:** `amount` (`Numeric(12, 2)`), `currency` (`String(3)`).
    - **Constraints:** `ck_payout_items_ck_payout_item_positive_amount` (`amount > 0`), `uq_payout_items_earning_id`.

16. **`reconciliation_records` (`ReconciliationRecord`)**
    - **Primary Key:** `id` (`UUID`)
    - **Foreign Keys:** `performed_by_user_id` $\rightarrow$ `users.id` (RESTRICT).
    - **Columns:** `reconciliation_reference` (`String(64)`, Unique), `reconciliation_type` (`String(32)`), `period_start`, `period_end`, `currency` (`String(3)`), `expected_total` (`Numeric(12, 2)`), `actual_total` (`Numeric(12, 2)`), `discrepancy` (`Numeric(12, 2)`), `status` (`String(32)`), `notes` (`Text`), `created_at`.
    - **Constraints:** `ck_reconciliation_records_ck_recon_period_order` (`period_end > period_start`), `ck_reconciliation_records_ck_recon_status` (`status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')`), `uq_reconciliation_records_reconciliation_reference`.

---

## 5. Ten Mandatory Financial Invariants (INV-01 through INV-10)

The table below details the formal mathematical invariants governing Group E:

| Invariant Code | Invariant Name | Mathematical Formulation | Enforcement Point | System Consequence on Violation |
|---|---|---|---|---|
| **INV-01** | `ZERO_SUM_LEDGER` | $\sum_{e \in T} \text{Debits} - \sum_{e \in T} \text{Credits} = 0.00 \land |T| \ge 2$ | Trigger: `trg_ledger_transaction_balance` | SQL exception; transaction aborts; zero unbalanced postings allowed. |
| **INV-02** | `POSTED_IMMUTABLE` | $\forall e \in \text{entries}: T(e).\text{is\_posted} = \text{True} \implies \Delta e = \emptyset$ | Trigger: `trg_ledger_entry_immutable` | SQL exception; DML rejected. Reversals must use new offsetting transactions. |
| **INV-03** | `NON_NEGATIVE_MONEY` | $\text{amount} > 0 \land \text{amount\_due} > 0 \land \text{amount\_paid} \ge 0$ | Constraints: `ck_*_positive_*` | SQL check violation; negative amounts rejected at the row level. |
| **INV-04** | `PAYOUT_MINIMUM_FLOOR`| $\text{payouts.total\_amount} \ge 1000.00$ | Constraint: `ck_payout_minimum_amount` | SQL check violation; payout batch cannot be generated or scheduled. |
| **INV-05** | `NET_EARNING_MATH` | $\text{net\_earning} = \text{gross} - \text{commission} - \text{fee} \land \text{net} \ge 0$ | Constraint: `ck_earning_net_calculation` | SQL check violation; mathematical drift or unallocated fee rejected. |
| **INV-06** | `REFUND_CEILING` | $\sum \text{Refunds} \le \text{PaymentAllocation.allocated\_amount}$ | Application Assertion & Row Lock | HTTP 422 Problem Details (`REFUND_EXCEEDS_PAYMENT`); zero DB changes. |
| **INV-07** | `CALLBACK_IDEMPOTENCY`| $\text{COUNT}(\text{provider\_events.idempotency\_key}) \le 1$ | Constraint: `uq_provider_events_idempotency_key` | Duplicate event flagged; second execution suppressed; cached ACK returned. |
| **INV-08** | `EARNING_ALLOC_1TO1` | $\text{COUNT}(\text{professional\_earnings.allocation\_id}) \le 1$ | Constraint: `uq_professional_earnings_allocation_id` | SQL duplicate key exception; impossible to double-credit professional earnings. |
| **INV-09** | `SINGLE_PAYOUT_INCLUSION` | $\text{COUNT}(\text{payout\_items.earning\_id}) \le 1$ | Constraint: `uq_payout_items_earning_id` | SQL duplicate key exception; impossible to include earning in multiple disbursements. |
| **INV-10** | `ZERO_REDIRECT_FULFIL`| $\text{Fulfilment} \iff \text{ProviderWebhook}(\text{ResultCode}=0) \lor \text{StatusQuery}(\text{ResultCode}=0)$ | Architectural Boundary Rule | Client return URL strictly limited to visual polling; zero entitlement without provider evidence. |

---

## 6. REST API & Event Contract Catalogue

### 6.1 REST Endpoints

1. **`POST /api/v1/payments/initiate`**
   - **Auth:** Bearer JWT (`client`, `professional`).
   - **Request:** `{ "obligation_id": "UUID", "provider_code": "mpesa_c2b", "phone_number": "+254712345678", "amount": 2500.00, "currency": "KES" }`
   - **Response (202 Accepted):** `{ "data": { "payment_id": "UUID", "payment_reference": "PAY-...", "status": "pending", "provider_reference": "ws_CO_...", "checkout_instructions": "Enter M-Pesa PIN", "expires_at": "ISO-8601" } }`
   - **Errors:** 400 Bad Request (`INVALID_PHONE_NUMBER`), 404 (`OBLIGATION_NOT_FOUND`), 409 (`OBLIGATION_ALREADY_PAID`), 502 (`PROVIDER_COMMUNICATION_FAILURE`).

2. **`GET /api/v1/payments/{id}/status`**
   - **Auth:** Bearer JWT (Owner or Admin).
   - **Response (200 OK):** `{ "data": { "payment_id": "UUID", "status": "completed", "amount": 2500.00, "currency": "KES", "provider_code": "mpesa_c2b", "receipt_number": "SKL1029384", "settled_at": "ISO-8601" } }`

3. **`POST /api/v1/payments/callbacks/mpesa/stk`**
   - **Auth:** CIDR IP Whitelist (`196.201.214.0/24`, `196.201.213.114`) & Secret token comparison.
   - **Payload:** Raw Safaricom Daraja STK Push JSON.
   - **Response (200 OK — Sub-3000ms SLA):** `{ "ResultCode": 0, "ResultDesc": "Callback accepted successfully" }`

4. **`POST /api/v1/payments/refund`**
   - **Auth:** Bearer JWT (`finance_manager` or `super_admin`).
   - **Request:** `{ "payment_id": "UUID", "payment_allocation_id": "UUID", "amount": 2500.00, "currency": "KES", "refund_type": "full", "reason": "Text" }`
   - **Response (200 OK):** `{ "data": { "refund_id": "UUID", "refund_reference": "REF-...", "status": "approved", "amount": 2500.00 } }`
   - **Errors:** 422 Unprocessable Entity (`REFUND_EXCEEDS_PAYMENT`).

5. **`POST /api/v1/payouts/batches/compile`**
   - **Auth:** Bearer JWT (`finance_analyst` or `finance_manager`).
   - **Request:** `{ "cutoff_date": "ISO-8601", "currency": "KES" }`
   - **Response (201 Created):** `{ "data": { "payout_id": "UUID", "payout_reference": "PO-...", "status": "scheduled", "professional_count": 34, "total_amount": 340000.00, "currency": "KES" } }`

6. **`POST /api/v1/payouts/batches/{id}/approve`**
   - **Auth:** Bearer JWT (`finance_controller`, must be distinct from compiler user).
   - **Response (200 OK):** `{ "data": { "payout_id": "UUID", "status": "processing", "approved_by": "UUID", "dispatched_at": "ISO-8601" } }`
   - **Errors:** 403 Forbidden (`DUAL_AUTHORIZATION_REQUIRED`).

### 6.2 Asynchronous Domain Event Contracts (CloudEvents v1.0)

1. **`payment.fulfilled`**
   - **Topic:** `events.payments.fulfilled`
   - **Payload:** `{ "specversion": "1.0", "type": "payment.fulfilled", "data": { "payment_id": "UUID", "obligation_id": "UUID", "payer_user_id": "UUID", "obligation_type": "programme_enrolment", "target_type": "programme", "target_id": "UUID", "amount_settled": 5000.00, "currency": "KES", "provider_receipt": "SKL1029384", "settled_at": "ISO-8601" } }`
   - **Downstream Actions:** Group C sets `enrolment.status = 'ACTIVE'`; Group D sets `booking.status = 'CONFIRMED'`.

2. **`payment.failed`**
   - **Topic:** `events.payments.failed`
   - **Payload:** `{ "specversion": "1.0", "type": "payment.failed", "data": { "payment_id": "UUID", "payer_user_id": "UUID", "amount": 2500.00, "currency": "KES", "failure_code": "WRONG_PIN", "failure_reason": "ResultCode 2001" } }`

3. **`payout.disbursed`**
   - **Topic:** `events.payouts.disbursed`
   - **Payload:** `{ "specversion": "1.0", "type": "payout.disbursed", "data": { "payout_id": "UUID", "professional_profile_id": "UUID", "total_amount": 15000.00, "currency": "KES", "provider_payout_reference": "B2C_QKL98234", "disbursed_at": "ISO-8601" } }`

4. **`subscription.expired`**
   - **Topic:** `events.subscriptions.expired`
   - **Downstream Actions:** Group B de-indexes practitioner directory listing and suspends booking calendar.

---

## 7. Commercial Discrepancy & Decision Register Summary

Forensic reconciliation between Phase 3 working proposals and Phase 5 seeds identified 8 discrepancies structured into 6 actionable decision packages:

| Decision ID | Policy Area | Phase 3 Working Proposal | Phase 5 Seed Baseline | Recommended Defensive Resolution |
|---|---|---|---|---|
| **DEC-COMM-01** | Professional Subscription Tiers | Flat KES 1,000/month | 3 Tiers: `basic_pro` (2,500), `standard_pro` (5,000), `premium_pro` (9,000) | Retain 3 tiers read dynamically from database; offer 30-day free trial on `basic_pro`. |
| **DEC-COMM-02** | Annual Subscription Plans | KES 10,000/year (2 months free) | Zero annual plans seeded (schema allows `'annual'`) | Seed annual counterparts with 16.7% discount (KES 25,000 / 50,000 / 90,000). |
| **DEC-COMM-03** | Gateway Fee Absorption | Platform absorbs gateway fee | Net formula mathematically deducts fee; GL 5000 is expense | **Platform Absorbs Fee**: populate `processing_fee = 0.00` in earnings; book fees to GL 5000. |
| **DEC-COMM-04** | Programme Commission Tariff | Flat 10.00% across all products | 15.00% on programmes, 7.00% on premium sessions | Ratify 15% standard programme commission; add 10% programme rate for `premium_pro`. |
| **DEC-COMM-05** | Payout Disbursement Frequency | Fixed monthly schedule | Flexible batching; KES 1,000 minimum floor | Implement **Weekly Automated Batching** (every Tuesday at 10:00 EAT). |
| **DEC-COMM-06** | Multi-Currency Strategy | Regional currencies (UGX, TZS) & USD | KES-only in seeds and accounts | Enforce KES-only baseline for Wave 1 launch; defer USD/Stripe gateway to Wave 3. |

---

## 8. Acceptance Criteria & QA Sign-Off Rubric

All Master Requirements (R1 through R5) and Section 8 Mandatory Financial Controls are verified:

- [x] **FC-01 (Zero-Redirect Fulfilment)**: No booking or course entitlement granted based on client browser redirects or return URLs.
- [x] **FC-02 (Verified Settlement Evidence)**: Every payment record tied to provider receipt (`MpesaReceiptNumber`) and ResultCode 0.
- [x] **FC-03 (Idempotency & Replay Defense)**: Duplicate callbacks intercepted by `uq_provider_events_idempotency_key` and pessimistic row locks.
- [x] **FC-04 (Double-Entry Balance)**: Enforced by trigger `trg_ledger_transaction_balance` ($\sum \text{Debits} = \sum \text{Credits}$).
- [x] **FC-05 (Posted Immutability)**: Enforced by trigger `trg_ledger_entry_immutable` (UPDATE/DELETE rejected on posted entries).
- [x] **FC-06 (Transparent Adjustments)**: Adjustments executed via full accounting reversals, never destructive edits.
- [x] **FC-07 (Decoupled Domain State)**: Payment states completely decoupled from booking/enrolment states; communication via CloudEvents.
- [x] **FC-08 (Zero-Invented Success)**: Fulfilment events emitted strictly upon confirmed provider settlement.
- [x] **FC-09 (Secrets Segregation)**: Credentials stored in secure vaults; database stores only opaque references (`configuration_ref`).
- [x] **RES-01 to RES-04 (Wave 1 Compliance)**: 100% specification completeness; zero schema DDL changes; zero live payment application code.
