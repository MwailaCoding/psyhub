# Phase 5 Database Models, Constraints, Enums & Migrations Survey
## Group E: Payments, Subscriptions, Commissions, Ledger, Earnings & Payouts

**Document Identifier:** `SURVEY-E1-MODELS-MIGRATIONS-v1.0`  
**Author:** Explorer Subagent `explorer_survey_e1` (Group E)  
**Parent Orchestrator:** `orchestrator_group_e` (`b44cc75b-e03e-4759-a1e4-86680d14d20b`)  
**Timestamp:** 2026-11-10T15:15:00Z  
**Integrity Mode:** Development (Read-Only Survey)  
**Governing Codebase Paths:**
- `database/src/psychhub_db/models/payments/__init__.py`
- `database/src/psychhub_db/models/finance/__init__.py`
- `database/src/psychhub_db/core/` (`base.py`, `types.py`)
- `database/src/psychhub_db/security/` (`apply_rls.py`, `roles.sql`)
- `database/src/psychhub_db/seeds/` (`run_seeds.py`)
- `database/alembic/` (`alembic.ini`, `env.py`, `versions/031e6e8c762e_initial_schema.py`)

---

## 1. Executive Summary

This survey provides an exhaustive, verified engineering investigation of the database baseline established in Phase 5 for PsychHub's payment processing, professional subscriptions, platform commissions, double-entry financial ledger, professional earnings, and payouts.

### Key Architectural Findings:
1. **Model Architecture**: Domain 5 is split into two distinct subpackages within `psychhub_db.models`:
   - `psychhub_db.models.payments`: Covers 10 entities: `PaymentProvider`, `Payment`, `ProviderEvent`, `FinancialObligation`, `PaymentAllocation`, `Refund`, `SubscriptionPlan`, `ProfessionalSubscription`, `CommissionRule`, and `ProfessionalEarning`.
   - `psychhub_db.models.finance`: Covers 6 entities: `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout`, `PayoutItem`, and `ReconciliationRecord`.
2. **Schema Baseline & Migrations**: A single authoritative initial Alembic revision exists: `031e6e8c762e_initial_schema.py` (`down_revision = None`), which creates all 85 tables across the entire PsychHub system, registers PostgreSQL triggers for ledger balance and immutability, and configures the `btree_gist` extension.
3. **Enum Representation**: Enums are **not** PostgreSQL native `ENUM` types or Python `enum.Enum` classes in the ORM. Instead, all domain status and type classifications are defined as `String(N)` columns bounded by explicit SQL `CheckConstraint` clauses. Phase 6 backend services must define matching Python `StrEnum` or Pydantic enums.
4. **Missing Invoice Model**: The database contains **no `invoices` table** and no `InvoiceStatus` enum. Subscription billing, programme purchases, and session bookings rely on `FinancialObligation`, `Payment`, and `PaymentAllocation` records. Invoicing is either handled dynamically or must be explicitly mapped to obligation/allocation records.
5. **Double-Entry Ledger Integrity**: The double-entry ledger enforces strict zero-sum balancing via a PostgreSQL trigger (`trg_ledger_transaction_balance`) on `ledger_transactions` before update to `is_posted = True`, requiring at least 2 entries and debits equal to credits. Posted entries are rendered immutable via `trg_ledger_entry_immutable` on `ledger_entries`.
6. **Row-Level Security (RLS)**: PostgreSQL RLS is **not enabled** on any financial or payment tables. RLS is confined to clinical and safeguarding tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`). Tenant and user isolation on financial tables is strictly enforced via foreign keys (`payer_user_id`, `debtor_user_id`, `professional_profile_id`) in application queries.
7. **Money & Precision Standards**: All monetary values use fixed-point `Numeric(12, 2)` representing currency amounts up to 9,999,999,999.99 with exact 2-decimal precision. Floating-point types are strictly forbidden by custom domain types (`StrictNumeric`, `Money`). Default currency is ISO 4217 `"KES"`.

---

## 2. Complete Table & Column Catalogue

Below is the definitive catalog of all 16 tables in Domain 5, extracted directly from SQLAlchemy 2.x declarative metadata and verified against `031e6e8c762e_initial_schema.py`.

### 2.1 Payments Domain (`psychhub_db.models.payments`)

#### 1. Table: `payment_providers` (Model: `PaymentProvider`)
Registry of payment gateways and mobile money channels (e.g., Safaricom M-Pesa C2B/B2C, card gateways).

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | RFC 4122 UUID v4 |
| `code` | `String(32)` | `str` | NO | - | None | Unique provider code (e.g. `mpesa_c2b`) |
| `name` | `String(128)` | `str` | NO | - | None | Human-readable name |
| `provider_type` | `String(32)` | `str` | NO | - | `'mobile_money'` | Classification (`ck_provider_type`) |
| `configuration_ref` | `String(256)` | `str` | YES | - | None | External config reference (never secrets) |
| `is_active` | `Boolean` | `bool` | NO | - | `True` | Active routing status |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |

- **Check Constraints:**
  - `ck_payment_providers_ck_provider_type`: `provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`
- **Unique Constraints:**
  - `uq_payment_providers_code` on `('code')`
- **Indexes:** None (lookup by unique `code` or PK `id`)

---

#### 2. Table: `payments` (Model: `Payment`)
Core payment entity recording all incoming customer payment attempts and completed transactions.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Unique payment identifier |
| `payment_reference`| `String(64)` | `str` | NO | - | None | Unique external/internal payment reference |
| `provider_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> payment_providers.id` (RESTRICT) |
| `payer_user_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> users.id` (RESTRICT) |
| `amount` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Payment amount (> 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | ISO 4217 currency code |
| `payment_purpose` | `String(32)` | `str` | NO | - | `'programme_purchase'` | Intent (`ck_payment_purpose`) |
| `status` | `String(32)` | `str` | NO | - | `'initiated'` | Lifecycle state (`ck_payment_status`) |
| `failure_reason` | `Text` | `str` | YES | - | None | Provider error details on failure |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Timestamp initiated |
| `updated_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Timestamp updated |

- **Check Constraints:**
  - `ck_payments_ck_payment_positive_amount`: `amount > 0`
  - `ck_payments_ck_payment_status`: `status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`
  - `ck_payments_ck_payment_purpose`: `payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`
- **Unique Constraints:**
  - `uq_payments_payment_reference` on `('payment_reference')`
- **Indexes:**
  - `ix_payments_payer_status`: `['payer_user_id', 'status']`
  - `ix_payments_created_at`: `['created_at']`
