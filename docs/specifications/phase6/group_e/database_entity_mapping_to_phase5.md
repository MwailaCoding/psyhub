# Group E: Database Entity Mapping to Phase 5 Consolidated Baseline

**Document Identifier:** `PSYCHHUB-P6-WS10-WS11-MAP-DB-01`  
**Workstream:** BE-WS10 & BE-WS11 (Financial Architecture & Data Models)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/database_entity_mapping_to_phase5.md`  
**Phase 5 Package Reference:** `database/src/psychhub_db/models/payments` & `database/src/psychhub_db/models/finance`  
**Migration Baseline:** `database/alembic/versions/031e6e8c762e_initial_schema.py`  
**Wave 1 Compliance:** 100% Schema Preservation — Zero DDL Changes, Zero New Migrations  

---

## 1. Executive Summary & Mapping Principles

This document provides the definitive physical and logical database mapping for all 16 financial and payment entities established during Phase 5.

### Governing Rules:
1. **Zero Schema Modification**: Group E strictly consumes the existing SQLAlchemy 2.x declarative models and Alembic initial migration. No tables, columns, indexes, or constraints are added or altered during Wave 1.
2. **Fixed-Point Decimal Precision**: All currency amounts are stored using PostgreSQL `NUMERIC(12, 2)` mapped to Python `Decimal`. Floating-point arithmetic is forbidden.
3. **Absence of Invoices Table**: Invoicing is synthesized dynamically from `financial_obligations` and `payment_allocations` rather than introducing an unapproved `invoices` table.

---

## 2. Table-by-Table Technical Entity Catalogue

### 2.1 Payments Domain (`psychhub_db.models.payments`)

#### 1. `payment_providers` (Model: `PaymentProvider`)
Registry of payment gateways and mobile money channels.
- **Table Name:** `payment_providers`
- **Primary Key:** `id` (UUID v4)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `code`: `String(32)` (Unique, Not Null) — e.g. `'mpesa_c2b'`, `'mpesa_b2c'`
  - `name`: `String(128)` (Not Null)
  - `provider_type`: `String(32)` (Not Null, Default `'mobile_money'`)
  - `configuration_ref`: `String(256)` (Nullable) — Reference to vault config
  - `is_active`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints:**
  - `ck_payment_providers_ck_provider_type`: `provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`
  - `uq_payment_providers_code`: Unique on `('code')`

---

#### 2. `payments` (Model: `Payment`)
Records customer payment transactions and gateway attempts.
- **Table Name:** `payments`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `provider_id` $\rightarrow$ `payment_providers.id` (RESTRICT)
  - `payer_user_id` $\rightarrow$ `users.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `payment_reference`: `String(64)` (Unique, Not Null)
  - `provider_id`: `UUID` (FK, Not Null)
  - `payer_user_id`: `UUID` (FK, Not Null)
  - `amount`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `payment_purpose`: `String(32)` (Not Null, Default `'programme_purchase'`)
  - `status`: `String(32)` (Not Null, Default `'initiated'`)
  - `failure_reason`: `Text` (Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `updated_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_payments_ck_payment_positive_amount`: `amount > 0`
  - `ck_payments_ck_payment_status`: `status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`
  - `ck_payments_ck_payment_purpose`: `payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`
  - `uq_payments_payment_reference`: Unique on `('payment_reference')`
  - Indexes: `ix_payments_payer_status (payer_user_id, status)`, `ix_payments_created_at (created_at)`

---

#### 3. `provider_events` (Model: `ProviderEvent`)
Immutable webhook audit log enforcing idempotency.
- **Table Name:** `provider_events`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `provider_id` $\rightarrow$ `payment_providers.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `provider_id`: `UUID` (FK, Not Null)
  - `event_id`: `String(128)` (Not Null)
  - `idempotency_key`: `String(128)` (Unique, Not Null)
  - `event_type`: `String(64)` (Not Null)
  - `payload`: `Text` (Not Null) — Raw JSON/XML
  - `processing_status`: `String(32)` (Not Null, Default `'received'`)
  - `error_details`: `Text` (Nullable)
  - `processed_at`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_provider_events_ck_provider_event_status`: `processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`
  - `uq_provider_events_idempotency_key`: Unique on `('idempotency_key')`
  - Index: `ix_provider_events_provider_type (provider_id, event_type)`

---

#### 4. `financial_obligations` (Model: `FinancialObligation`)
Represents customer financial liability for services or programmes.
- **Table Name:** `financial_obligations`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `debtor_user_id` $\rightarrow$ `users.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `debtor_user_id`: `UUID` (FK, Not Null)
  - `obligation_type`: `String(32)` (Not Null)
  - `target_type`: `String(32)` (Not Null, Default `'programme'`)
  - `target_id`: `UUID` (Not Null)
  - `amount_due`: `Numeric(12, 2)` (Not Null)
  - `amount_paid`: `Numeric(12, 2)` (Not Null, Default `Decimal('0.00')`)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `status`: `String(32)` (Not Null, Default `'pending'`)
  - `due_date`: `DateTime(timezone=True)` (Not Null)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `updated_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_financial_obligations_ck_obligation_positive_amount`: `amount_due > 0`
  - `ck_financial_obligations_ck_obligation_paid_non_negative`: `amount_paid >= 0`
  - `ck_financial_obligations_ck_obligation_status`: `status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`
  - Index: `ix_obligations_debtor_status (debtor_user_id, status)`

---

#### 5. `payment_allocations` (Model: `PaymentAllocation`)
Links payments to satisfied obligations.
- **Table Name:** `payment_allocations`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `payment_id` $\rightarrow$ `payments.id` (RESTRICT)
  - `obligation_id` $\rightarrow$ `financial_obligations.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `payment_id`: `UUID` (FK, Not Null)
  - `obligation_id`: `UUID` (FK, Not Null)
  - `allocated_amount`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `allocated_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_payment_allocations_ck_alloc_positive_amount`: `allocated_amount > 0`
  - Indexes: `ix_allocations_payment (payment_id)`, `ix_allocations_obligation (obligation_id)`

---

#### 6. `refunds` (Model: `Refund`)
Tracks refund requests and settlements.
- **Table Name:** `refunds`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `payment_id` $\rightarrow$ `payments.id` (RESTRICT)
  - `payment_allocation_id` $\rightarrow$ `payment_allocations.id` (RESTRICT)
  - `requested_by_user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `approved_by_user_id` $\rightarrow$ `users.id` (Nullable, RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `refund_reference`: `String(64)` (Unique, Not Null)
  - `payment_id`: `UUID` (FK, Not Null)
  - `payment_allocation_id`: `UUID` (FK, Not Null)
  - `amount`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `refund_type`: `String(16)` (Not Null, Default `'full'`)
  - `status`: `String(32)` (Not Null, Default `'approved'`)
  - `reason`: `Text` (Not Null)
  - `requested_by_user_id`: `UUID` (FK, Not Null)
  - `approved_by_user_id`: `UUID` (FK, Nullable)
  - `provider_refund_reference`: `String(128)` (Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `processed_at`: `DateTime(timezone=True)` (Nullable)
- **Constraints:**
  - `ck_refunds_ck_refund_positive_amount`: `amount > 0`
  - `ck_refunds_ck_refund_type`: `refund_type IN ('full', 'partial')`
  - `ck_refunds_ck_refund_status`: `status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`
  - `uq_refunds_refund_reference`: Unique on `('refund_reference')`

---

#### 7. `subscription_plans` (Model: `SubscriptionPlan`)
Defines practitioner membership tiers.
- **Table Name:** `subscription_plans`
- **Primary Key:** `id` (UUID v4)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `plan_code`: `String(32)` (Unique, Not Null) — e.g. `'basic_pro'`, `'standard_pro'`, `'premium_pro'`
  - `name`: `String(128)` (Not Null)
  - `description`: `Text` (Nullable)
  - `billing_interval`: `String(16)` (Not Null, Default `'monthly'`)
  - `price`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `features`: `Text` (Nullable) — JSON string
  - `is_active`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints:**
  - `ck_subscription_plans_ck_plan_non_negative_price`: `price >= 0`
  - `ck_subscription_plans_ck_plan_billing_interval`: `billing_interval IN ('monthly', 'quarterly', 'annual')`
  - `uq_subscription_plans_plan_code`: Unique on `('plan_code')`

---

#### 8. `professional_subscriptions` (Model: `ProfessionalSubscription`)
Active practitioner subscription instances.
- **Table Name:** `professional_subscriptions`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT)
  - `plan_id` $\rightarrow$ `subscription_plans.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `plan_id`: `UUID` (FK, Not Null)
  - `status`: `String(32)` (Not Null, Default `'active'`)
  - `current_period_start`: `DateTime(timezone=True)` (Not Null)
  - `current_period_end`: `DateTime(timezone=True)` (Not Null)
  - `cancel_at_period_end`: `Boolean` (Not Null, Default `False`)
  - `cancelled_at`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `updated_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_professional_subscriptions_ck_subscription_status`: `status IN ('active', 'past_due', 'cancelled', 'expired')`
  - `ck_professional_subscriptions_ck_subscription_period_order`: `current_period_end > current_period_start`
  - Index: `ix_prof_subscriptions_profile_status (professional_profile_id, status)`

---

#### 9. `commission_rules` (Model: `CommissionRule`)
Configurable platform commission schedules.
- **Table Name:** `commission_rules`
- **Primary Key:** `id` (UUID v4)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `rule_name`: `String(128)` (Not Null)
  - `target_type`: `String(32)` (Not Null, Default `'session'`)
  - `percentage_rate`: `Numeric(5, 2)` (Not Null, Default `Decimal('10.00')`)
  - `fixed_fee`: `Numeric(12, 2)` (Not Null, Default `Decimal('0.00')`)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `effective_from`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `effective_to`: `DateTime(timezone=True)` (Nullable)
  - `is_active`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints:**
  - `ck_commission_rules_ck_comm_rate_range`: `percentage_rate >= 0 AND percentage_rate <= 100`
  - `ck_commission_rules_ck_comm_fixed_fee_non_negative`: `fixed_fee >= 0`
  - `ck_commission_rules_ck_comm_target_type`: `target_type IN ('session', 'programme')`

---

#### 10. `professional_earnings` (Model: `ProfessionalEarning`)
Calculated net revenue accrued by a practitioner.
- **Table Name:** `professional_earnings`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT)
  - `allocation_id` $\rightarrow$ `payment_allocations.id` (UNIQUE, RESTRICT)
  - `commission_rule_id` $\rightarrow$ `commission_rules.id` (Nullable, RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `source_type`: `String(32)` (Not Null)
  - `source_id`: `UUID` (Not Null)
  - `allocation_id`: `UUID` (FK, Unique, Not Null)
  - `commission_rule_id`: `UUID` (FK, Nullable)
  - `gross_amount`: `Numeric(12, 2)` (Not Null)
  - `platform_commission`: `Numeric(12, 2)` (Not Null)
  - `processing_fee`: `Numeric(12, 2)` (Not Null)
  - `net_earning`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `status`: `String(32)` (Not Null, Default `'accrued'`)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_professional_earnings_ck_earning_positive_gross`: `gross_amount > 0`
  - `ck_professional_earnings_ck_earning_commission_non_negative`: `platform_commission >= 0`
  - `ck_professional_earnings_ck_earning_fee_non_negative`: `processing_fee >= 0`
  - `ck_professional_earnings_ck_earning_net_calculation`: `net_earning = gross_amount - platform_commission - processing_fee`
  - `ck_professional_earnings_ck_earning_status`: `status IN ('accrued', 'available', 'paid_out', 'reversed')`
  - `ck_professional_earnings_ck_earning_source_type`: `source_type IN ('session', 'programme')`
  - `uq_professional_earnings_allocation_id`: Unique on `('allocation_id')`
  - Index: `ix_earnings_profile_status (professional_profile_id, status)`

---

### 2.2 Financial Ledger Domain (`psychhub_db.models.finance`)

#### 11. `ledger_accounts` (Model: `LedgerAccount`)
Chart of accounts master registry.
- **Table Name:** `ledger_accounts`
- **Primary Key:** `id` (UUID v4)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `account_code`: `String(64)` (Unique, Not Null) — e.g. `'1000'`, `'2000'`
  - `account_name`: `String(128)` (Not Null)
  - `account_type`: `String(32)` (Not Null)
  - `normal_balance`: `String(16)` (Not Null, Default `'debit'`)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `parent_account_id`: `UUID` (FK to `ledger_accounts.id`, Nullable)
  - `is_active`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints:**
  - `ck_ledger_accounts_ck_ledger_account_type`: `account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')`
  - `ck_ledger_accounts_ck_ledger_normal_balance`: `normal_balance IN ('debit', 'credit')`
  - `uq_ledger_accounts_account_code`: Unique on `('account_code')`

---

#### 12. `ledger_transactions` (Model: `LedgerTransaction`)
Header for balanced double-entry accounting transactions.
- **Table Name:** `ledger_transactions`
- **Primary Key:** `id` (UUID v4)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `transaction_reference`: `String(64)` (Unique, Not Null)
  - `transaction_type`: `String(32)` (Not Null)
  - `description`: `Text` (Nullable)
  - `source_document_type`: `String(64)` (Not Null) — e.g. `'payment'`, `'payout'`
  - `source_document_id`: `UUID` (Not Null)
  - `is_posted`: `Boolean` (Not Null, Default `False`)
  - `posted_at`: `DateTime(timezone=True)` (Nullable)
  - `voided_at`: `DateTime(timezone=True)` (Nullable)
  - `voided_by_transaction_id`: `UUID` (FK to `ledger_transactions.id`, Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_ledger_transactions_ck_ledger_txn_type`: `transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')`
  - `uq_ledger_transactions_transaction_reference`: Unique on `('transaction_reference')`
  - Indexes: `ix_ledger_txn_source (source_document_type, source_document_id)`, `ix_ledger_txn_posted (is_posted)`
- **Trigger:**
  - `trg_ledger_transaction_balance` (BEFORE UPDATE): Asserts $\text{COUNT} \ge 2$ and $\sum \text{Debits} = \sum \text{Credits}$.

---

#### 13. `ledger_entries` (Model: `LedgerEntry`)
Debit and credit line items for transactions.
- **Table Name:** `ledger_entries`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `transaction_id` $\rightarrow$ `ledger_transactions.id` (RESTRICT)
  - `account_id` $\rightarrow$ `ledger_accounts.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `transaction_id`: `UUID` (FK, Not Null)
  - `account_id`: `UUID` (FK, Not Null)
  - `entry_type`: `String(16)` (Not Null) — `'debit'` or `'credit'`
  - `amount`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `description`: `Text` (Nullable)
  - `sequence_order`: `Integer` (Not Null, Default `1`)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_ledger_entries_ck_entry_positive_amount`: `amount > 0`
  - `ck_ledger_entries_ck_entry_type`: `entry_type IN ('debit', 'credit')`
  - Indexes: `ix_ledger_entry_transaction (transaction_id)`, `ix_ledger_entry_account (account_id)`
- **Trigger:**
  - `trg_ledger_entry_immutable` (BEFORE UPDATE OR DELETE): Prohibits modifications if transaction `is_posted = True`.

---

#### 14. `payouts` (Model: `Payout`)
Batched disbursements to professionals.
- **Table Name:** `payouts`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `payout_reference`: `String(64)` (Unique, Not Null)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `total_amount`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `payout_provider`: `String(32)` (Not Null, Default `'mpesa_b2c'`)
  - `provider_payout_reference`: `String(128)` (Nullable)
  - `status`: `String(32)` (Not Null, Default `'scheduled'`)
  - `failure_reason`: `Text` (Nullable)
  - `initiated_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `completed_at`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - `ck_payouts_ck_payout_minimum_amount`: `total_amount >= 1000.00`
  - `ck_payouts_ck_payout_status`: `status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')`
  - `uq_payouts_payout_reference`: Unique on `('payout_reference')`
  - Index: `ix_payouts_profile_status (professional_profile_id, status)`

---

#### 15. `payout_items` (Model: `PayoutItem`)
Individual earning aggregated into a payout.
- **Table Name:** `payout_items`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `payout_id` $\rightarrow$ `payouts.id` (CASCADE on delete)
  - `earning_id` $\rightarrow$ `professional_earnings.id` (UNIQUE, RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `payout_id`: `UUID` (FK, Not Null)
  - `earning_id`: `UUID` (FK, Unique, Not Null)
  - `amount`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
- **Constraints:**
  - `ck_payout_items_ck_payout_item_positive_amount`: `amount > 0`
  - `uq_payout_items_earning_id`: Unique on `('earning_id')`

---

#### 16. `reconciliation_records` (Model: `ReconciliationRecord`)
Periodic clearing and settlement audit logs.
- **Table Name:** `reconciliation_records`
- **Primary Key:** `id` (UUID v4)
- **Foreign Keys:**
  - `performed_by_user_id` $\rightarrow$ `users.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `reconciliation_reference`: `String(64)` (Unique, Not Null)
  - `reconciliation_type`: `String(32)` (Not Null)
  - `period_start`: `DateTime(timezone=True)` (Not Null)
  - `period_end`: `DateTime(timezone=True)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `expected_total`: `Numeric(12, 2)` (Not Null)
  - `actual_total`: `Numeric(12, 2)` (Not Null)
  - `discrepancy`: `Numeric(12, 2)` (Not Null)
  - `status`: `String(32)` (Not Null, Default `'pending_review'`)
  - `notes`: `Text` (Nullable)
  - `performed_by_user_id`: `UUID` (FK, Not Null)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints:**
  - `ck_reconciliation_records_ck_recon_period_order`: `period_end > period_start`
  - `ck_reconciliation_records_ck_recon_status`: `status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')`
  - `uq_reconciliation_records_reconciliation_reference`: Unique on `('reconciliation_reference')`

---

## 3. Dynamic Invoice Synthesis Architecture (No `invoices` Table)

To fulfill commercial invoicing without violating the Wave 1 restriction against adding database tables:
1. **Dynamic Composition**:
   ```sql
   -- View query mapping obligations, payments, and allocations into invoice entities
   SELECT 
       fo.id AS obligation_id,
       'INV-' || TO_CHAR(fo.created_at, 'YYYYMM') || '-' || UPPER(SUBSTRING(fo.id::text, 1, 8)) AS invoice_number,
       fo.debtor_user_id,
       u.email AS debtor_email,
       fo.obligation_type,
       fo.target_type,
       fo.target_id,
       fo.amount_due AS subtotal_amount,
       fo.amount_paid AS paid_amount,
       (fo.amount_due - fo.amount_paid) AS balance_remaining,
       fo.currency,
       fo.status AS invoice_status,
       fo.due_date,
       fo.created_at AS invoice_date,
       p.payment_reference,
       p.status AS payment_status
   FROM financial_obligations fo
   JOIN users u ON u.id = fo.debtor_user_id
   LEFT JOIN payment_allocations pa ON pa.obligation_id = fo.id
   LEFT JOIN payments p ON p.id = pa.payment_id;
   ```
2. **Artifact Synthesis**: Invoice documents (PDF/HTML) are rendered just-in-time and cached as immutable files in object storage, tagged by `obligation_id`.
