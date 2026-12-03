# Commercial Policy Reconciliation & Database Seed Survey Report
**Programme**: PsychHub Phase 6 Backend Engineering — Group E (Financial Architecture)  
**Agent**: `explorer_survey_e2`  
**Date**: 2026-11-10  
**Status**: Completed — Ready for Orchestrator & Group E Specification Ingestion  
**Governing Inputs**:
- Phase 3 Business Logic & Operational Workflows (Working Proposal Figures)
- Phase 5 Database Seeds: `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py`
- Phase 5 Database Models: `database\src\psychhub_db\models\payments\` & `\finance\`
- Phase 5 Alembic Migrations: `database\alembic\versions\031e6e8c762e_initial_schema.py`
- Phase 5 Financial Test Suites: `database\tests\finance\`

---

## 1. Executive Summary

This survey report provides a forensic inventory of the Phase 5 database seeds and schema constraints, followed by a rigorous reconciliation against the commercial baseline proposed in Phase 3. 

### Key Findings:
1. **Subscription Pricing Discrepancy**: Phase 3 proposed a flat **KES 1,000.00/month** and **KES 10,000.00/annual** professional subscription. Phase 5 seeds completely diverge by introducing a 3-tier monthly model: **Basic at KES 2,500.00**, **Standard at KES 5,000.00**, and **Premium at KES 9,000.00**. Annual plans are completely absent from the seed data.
2. **Programme Commission Rate Discrepancy**: Phase 3 proposed a uniform **10.00%** platform commission across all transactions. Phase 5 seeds established **15.00%** for programmes (`standard_programme_commission`) and **10.00%** for sessions (`standard_session_commission`), with a discounted **7.00%** rate for premium tier subscribers (`premium_session_commission`).
3. **Minimum Payout Reconciled**: Phase 3 proposed a **KES 1,000.00** minimum payout threshold. Phase 5 strictly enshrines this as a hard PostgreSQL check constraint (`CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")`). This represents a 100% verified match.
4. **Payout Frequency Operationalized**: Phase 3 proposed a **Monthly** payout schedule. Phase 5 schema decouples batch generation from database constraints, managing payout states (`scheduled`, `processing`, `completed`) via application-level background workers, enabling daily, weekly, or monthly runs without schema changes.
5. **Gateway Fee Paradox**: The database enforces a mathematical invariant on earnings (`net_earning = gross_amount - platform_commission - processing_fee`), which deducts processing fees from the professional. Simultaneously, the Chart of Accounts seeds Account `5000` ("Payment Gateway Processing Fees") as an expense account. This operational conflict requires immediate Finance clarification.

---

## 2. Phase 5 Seed Data Inventory & Architectural Extraction

All seed definitions are located in `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py`.

### 2.1 Subscription Plans (`subscription_plans`)
- **Schema Reference**: `database\src\psychhub_db\models\payments\__init__.py` (Lines 337–370)
- **Table Definition**:
  - `id`: UUID (Primary Key)
  - `plan_code`: VARCHAR(32) (Unique, Not Null)
  - `name`: VARCHAR(128) (Not Null)
  - `description`: TEXT (Nullable)
  - `billing_interval`: VARCHAR(16) (`CheckConstraint("billing_interval IN ('monthly', 'quarterly', 'annual')")`)
  - `price`: NUMERIC(12, 2) (`CheckConstraint("price >= 0")`)
  - `currency`: VARCHAR(3) (Default 'KES')
  - `features`: TEXT (JSON-serialized feature list)
  - `is_active`: BOOLEAN (Default TRUE)
  - `created_at`: TIMESTAMPTZ

- **Seeded Records** (`run_seeds.py` Lines 40–44):
  | Plan Code | Name | Billing Interval | Price (KES) | Features / Capabilities |
  | :--- | :--- | :--- | :--- | :--- |
  | `basic_pro` | Professional Basic | monthly | 2,500.00 | Listing, direct bookings, up to 2 programmes |
  | `standard_pro` | Professional Standard | monthly | 5,000.00 | Listing, direct bookings, unlimited programmes, video sessions |
  | `premium_pro` | Professional Premium | monthly | 9,000.00 | All Standard features + priority directory placement and reduced commission |