- **ORM Relationships:**
  - `allocations`: `1:N` relationship to `PaymentAllocation` (`back_populates="payment"`)

---

#### 3. Table: `provider_events` (Model: `ProviderEvent`)
Immutable audit log of inbound provider webhooks/callbacks providing idempotency protection.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Event log PK |
| `provider_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> payment_providers.id` (RESTRICT) |
| `event_id` | `String(128)` | `str` | NO | - | None | Provider-assigned event identifier |
| `idempotency_key` | `String(128)` | `str` | NO | - | None | Unique hash/token preventing duplicate processing |
| `event_type` | `String(64)` | `str` | NO | - | None | E.g. `c2b_callback`, `b2c_result` |
| `payload` | `Text` | `str` | NO | - | None | Raw webhook payload (JSON/XML) |
| `processing_status`| `String(32)` | `str` | NO | - | `'received'` | State (`ck_provider_event_status`) |
| `error_details` | `Text` | `str` | YES | - | None | Processing error trace if failed |
| `processed_at` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Timestamp processing finalized |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Timestamp received |

- **Check Constraints:**
  - `ck_provider_events_ck_provider_event_status`: `processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`
- **Unique Constraints:**
  - `uq_provider_events_idempotency_key` on `('idempotency_key')`
- **Indexes:**
  - `ix_provider_events_provider_type`: `['provider_id', 'event_type']`

---

