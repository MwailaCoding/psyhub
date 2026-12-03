# Handoff Report: Phase 5 Database Seeds & Commercial Reconciliation Survey
**Agent**: `explorer_survey_e2`  
**Milestone**: Phase 6 Group E Survey & Commercial Policy Reconciliation  
**Date**: 2026-11-10  
**Handoff Type**: Hard (Task Complete)  
**Primary Deliverable**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e2\survey_seeds_commercial.md`

---

## 1. Observation

Direct observations extracted from the codebase, seeds, migrations, and test suites:

1. **Seed Definitions** (`database\src\psychhub_db\seeds\run_seeds.py`):
   - **Subscription Plans** (Lines 40–44):
     ```python
     SUBSCRIPTION_PLANS = [
         ("basic_pro", "Professional Basic", "monthly", Decimal("2500.00"), "KES", "Listing, direct bookings, up to 2 programmes"),
         ("standard_pro", "Professional Standard", "monthly", Decimal("5000.00"), "KES", "Listing, direct bookings, unlimited programmes, video sessions"),
         ("premium_pro", "Professional Premium", "monthly", Decimal("9000.00"), "KES", "All Standard features + priority directory placement and reduced commission"),
     ]
     ```
     *Price range*: KES 2,500.00 to KES 9,000.00.
     *Billing interval*: All 3 plans are `"monthly"`. No annual plans are seeded.
     *Currencies*: All seeded in `"KES"`.
   - **Commission Rules** (Lines 47–51):
     ```python
     COMMISSION_RULES = [
         ("standard_session_commission", "session", Decimal("10.00"), Decimal("0.00"), "KES"),
         ("standard_programme_commission", "programme", Decimal("15.00"), Decimal("0.00"), "KES"),
         ("premium_session_commission", "session", Decimal("7.00"), Decimal("0.00"), "KES"),
     ]
     ```
     *Session rates*: 10.00% (standard) and 7.00% (premium tier).
     *Programme rate*: 15.00% (standard).
     *Fixed fee*: Decimal("0.00") across all rules.
   - **Payment Providers** (Lines 33–37):
     ```python
     PAYMENT_PROVIDERS = [
         ("mpesa_c2b", "Safaricom M-Pesa Express (STK Push)", "mobile_money", "config/mpesa_c2b"),
         ("mpesa_b2c", "Safaricom M-Pesa B2C Payouts", "mobile_money", "config/mpesa_b2c"),
         ("card_gateway", "Stripe / DPO Card Gateway", "card_gateway", "config/card_gateway"),
     ]
     ```
   - **Chart of Accounts** (Lines 71–80):
     ```python
     LEDGER_ACCOUNTS = [
         ("1000", "Cash & Payment Clearing (M-Pesa/Bank)", "asset", "debit", "KES"),
         ("1100", "Accounts Receivable - Clients", "asset", "debit", "KES"),
         ("2000", "Accounts Payable - Professionals", "liability", "credit", "KES"),
         ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit", "KES"),
         ("4000", "Platform Commission Revenue", "revenue", "credit", "KES"),
         ("4100", "Subscription Revenue", "revenue", "credit", "KES"),
         ("5000", "Payment Gateway Processing Fees", "expense", "debit", "KES"),
         ("5100", "Refunds & Adjustments Expense", "expense", "debit", "KES"),
     ]
     ```
     *Account Types*: 2 Asset, 2 Liability, 2 Revenue, 2 Expense. No Equity accounts seeded.

2. **Database Models & Constraints**:
   - **Payout Minimum** (`database\src\psychhub_db\models\finance\__init__.py` Line 230–232):
     ```python
     CheckConstraint(
         "total_amount >= 1000.00", name="ck_payout_minimum_amount"
     ),
     ```
   - **Earning Calculation Invariant** (`database\src\psychhub_db\models\payments\__init__.py` Line 534–536):
     ```python
     CheckConstraint(
         "net_earning = gross_amount - platform_commission - processing_fee",
         name="ck_earning_net_calculation",
     ),
     ```
   - **Subscription Plan Constraints** (`database\src\psychhub_db\models\payments\__init__.py` Line 364–369):
     ```python
     CheckConstraint("price >= 0", name="ck_plan_non_negative_price"),
     CheckConstraint(
         "billing_interval IN ('monthly', 'quarterly', 'annual')",
         name="ck_plan_billing_interval",
     ),
     ```

3. **Database Triggers** (`database\alembic\versions\031e6e8c762e_initial_schema.py`):
   - `trg_ledger_transaction_balance` (Lines 1347–1351 executing `check_ledger_transaction_balance()`): Enforces that when `is_posted` becomes TRUE, `v_count >= 2` and `v_debits = v_credits`.
   - `trg_ledger_entry_immutable` (Lines 1379–1383 executing `enforce_posted_ledger_immutability()`): Forbids `UPDATE` or `DELETE` on `ledger_entries` for transactions where `is_posted = TRUE`.

4. **Phase 3 Working Proposal Baseline Figures** (`ORIGINAL_REQUEST.md` Line 201):
   - Monthly subscription: KES 1,000.00
   - Annual subscription: KES 10,000.00
   - Programme commission: 10%
   - Session commission: 10%
   - Minimum payout: KES 1,000.00
   - Payout frequency: Monthly

---

## 2. Logic Chain

1. **Reconciliation of Minimum Payout**:
   - Observation: Phase 3 proposed KES 1,000.00. Phase 5 database model `payouts` specifies `CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")`.
   - Inference: The minimum payout threshold is 100% reconciled and mechanically enforced by PostgreSQL.