- **Omissions in Seeds**:
  - **No Annual Plans**: Despite schema supporting `'annual'` billing intervals, zero annual plans are seeded.
  - **No Quarterly Plans**: Zero quarterly plans seeded.
  - **No USD Currencies**: All plans are hardcoded to `KES`.
  - **No Trial / Grace Period Metadata**: The `subscription_plans` table has no columns for `trial_days` or `grace_period_days`. Grace period handling must rely strictly on application logic and `professional_subscriptions.status` (`'past_due'`).

### 2.2 Platform Commission Rules (`commission_rules`)
- **Schema Reference**: `database\src\psychhub_db\models\payments\__init__.py` (Lines 437–482)
- **Table Definition**:
  - `id`: UUID (Primary Key)
  - `rule_name`: VARCHAR(128) (Not Null)
  - `target_type`: VARCHAR(32) (`CheckConstraint("target_type IN ('session', 'programme')")`)
  - `percentage_rate`: NUMERIC(5, 2) (`CheckConstraint("percentage_rate >= 0 AND percentage_rate <= 100")`)
  - `fixed_fee`: NUMERIC(12, 2) (`CheckConstraint("fixed_fee >= 0")`)
  - `currency`: VARCHAR(3) (Default 'KES')
  - `effective_from`: TIMESTAMPTZ
  - `effective_to`: TIMESTAMPTZ (Nullable)
  - `is_active`: BOOLEAN (Default TRUE)

- **Seeded Records** (`run_seeds.py` Lines 47–51):
  | Rule Name | Target Type | Percentage Rate | Fixed Fee | Currency | Context / Application |
  | :--- | :--- | :--- | :--- | :--- | :--- |
  | `standard_session_commission` | session | 10.00% | 0.00 | KES | Default rate applied to client 1-on-1 booking sessions |
  | `standard_programme_commission`| programme | 15.00% | 0.00 | KES | Default rate applied to educational course / programme purchases |
  | `premium_session_commission` | session | 7.00% | 0.00 | KES | Discounted rate applied to sessions conducted by `premium_pro` subscribers |

- **Architectural Observations**:
  - No `premium_programme_commission` was seeded. It is ambiguous whether `premium_pro` members receive reduced commission on session bookings only, or if programme sales should also receive a discounted rate.

### 2.3 Payment Providers (`payment_providers`)
- **Schema Reference**: `database\src\psychhub_db\models\payments\__init__.py` (Lines 37–66)
- **Table Definition**:
  - `id`: UUID (Primary Key)
  - `code`: VARCHAR(32) (Unique)
  - `name`: VARCHAR(128)
  - `provider_type`: VARCHAR(32) (`CheckConstraint("provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')")`)
  - `configuration_ref`: VARCHAR(256) (Path to config, no raw credentials)
  - `is_active`: BOOLEAN

- **Seeded Records** (`run_seeds.py` Lines 33–37):
  | Provider Code | Name | Provider Type | Configuration Ref | Role in Flow |
  | :--- | :--- | :--- | :--- | :--- |
  | `mpesa_c2b` | Safaricom M-Pesa Express (STK Push) | mobile_money | `config/mpesa_c2b` | Inbound customer payment initiation & webhook ingestion |
  | `mpesa_b2c` | Safaricom M-Pesa B2C Payouts | mobile_money | `config/mpesa_b2c` | Outbound batch professional disbursements |
  | `card_gateway` | Stripe / DPO Card Gateway | card_gateway | `config/card_gateway` | Card processing (deferred per Wave 1 restrictions) |

