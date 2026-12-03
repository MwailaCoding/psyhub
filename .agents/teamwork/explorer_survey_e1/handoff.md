# Handoff Report: Phase 5 Database Models & Migrations Survey
## Explorer Subagent `explorer_survey_e1` (Group E)

**Task**: Deeply investigate and document the Phase 5 database models, constraints, enums, tables, columns, relationships, indexes, and Alembic migrations for Payments, Subscriptions, Commissions, Ledger, Earnings, and Payouts.  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e1`  
**Primary Deliverable**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e1\survey_models_migrations.md`  
**Status**: COMPLETE (Hard Handoff)  
**Timestamp**: 2026-11-10T15:17:00Z  

---

### 1. Observation

Direct code observations from the repository:

1. **Domain 5 Package Partitioning**:
   - `database/src/psychhub_db/models/__init__.py:71-92`:
     - Exports `payments` models: `PaymentProvider`, `Payment`, `ProviderEvent`, `FinancialObligation`, `PaymentAllocation`, `Refund`, `SubscriptionPlan`, `ProfessionalSubscription`, `CommissionRule`, `ProfessionalEarning`.
     - Exports `finance` models: `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout`, `PayoutItem`, `ReconciliationRecord`.
   - Total of 16 tables across `payments` and `finance`.

2. **Schema Definition & Types**:
   - `database/src/psychhub_db/models/payments/__init__.py:37-548` and `database/src/psychhub_db/models/finance/__init__.py:37-326`:
     - Primary keys are RFC 4122 UUID v4 (`UUID(as_uuid=True)`, default `uuid.uuid4`).
     - Monetary amounts use `Numeric(12, 2)` throughout (`amount`, `amount_due`, `amount_paid`, `allocated_amount`, `price`, `percentage_rate`, `fixed_fee`, `gross_amount`, `platform_commission`, `processing_fee`, `net_earning`, `total_amount`, `expected_total`, `actual_total`, `discrepancy`).
     - Currencies default to `"KES"` (`String(3)`).

3. **Domain Statuses Enforced by String CheckConstraints (No Native ENUMs)**:
   - Grep search for `Enum` in `database/src/psychhub_db/` returned 0 matches.
   - Statuses and types are implemented via SQL `CheckConstraint`:
     - `payments.__table_args__`: `CheckConstraint("status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')", name="ck_payment_status")` (`payments/__init__.py:116-119`)
     - `payments.__table_args__`: `CheckConstraint("payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')", name="ck_payment_purpose")` (`payments/__init__.py:120-123`)
     - `financial_obligations.__table_args__`: `CheckConstraint("status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')", name="ck_obligation_status")` (`payments/__init__.py:221-224`)
     - `provider_events.__table_args__`: `CheckConstraint("processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')", name="ck_provider_event_status")` (`payments/__init__.py:165-168`)
     - `payouts.__table_args__`: `CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")` (`finance/__init__.py:230-232`)
     - `payouts.__table_args__`: `CheckConstraint("status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')", name="ck_payout_status")` (`finance/__init__.py:233-236`)
     - `ledger_transactions.__table_args__`: `CheckConstraint("transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')", name="ck_ledger_txn_type")` (`finance/__init__.py:119-123`)
     - `ledger_entries.__table_args__`: `CheckConstraint("entry_type IN ('debit', 'credit')", name="ck_entry_type")` (`finance/__init__.py:170-172`)

4. **Absence of Invoice Entity**:
   - Grep search across `database/` for `invoice` returned 0 matches. No `invoices` table exists in `psychhub_db` models or Alembic migrations.

