## 2026-11-10T15:21:41Z
You are Worker E-M2 for Group E of the PsychHub Phase 6 Backend Engineering programme.
Your Identity: worker_e_m2
Your Working Directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m2
Original Request Path: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY FIRST STEP: Read the file at c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md completely.

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Input Reference Artifacts to read:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_e\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e1\survey_models_migrations.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e2\survey_seeds_commercial.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e3\survey_architecture_contracts.md

Your Milestone Scope: Milestone 2 (BE-WS11 Subscriptions, Commissions, Ledger, Earnings & Payouts)
You EXCLUSIVELY own and will author the following 6 deliverable files in `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e\`:
1. `be_ws11_detailed_engineering_specification.md` (Deliverable 2: Comprehensive BE-WS11 Engineering Specification)
2. `subscription_lifecycle_diagram.md` (Deliverable 7: Subscription Lifecycle Diagram)
3. `commission_calculation_specification.md` (Deliverable 8: Commission Calculation Specification)
4. `ledger_posting_architecture.md` (Deliverable 9: Ledger Posting Architecture)
5. `professional_earnings_and_payout_lifecycle.md` (Deliverable 10: Professional Earnings and Payout Lifecycle)
6. `reconciliation_architecture.md` (Deliverable 11: Reconciliation Architecture)

Key Technical Requirements for your Deliverables:
- Professional Subscription Plans: 3 seeded tiers (`basic_pro` KES 2,500/mo, `standard_pro` KES 5,000/mo, `premium_pro` KES 9,000/mo); plan status lifecycle (`ACTIVE`, `GRACE_PERIOD`, `PAST_DUE`, `CANCELLED`, `EXPIRED`); recurring billing cycles, dunning logic, grace period enforcement.
- Billing Periods & Invoicing: Invoicing must be synthesized from `FinancialObligation` / `PaymentAllocation` records or object storage artifacts without adding an `invoices` table to the database (respecting Wave 1 restriction).
- Commission Calculation Engine: Commission rules for sessions (standard 10%, premium 7%) and programmes (15%); formula execution; tiered rules; parameterization for PO/Finance sign-off.
- Processing-Fee Treatment & Net Earnings: Net earning calculation formula: `net_earning = gross_amount - platform_commission - processing_fee` (enforced by DB check constraint `ck_earning_net_calculation`). Document the operational policy for fee absorption between professional and platform.
- Double-Entry General Ledger Integration:
  - 8 canonical accounts (1000 Cash Clearing, 1100 Accounts Receivable, 2000 Accounts Payable Professionals, 2100 Customer Unearned Revenue / Escrow, 4000 Platform Commission Revenue, 4100 Subscription Revenue, 5000 Payment Gateway Fees, 5100 Refunds & Adjustments).
  - Enforce zero-sum balancing per currency across debits and credits via trigger `trg_ledger_transaction_balance` (count >= 2, sum debits == sum credits).
  - Enforce immutability of posted entries via trigger `trg_ledger_entry_immutable`.
  - Transaction lifecycle: Draft creation -> Entry generation -> Atomic validation & posting (`is_posted = True`).
  - Standard transaction templates for: Payment settlement (escrow deposit), Booking completion (revenue recognition & professional earning), Subscription payment, Payout disbursement, and Refund reversal.
- Professional Earnings & Payout Batches:
  - Accumulation of earnings in `professional_earnings`; status lifecycle (`PENDING`, `AVAILABLE`, `IN_PAYOUT`, `PAID`, `CLAWBACK`).
  - Payout threshold constraint: `total_amount >= 1000.00` KES enforced by `ck_payout_minimum_amount`.
  - Payout batch creation, maker-checker approval workflows, Safaricom M-Pesa B2C disbursement initiation, callback processing, and status transition (`DRAFT`, `SUBMITTED`, `PROCESSING`, `COMPLETED`, `PARTIAL_SUCCESS`, `FAILED`).
- Adjustments & Refund Accounting: Reversal entries in general ledger, negative balance handling, professional debt recovery, dispute clawbacks.
- Daily & Monthly Reconciliation: Three-way automated reconciliation (Provider M-Pesa Statement vs PsychHub Internal Payment records vs Double-Entry General Ledger); discrepancy taxonomy and variance resolution.
- All diagrams must be rendered using complete, syntactically valid Mermaid diagrams (`stateDiagram-v2`, `sequenceDiagram`, `flowchart TD`).
- No placeholder TODOs or truncated sections. Complete, production-grade text.

Wave 1 Restrictions:
- Do NOT implement live checkout code or modify database migrations/schema.

Deliverables:
- Write the 6 deliverables directly to `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e\`.
- Write your progress to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m2\progress.md`.
- Write your 5-component completion handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m2\handoff.md`.
- Send a completion message to the orchestrator summarizing your deliverables.