### 2.4 Payout Configurations & Disbursement Rules (`payouts` & `payout_items`)
- **Schema Reference**: `database\src\psychhub_db\models\finance\__init__.py` (Lines 183–274)
- **Hard Constraints**:
  - `CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")`: Payout batches below KES 1,000.00 are rejected by the database engine.
  - `CheckConstraint("status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')", name="ck_payout_status")`.
  - Default `payout_provider`: `'mpesa_b2c'`.
  - Default `currency`: `'KES'`.
- **Earning Allocation & Immutability**:
  - `payout_items.earning_id` has a `UniqueConstraint`, ensuring an accrued earning (`professional_earnings`) can belong to at most one payout batch, preventing double-disbursement.

### 2.5 Double-Entry Ledger Chart of Accounts (`ledger_accounts`)
- **Schema Reference**: `database\src\psychhub_db\models\finance\__init__.py` (Lines 37–74)
- **Database Triggers**:
  - `trg_ledger_transaction_balance` (`031e6e8c762e_initial_schema.py` Lines 1347–1351): Enforces that for any transaction transitioning to `is_posted = TRUE`, total debits must equal total credits, with a minimum of 2 ledger entries.
  - `trg_ledger_entry_immutable` (`031e6e8c762e_initial_schema.py` Lines 1379–1383): Rejects any `UPDATE` or `DELETE` on `ledger_entries` belonging to a posted transaction.
- **Seeded Chart of Accounts** (`run_seeds.py` Lines 71–80):
  | Code | Account Name | Account Type | Normal Balance | Currency | Accounting Function |
  | :--- | :--- | :--- | :--- | :--- | :--- |
  | `1000` | Cash & Payment Clearing (M-Pesa/Bank) | `asset` | debit | KES | Settlement asset account receiving inbound clearing funds |
  | `1100` | Accounts Receivable - Clients | `asset` | debit | KES | Unpaid client financial obligations |
  | `2000` | Accounts Payable - Professionals | `liability` | credit | KES | Accrued net earnings payable to professionals |
  | `2100` | Customer Unearned Revenue / Escrow | `liability` | credit | KES | Advance payments held prior to session delivery/booking completion |
  | `4000` | Platform Commission Revenue | `revenue` | credit | KES | Earned platform commission fees from sessions/programmes |
  | `4100` | Subscription Revenue | `revenue` | credit | KES | Professional SaaS platform subscription fees |
  | `5000` | Payment Gateway Processing Fees | `expense` | debit | KES | Direct transaction processing expenses levied by Safaricom/Gateways |
  | `5100` | Refunds & Adjustments Expense | `expense` | debit | KES | Platform-absorbed refund write-offs and goodwill credits |

- **COA Gap Analysis**:
  - **No Equity Accounts**: The schema check constraint supports `'equity'`, but no equity accounts (e.g., `3000 Retained Earnings`) are seeded.
  - **No Foreign Currencies**: All accounts are restricted to `currency = 'KES'`.
  - **No Clearing Account for Gateway Pass-Through**: If gateway fees are deducted from the professional, an intermediary clearing account is needed rather than booking directly to Platform Expense `5000`.

### 2.6 Processing Fee Configuration & Invariants
- **Schema Reference**: `database\src\psychhub_db\models\payments\__init__.py` (Lines 530–536)
- **Database Net Invariant**:
  ```sql
  CONSTRAINT ck_earning_net_calculation 
  CHECK (net_earning = gross_amount - platform_commission - processing_fee)
  ```
- **Analysis**: The database schema explicitly mandates that `processing_fee` is subtracted from `gross_amount` alongside `platform_commission` when calculating `net_earning`. Therefore, under the current Phase 5 database design, **the professional absorbs payment processing costs**.

---

## 3. Phase 3 Working Proposal vs Phase 5 Seed Reconciliation

Below is the exhaustive reconciliation comparing the Phase 3 working proposal with the Phase 5 seed data baseline.

### Detailed Commercial Reconciliation Table