#### 4. Table: `financial_obligations` (Model: `FinancialObligation`)
Represents an amount due by a user for a specific service or resource (e.g. programme purchase, booking fee).

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Obligation PK |
| `debtor_user_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> users.id` (RESTRICT) |
| `obligation_type` | `String(32)` | `str` | NO | - | None | E.g. `programme_enrolment`, `booking_session` |
| `target_type` | `String(32)` | `str` | NO | - | `'programme'` | Polymorphic target entity discriminator |
| `target_id` | `UUID` | `uuid.UUID` | NO | - | None | Target PK (`programmes.id`, `bookings.id`) |
| `amount_due` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Total billed amount (> 0) |
| `amount_paid` | `Numeric(12, 2)` | `Decimal` | NO | - | `Decimal('0.00')` | Cumulative allocated amount (>= 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency code |
| `status` | `String(32)` | `str` | NO | - | `'pending'` | Lifecycle state (`ck_obligation_status`) |
| `due_date` | `DateTime(timezone=True)` | `datetime` | NO | - | None | Payment due deadline |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |
| `updated_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Last modified timestamp |

- **Check Constraints:**
  - `ck_financial_obligations_ck_obligation_positive_amount`: `amount_due > 0`
  - `ck_financial_obligations_ck_obligation_paid_non_negative`: `amount_paid >= 0`
  - `ck_financial_obligations_ck_obligation_status`: `status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`
- **Unique Constraints:** None
- **Indexes:**
  - `ix_obligations_debtor_status`: `['debtor_user_id', 'status']`
- **ORM Relationships:**
  - `allocations`: `1:N` relationship to `PaymentAllocation` (`back_populates="obligation"`)

---

#### 5. Table: `payment_allocations` (Model: `PaymentAllocation`)
Bridge entity allocating money from a completed `Payment` to satisfy one or more `FinancialObligation` records.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Allocation PK |
| `payment_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> payments.id` (RESTRICT) |
| `obligation_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> financial_obligations.id` (RESTRICT) |
| `allocated_amount`| `Numeric(12, 2)` | `Decimal` | NO | - | None | Portion allocated (> 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |
| `allocated_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Timestamp allocated |

- **Check Constraints:**
  - `ck_payment_allocations_ck_alloc_positive_amount`: `allocated_amount > 0`
- **Unique Constraints:** None (supports multiple split allocations)
- **Indexes:**
  - `ix_allocations_payment`: `['payment_id']`
  - `ix_allocations_obligation`: `['obligation_id']`
- **ORM Relationships:**
  - `payment`: `N:1` relationship to `Payment` (`back_populates="allocations"`)
  - `obligation`: `N:1` relationship to `FinancialObligation` (`back_populates="allocations"`)

---

#### 6. Table: `refunds` (Model: `Refund`)
Tracks refund requests and payouts against specific payment allocations.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Refund PK |
| `refund_reference` | `String(64)` | `str` | NO | - | None | Unique business refund reference |
| `payment_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> payments.id` (RESTRICT) |
| `payment_allocation_id`| `UUID` | `uuid.UUID` | NO | FK | None | `-> payment_allocations.id` (RESTRICT) |
| `amount` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Refunded amount (> 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency code |
| `refund_type` | `String(16)` | `str` | NO | - | `'full'` | `full` or `partial` (`ck_refund_type`) |
| `status` | `String(32)` | `str` | NO | - | `'approved'` | State (`ck_refund_status`) |
| `reason` | `Text` | `str` | NO | - | None | Reason / audit justification |
| `requested_by_user_id`| `UUID` | `uuid.UUID` | NO | FK | None | `-> users.id` (Client or Staff requester) |
| `approved_by_user_id` | `UUID` | `uuid.UUID` | YES | FK | None | `-> users.id` (Finance manager approver) |
| `provider_refund_reference`| `String(128)`| `str` | YES | - | None | External provider transaction reference |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Initiated timestamp |
| `processed_at` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Completed timestamp |

- **Check Constraints:**
  - `ck_refunds_ck_refund_positive_amount`: `amount > 0`
  - `ck_refunds_ck_refund_type`: `refund_type IN ('full', 'partial')`
  - `ck_refunds_ck_refund_status`: `status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`
- **Unique Constraints:**
  - `uq_refunds_refund_reference` on `('refund_reference')`
- **Indexes:** None (indexed by PK and unique reference)

---

#### 7. Table: `subscription_plans` (Model: `SubscriptionPlan`)
Defines professional membership subscription tiers and recurring billing intervals.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Plan PK |
| `plan_code` | `String(32)` | `str` | NO | - | None | Unique tier code (e.g. `basic_pro`) |
| `name` | `String(128)` | `str` | NO | - | None | Display name |
| `description` | `Text` | `str` | YES | - | None | Marketing / feature description |
| `billing_interval` | `String(16)` | `str` | NO | - | `'monthly'` | Interval (`ck_plan_billing_interval`) |
| `price` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Recurring price (>= 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | ISO 4217 currency |
| `features` | `Text` | `str` | YES | - | None | JSON-serialized feature list |
| `is_active` | `Boolean` | `bool` | NO | - | `True` | Active for new subscribers |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |

- **Check Constraints:**
  - `ck_subscription_plans_ck_plan_non_negative_price`: `price >= 0`
  - `ck_subscription_plans_ck_plan_billing_interval`: `billing_interval IN ('monthly', 'quarterly', 'annual')`
- **Unique Constraints:**
  - `uq_subscription_plans_plan_code` on `('plan_code')`

---

#### 8. Table: `professional_subscriptions` (Model: `ProfessionalSubscription`)
Active, past-due, or cancelled subscription instance linking a professional to a plan.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Subscription PK |
| `professional_profile_id`| `UUID` | `uuid.UUID` | NO | FK | None | `-> professional_profiles.id` (RESTRICT) |
| `plan_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> subscription_plans.id` (RESTRICT) |
| `status` | `String(32)` | `str` | NO | - | `'active'` | State (`ck_subscription_status`) |
| `current_period_start`| `DateTime(timezone=True)` | `datetime` | NO | - | None | Start of active billing cycle |
| `current_period_end` | `DateTime(timezone=True)` | `datetime` | NO | - | None | End of active billing cycle |
| `cancel_at_period_end`| `Boolean` | `bool` | NO | - | `False` | Auto-renewal cancellation flag |
| `cancelled_at` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Timestamp explicitly cancelled |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Record created |
| `updated_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Record updated |

- **Check Constraints:**
  - `ck_professional_subscriptions_ck_subscription_status`: `status IN ('active', 'past_due', 'cancelled', 'expired')`
  - `ck_professional_subscriptions_ck_subscription_period_order`: `current_period_end > current_period_start`
- **Unique Constraints:** None
- **Indexes:**
  - `ix_prof_subscriptions_profile_status`: `['professional_profile_id', 'status']`

---

#### 9. Table: `commission_rules` (Model: `CommissionRule`)
Configurable platform commission rules specifying percentage and fixed cuts on transactions.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Rule PK |
| `rule_name` | `String(128)` | `str` | NO | - | None | Descriptive rule name |
| `target_type` | `String(32)` | `str` | NO | - | `'session'` | Scope (`ck_comm_target_type`) |
| `percentage_rate` | `Numeric(5, 2)` | `Decimal` | NO | - | `Decimal('10.00')` | Percentage (0.00 to 100.00) |
| `fixed_fee` | `Numeric(12, 2)` | `Decimal` | NO | - | `Decimal('0.00')` | Fixed flat fee (>= 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |
| `effective_from` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Validity window start |
| `effective_to` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Validity window end (optional) |
| `is_active` | `Boolean` | `bool` | NO | - | `True` | Active flag |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |

- **Check Constraints:**
  - `ck_commission_rules_ck_comm_rate_range`: `percentage_rate >= 0 AND percentage_rate <= 100`
  - `ck_commission_rules_ck_comm_fixed_fee_non_negative`: `fixed_fee >= 0`
  - `ck_commission_rules_ck_comm_target_type`: `target_type IN ('session', 'programme')`
- **Unique Constraints:** None

---

#### 10. Table: `professional_earnings` (Model: `ProfessionalEarning`)
Calculated net revenue accrued by a professional from a fulfilled session or programme sale.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Earning PK |
| `professional_profile_id`| `UUID` | `uuid.UUID` | NO | FK | None | `-> professional_profiles.id` (RESTRICT) |
| `source_type` | `String(32)` | `str` | NO | - | None | `session` or `programme` (`ck_earning_source_type`) |
| `source_id` | `UUID` | `uuid.UUID` | NO | - | None | ID of session or programme enrolment |
| `allocation_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> payment_allocations.id` (UNIQUE, RESTRICT) |
| `commission_rule_id`| `UUID` | `uuid.UUID` | YES | FK | None | `-> commission_rules.id` (RESTRICT) |
| `gross_amount` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Total customer payment (> 0) |
| `platform_commission`| `Numeric(12, 2)`| `Decimal` | NO | - | None | PsychHub platform cut (>= 0) |
| `processing_fee` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Payment gateway fee (>= 0) |
| `net_earning` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Net owed to professional |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |
| `status` | `String(32)` | `str` | NO | - | `'accrued'` | State (`ck_earning_status`) |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Timestamp calculated |

- **Check Constraints:**
  - `ck_professional_earnings_ck_earning_positive_gross`: `gross_amount > 0`
  - `ck_professional_earnings_ck_earning_commission_non_negative`: `platform_commission >= 0`
  - `ck_professional_earnings_ck_earning_fee_non_negative`: `processing_fee >= 0`
  - `ck_professional_earnings_ck_earning_net_calculation`: `net_earning = gross_amount - platform_commission - processing_fee`
  - `ck_professional_earnings_ck_earning_status`: `status IN ('accrued', 'available', 'paid_out', 'reversed')`
  - `ck_professional_earnings_ck_earning_source_type`: `source_type IN ('session', 'programme')`
- **Unique Constraints:**
  - `uq_professional_earnings_allocation_id` on `('allocation_id')` *(enforces 1:1 mapping between payment allocation and earning!)*
- **Indexes:**
  - `ix_earnings_profile_status`: `['professional_profile_id', 'status']`

---

### 2.2 Financial Ledger & Payouts Domain (`psychhub_db.models.finance`)

#### 11. Table: `ledger_accounts` (Model: `LedgerAccount`)
Chart-of-accounts master registry for double-entry bookkeeping.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Account PK |
| `account_code` | `String(64)` | `str` | NO | - | None | Unique GL account code (e.g. `1000`) |
| `account_name` | `String(128)` | `str` | NO | - | None | Name (e.g. `Cash & Payment Clearing`) |
| `account_type` | `String(32)` | `str` | NO | - | None | GL Type (`ck_ledger_account_type`) |
| `normal_balance` | `String(16)` | `str` | NO | - | `'debit'` | Normal polarity (`ck_ledger_normal_balance`) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |
| `parent_account_id`| `UUID` | `uuid.UUID` | YES | FK | None | `-> ledger_accounts.id` (Hierarchical chart) |
| `is_active` | `Boolean` | `bool` | NO | - | `True` | Active status |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |

- **Check Constraints:**
  - `ck_ledger_accounts_ck_ledger_account_type`: `account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')`
  - `ck_ledger_accounts_ck_ledger_normal_balance`: `normal_balance IN ('debit', 'credit')`
- **Unique Constraints:**
  - `uq_ledger_accounts_account_code` on `('account_code')`

---

#### 12. Table: `ledger_transactions` (Model: `LedgerTransaction`)
Header record for a balanced double-entry accounting journal transaction.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Transaction PK |
| `transaction_reference`| `String(64)`| `str` | NO | - | None | Unique journal reference |
| `transaction_type` | `String(32)` | `str` | NO | - | None | Classification (`ck_ledger_txn_type`) |
| `description` | `Text` | `str` | YES | - | None | Journal entry narrative |
| `source_document_type`| `String(64)` | `str` | NO | - | None | Polymorphic source (e.g. `payment`, `payout`) |
| `source_document_id` | `UUID` | `uuid.UUID` | NO | - | None | PK of source business entity |
| `is_posted` | `Boolean` | `bool` | NO | - | `False` | Posting flag (triggers balance validation) |
| `posted_at` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Timestamp posted (set by trigger or app) |
| `voided_at` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Timestamp voided |
| `voided_by_transaction_id`| `UUID` | `uuid.UUID` | YES | FK | None | `-> ledger_transactions.id` (Reversal link) |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |

- **Check Constraints:**
  - `ck_ledger_transactions_ck_ledger_txn_type`: `transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')`
- **Unique Constraints:**
  - `uq_ledger_transactions_transaction_reference` on `('transaction_reference')`
- **Indexes:**
  - `ix_ledger_txn_source`: `['source_document_type', 'source_document_id']`
  - `ix_ledger_txn_posted`: `['is_posted']`
- **ORM Relationships:**
  - `entries`: `1:N` relationship to `LedgerEntry` (`back_populates="transaction"`)

---

#### 13. Table: `ledger_entries` (Model: `LedgerEntry`)
Debit or credit line items belonging to a `LedgerTransaction`.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Entry PK |
| `transaction_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> ledger_transactions.id` (RESTRICT) |
| `account_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> ledger_accounts.id` (RESTRICT) |
| `entry_type` | `String(16)` | `str` | NO | - | None | `debit` or `credit` (`ck_entry_type`) |
| `amount` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Positive line amount (> 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Line currency |
| `description` | `Text` | `str` | YES | - | None | Line narrative |
| `sequence_order` | `Integer` | `int` | NO | - | `1` | Presentation sequence |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Creation timestamp |

- **Check Constraints:**
  - `ck_ledger_entries_ck_entry_positive_amount`: `amount > 0`
  - `ck_ledger_entries_ck_entry_type`: `entry_type IN ('debit', 'credit')`
- **Unique Constraints:** None
- **Indexes:**
  - `ix_ledger_entry_transaction`: `['transaction_id']`
  - `ix_ledger_entry_account`: `['account_id']`
- **ORM Relationships:**
  - `transaction`: `N:1` relationship to `LedgerTransaction` (`back_populates="entries"`)
  - `account`: `N:1` relationship to `LedgerAccount`

---

#### 14. Table: `payouts` (Model: `Payout`)
Batched disbursement of accrued earnings to a professional via M-Pesa B2C or bank.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Payout PK |
| `payout_reference` | `String(64)` | `str` | NO | - | None | Unique payout reference |
| `professional_profile_id`| `UUID` | `uuid.UUID` | NO | FK | None | `-> professional_profiles.id` (RESTRICT) |
| `total_amount` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Total disbursed amount (>= 1000.00) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |
| `payout_provider` | `String(32)` | `str` | NO | - | `'mpesa_b2c'` | Provider channel |
| `provider_payout_reference`| `String(128)`| `str` | YES | - | None | External provider transaction reference |
| `status` | `String(32)` | `str` | NO | - | `'scheduled'` | State (`ck_payout_status`) |
| `failure_reason` | `Text` | `str` | YES | - | None | Error reason if failed |
| `initiated_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Timestamp initiated |
| `completed_at` | `DateTime(timezone=True)` | `datetime` | YES | - | None | Timestamp confirmed |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Record created |

- **Check Constraints:**
  - `ck_payouts_ck_payout_minimum_amount`: `total_amount >= 1000.00` *(Database enforces KES 1,000 minimum payout threshold)*
  - `ck_payouts_ck_payout_status`: `status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')`
- **Unique Constraints:**
  - `uq_payouts_payout_reference` on `('payout_reference')`
- **Indexes:**
  - `ix_payouts_profile_status`: `['professional_profile_id', 'status']`
- **ORM Relationships:**
  - `items`: `1:N` relationship to `PayoutItem` (`back_populates="payout"`)

---

#### 15. Table: `payout_items` (Model: `PayoutItem`)
Individual earning item aggregated into a payout batch.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Item PK |
| `payout_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> payouts.id` (`ondelete='CASCADE'`) |
| `earning_id` | `UUID` | `uuid.UUID` | NO | FK | None | `-> professional_earnings.id` (UNIQUE, RESTRICT) |
| `amount` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Item amount (> 0) |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |

- **Check Constraints:**
  - `ck_payout_items_ck_payout_item_positive_amount`: `amount > 0`
- **Unique Constraints:**
  - `uq_payout_items_earning_id` on `('earning_id')` *(guarantees an earning cannot be included in more than one payout!)*
- **Indexes:** None
- **ORM Relationships:**
  - `payout`: `N:1` relationship to `Payout` (`back_populates="items"`)

---

#### 16. Table: `reconciliation_records` (Model: `ReconciliationRecord`)
Audit record of periodic ledger vs. gateway reconciliation runs.

| Column Name | SQLAlchemy Type | Python Type | Nullable | PK / FK | Default / Server Default | Description / Notes |
|:---|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | `uuid.UUID` | NO | PK | `uuid.uuid4` | Reconciliation PK |
| `reconciliation_reference`| `String(64)`| `str` | NO | - | None | Unique recon reference |
| `reconciliation_type` | `String(32)` | `str` | NO | - | None | E.g. `daily_gateway`, `monthly_payout` |
| `period_start` | `DateTime(timezone=True)` | `datetime` | NO | - | None | Period start timestamp |
| `period_end` | `DateTime(timezone=True)` | `datetime` | NO | - | None | Period end timestamp |
| `currency` | `String(3)` | `str` | NO | - | `'KES'` | Currency |
| `expected_total` | `Numeric(12, 2)` | `Decimal` | NO | - | None | System ledger expected total |
| `actual_total` | `Numeric(12, 2)` | `Decimal` | NO | - | None | Gateway statement actual total |
| `discrepancy` | `Numeric(12, 2)` | `Decimal` | NO | - | None | `actual_total - expected_total` |
| `status` | `String(32)` | `str` | NO | - | `'pending_review'` | State (`ck_recon_status`) |
| `notes` | `Text` | `str` | YES | - | None | Variance explanation / notes |
| `performed_by_user_id`| `UUID` | `uuid.UUID` | NO | FK | None | `-> users.id` (Staff / Auditor) |
| `created_at` | `DateTime(timezone=True)` | `datetime` | NO | - | `utcnow` | Run execution timestamp |

- **Check Constraints:**
  - `ck_reconciliation_records_ck_recon_period_order`: `period_end > period_start`
  - `ck_reconciliation_records_ck_recon_status`: `status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')`
- **Unique Constraints:**
  - `uq_reconciliation_records_reconciliation_reference` on `('reconciliation_reference')`
- **Indexes:** None

---

## 3. Domain Status & Type Enums Catalogue

The Phase 5 schema implements all status machines and entity types as **string check constraints** rather than PostgreSQL ENUMs. Below is the canonical inventory of all 17 enum types required by the domain.

| Enum / Concept | Target Column | Allowed Literal Values | Default Value | Recommended Phase 6 Python Enum |
|:---|:---|:---|:---|:---|
| **PaymentProviderType** | `payment_providers.provider_type` | `'mobile_money'`, `'card_gateway'`, `'bank_transfer'`, `'wallet'` | `'mobile_money'` | `class PaymentProviderType(StrEnum)` |
| **PaymentStatus** | `payments.status` | `'initiated'`, `'pending'`, `'completed'`, `'failed'`, `'cancelled'`, `'refunded'` | `'initiated'` | `class PaymentStatus(StrEnum)` |
| **PaymentPurpose** | `payments.payment_purpose` | `'programme_purchase'`, `'session_payment'`, `'subscription_payment'`, `'top_up'` | `'programme_purchase'` | `class PaymentPurpose(StrEnum)` |
| **ProviderEventStatus**| `provider_events.processing_status` | `'received'`, `'processing'`, `'processed'`, `'failed'`, `'duplicate'` | `'received'` | `class ProviderEventStatus(StrEnum)` |
| **ObligationStatus** | `financial_obligations.status` | `'pending'`, `'partially_paid'`, `'paid'`, `'cancelled'`, `'waived'` | `'pending'` | `class ObligationStatus(StrEnum)` |
| **RefundType** | `refunds.refund_type` | `'full'`, `'partial'` | `'full'` | `class RefundType(StrEnum)` |
| **RefundStatus** | `refunds.status` | `'approved'`, `'processing'`, `'completed'`, `'failed'`, `'rejected'` | `'approved'` | `class RefundStatus(StrEnum)` |
| **BillingInterval** | `subscription_plans.billing_interval` | `'monthly'`, `'quarterly'`, `'annual'` | `'monthly'` | `class BillingInterval(StrEnum)` |
| **SubscriptionStatus** | `professional_subscriptions.status` | `'active'`, `'past_due'`, `'cancelled'`, `'expired'` | `'active'` | `class SubscriptionStatus(StrEnum)` |
| **CommissionTargetType**| `commission_rules.target_type` | `'session'`, `'programme'` | `'session'` | `class CommissionTargetType(StrEnum)` |
| **EarningSourceType** | `professional_earnings.source_type` | `'session'`, `'programme'` | (none) | `class EarningSourceType(StrEnum)` |
| **EarningStatus** | `professional_earnings.status` | `'accrued'`, `'available'`, `'paid_out'`, `'reversed'` | `'accrued'` | `class EarningStatus(StrEnum)` |
| **LedgerAccountType** | `ledger_accounts.account_type` | `'asset'`, `'liability'`, `'equity'`, `'revenue'`, `'expense'` | (none) | `class LedgerAccountType(StrEnum)` |
| **LedgerNormalBalance**| `ledger_accounts.normal_balance` | `'debit'`, `'credit'` | `'debit'` | `class LedgerNormalBalance(StrEnum)` |
| **LedgerTransactionType**| `ledger_transactions.transaction_type`| `'payment_received'`, `'commission_earned'`, `'professional_payout'`, `'refund_issued'`, `'adjustment'`, `'reversal'` | (none) | `class LedgerTransactionType(StrEnum)` |
| **LedgerEntryType** | `ledger_entries.entry_type` | `'debit'`, `'credit'` | (none) | `class LedgerEntryType(StrEnum)` |
| **PayoutStatus** | `payouts.status` | `'scheduled'`, `'processing'`, `'completed'`, `'failed'`, `'cancelled'` | `'scheduled'` | `class PayoutStatus(StrEnum)` |
| **ReconciliationStatus**| `reconciliation_records.status` | `'pending_review'`, `'balanced'`, `'discrepancy_found'`, `'resolved'` | `'pending_review'` | `class ReconciliationStatus(StrEnum)` |

### Critical Finding: Absence of Invoices & InvoiceStatus
The Phase 5 database models do **not** contain an `invoices` table or an `InvoiceStatus` enum.
- In the commercial and operational workflows, billing for professional subscriptions and purchases is tracked via `financial_obligations`, `payments`, and `payment_allocations`.
- If an invoice artifact (PDF, HTML, or tax receipt) is required by commercial specifications, it must be synthesized from `FinancialObligation` and `PaymentAllocation` data or managed as an unpersisted view / R2 storage document, because modifying database tables is strictly prohibited during Wave 1.

---

## 4. Database-Level Constraints & Indexes Deep Dive

### 4.1 Unique Constraints & Financial Idempotency
Idempotency in the financial domain is backed by strict unique database constraints:
1. `uq_provider_events_idempotency_key` (`provider_events.idempotency_key`): Prevents multiple processing of identical provider webhooks or repeated callback retries.
2. `uq_payments_payment_reference` (`payments.payment_reference`): Enforces unique reference strings per payment initiation.
3. `uq_professional_earnings_allocation_id` (`professional_earnings.allocation_id`): Guarantees that a single `PaymentAllocation` can produce at most one `ProfessionalEarning` record, preventing double-crediting of professional earnings.
4. `uq_payout_items_earning_id` (`payout_items.earning_id`): Guarantees that an individual earning can never be attached to more than one `Payout` batch.
5. `uq_ledger_transactions_transaction_reference` (`ledger_transactions.transaction_reference`): Enforces uniqueness across all financial ledger journal entries.
6. `uq_ledger_accounts_account_code` (`ledger_accounts.account_code`): Prevents duplicate chart-of-accounts entries.
7. `uq_payouts_payout_reference` (`payouts.payout_reference`): Prevents duplicate payout disbursement references.
8. `uq_refunds_refund_reference` (`refunds.refund_reference`): Enforces unique refund tracking IDs.

### 4.2 Invariant Check Constraints
The database enforces core financial logic directly within the PostgreSQL engine:
- **Strict Positive Amounts**:
  - `payments.amount > 0`
  - `financial_obligations.amount_due > 0`
  - `payment_allocations.allocated_amount > 0`
  - `refunds.amount > 0`
  - `professional_earnings.gross_amount > 0`
  - `ledger_entries.amount > 0`
  - `payout_items.amount > 0`
- **Non-Negative Deductions**:
  - `financial_obligations.amount_paid >= 0`
  - `professional_earnings.platform_commission >= 0`
  - `professional_earnings.processing_fee >= 0`
  - `commission_rules.percentage_rate >= 0 AND percentage_rate <= 100`
  - `commission_rules.fixed_fee >= 0`
  - `subscription_plans.price >= 0`
- **Mathematical Invariant Check**:
  - `professional_earnings.net_earning = gross_amount - platform_commission - processing_fee` (Enforces mathematical reconciliation at the row level).
- **Minimum Payout Invariant**:
  - `payouts.total_amount >= 1000.00` (Database enforces KES 1,000 minimum threshold).
- **Temporal Order Invariants**:
  - `professional_subscriptions.current_period_end > current_period_start`
  - `reconciliation_records.period_end > period_start`

### 4.3 Referential Integrity & Cascade Rules
- **Cascade Delete**:
  - Only `payout_items.payout_id -> payouts.id` specifies `ondelete='CASCADE'`. Deleting an unposted/cancelled payout removes its item associations.
- **Restrict / No Action**:
  - All other foreign keys use standard `NO ACTION` (default in PostgreSQL), which forbids deleting parent records (`Payment`, `FinancialObligation`, `PaymentAllocation`, `LedgerAccount`, `LedgerTransaction`, `User`, `ProfessionalProfile`) while dependent financial child rows exist.

### 4.4 Index Coverage for Query Performance
- `ix_payments_payer_status` on `(payer_user_id, status)`: Fast lookups for client payment history and pending checkouts.
- `ix_payments_created_at` on `(created_at)`: Efficient range scans for financial audit and reconciliation.
- `ix_provider_events_provider_type` on `(provider_id, event_type)`: Fast webhook routing.
- `ix_obligations_debtor_status` on `(debtor_user_id, status)`: Rapid lookup of unpaid dues per client.
- `ix_allocations_payment` on `(payment_id)` and `ix_allocations_obligation` on `(obligation_id)`: Bidirectional join efficiency.
- `ix_prof_subscriptions_profile_status` on `(professional_profile_id, status)`: Professional subscription entitlement lookups.
- `ix_earnings_profile_status` on `(professional_profile_id, status)`: Payout aggregation queries (`status = 'accrued'`).
- `ix_payouts_profile_status` on `(professional_profile_id, status)`: Payout history and scheduling checks.
- `ix_ledger_txn_source` on `(source_document_type, source_document_id)`: Immediate reverse lookups from any domain entity to its corresponding journal entry.
- `ix_ledger_txn_posted` on `(is_posted)`: Ledger posting queue filtering.
- `ix_ledger_entry_transaction` on `(transaction_id)` and `ix_ledger_entry_account` on `(account_id)`: Balance calculation and ledger reporting performance.

---

## 5. Double-Entry Financial Ledger Schema & Invariants

### 5.1 Chart of Accounts (COA)
PsychHub uses a standardized General Ledger Chart of Accounts seeded via `database/src/psychhub_db/seeds/run_seeds.py`:

| Account Code | Account Name | Account Type | Normal Balance | Seeded Currency | Operational Purpose |
|:---|:---|:---|:---:|:---:|:---|
| `1000` | Cash & Payment Clearing (M-Pesa/Bank) | `asset` | `debit` | `KES` | Holding account for funds received from payment providers / clearing |
| `1100` | Accounts Receivable - Clients | `asset` | `debit` | `KES` | Accrued client obligations pending settlement |
| `2000` | Accounts Payable - Professionals | `liability` | `credit` | `KES` | Accrued professional net earnings owed for completed sessions/programmes |
| `2100` | Customer Unearned Revenue / Escrow | `liability` | `credit` | `KES` | Client advance payments held before service delivery/session completion |
| `4000` | Platform Commission Revenue | `revenue` | `credit` | `KES` | Earned platform transaction fee revenue (10% session / 15% programme) |
| `4100` | Subscription Revenue | `revenue` | `credit` | `KES` | Recurring monthly/annual professional subscription fee revenue |
| `5000` | Payment Gateway Processing Fees | `expense` | `debit` | `KES` | Provider processing costs absorbed or recorded by the platform |
| `5100` | Refunds & Adjustments Expense | `expense` | `debit` | `KES` | Compensations, dispute losses, and platform adjustments |

### 5.2 Journal Entry Lifecycle & Balancing Constraints
Financial transactions are modeled as header-line structures:
1. A `LedgerTransaction` is created in an unposted draft state (`is_posted = False`).
2. Two or more `LedgerEntry` line items are inserted, referencing `LedgerAccount` IDs with positive `amount` and `entry_type` (`debit` or `credit`).
3. To post the transaction, the service updates `is_posted = True`.
4. PostgreSQL Trigger `trg_ledger_transaction_balance` intercepts the `UPDATE`:

```sql
CREATE OR REPLACE FUNCTION check_ledger_transaction_balance()
RETURNS TRIGGER AS $$
DECLARE
    v_debits NUMERIC(12, 2);
    v_credits NUMERIC(12, 2);
    v_count INTEGER;
BEGIN
    -- Only validate when is_posted becomes TRUE
    IF NEW.is_posted = TRUE AND (OLD.is_posted IS NULL OR OLD.is_posted = FALSE) THEN
        SELECT 
            COALESCE(SUM(CASE WHEN entry_type = 'debit' THEN amount ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END), 0),
            COUNT(*)
        INTO v_debits, v_credits, v_count
        FROM ledger_entries
        WHERE transaction_id = NEW.id;

        IF v_count < 2 THEN
            RAISE EXCEPTION 'Posted ledger transaction % must have at least 2 entries (found %)', NEW.id, v_count;
        END IF;

        IF v_debits <> v_credits THEN
            RAISE EXCEPTION 'Ledger transaction % does not balance: total debits (%) <> total credits (%)', 
                NEW.id, v_debits, v_credits;
        END IF;

        NEW.posted_at := COALESCE(NEW.posted_at, clock_timestamp());
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ledger_transaction_balance
BEFORE UPDATE ON ledger_transactions
FOR EACH ROW
EXECUTE FUNCTION check_ledger_transaction_balance();
```

### 5.3 Immutability of Posted Entries
Once a transaction is posted, its ledger lines are locked at the database engine level via `trg_ledger_entry_immutable`:

```sql
CREATE OR REPLACE FUNCTION enforce_posted_ledger_immutability()
RETURNS TRIGGER AS $$
DECLARE
    v_posted BOOLEAN;
BEGIN
    IF TG_TABLE_NAME = 'ledger_transactions' THEN
        IF OLD.is_posted = TRUE THEN
            -- Only allow setting voided_at / voided_by_transaction_id
            IF NEW.is_posted <> OLD.is_posted OR NEW.transaction_reference <> OLD.transaction_reference OR NEW.transaction_type <> OLD.transaction_type THEN
                RAISE EXCEPTION 'Cannot modify core fields of a posted ledger transaction %', OLD.id;
            END IF;
        END IF;
    ELSIF TG_TABLE_NAME = 'ledger_entries' THEN
        SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = OLD.transaction_id;
        IF v_posted = TRUE THEN
            RAISE EXCEPTION 'Cannot update or delete ledger entry % belonging to posted transaction %', OLD.id, OLD.transaction_id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ledger_entry_immutable
BEFORE UPDATE OR DELETE ON ledger_entries
FOR EACH ROW
EXECUTE FUNCTION enforce_posted_ledger_immutability();
```

### 5.4 Architectural Observations & Subtleties for Group E
1. **Trigger Missing on `ledger_transactions`**: Although `enforce_posted_ledger_immutability()` includes logic for `TG_TABLE_NAME = 'ledger_transactions'` (preventing changes to `transaction_reference`, `transaction_type`, and `is_posted` once posted), the Alembic migration only attached the trigger to `ledger_entries` (`BEFORE UPDATE OR DELETE ON ledger_entries`). Group E backend services must therefore enforce transaction-header immutability in the application layer.
2. **Direct INSERT Bypass**: Because `trg_ledger_transaction_balance` is a `BEFORE UPDATE` trigger, inserting a `LedgerTransaction` directly with `is_posted = True` on initial insert would not execute the trigger. Group E ledger services must **always** insert transactions with `is_posted = False`, insert entries, and then update `is_posted = True` in a single database transaction.
3. **Multi-Currency Balancing**: The trigger sums debits and credits without partitioning by `currency`. Because PsychHub supports multiple currencies (`KES`, `USD`, etc.), the service layer must enforce that all entries within a single `LedgerTransaction` share identical currency codes before posting.

---

## 6. Security, Isolation & Row-Level Security (RLS) Analysis

### 6.1 PostgreSQL Row-Level Security (RLS)
Inspection of `database/src/psychhub_db/security/apply_rls.py` confirms:
- **Financial Tables Have NO Database-Level RLS**:
  - `payments`, `payment_allocations`, `financial_obligations`, `refunds`, `provider_events`, `subscription_plans`, `professional_subscriptions`, `commission_rules`, `professional_earnings`, `ledger_accounts`, `ledger_transactions`, `ledger_entries`, `payouts`, `payout_items`, `reconciliation_records` are **not** listed in `apply_rls.py`.
  - Database-level RLS in PsychHub is reserved exclusively for clinical and safeguarding tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`).

### 6.2 Application-Level Tenant and User Isolation
User and tenant isolation on financial tables is achieved strictly via foreign keys and application authorization:
- **Client Isolation**:
  - Inquiries for payment history or outstanding obligations filter strictly on `payments.payer_user_id = current_user.id` and `financial_obligations.debtor_user_id = current_user.id`.
- **Professional Isolation**:
  - Professional earnings, payouts, and subscriptions filter strictly on `professional_profile_id = current_professional.id`.
- **Administrative & Ledger Isolation**:
  - General ledger tables (`ledger_accounts`, `ledger_transactions`, `ledger_entries`) and reconciliation runs (`reconciliation_records`) have no individual user ownership. Access is restricted to users holding administrative/finance roles (`finance_manager`, `super_admin`) via FastAPI dependency injection guards.

### 6.3 Database Role Privileges (`database/src/psychhub_db/security/roles.sql`)
1. `db_migrator`: Schema owner with full DDL/DML. Runs Alembic migrations.
2. `db_app`: Runtime application user for the FastAPI connection pool. Has `SELECT`, `INSERT`, `UPDATE`, `DELETE` on all tables in `public`. Configured with `NOBYPASSRLS`.
3. `db_reporting`: Analytics/BI user. Has `SELECT` on all tables in `public` **except** sensitive clinical tables which are explicitly revoked (`REVOKE ALL ON ... FROM db_reporting`). Note: `db_reporting` has read access to all payments and finance tables for reporting.
4. `db_backup`: Maintenance user with `pg_read_all_data` and `BYPASSRLS` for snapshots.

---

## 7. Alembic Migrations & Schema Evolution

### 7.1 Migration Revision Details
- **Current Revision**: `031e6e8c762e`
- **Revision File**: `database/alembic/versions/031e6e8c762e_initial_schema.py`
- **Revises**: `None` (baseline root migration)
- **Branch / Down Revision**: None
- **Total Tables Created**: 85 tables

### 7.2 Migration Execution Environment (`env.py`)
- Configured with `compare_type=True` and `compare_server_default=True` for deterministic autogeneration.
- Online migration execution automatically executes:
  `CREATE EXTENSION IF NOT EXISTS btree_gist;`
  This extension is mandatory for temporal and exclusion constraints (e.g. `ex_slot_reservations_no_overlap` on `slot_reservations`).

### 7.3 Custom Migration Injections
The initial migration script contains manual SQL injections beyond pure table definitions:
1. Exclusion constraint on `slot_reservations` using GiST.
2. Function `check_ledger_transaction_balance()` and trigger `trg_ledger_transaction_balance`.
3. Function `enforce_posted_ledger_immutability()` and trigger `trg_ledger_entry_immutable`.
4. Function `check_recording_consent_before_insert()` and trigger `trg_check_recording_consent`.

---

## 8. Inter-Domain Integration & Related Model Interactions

The payment and finance domain interfaces directly with five other PsychHub domains:

```
                      +-------------------+
                      |       users       |
                      +---------+---------+
                                |
             +------------------+------------------+
             | (payer / debtor)                    | (user_id)
             v                                     v
   +-------------------+                +------------------------+
   |     payments      |                | professional_profiles  |
   +---------+---------+                +-----------+------------+
             |                                      |
             | (allocation)                         | (earner / payee / subscriber)
             v                                      v
   +-------------------+                +------------------------+
   |payment_allocations| -------------> | professional_earnings  |
   +---------+---------+                +-----------+------------+
             |                                      |
             |                                      | (aggregated into)
             v                                      v
+------------------------+              +------------------------+
| financial_obligations  |              |        payouts         |
+------------------------+              +-----------+------------+
  | (target_id)                                     |
  +-----------------------+                         | (payout_id)
  |                       |                         v
  v                       v             +------------------------+
+-----------+       +-----------+       |      payout_items      |
|programmes |       | bookings  |       +------------------------+
+-----------+       +-----+-----+
                          |
                          v
                    +-----------+
                    | sessions  |
                    +-----------+
```

### 8.1 Identity & Access (`psychhub_db.models.identity.User`)
- `payments.payer_user_id -> users.id`
- `financial_obligations.debtor_user_id -> users.id`
- `refunds.requested_by_user_id -> users.id`
- `refunds.approved_by_user_id -> users.id`
- `reconciliation_records.performed_by_user_id -> users.id`

### 8.2 Professionals (`psychhub_db.models.professionals.ProfessionalProfile`)
- `professional_subscriptions.professional_profile_id -> professional_profiles.id`
- `professional_earnings.professional_profile_id -> professional_profiles.id`
- `payouts.professional_profile_id -> professional_profiles.id`
- `programmes.creator_profile_id -> professional_profiles.id`
- `bookings.professional_profile_id -> professional_profiles.id`

### 8.3 Marketplace & Programmes (`psychhub_db.models.marketplace`)
- `Programme` (`programmes`):
  - `price`: `Numeric(12, 2)` (>= 0)
  - `pricing_type`: `'free'` or `'paid'`
  - `currency`: `String(3)`
  - Linked polymorphically via `financial_obligations.target_type = 'programme'` and `target_id = programmes.id`.
- `Enrolment` (`enrolments`):
  - `payment_allocation_id`: `UUID`, nullable. Loose reference to `payment_allocations.id` (without an explicit foreign key in DDL).
  - Fulfilment rule: Creating or activating an enrolment for a paid programme requires a valid `payment_allocation_id` linked to a completed payment.

### 8.4 Bookings & Sessions (`psychhub_db.models.bookings`)
- `Booking` (`bookings`):
  - `price_snapshot`: `Numeric(12, 2)`
  - `currency_snapshot`: `String(3)`
  - `status`: `'pending'`, `'confirmed'`, `'cancelled'`, `'completed'`, `'rescheduled'`, `'no_show'`
  - Linked polymorphically via `financial_obligations.target_type = 'booking'` and `target_id = bookings.id`.
- `SessionModel` (`sessions`):
  - `session_status`: `'scheduled'`, `'in_progress'`, `'completed'`, `'cancelled'`, `'missed'`
  - Earning accrual rule: When a session transitions to `session_status = 'completed'`, the backend triggers creation of a `ProfessionalEarning` with `source_type = 'session'` and `source_id = sessions.id`.

---

## 9. Seed Data & Commercial Reconciliation Matrix

Below is the verified discrepancy matrix between Phase 5 database seeds (`database/src/psychhub_db/seeds/run_seeds.py`) and Phase 3 commercial working proposals.

| Domain Item | Phase 3 Working Proposal | Phase 5 Seed (`run_seeds.py`) | Discrepancy Status | Required Group E Action |
|:---|:---|:---|:---:|:---|
| **Basic Subscription** | KES 1,000 monthly / KES 10,000 annual | `basic_pro`: KES 2,500 monthly | **MISMATCH** (+150%) | Catalogue in Commercial Discrepancy Register; do not hardcode tariffs as fixed business rules. |
| **Standard Subscription** | Not specified in Phase 3 | `standard_pro`: KES 5,000 monthly | **NEW TIER** | Flag for PO / Commercial confirmation. |
| **Premium Subscription** | Not specified in Phase 3 | `premium_pro`: KES 9,000 monthly | **NEW TIER** | Flag for PO / Commercial confirmation. |
| **Session Commission** | 10% | `standard_session_commission`: 10.00% | **MATCH** | Aligns with standard proposal. Premium tier introduces 7.00%. |
| **Programme Commission**| 10% | `standard_programme_commission`: 15.00% | **MISMATCH** (+50%) | Catalogue in Commercial Discrepancy Register. Requires Finance sign-off. |
| **Minimum Payout** | KES 1,000 | `ck_payout_minimum_amount`: 1000.00 | **MATCH** | Hardcoded at database level in CheckConstraint. |
| **Payout Frequency** | Monthly | Not constrained in database | **FLEXIBLE** | Application scheduling rule. |
| **Chart of Accounts** | Not detailed in Phase 3 | 8 Canonical GL Accounts (1000, 1100, 2000, 2100, 4000, 4100, 5000, 5100) | **PHASE 5 EXPANSION**| Adopt Phase 5 Chart of Accounts for all ledger posting specifications. |

---

## 10. Summary of Architectural Recommendations for Group E Specifications

1. **BE-WS10 (Payments & Transactions)**:
   - Base callback idempotency on `provider_events.idempotency_key` unique constraint.
   - Enforce payment state isolation: `Payment.status` transitions independently of `Booking.status` and `Enrolment.status`.
   - Fulfilment signals must require `Payment.status = 'completed'` with verified `ProviderEvent`. Prohibit any browser redirect-based fulfilment.
   - Create `FinancialObligation` first, record `Payment`, then link via `PaymentAllocation`.
2. **BE-WS11 (Subscriptions, Commissions, Ledger & Payouts)**:
   - For ledger transactions: Always insert `LedgerTransaction(is_posted=False)` and `LedgerEntry` records in a single database transaction, then update `is_posted = True` to trigger `trg_ledger_transaction_balance`.
   - Enforce single-currency constraint across entries within a transaction at the application service level.
   - For professional payouts: Enforce `total_amount >= 1000.00` and aggregate only earnings with `status = 'accrued'` and `status = 'available'`.
   - For invoices: Treat invoices as generated views/documents backed by `FinancialObligation` and `PaymentAllocation` records.
3. **Cross-Group Contracts**:
   - Publish obligation and allocation schemas to Group C (programmes) and Group D (bookings).
   - Coordinate with Group A on database session/transaction propagation and background jobs.
   - Coordinate with Group F on financial notification event payloads (`payment_confirmed`, `payout_completed`, `refund_issued`).