5. **Double-Entry Ledger Balancing & Immutability Triggers**:
   - `database/alembic/versions/031e6e8c762e_initial_schema.py:1315-1351`:
     - Function `check_ledger_transaction_balance()`: When `NEW.is_posted = TRUE`, verifies `COUNT(*) >= 2` and `SUM(debit amount) = SUM(credit amount)`.
     - Trigger `trg_ledger_transaction_balance`: Attached `BEFORE UPDATE ON ledger_transactions FOR EACH ROW`.
   - `database/alembic/versions/031e6e8c762e_initial_schema.py:1357-1383`:
     - Function `enforce_posted_ledger_immutability()`: Raises exception if updating/deleting `ledger_entries` belonging to a posted transaction (`is_posted = TRUE`).
     - Trigger `trg_ledger_entry_immutable`: Attached `BEFORE UPDATE OR DELETE ON ledger_entries FOR EACH ROW`.
     - *Observation*: The function handles `TG_TABLE_NAME = 'ledger_transactions'`, but in line 1379, the trigger is created ONLY on `ledger_entries`, omitting a trigger on `ledger_transactions`.

6. **Row-Level Security (RLS) Baseline**:
   - `database/src/psychhub_db/security/apply_rls.py:22-33`:
     - `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` executed only for: `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents`.
     - Zero financial or payment tables are configured with RLS.
   - `database/src/psychhub_db/security/roles.sql:107`:
     - Application role `db_app` has `GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO db_app;`.

7. **Alembic Migration Single Baseline**:
   - `database/alembic/versions/031e6e8c762e_initial_schema.py:16-17`:
     - `revision = '031e6e8c762e'`, `down_revision = None`.
     - Single baseline migration creating all 85 tables and custom triggers.

8. **Seed Discrepancies**:
   - `database/src/psychhub_db/seeds/run_seeds.py:40-51`:
     - Subscription plans seeded: `basic_pro` (KES 2,500), `standard_pro` (KES 5,000), `premium_pro` (KES 9,000). (Phase 3 proposal had Basic at KES 1,000).
     - Commission rules seeded: `standard_session_commission` (10%), `standard_programme_commission` (15%), `premium_session_commission` (7%). (Phase 3 proposal had programme commission at 10%).

---

### 2. Logic Chain

1. From Observation 1, Domain 5 models are modularized into `payments` (transactions, obligations, allocations, refunds, subscriptions, commissions, earnings) and `finance` (accounts, transactions, entries, payouts, reconciliation). Group E specifications must map to these exact model classes without introducing duplicate accounting or payment structures.
2. From Observation 3, because PostgreSQL native ENUMs and Python Enum classes were not declared in Phase 5 models, backend services must define explicit Python `enum.StrEnum` classes matching the verbatim string literals in the database check constraints. Using any other string literal will trigger a database `CheckViolation` error upon insert or update.
3. From Observation 4, since there is no `invoices` table, invoice generation must either be modeled as an unpersisted document/view generated from `financial_obligations` and `payment_allocations`, or stored as metadata in Cloudflare R2 / background jobs without modifying database schemas (as Wave 1 prohibits DDL changes).
4. From Observation 5, the double-entry ledger is mechanically safeguarded at the database level:
   - When posting a journal entry (`is_posted` transition from `False` to `True`), the trigger aborts if debits do not equal credits or if fewer than 2 entries exist.
   - Modifying or deleting ledger entries for posted transactions is blocked by database exceptions.
   - However, because `trg_ledger_transaction_balance` is a `BEFORE UPDATE` trigger, inserting a transaction with `is_posted = True` initially would bypass the trigger. Therefore, the application service layer must enforce the draft-then-post workflow: insert unposted header + entries, then update `is_posted = True`.
   - Furthermore, because the immutability trigger was omitted on the `ledger_transactions` table, application code must guard against unauthorized modification of posted transaction headers.
5. From Observation 6, because PostgreSQL RLS is not active on financial tables, multi-tenant and user data isolation cannot rely on database RLS. Isolation must be strictly enforced in FastAPI route dependencies and SQLAlchemy query filters by querying against `payer_user_id`, `debtor_user_id`, and `professional_profile_id`.
6. From Observation 7, `031e6e8c762e` is the single source of truth for schema revisions. No further Alembic revisions exist, and Wave 1 mandates that no new migrations be authored.
7. From Observation 8, the tariff and commission discrepancies between Phase 3 and Phase 5 seeds require cataloging in the Commercial Discrepancy Register (Deliverable 15) for PO/Finance sign-off rather than hardcoding disputed values as permanent business logic.