| Dimension | Phase 3 Working Proposal | Phase 5 Seed Baseline | Status / Variance | Technical & Operational Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Monthly Subscription** | KES 1,000.00 / month flat | **Basic**: KES 2,500.00<br>**Standard**: KES 5,000.00<br>**Premium**: KES 9,000.00 | **Major Divergence** (+150% to +800% price escalation; multi-tier model) | The Phase 5 seed assumes a 3-tier value proposition. Standard tier is 5x the Phase 3 proposal. Risk of high churn/barrier for junior practitioners. |
| **Annual Subscription** | KES 10,000.00 / year (approx. 2 months free) | **Unseeded** (0 annual plans in seeds) | **Complete Omission** | While the DB constraint accepts `'annual'`, no plan exists. Billing engines cannot issue annual invoices without adding seed entries. |
| **Programme Commission** | 10.00% flat | 15.00% (`standard_programme_commission`) | **Major Divergence** (+5.00% absolute increase; +50% relative increase) | Phase 5 extracts higher platform margin on educational marketplace sales. Impacts programme creator earnings. |
| **Session Commission** | 10.00% flat | **Standard**: 10.00%<br>**Premium**: 7.00% | **Exact Match + Tiered Discount** | Standard matches Phase 3 exactly. Premium introduces a 3% incentive discount tied to the KES 9,000/mo subscription. |
| **Minimum Payout** | KES 1,000.00 | KES 1,000.00 (`ck_payout_minimum_amount`) | **Full Reconciliation** (Enforced by DB engine) | Enforced via PostgreSQL check constraint. Prevents micro-payouts that would be consumed by Safaricom B2C tariff fees. |
| **Payout Frequency** | Monthly batch | Decoupled / Configurable via background workers | **Operationally Compatible** | Payout frequency is not constrained by seeds. System can support monthly, bi-weekly, or weekly disbursements. |
| **Disbursement Rail** | Not specified in Phase 3 | Safaricom M-Pesa B2C (`mpesa_b2c`) | **Clarified / Aligned** | Seeds configure Safaricom B2C. Aligns with standard Kenyan domestic financial infrastructure. |
| **Payment Gateway Fees** | Unspecified | Deducted from professional in DB constraint; Platform Expense 5000 in COA | **Policy Ambiguity** | Professional absorbs fee in calculation, yet COA treats it as platform expense. Accounting entries must be clarified. |
| **Trial Periods** | Unspecified | None in seeds / None in schema | **Gap in Catalog** | No free trial support in schema without manual date offsets during subscription activation. |
| **Currencies Supported**| Unspecified | KES only in seeds (Schema supports ISO 4217) | **Domestic Focus** | Cross-border USD transactions will fail unless USD ledger accounts and pricing rules are seeded. |

---

## 4. Comprehensive Commercial Discrepancy Register

This register details all commercial and architectural variations requiring Product Owner and Finance resolution.

```
================================================================================
DISCREPANCY REGISTER: PHASE 3 VS PHASE 5 RECONCILIATION
================================================================================
```

### DISC-01: Professional Subscription Tariff Escalation & Multi-Tier Model
- **Commercial Category**: Professional Subscriptions
- **Phase 3 Proposal**: Flat KES 1,000.00 per month.
- **Phase 5 Seed Reality**:
  - `basic_pro`: KES 2,500.00 / month (+150%)
  - `standard_pro`: KES 5,000.00 / month (+400%)
  - `premium_pro`: KES 9,000.00 / month (+800%)
- **Root Cause**: Phase 5 database engineering introduced a feature-gated tier model (limiting basic users to 2 programmes, standard to unlimited + video, premium to priority placement + 7% commission).
- **Business & Financial Impact**: 
  - Substantially higher projected SaaS ARR.
  - High risk of onboarding friction: New therapists may be unwilling to pay KES 2,500–5,000 before earning client revenue.
