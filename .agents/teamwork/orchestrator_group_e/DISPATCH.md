# Dispatch Assignment — Group E (Financial Architecture & Payment Processing)

## 2026-11-10T15:02:29Z

You are Group E of the PsychHub Phase 6 Backend Engineering programme (Agent E00 — Group Lead / Financial Architect, Agent E01 — Financial Obligations and Payment Initiation, Agent E02 — M-Pesa Integration, Agent E03 — Callback Verification and Idempotency, Agent E04 — Payment Allocation, Refunds and Reconciliation, Agent E05 — Subscription Billing and Invoices, Agent E06 — Commission, Ledger and Earnings, Agent E07 — Payouts and Financial QA). Prepare the technical and business-rule-aware specifications for payment processing, subscriptions, commissions, ledger transactions, professional earnings and payouts, submitting one consolidated Group E specification package to Agent 00.

Working directory: c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e
Integrity mode: development

Reference Material: Phase 5 database models and Alembic migrations (c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\payments and \finance), Phase 5 database seeds (c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\), and Phase 3 commercial working proposal figures in the request.

## Requirements

### R1. BE-WS10 — Payments & Transaction Processing Specification
Specify financial obligations, payment initiation, M-Pesa integration architecture, provider request and response lifecycle, callback verification, payment state management, idempotency, duplicate callback handling, payment allocation, fulfilment signals, refunds, failed and pending payments, reconciliation inputs, and audit records:
- M-Pesa is the initial payment direction; do not assume a specific Daraja product or callback implementation without verifying approved provider integration requirements.
- Payment state must remain separate from booking and enrolment state.
- No fulfilment may be based solely on a browser redirect; verify payment evidence through the approved provider process.
- Duplicate callbacks and repeated fulfilment must be prevented.

### R2. BE-WS11 — Subscriptions, Commissions & Payouts Specification
Specify professional subscription plans, subscription lifecycle, billing periods, invoice generation, commission calculation, processing-fee treatment, double-entry ledger integration, professional earnings, payout batches, payout status, adjustments, refund accounting, and reconciliation:
- Use the existing Phase 5 ledger model and constraints; do not duplicate financial accounting structures.
- Preserve balanced double-entry accounting and immutability rules for posted ledger entries.
- Record financial adjustments transparently.

### R3. Commercial Policy Reconciliation & Cross-Group Contracts
- Reconcile differences between the Phase 3 working proposal (KES 1,000 monthly subscription, KES 10,000 annual subscription, 10% programme commission, 10% session commission, KES 1,000 minimum payout, monthly payout frequency) and reported Phase 5 seed values; produce a discrepancy table and identify all decisions requiring Product Owner / Finance approval without encoding disputed tariffs as binding business rules.
- Coordinate cross-group dependencies and define stable contracts for payment obligations, verified payment results, allocations, and fulfilment: Group A (transaction and database interfaces), Group B (payer identity and professional identity), Group C (programme purchase and enrolment fulfilment), Group D (booking and session payment obligations), and Group F (financial notifications and administrative review).

### R4. Consolidated Deliverables Package
Produce all 17 required deliverables in the consolidated package:
1. BE-WS10 Detailed Engineering Specification
2. BE-WS11 Detailed Engineering Specification
3. Payment Lifecycle Diagram
4. M-Pesa Integration Architecture
5. Callback Verification and Idempotency Design
6. Financial Obligation and Allocation Model
7. Subscription Lifecycle Diagram
8. Commission Calculation Specification
9. Ledger Posting Architecture
10. Professional Earnings and Payout Lifecycle
11. Reconciliation Architecture
12. API and event contract catalogue
13. Database entity mapping to Phase 5
14. Financial invariants and test matrix
15. Commercial discrepancy register
16. Unresolved Decision Register
17. Acceptance criteria

### R5. Mandatory Financial Controls and Wave 1 Restrictions
Strictly adhere to mandatory financial controls and Wave 1 restrictions:
- Do not implement live payment checkout.
- Do not modify database schema or migrations.
- Do not select a card provider without approval.
- Do not finalize tariffs, commissions, processing-fee allocation, refund policy or payout policy.
- Never invent payment success.
- Do not expose provider secrets.

## Acceptance Criteria

### Deliverable Completeness and Traceability
- [ ] All 17 required deliverables are documented in full in c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e without placeholder TODOs.
- [ ] Database entity mappings explicitly trace to Phase 5 database models (payments and finance) and constraints without duplicating accounting structures.
- [ ] Cross-group contracts (Groups A, B, C, D, F) for payment obligations, verified results, allocations, and fulfilment are defined with stable schemas.
- [ ] Commercial discrepancy register documents all variations between Phase 3 proposals and Phase 5 seeds, cataloguing unresolved decisions for PO/Finance sign-off without embedding disputed tariffs.

### Financial Invariants and Boundary Compliance
- [ ] Payment state transitions enforce strict separation from booking and enrolment state.
- [ ] Callback processing specifies idempotent verification preventing duplicate fulfilment or double-crediting on repeated provider callbacks.
- [ ] Double-entry ledger integration specifies zero-sum balancing per currency across debits and credits and enforces immutability for posted entries.
- [ ] Fulfilment rules prohibit any fulfilment based solely on browser redirects and require verified provider payment evidence.
- [ ] Wave 1 restrictions are satisfied: no application code implementation is created, no live checkout is implemented, and no database migrations or schemas are modified.

### Independent Financial Domain QA Sign-Off
- [ ] Independent Financial Domain QA review checklist (Agent E07) verifies all 17 deliverables, Section 8 mandatory financial controls, zero-sum ledger balancing rules, and Phase 5 schema mappings before submission to Agent 00.