---

### 3. Caveats

1. **Card Gateway Details**: `payment_providers` has a seed entry `card_gateway` (`Stripe / DPO Card Gateway`), but no card-specific columns (e.g. card brand, last 4 digits) exist. Per Wave 1 restrictions, no card gateway may be selected or finalized without explicit approval.
2. **Multi-Currency Balancing**: The trigger `check_ledger_transaction_balance()` does not group debits and credits by `currency`. If entries in mixed currencies have equal nominal amounts, the trigger would technically pass. Group E application services must enforce currency consistency per transaction.
3. **No Dynamic Invoice Model**: No caveats exist regarding the absence of `invoices`; this is confirmed across all models and migrations.

---

### 4. Conclusion

The Phase 5 database foundation for Payments and Finance is robust, highly constrained, and fully capable of supporting the Group E BE-WS10 and BE-WS11 engineering specifications without schema modifications.

Key architectural realities for Group E:
- **Table mapping**: 16 authoritative tables in `payments` and `finance` are completely mapped.
- **Idempotency**: Webhook idempotency is guaranteed by `provider_events.idempotency_key` (unique constraint). Double-crediting of earnings is prevented by `professional_earnings.allocation_id` (unique constraint). Duplicate payout inclusion is prevented by `payout_items.earning_id` (unique constraint).
- **Ledger Invariants**: Double-entry ledger zero-sum balance and entry immutability are enforced by PostgreSQL triggers. Service layer must follow draft-then-post lifecycle and enforce single-currency transactions.
- **Security**: Financial isolation is application-level (foreign key-driven) since PostgreSQL RLS is not applied to financial tables.
- **Commercial Policy**: Discrepancies between Phase 3 and Phase 5 seeds (Basic subscription KES 2,500 vs 1,000; programme commission 15% vs 10%) must be cataloged in the Discrepancy Register for PO approval.

All detailed schemas, constraints, column types, relationships, and seed mappings are fully documented in:  
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e1\survey_models_migrations.md`

---

### 5. Verification Method

To independently verify the observations and findings in this report, execute the following commands in PowerShell from the repository root:

1. **Verify All 16 Domain 5 Models and MetaData Reflection**:
   ```powershell
   @'
   import sys
   sys.path.insert(0, r"database/src")
   from psychhub_db.models.payments import *
   from psychhub_db.models.finance import *
   from psychhub_db.core.base import Base

   payments_tables = ["payment_providers", "payments", "provider_events", "financial_obligations", "payment_allocations", "refunds", "subscription_plans", "professional_subscriptions", "commission_rules", "professional_earnings"]
   finance_tables = ["ledger_accounts", "ledger_transactions", "ledger_entries", "payouts", "payout_items", "reconciliation_records"]

   for t in payments_tables + finance_tables:
       assert t in Base.metadata.tables, f"Table {t} missing from Base.metadata"
   print(f"Verified all {len(payments_tables) + len(finance_tables)} Domain 5 tables exist in Base.metadata!")
   '@ | & "database/venv/Scripts/python.exe" -
   ```

2. **Verify Check Constraints and Trigger Definitions in Migration**:
   ```powershell
   Select-String -Path "database/alembic/versions/031e6e8c762e_initial_schema.py" -Pattern "trg_ledger_transaction_balance", "trg_ledger_entry_immutable", "ck_payout_minimum_amount"
   ```

3. **Verify Absence of Invoices Table**:
   ```powershell
   Select-String -Path "database/src/psychhub_db/models/payments/__init__.py", "database/src/psychhub_db/models/finance/__init__.py" -Pattern "Invoice"
   ```
   *(Returns no matches, confirming absence).*

4. **Verify RLS Exclusion on Financial Tables**:
   ```powershell
   Get-Content "database/src/psychhub_db/security/apply_rls.py" | Select-String "ENABLE ROW LEVEL SECURITY"
   ```
   *(Confirms only 5 clinical/safeguarding tables have RLS enabled).*