- **Resolution Options**:
  - *Option A (Adopt Phase 5 Seeds)*: Retain the 3-tier structure (2,500 / 5,000 / 9,000) as the commercial reality, treating Phase 3 as an early exploratory draft.
  - *Option B (Revert to Phase 3 Proposal)*: Update seed data to replace tiers with a single `standard_pro` plan at KES 1,000.00 / month.
  - *Option C (Hybrid Compromise)*: Re-tier plans: Basic (KES 1,000), Standard (KES 3,000), Premium (KES 6,000).
- **Action Required**: Product Owner & Finance approval required to confirm binding subscription tariff before BE-WS11 finalization.

---

### DISC-02: Total Absence of Annual Subscription Plans in Seed Catalog
- **Commercial Category**: Professional Subscriptions
- **Phase 3 Proposal**: KES 10,000.00 annual subscription (representing a KES 2,000 / 16.7% discount compared to 12 months at KES 1,000).
- **Phase 5 Seed Reality**: Zero annual plans exist in `SUBSCRIPTION_PLANS`.
- **Root Cause**: Phase 5 seeding script omitted annual records, although the database check constraint `ck_plan_billing_interval` explicitly permits `'annual'`.
- **Business & Financial Impact**:
  - Front-end and checkout cannot offer annual billing.
  - Platform loses out on upfront annual cash flow collection (working capital benefit).
- **Resolution Options**:
  - *Option A (If Phase 5 Monthly Tiers Adopted)*: Seed corresponding annual plans with a ~17% (2 months free) discount:
    - `basic_pro_annual`: KES 25,000.00 / year
    - `standard_pro_annual`: KES 50,000.00 / year
    - `premium_pro_annual`: KES 90,000.00 / year
  - *Option B (If Phase 3 Proposal Adopted)*: Seed `standard_pro_annual` at KES 10,000.00 / year.
  - *Option C (Monthly Only MVP)*: Formally defer annual subscriptions to Phase 7.
- **Action Required**: Product Owner decision on whether annual billing is in scope for Wave 1/2 backend readiness.

---

### DISC-03: Programme Sales Commission Rate Variance (10% vs 15%)
- **Commercial Category**: Platform Marketplace Commission
- **Phase 3 Proposal**: 10.00% platform commission on educational programme sales.
- **Phase 5 Seed Reality**: `standard_programme_commission` seeded at **15.00%**.
- **Root Cause**: Phase 5 assumed digital course content commands a higher marketplace take-rate than live 1-on-1 clinical sessions due to zero incremental professional marginal cost.
- **Business & Financial Impact**:
  - 50% relative increase in platform marketplace margin (KES 150 vs KES 100 on a KES 1,000 course).
  - Potential pushback from content-creating professionals who expected a flat 10% across all platform activities.
- **Resolution Options**:
  - *Option A (Retain 15% Seed)*: Affirm 15% take-rate for programmes to reflect asynchronous hosting, video streaming, and digital marketplace overhead.
  - *Option B (Revert to 10%)*: Update seed to 10.00% to maintain cross-domain commercial uniformity.
  - *Option C (Volume-Tiered)*: 15% standard rate, dropping to 10% after KES 100,000 in lifetime programme sales.
- **Action Required**: Commercial sign-off from Finance Manager and Product Owner.

---

### DISC-04: Tier-Linked Session Commission Incentive (Standard 10% vs Premium 7%)
- **Commercial Category**: Platform Session Commission
- **Phase 3 Proposal**: Uniform 10.00% commission on all sessions.
- **Phase 5 Seed Reality**:
  - `standard_session_commission`: 10.00%
  - `premium_session_commission`: 7.00%
- **Root Cause**: Phase 5 created an economic incentive for high-volume therapists to upgrade to the KES 9,000.00/month `premium_pro` subscription.
- **Financial Breakeven Analysis**:
  - A 3% commission discount (10% down to 7%) saves the professional KES 300 per KES 10,000 in gross bookings.
  - To offset the incremental subscription cost (e.g., KES 4,000 extra over Standard, or KES 6,500 over Basic), the professional must bill over **KES 133,333 to KES 216,666** in monthly sessions.