2. **Reconciliation of Monthly Subscription**:
   - Observation: Phase 3 proposed flat KES 1,000.00. Phase 5 seeds 3 plans at KES 2,500.00, KES 5,000.00, and KES 9,000.00.
   - Inference: Phase 5 abandoned the single-tier flat rate in favor of a 3-tier value model. This represents an escalation of +150% to +800%. Because this changes the financial onboarding barrier for practitioners, it cannot be hardcoded without Product Owner / Finance approval.

3. **Reconciliation of Annual Subscription**:
   - Observation: Phase 3 proposed KES 10,000.00. Phase 5 seeds zero annual plans, though the schema constraint supports `'annual'`.
   - Inference: Annual subscription capability exists at the database constraint level, but has been omitted from reference seed data. Billing engines cannot offer annual billing until seed plans are introduced.

4. **Reconciliation of Commissions**:
   - Observation: Phase 3 proposed 10% for sessions and 10% for programmes. Phase 5 seeds `standard_session_commission` at 10%, `standard_programme_commission` at 15%, and `premium_session_commission` at 7%.
   - Inference: Session commission matches the 10% baseline for standard professionals, while offering a 3% discount to premium tier subscribers. Programme commission reflects a deliberate 5% higher take-rate (15%) for educational content. This requires commercial confirmation from Finance.

5. **Reconciliation of Processing Fees**:
   - Observation: Check constraint `ck_earning_net_calculation` mandates `net_earning = gross_amount - platform_commission - processing_fee`. Account `5000` is seeded as "Payment Gateway Processing Fees" (`expense`, `debit`).
   - Inference: If processing fees are subtracted from professional earnings, the professional absorbs the fee. However, booking the gateway fee to Platform Expense Account `5000` implies the platform absorbs the fee. This operational accounting contradiction must be resolved by Finance.

---

## 3. Caveats

1. **Absence of Separate Fee Configuration Tables**: Transaction fees (e.g., graduated Safaricom M-Pesa B2C tariff bands) are not modeled in relational seed tables; they must be managed via provider-specific adapter configuration or calculation services.
2. **Multi-Currency Operation**: While the schema uses `String(3)` for currency across all models, all seed data (plans, rules, COA) is configured exclusively in `KES`. Cross-border USD operations will require seeding corresponding USD accounts and rules.
3. **No Migration Modifications Made**: In strict adherence to Wave 1 restrictions, no SQL migrations or Python seed files were edited during this investigation.

---

## 4. Conclusion

- The Phase 5 database establishes a robust, highly constrained financial foundation (enforcing zero-sum ledger balancing, entry immutability, payout minimums, and net earning calculations).
- Commercial reconciliation reveals **1 full match** (minimum payout KES 1,000), **1 operational alignment** (payout frequency and M-Pesa B2C rail), **2 major price/tariff discrepancies** (subscription tiers 2.5k–9k vs 1k, programme commission 15% vs 10%), **1 omission** (annual subscription plans), and **1 accounting policy ambiguity** (gateway fee absorption).
- All 8 identified discrepancies have been catalogued in `survey_seeds_commercial.md` alongside 6 concrete decisions requiring Product Owner and Finance sign-off (DEC-COMM-01 through DEC-COMM-06). Group E specification authors (BE-WS10 and BE-WS11) can safely proceed by parameterizing these commercial tariffs rather than embedding disputed values.

---

## 5. Verification Method

To independently verify the observations and conclusions in this report:

1. **Verify Database Seeds**:
   - Inspect `database\src\psychhub_db\seeds\run_seeds.py`:
     - Lines 40–44 for `SUBSCRIPTION_PLANS`
     - Lines 47–51 for `COMMISSION_RULES`
     - Lines 71–80 for `LEDGER_ACCOUNTS`
     - Lines 33–37 for `PAYMENT_PROVIDERS`
2. **Verify Database Constraints & Triggers**:
   - Inspect `database\src\psychhub_db\models\finance\__init__.py`:
     - Line 230: `CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")`
   - Inspect `database\src\psychhub_db\models\payments\__init__.py`:
     - Line 534: `CheckConstraint("net_earning = gross_amount - platform_commission - processing_fee", name="ck_earning_net_calculation")`
   - Inspect `database\alembic\versions\031e6e8c762e_initial_schema.py`:
     - Lines 1347–1351: `trg_ledger_transaction_balance`
     - Lines 1379–1383: `trg_ledger_entry_immutable`
3. **Verify Financial Invariants Test Suite**:
   - Inspect `database\tests\finance\test_ledger_balancing.py` to confirm double-entry balancing and immutability assertions.
   - Inspect `database\tests\finance\test_payment_idempotency.py` to confirm duplicate webhook bypass and refund ceiling enforcement.
4. **Invalidation Conditions**:
   - This report would be invalidated if additional seed files or configuration files outside `run_seeds.py` exist in the repository that define alternate subscription plans or annual rates. Search confirmed `run_seeds.py` is the sole seed definition file in the workspace.