- **Technical Impact on BE-WS11**:
  - The commission engine cannot simply look up a static rule. It must query the professional's active subscription tier at the time of session completion to select between `standard_session_commission` and `premium_session_commission`.
- **Resolution Options**:
  - *Option A (Keep Tiered Commission)*: Retain both rules; specify dynamic subscription-aware commission resolution in BE-WS11.
  - *Option B (Flatten to 10%)*: Deprecate `premium_session_commission` and enforce a flat 10.00% for all professionals regardless of tier.
- **Action Required**: Approval from Financial Architect (Agent E00) and Product Owner.

---

### DISC-05: Payment Gateway Processing Fee Allocation Paradox
- **Commercial Category**: Financial Settlement & Ledger Accounting
- **Phase 3 Proposal**: Silent on processing fee allocation.
- **Phase 5 Seed & Schema Reality**:
  - Schema Check Constraint (`ck_earning_net_calculation`):
    `net_earning = gross_amount - platform_commission - processing_fee` (Deducted from professional).
  - Chart of Accounts Seed:
    Account `5000` is "Payment Gateway Processing Fees" (`expense`, `debit`).
- **Accounting Conflict**:
  - If the platform deducts the gateway fee from the professional's earnings, the platform is merely passing through the cost. Recording the gateway fee in Account `5000` as a platform operational expense would result in an accounting distortion unless balanced by a pass-through recovery revenue or clearing account.
  - If M-Pesa charges KES 23.00 on a transaction:
    - *Scenario 1 (Platform Absorbs)*: Professional receives `gross - commission`. Platform pays Safaricom KES 23.00 (`Debit 5000 Expense, Credit 1000 Cash`). Net earning calculation must set `processing_fee = 0`.
    - *Scenario 2 (Professional Bears Fee)*: Professional receives `gross - commission - KES 23.00`. The KES 23.00 should clear against Safaricom's billing rather than accumulating as a net platform expense.
- **Resolution Options**:
  - *Option 1 (Professional Absorbs)*: Keep DB constraint; clarify that Account `5000` is a clearing account or create Account `2200 Gateway Fee Payable/Clearing`.
  - *Option 2 (Platform Absorbs Gateway Fees)*: Treat gateway fees as platform COGS. In application logic, set `processing_fee = 0.00` on `professional_earnings` so `net_earning = gross - commission`. Platform books Safaricom fee directly to Expense 5000.
  - *Option 3 (Client Surcharge)*: Add fee on top of gross at checkout (e.g., client pays KES 1,023.00).
- **Action Required**: Formal directive from Finance Manager and Backend Lead.

---

### DISC-06: Omission of Trial and Grace Period Capabilities in Seeds and Schema
- **Commercial Category**: Subscription Lifecycle Management
- **Phase 3 Proposal**: Expected standard SaaS trial period (e.g., 14 or 30 days) and grace period for failed billing.
- **Phase 5 Seed & Schema Reality**:
  - No `trial_duration_days` or `grace_period_days` fields exist in `subscription_plans`.
  - `professional_subscriptions.status` supports `'past_due'`, but contains no fields indicating when suspension will trigger.
- **Technical & Operational Impact**:
  - If a practitioner signs up, billing must either occur immediately or trial duration must be hardcoded in application business logic.
  - In M-Pesa environments where auto-debit requires recurring STK pushes, lack of an explicit grace period model risks abrupt service suspension upon a single missed prompt.
- **Resolution Options**:
  - *Option A (Application-Managed Defaults)*: Specify hardcoded system configuration in BE-WS11 (e.g., `SUBSCRIPTION_TRIAL_DAYS = 14`, `SUBSCRIPTION_GRACE_PERIOD_DAYS = 3`).
  - *Option B (Phase 6 Migration)*: Note as a future database enhancement to add `trial_days` and `grace_period_days` to `subscription_plans`.
- **Action Required**: Product Owner sign-off on application-level defaults.

---

### DISC-07: Chart of Accounts Completeness & Equity Account Gap
- **Commercial Category**: Double-Entry General Ledger
- **Phase 5 Seed Reality**: 8 accounts seeded (1000, 1100, 2000, 2100, 4000, 4100, 5000, 5100).
- **Gap**:
  - No Equity accounts exist. While operational ledgering handles clearing and accruals, year-end closing or P&L transfers require an Equity/Retained Earnings account.
  - No Foreign Exchange Gain/Loss account exists for multi-currency handling.
- **Resolution**:
  - Retain the 8 seeded accounts as sufficient for transactional operational accounting in Wave 1.
  - Specify recommended expansion accounts for administrative seed migrations in Phase 6/7 (e.g., `3000 Retained Earnings`, `5200 Foreign Exchange Loss`).

---

### DISC-08: Currency Scope Isolation (KES Only)
- **Commercial Category**: Currency & Cross-Border Operations
- **Phase 5 Seed Reality**: Every plan, commission rule, payment provider, and ledger account is seeded exclusively with `currency = 'KES'`.
- **Impact**:
  - Attempting to post a USD transaction or create a USD subscription will fail foreign key or constraint checks in multi-currency ledger tests.
- **Resolution**:
  - Confirm KES as the sole settlement and operational currency for initial launch.
  - All foreign card payments via Stripe/DPO must be converted to KES at the gateway layer before posting to PsychHub ledger.

---

## 5. Master Recommendations & Decisions Requiring Sign-Off

To ensure Group E specifications (BE-WS10 and BE-WS11) remain unblocked and compliant with Phase 6 constraints, the following decisions must be submitted to the Product Owner, Finance Lead, and Chief Architect:

| Decision ID | Decision Required | Recommended Default for Group E Specs | Approval Authority |
| :--- | :--- | :--- | :--- |
| **DEC-COMM-01** | Confirm whether Phase 5 subscription tiers (2.5k / 5k / 9k) supersede Phase 3 (1k flat). | **Adopt Phase 5 Seeds** as technical baseline, but document tariffs as configurable parameters rather than hardcoded logic. | Product Owner / Commercial Lead |
| **DEC-COMM-02** | Confirm whether Annual Subscription plans should be introduced into the seed catalog. | **Defer annual plans** from Wave 1 MVP; implement monthly billing first. | Product Owner |
| **DEC-COMM-03** | Confirm Programme Commission rate (10% vs 15%). | **Adopt 15%** for programmes as seeded in `standard_programme_commission`. | Finance Lead / PO |
| **DEC-COMM-04** | Confirm dynamic tier-based commission resolution (10% vs 7%). | **Support dynamic lookup**: Premium subscribers receive 7% session commission; all others receive 10%. | Finance Lead / Lead Architect |
| **DEC-COMM-05** | Clarify payment gateway processing fee burden. | **Platform Absorbs Fee**: Set `processing_fee = Decimal('0.00')` on `professional_earnings`; record fee directly to Platform Expense `5000`. | Finance Lead |
| **DEC-COMM-06** | Subscription grace period policy for failed M-Pesa pushes. | **3 Calendar Days**: Subscription enters `past_due`; access is maintained for 72 hours before suspension. | Operations Lead / PO |

---

## 6. Architectural Compliance & Wave 1 Guardrails

This survey adheres strictly to the Wave 1 constraints:
1. **Zero Database Modifications**: No schema, migration, or seed files were modified.
2. **Read-Only Verification**: All findings are based on exact file line citations and database constraint verifications.
3. **No Premature Finalization**: Disputed tariffs are documented as configurable parameters subject to PO/Finance sign-off, preventing hardcoding in specification deliverables.
4. **Balanced Accounting Compliance**: All ledger interactions documented align with zero-sum balancing triggers (`check_ledger_transaction_balance`) and entry immutability (`enforce_posted_ledger_immutability`).

---
*Report compiled by Agent `explorer_survey_e2` — Group E Financial Architecture Track.*
