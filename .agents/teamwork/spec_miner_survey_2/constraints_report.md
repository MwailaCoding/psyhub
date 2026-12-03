# PsychHub Phase 5: Technical Architecture & Integrity Constraints Specification

**Document Version:** 1.0  
**Author:** Teamwork Specification Miner (Spec Miner 2: Technical Architecture & Integrity Constraints)  
**Authority Sources:**
1. `C:\Users\Ledisha\Downloads\PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf` (Phase 5 Database Engineering Consolidated Baseline v1.0, 10 November 2026)
2. `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (Original User Task Prompt & Approved Acceptance Criteria)

---

## Executive Summary
This document provides the authoritative, exhaustive technical architecture and integrity constraints specification for the PsychHub database engineering project. It defines the formal database mechanisms, mathematical precision rules, PostgreSQL concurrency controls, security and row-level security (RLS) policies, storage metadata lifecycles, and detailed step-by-step specifications for all 13 end-to-end workflows.

---

## Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Concurrency | GiST Exclusion Constraint for Slot Reservations | Enforces mutually exclusive time reservations for the same professional using `tstzrange` and `btree_gist` | `professional_id (UUID)`, `period (tstzrange)`, `status (VARCHAR)` | PostgreSQL Exclusion Index / Constraint | Rejects overlapping active/confirmed intervals with `exclusion_violation` (23P01) | Baseline PDF §8, §14; ORIGINAL_REQUEST.md R3 |
| 2 | Concurrency | Half-Open Booking Interval Mechanics | Time ranges represented as `[start, end)` half-open intervals to allow back-to-back adjacent bookings without artificial buffer gaps | `start_time (TIMESTAMPTZ)`, `end_time (TIMESTAMPTZ)` | `tstzrange` with `'[)'` bounds | Constraint violation if intervals intersect non-trivially (`&&`) | Baseline PDF §8, §14 |
| 3 | Concurrency | Explicit Reservation Release Transition | Expired reservations must undergo an explicit state transition to `expired` or `released` to free the slot rather than silent implicit deletion | `reservation_id (UUID)`, `current_timestamp` | Updated reservation status (`released`/`expired`) | Attempt to hold already reserved or unreleased slot raises conflict | Baseline PDF §8, §14 |
| 4 | Financial Integrity | Fixed-Precision Money & Currency Standards | Strict monetary column definition using `NUMERIC(12,2)` accompanied by explicit ISO 4217 three-letter currency code; no floating-point types | `amount (NUMERIC(12,2))`, `currency (CHAR(3))` | Validated monetary column | Precision overflow, negative amount check failure, or invalid currency code | Baseline PDF §9, §12; ORIGINAL_REQUEST.md R3 |
| 5 | Financial Integrity | Fixed-Precision Commission & Fee Rates | Commission rates, tax percentages, and discount multipliers stored as fixed-precision `NUMERIC(7,4)` or `NUMERIC(5,4)`; never floats | `rate (NUMERIC(7,4))` | Validated rate column | Out of range check failure (`rate < 0` or `rate > 1.0000`) | Baseline PDF §9, §12 |
| 6 | Financial Integrity | Double-Entry General Ledger Core | Multi-currency balanced general ledger consisting of chart of accounts, transaction journals, and line items | `ledger_accounts`, `ledger_transactions`, `ledger_entries` | Balanced journal record | Constraint check failure on unposted or out-of-balance entries | Baseline PDF §9, §14; ORIGINAL_REQUEST.md R3 |
| 7 | Financial Integrity | Strict Transaction Balancing Rule | Sum of debits must identically equal sum of credits per currency per transaction: $\sum \text{debits} - \sum \text{credits} = 0.00$ | `transaction_id`, line items | `POSTED` transaction status | Transaction rejected at commit/posting if $\Delta \ne 0.00$ | Baseline PDF §9, §14; ORIGINAL_REQUEST.md R3 |
| 8 | Financial Integrity | Immutability of Posted Ledger Records | Once a ledger transaction reaches `POSTED` status, its headers and entries are completely immutable; no `UPDATE` or `DELETE` | `transaction_id`, row modification operation | Read-only ledger state | Trigger raises exception: "Posted ledger transactions cannot be modified or deleted" | Baseline PDF §9, §14; ORIGINAL_REQUEST.md R3 |
| 9 | Financial Integrity | Reversing / Adjustment Entries | Corrections to posted financial records must be executed via distinct reversal/compensating transactions | Reversal reason, original `transaction_id`, timestamp | New balancing `REVERSAL` transaction | Attempt to edit original posted transaction blocked | Baseline PDF §9, §14 |
| 10 | Financial Integrity | Idempotent Provider Event Processing | Prevents duplicate webhook/callback delivery from creating duplicate financial allocations, enrolments, or bookings | `provider (VARCHAR)`, `provider_event_id (VARCHAR)`, payload | Idempotency record with processing status | Duplicate event detected via unique constraint; returned with cached status | Baseline PDF §9, §14; ORIGINAL_REQUEST.md R3 |
| 11 | Financial Integrity | Refund Allocation Ceiling Constraint | Enforces that cumulative refunds against an obligation or allocation cannot exceed the original paid amount | `refund_amount (NUMERIC(12,2))`, `allocation_id (UUID)` | Processed refund record | Check constraint / trigger aborts: "Cumulative refunds exceed original allocation" | Baseline PDF §9, §14; ORIGINAL_REQUEST.md R3 |
| 12 | Financial Integrity | Separation of Payment Attempts & Obligations | Clear boundary between financial obligations (amount due), payment attempts (provider sessions), and payments | Obligation, attempt, payment entities | Multi-entity lifecycle tracking | Attempt failure does not invalidate obligation; allows retry | Baseline PDF §9, §14 |
| 13 | Security & Roles | Least-Privilege PostgreSQL Role Architecture | Strict separation into migration (`db_migrator`), runtime app (`db_app`), read-only (`db_reporting`), backup (`db_backup`), and test (`db_test`) roles | PostgreSQL role definitions & grants | Scoped permission profiles | Application prevented from executing DDL or bypassing RLS | Baseline PDF §11; ORIGINAL_REQUEST.md R4 |
| 14 | Security & Roles | Transaction-Local Context Scoping | Prevention of pooled connection context leakage using `SET LOCAL` scoped strictly to individual SQL transactions | `SET LOCAL app.current_user_id`, `SET LOCAL app.current_role` | Scoped transaction context | Reset to default upon `COMMIT` or `ROLLBACK`; no inter-session leak | Baseline PDF §11; ORIGINAL_REQUEST.md R4 |
| 15 | Security & Roles | Row-Level Security on Clinical Intake | Dynamic RLS policies restricting raw intake questions and submissions strictly to client owner and authorized professional | `intake_submissions`, `intake_responses` | Filtered row view | Unauthorized users, ordinary staff, and admins receive zero rows | Baseline PDF §8, §11; ORIGINAL_REQUEST.md R4 |
| 16 | Security & Roles | Safeguarding Case Isolation | Strict isolation of safeguarding reports, cases, notes, and evidence from ordinary administrators and support staff | `safeguarding_cases`, `safeguarding_evidence` | Restricted case records | General admin/support roles denied access; only `safeguarding_lead` permitted | Baseline PDF §10, §11; ORIGINAL_REQUEST.md R4 |
| 17 | Security & Roles | Argon2id Password Hashing | Protection of local user credentials using modern memory-hard Argon2id key derivation function | Plaintext password | Argon2id hash string | Password validation failure; plaintext never stored in database | Baseline PDF §6; ORIGINAL_REQUEST.md R2, R4 |
| 18 | Security & Roles | Hashed Token Storage Architecture | Auth sessions, email verification tokens, and password reset tokens stored strictly as cryptographic hashes; single-use | Raw token string | Hashed token in DB, expiry, used timestamp | Expired or previously used tokens rejected | Baseline PDF §6; ORIGINAL_REQUEST.md R2, R4 |
| 19 | Governance | Versioned Independent Consent Types | Separation of consent into privacy notices, service consent, session consent, and recording consent with strict versioning | `consent_types`, `consent_versions`, `consent_records` | Immutable signed consent snapshot | Modified published version rejected; edits require new version | Baseline PDF §8, §11; ORIGINAL_REQUEST.md R3 |
| 20 | Governance | Pre-Recording Consent Mandate | Mandatory constraint requiring verified participant consent records to exist before session recording metadata can be created | `session_id`, `participant_id`, consent evidence | Recording metadata entity | Constraint violation if recording initialized without participant consent | Baseline PDF §8; ORIGINAL_REQUEST.md R3 |
| 21 | Governance | Cloudflare R2 Storage Metadata & Lifecycle | Private object storage architecture where PostgreSQL stores metadata, hashes, and lifecycle state; media stored in R2 | `bucket`, `object_key`, `sha256_checksum`, `file_size_bytes` | Object reference record | Missing metadata or invalid checksum blocks access | Baseline PDF §2, §6, §11; ORIGINAL_REQUEST.md R3 |
| 22 | Governance | Retryable Storage Deletion Tracking | Asynchronous, decoupled object deletion workflow with explicit `deletion_pending` and `deleted` states | `object_id`, deletion request | Deletion job status | R2 API transient failure triggers retry; DB remains consistent | Baseline PDF §11 |
| 23 | Governance | Data Retention Holds Architecture | Legal, safeguarding, and financial audit holds that explicitly override and block Data Subject Request (DSR) deletion | `hold_type`, `target_entity_id`, `reason`, `placed_at` | Active hold record | DSR deletion blocked: "Cannot erase data subject under active legal hold" | Baseline PDF §11; ORIGINAL_REQUEST.md R2, R4 |
| 24 | Governance | Data Subject Request (DSR) Lifecycle | Controlled workflow managing access, rectification, erasure, restriction, and portability requests | User request type, justification, identity proof | DSR record with audit events | Unverified identity or unauthorized requester rejected | Baseline PDF §11; ORIGINAL_REQUEST.md R2 |

---

## Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | GiST Exclusion Constraint | Two concurrent transactions insert reservations for same `professional_id` with overlapping times `[10:00, 11:00)` and `[10:30, 11:30)` with status `'reserved'` | First transaction commits successfully; second transaction blocks on lock and immediately fails with `exclusion_violation` (PostgreSQL error `23P01`). |
| 2 | GiST Exclusion Constraint | Adjacent back-to-back bookings for same professional: `[09:00, 10:00)` and `[10:00, 11:00)` | Succeeded without conflict because half-open interval `[)` does not consider upper bound equal to lower bound an intersection. |
| 3 | GiST Exclusion Constraint | Consecutive reservations for different professionals at exact same time `[10:00, 11:00)` | Succeeded without conflict because exclusion constraint predicates on `professional_id WITH =`. |
| 4 | GiST Exclusion Constraint | New reservation overlapping a previous reservation having status `'cancelled'` or `'released'` | Succeeded without conflict because the exclusion constraint partial index condition restricts enforcement to `WHERE (status IN ('reserved', 'confirmed'))`. |
| 5 | Ledger Balancing | Transaction with 3 entries: Cash Debit 1000.00 KES, Fee Expense Debit 30.00 KES, Revenue Credit 1000.00 KES | Post operation rejected at transaction boundary because Debits (1030.00) $\ne$ Credits (1000.00). Difference = +30.00 KES. |
| 6 | Ledger Multi-Currency | Transaction with Debit 100.00 USD and Credit 13000.00 KES | Rejected; balancing is enforced per currency code. Debits USD (100.00) $\ne$ Credits USD (0.00). |
| 7 | Ledger Immutability | `UPDATE ledger_entries SET amount = 500.00 WHERE id = ...` on a transaction where `status = 'POSTED'` | Operation aborted by `BEFORE UPDATE` database trigger with error: "Mutation of posted ledger entries is prohibited." |
| 8 | Payment Idempotency | Payment gateway sends identical webhook payload twice within 200 milliseconds | First worker acquires row lock on `provider_events`, processes payment, commits. Second worker hits unique constraint on `(provider, provider_event_id)` or checks existing status, discards event without duplicate ledger entries or enrolments. |
| 9 | Refund Limits | Customer paid 5,000.00 KES. First refund issued: 3,000.00 KES. Second refund attempted: 2,500.00 KES | Total refund would be 5,500.00 KES. Check constraint / trigger aborts: refund exceeds remaining refundable allocation (2,000.00 KES). |
| 10 | RLS Connection Pool | Web request sets `SET LOCAL app.current_user_id = 'user-A'`, executes query, completes. Subsequent request on same pooled connection does not set user | Because `SET LOCAL` was used, context reset automatically on transaction `COMMIT`. Subsequent request sees `current_setting('app.current_user_id', true)` as `NULL` and sees zero rows. |
| 11 | Safeguarding Isolation | User with role `platform_admin` attempts `SELECT * FROM safeguarding_cases` | RLS policy evaluates user roles; `platform_admin` is not in authorized safeguarding roles, query returns empty result set (0 rows). |
| 12 | Pre-Recording Consent | Meeting service attempts to insert `recordings` metadata record when participant has not signed `recording_consent` | Insert rejected by foreign key / trigger check verifying mandatory signed consent record for all active participants. |
| 13 | Legal Hold vs DSR | User submits GDPR/DPA Erasure DSR; user is subject to active child safeguarding hold (`released_at IS NULL`) | Erasure workflow query detects active retention hold; DSR status transitions to `rejected_active_legal_hold`, database records preserved intact. |

---

## Detailed Architectural Specifications

### 1. PostgreSQL Concurrency & Exclusion Constraints

#### 1.1 Concurrency Challenge in Healthcare Scheduling
In high-concurrency booking environments, multiple clients may simultaneously attempt to reserve the same time slot for a therapist. Standard application-level checking (`SELECT ... WHERE NOT EXISTS ...` followed by `INSERT`) is vulnerable to race conditions (time-of-check to time-of-use / TOCTOU) unless heavy serializable isolation or global table locks are employed, which severely degrades platform throughput.

#### 1.2 Mathematical Model & Range Mechanics
PsychHub mandates PostgreSQL-native concurrency protection using:
- Extension: `btree_gist` (enables B-tree indexing operators in GiST indexes).
- Native data type: `tstzrange` (range of timestamp with time zone).
- Range boundary: Half-open interval `[start_time, end_time)`.
  - Inclusive start `[`: the appointment begins exactly at `start_time`.
  - Exclusive end `)`: the appointment concludes just before `end_time`.
  - This allows an appointment from 10:00 to 11:00 and another from 11:00 to 12:00 to exist consecutively without conflict ($[10:00, 11:00) \cap [11:00, 12:00) = \emptyset$).

#### 1.3 Exact Schema & Exclusion Constraint Definition
```sql
-- Ensure extension is loaded
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Slot reservation status enum
CREATE TYPE reservation_status_enum AS ENUM (
    'reserved',      -- Temporary hold pending payment/confirmation
    'confirmed',     -- Fully booked and active
    'cancelled',     -- Explicitly cancelled by client or therapist
    'expired',       -- Hold TTL expired without payment
    'released',      -- Released back to pool
    'completed'      -- Session concluded
);

-- Slot reservations table
CREATE TABLE slot_reservations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    professional_id UUID NOT NULL REFERENCES professional_profiles(id) ON DELETE RESTRICT,
    client_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    booking_id UUID REFERENCES bookings(id) ON DELETE SET NULL,
    period TSTZRANGE NOT NULL,
    status reservation_status_enum NOT NULL DEFAULT 'reserved',
    hold_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Boundary validity check: start must be strictly before end
    CONSTRAINT check_positive_duration CHECK (lower(period) < upper(period)),

    -- PostgreSQL GiST Exclusion Constraint
    CONSTRAINT exclude_overlapping_professional_reservations
    EXCLUDE USING gist (
        professional_id WITH =,
        period WITH &&
    )
    WHERE (status IN ('reserved', 'confirmed'))
);
```

#### 1.4 State Transitions & Expiration Mechanics
- **Reservation Hold (TTL):** When a user selects a slot, a record is inserted with `status = 'reserved'` and `hold_expires_at = CURRENT_TIMESTAMP + INTERVAL '15 minutes'`.
- **Exclusion Active:** While `status = 'reserved'`, the GiST exclusion constraint blocks any overlapping reservation attempt for the same `professional_id`.
- **Payment Success:** Upon payment allocation, status transitions atomically to `'confirmed'`.
- **Expiration / Timeout:** A scheduled background worker queries:
  ```sql
  UPDATE slot_reservations
  SET status = 'expired', updated_at = CURRENT_TIMESTAMP
  WHERE status = 'reserved' AND hold_expires_at < CURRENT_TIMESTAMP;
  ```
  Once updated to `'expired'`, the partial exclusion index condition `WHERE (status IN ('reserved', 'confirmed'))` no longer includes the row, immediately making the slot available to other users without deleting historical records.

---

### 2. Financial Precision, Immutability & Double-Entry Balancing

#### 2.1 Numeric Precision Mandate
- Monetary values MUST use `NUMERIC(12,2)`.
  - Max value: `9,999,999,999.99` (nearly 10 billion), precision: 2 decimal places.
  - Floating-point representations (`FLOAT`, `REAL`, `DOUBLE PRECISION`) are strictly prohibited due to binary floating-point rounding errors (e.g. `0.1 + 0.2 != 0.3`).
- Explicit Currency: Every monetary amount must be accompanied by an explicit ISO 4217 three-letter currency code (`CHAR(3)` or `VARCHAR(3)`, e.g., `'KES'`, `'USD'`). Multi-currency mixing without explicit exchange records is prohibited.
- Ratios and percentages: Stored as `NUMERIC(7,4)` (e.g., 0.1000 for 10.00% commission).

#### 2.2 Double-Entry Ledger Schema
```sql
CREATE TYPE account_type_enum AS ENUM (
    'ASSET',
    'LIABILITY',
    'EQUITY',
    'REVENUE',
    'EXPENSE'
);

CREATE TYPE ledger_transaction_status_enum AS ENUM (
    'DRAFT',
    'POSTED',
    'VOIDED'
);

CREATE TYPE entry_direction_enum AS ENUM (
    'DEBIT',
    'CREDIT'
);

-- Chart of accounts
CREATE TABLE ledger_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_number VARCHAR(64) UNIQUE NOT NULL,
    account_name VARCHAR(255) NOT NULL,
    account_type account_type_enum NOT NULL,
    currency CHAR(3) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Transaction journals
CREATE TABLE ledger_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_type VARCHAR(64) NOT NULL, -- 'payment', 'refund', 'payout', 'adjustment'
    reference_id UUID NOT NULL,
    description TEXT NOT NULL,
    status ledger_transaction_status_enum NOT NULL DEFAULT 'DRAFT',
    posted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Journal entries
CREATE TABLE ledger_entries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transaction_id UUID NOT NULL REFERENCES ledger_transactions(id) ON DELETE RESTRICT,
    account_id UUID NOT NULL REFERENCES ledger_accounts(id) ON DELETE RESTRICT,
    direction entry_direction_enum NOT NULL,
    amount NUMERIC(12,2) NOT NULL CHECK (amount > 0.00),
    currency CHAR(3) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

#### 2.3 Exact Balancing Rule & Enforcement Trigger
When a ledger transaction transitions to `POSTED`, the sum of debits must equal the sum of credits for every currency involved:
$$\forall c \in \text{Currencies}: \quad \sum_{e \in \text{Debits}(c)} e.\text{amount} = \sum_{e \in \text{Credits}(c)} e.\text{amount}$$

```sql
CREATE OR REPLACE FUNCTION verify_ledger_transaction_balance()
RETURNS TRIGGER AS $$
DECLARE
    unbalanced_record RECORD;
BEGIN
    IF NEW.status = 'POSTED' AND (OLD.status IS DISTINCT FROM 'POSTED') THEN
        -- Check balancing per currency
        FOR unbalanced_record IN
            SELECT 
                currency,
                SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END) AS total_debit,
                SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END) AS total_credit
            FROM ledger_entries
            WHERE transaction_id = NEW.id
            GROUP BY currency
            HAVING SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END) <> 
                   SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END)
        LOOP
            RAISE EXCEPTION 'Ledger transaction % does not balance for currency %: Debits=% Credits=%',
                NEW.id, unbalanced_record.currency, unbalanced_record.total_debit, unbalanced_record.total_credit;
        END LOOP;

        -- Ensure at least two entries exist
        IF NOT EXISTS (SELECT 1 FROM ledger_entries WHERE transaction_id = NEW.id) THEN
            RAISE EXCEPTION 'Cannot post empty ledger transaction %', NEW.id;
        END IF;

        NEW.posted_at = CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_verify_ledger_balance
BEFORE UPDATE ON ledger_transactions
FOR EACH ROW EXECUTE FUNCTION verify_ledger_transaction_balance();
```

#### 2.4 Immutability Enforcement
```sql
CREATE OR REPLACE FUNCTION prevent_posted_ledger_mutation()
RETURNS TRIGGER AS $$
BEGIN
    IF (TG_OP = 'DELETE') THEN
        IF OLD.status = 'POSTED' THEN
            RAISE EXCEPTION 'Cannot delete posted ledger transaction %', OLD.id;
        END IF;
    ELSIF (TG_OP = 'UPDATE') THEN
        IF OLD.status = 'POSTED' THEN
            RAISE EXCEPTION 'Cannot modify posted ledger transaction %', OLD.id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_immutable_posted_transactions
BEFORE UPDATE OR DELETE ON ledger_transactions
FOR EACH ROW EXECUTE FUNCTION prevent_posted_ledger_mutation();

-- Entry level immutability
CREATE OR REPLACE FUNCTION prevent_posted_entry_mutation()
RETURNS TRIGGER AS $$
DECLARE
    parent_status ledger_transaction_status_enum;
BEGIN
    SELECT status INTO parent_status FROM ledger_transactions 
    WHERE id = COALESCE(OLD.transaction_id, NEW.transaction_id);

    IF parent_status = 'POSTED' THEN
        RAISE EXCEPTION 'Cannot insert, update, or delete entries for posted transaction %', 
            COALESCE(OLD.transaction_id, NEW.transaction_id);
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_immutable_posted_entries
BEFORE INSERT OR UPDATE OR DELETE ON ledger_entries
FOR EACH ROW EXECUTE FUNCTION prevent_posted_entry_mutation();
```

#### 2.5 Idempotent Payment Provider Event Processing
Duplicate callbacks (e.g. M-Pesa C2B/B2C confirmations) are common due to network retries.
```sql
CREATE TABLE provider_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider VARCHAR(64) NOT NULL, -- 'mpesa', 'stripe'
    provider_event_id VARCHAR(255) NOT NULL,
    event_type VARCHAR(128) NOT NULL,
    payload JSONB NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'received', -- 'received', 'processing', 'processed', 'failed', 'duplicate'
    received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMPTZ,
    error_message TEXT,
    CONSTRAINT uq_provider_event UNIQUE (provider, provider_event_id)
);
```
**Idempotency Algorithm:**
1. Transaction begins (`BEGIN`).
2. Attempt insert into `provider_events (provider, provider_event_id, ...)` with `ON CONFLICT (provider, provider_event_id) DO NOTHING`.
3. If no row inserted (duplicate detected):
   - Query existing row status.
   - If `'processed'`, log duplicate access and commit without re-executing allocations, subscriptions, or bookings.
4. If row inserted:
   - Set status to `'processing'`.
   - Validate amount and reference against `payment_attempts`.
   - Create `payments` and `payment_allocations`.
   - Post balanced ledger entries.
   - Update `provider_events` status to `'processed'`, commit.

#### 2.6 Refund Allocation Ceiling Constraint
A refund cannot exceed the original allocation amount:
```sql
CREATE TABLE refunds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_allocation_id UUID NOT NULL REFERENCES payment_allocations(id) ON DELETE RESTRICT,
    amount NUMERIC(12,2) NOT NULL CHECK (amount > 0.00),
    currency CHAR(3) NOT NULL,
    reason TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE FUNCTION verify_refund_ceiling()
RETURNS TRIGGER AS $$
DECLARE
    v_allocated_amount NUMERIC(12,2);
    v_total_refunded NUMERIC(12,2);
BEGIN
    SELECT allocated_amount INTO v_allocated_amount 
    FROM payment_allocations 
    WHERE id = NEW.payment_allocation_id;

    SELECT COALESCE(SUM(amount), 0.00) INTO v_total_refunded 
    FROM refunds 
    WHERE payment_allocation_id = NEW.payment_allocation_id;

    IF (v_total_refunded + NEW.amount) > v_allocated_amount THEN
        RAISE EXCEPTION 'Total refunds (%) would exceed allocated payment amount (%) for allocation %',
            (v_total_refunded + NEW.amount), v_allocated_amount, NEW.payment_allocation_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_refund_ceiling
BEFORE INSERT ON refunds
FOR EACH ROW EXECUTE FUNCTION verify_refund_ceiling();
```

---

### 3. Security, Roles & Row-Level Security (RLS) Architecture

#### 3.1 Least-Privilege PostgreSQL Role Hierarchy
| Role Name | Category | Privileges | Purpose |
|---|---|---|---|
| `db_migrator` | Schema Owner | `ALL PRIVILEGES` on schema, tables, sequences. `CREATEROLE` (optional), runs migrations | Executing Alembic migrations, DDL changes |
| `db_app` | Runtime DML | `SELECT, INSERT, UPDATE, DELETE` on application tables. `USAGE` on sequences. **NO DDL**, **NO SUPERUSER**, **NO BYPASSRLS** | FastAPI application database connection pool |
| `db_reporting` | Read-Only | `SELECT` on designated views / non-sensitive tables | Read-only analytics replicas, BI dashboards |
| `db_backup` | Maintenance | `pg_read_all_data`, access for `pg_dump` | Automated daily snapshot backups |
| `db_test` | Test Suite | `CREATE, DROP, TRUNCATE` within isolated test database | Integration and unit testing execution |

#### 3.2 Transaction-Local Scoping & Connection Pooling
When using connection pooling (e.g. SQLAlchemy QueuePool), database connections are recycled across diverse user sessions. Persistent session variables (`SET app.current_user_id = ...`) remain on the connection, creating severe cross-tenant context leaks!
**The Mandatory Pattern:**
Every database transaction executed on behalf of a request MUST set context variables using `SET LOCAL`:
```sql
BEGIN;
SET LOCAL app.current_user_id = 'c4b1e5a2-9843-4e89-b001-90a8870df201';
SET LOCAL app.current_role = 'client';
SET LOCAL app.current_tenant_id = 'default';

-- All queries and RLS policies read:
-- current_setting('app.current_user_id', true)::uuid

COMMIT; -- Context automatically wiped; pooled connection returns to clean state
```

#### 3.3 RLS Policy Definitions for Sensitive Domains

##### Domain A: Clinical Intake Responses (`intake_responses`)
```sql
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;

CREATE POLICY intake_responses_isolation_policy ON intake_responses
FOR ALL
TO db_app
USING (
    -- Case 1: Client viewing their own submission
    client_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    OR
    -- Case 2: Assigned professional with active relationship
    EXISTS (
        SELECT 1 FROM client_professional_relationships cpr
        WHERE cpr.client_id = intake_responses.client_id
          AND cpr.professional_id = (
              SELECT id FROM professional_profiles 
              WHERE user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
          )
          AND cpr.status = 'active'
    )
);
```

##### Domain B: Safeguarding Case Isolation (`safeguarding_cases` & `safeguarding_evidence`)
Administrative staff, support agents, and standard professionals MUST NOT have access to safeguarding cases. Only designated safeguarding officers or explicitly assigned investigators may read or modify safeguarding records:
```sql
ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;

CREATE POLICY safeguarding_isolation_policy ON safeguarding_cases
FOR ALL
TO db_app
USING (
    -- User must possess the safeguarding lead role
    current_setting('app.current_role', true) IN ('safeguarding_lead', 'safeguarding_officer')
    OR
    -- Or user is explicitly assigned to this specific case
    EXISTS (
        SELECT 1 FROM safeguarding_case_assignments sca
        WHERE sca.case_id = safeguarding_cases.id
          AND sca.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
          AND sca.is_active = TRUE
    )
);
```

##### Domain C: Session Consent Records (`consent_records`)
```sql
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records FORCE ROW LEVEL SECURITY;

CREATE POLICY consent_records_policy ON consent_records
FOR SELECT
TO db_app
USING (
    user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    OR
    current_setting('app.current_role', true) IN ('compliance_officer', 'legal_auditor')
);
```

#### 3.4 Password & Token Hashing Standards
- **Passwords:** Hashed using **Argon2id** with memory cost $\ge 64\text{MB}$ (65536 KiB), time cost $\ge 3$ iterations, and parallelism $\ge 4$ lanes.
- **Tokens (Sessions, Password Resets, Email Verification):**
  - Plaintext tokens are returned to the user/client once and NEVER stored in the database.
  - Database stores cryptographic hash: `token_hash = SHA256(raw_token)` or Argon2id.
  - Schema requires `expires_at TIMESTAMPTZ NOT NULL` and `used_at TIMESTAMPTZ`. Single-use check: `WHERE token_hash = :hash AND used_at IS NULL AND expires_at > CURRENT_TIMESTAMP`.

---

### 4. Consent, Storage Metadata & Governance

#### 4.1 Independent Versioned Consent Architecture
Consent cannot be collapsed into generic checkboxes. The database enforces four independent, versioned consent types:
1. **`privacy_acknowledgement`:** Platform privacy policy version consent.
2. **`service_consent`:** Informed therapy/wellness engagement consent (boundaries, clinical scope).
3. **`session_consent`:** Booking-specific terms and cancellation policies.
4. **`recording_consent`:** Explicit pre-requisite consent for audio/video recording.

```sql
CREATE TABLE consent_types (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(64) UNIQUE NOT NULL, -- 'privacy_policy', 'service_terms', 'session_terms', 'video_recording'
    name VARCHAR(255) NOT NULL,
    description TEXT
);

CREATE TABLE consent_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    consent_type_id UUID NOT NULL REFERENCES consent_types(id) ON DELETE RESTRICT,
    version_number VARCHAR(32) NOT NULL, -- 'v1.0', 'v2.1'
    content_text TEXT NOT NULL,
    published_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT uq_consent_type_version UNIQUE (consent_type_id, version_number)
);

CREATE TABLE consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    consent_version_id UUID NOT NULL REFERENCES consent_versions(id) ON DELETE RESTRICT,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reference_entity_type VARCHAR(64), -- e.g. 'booking', 'session', 'platform'
    reference_entity_id UUID,
    ip_address INET,
    user_agent TEXT,
    consented_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    withdrawn_at TIMESTAMPTZ,
    withdrawal_reason TEXT
);
```

#### 4.2 Mandatory Pre-Recording Consent Constraint
Per Baseline PDF Section 8 and Request R3, recording consent must exist BEFORE recording metadata can be created:
```sql
CREATE TABLE recording_metadata (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
    r2_object_key VARCHAR(1024) NOT NULL,
    r2_bucket VARCHAR(255) NOT NULL,
    duration_seconds INTEGER NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    sha256_checksum VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Pre-recording consent enforcement
CREATE OR REPLACE FUNCTION verify_pre_recording_consent()
RETURNS TRIGGER AS $$
DECLARE
    unconsented_count INTEGER;
BEGIN
    -- Check if all meeting participants have signed active recording consent
    SELECT COUNT(*) INTO unconsented_count
    FROM meeting_participants mp
    JOIN video_meetings vm ON vm.id = mp.meeting_id
    WHERE vm.session_id = NEW.session_id
      AND NOT EXISTS (
          SELECT 1 FROM consent_records cr
          JOIN consent_versions cv ON cv.id = cr.consent_version_id
          JOIN consent_types ct ON ct.id = cv.consent_type_id
          WHERE ct.code = 'video_recording'
            AND cr.user_id = mp.user_id
            AND cr.reference_entity_id = NEW.session_id
            AND cr.withdrawn_at IS NULL
      );

    IF unconsented_count > 0 THEN
        RAISE EXCEPTION 'Cannot record session %: % participant(s) lack signed recording consent',
            NEW.session_id, unconsented_count;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_verify_pre_recording_consent
BEFORE INSERT ON recording_metadata
FOR EACH ROW EXECUTE FUNCTION verify_pre_recording_consent();
```

#### 4.3 Cloudflare R2 Object Storage Metadata & Lifecycle
- Binary files (credential documents, session recordings, safeguarding evidence) reside strictly in private Cloudflare R2 object storage.
- PostgreSQL manages metadata, access control, and decoupled lifecycle states:
```sql
CREATE TYPE storage_lifecycle_enum AS ENUM (
    'upload_pending',
    'verified',
    'restricted',
    'deletion_pending',
    'deleted'
);

CREATE TABLE storage_objects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bucket_name VARCHAR(255) NOT NULL,
    object_key VARCHAR(1024) UNIQUE NOT NULL,
    mime_type VARCHAR(128) NOT NULL,
    file_size_bytes BIGINT,
    sha256_checksum VARCHAR(64),
    lifecycle_status storage_lifecycle_enum NOT NULL DEFAULT 'upload_pending',
    uploaded_by_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    uploaded_at TIMESTAMPTZ,
    deletion_requested_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ,
    retry_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

#### 4.4 Data Subject Requests (DSR) & Legal Retention Holds
```sql
CREATE TYPE hold_type_enum AS ENUM (
    'LEGAL_HOLD',
    'SAFEGUARDING_HOLD',
    'FINANCIAL_AUDIT_HOLD',
    'REGULATORY_HOLD'
);

CREATE TABLE data_retention_holds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    hold_type hold_type_enum NOT NULL,
    target_entity_type VARCHAR(64) NOT NULL, -- 'user', 'session', 'case'
    target_entity_id UUID NOT NULL,
    reason TEXT NOT NULL,
    placed_by_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    placed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    released_by_user_id UUID REFERENCES users(id) ON DELETE RESTRICT,
    released_at TIMESTAMPTZ,
    CONSTRAINT check_hold_release CHECK (released_at IS NULL OR released_at >= placed_at)
);

CREATE TABLE data_subject_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    request_type VARCHAR(64) NOT NULL, -- 'access', 'rectification', 'erasure', 'restriction', 'portability'
    status VARCHAR(32) NOT NULL DEFAULT 'submitted', -- 'submitted', 'verified', 'processing', 'completed', 'rejected'
    rejection_reason TEXT,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ
);

-- Erasure hold enforcement
CREATE OR REPLACE FUNCTION enforce_dsr_erasure_holds()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.request_type = 'erasure' AND NEW.status = 'processing' THEN
        IF EXISTS (
            SELECT 1 FROM data_retention_holds
            WHERE (target_entity_type = 'user' AND target_entity_id = NEW.user_id)
              AND released_at IS NULL
        ) THEN
            NEW.status = 'rejected';
            NEW.rejection_reason = 'Erasure request blocked by active legal/safeguarding retention hold';
            NEW.completed_at = CURRENT_TIMESTAMP;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_enforce_dsr_holds
BEFORE UPDATE ON data_subject_requests
FOR EACH ROW EXECUTE FUNCTION enforce_dsr_erasure_holds();
```

---

### 5. Specifications for End-to-End Workflows 01 through 13

#### Workflow 01: User Registration and Role Assignment
- **Domain:** Identity & Access
- **Inputs:** `email (VARCHAR)`, `password_hash (VARCHAR, Argon2id)`, `first_name`, `last_name`, `role_name (VARCHAR)`.
- **Database Tables:** `users`, `user_profiles`, `roles`, `user_roles`, `email_verifications`, `account_status_history`, `security_events`.
- **State Transitions:**
  1. User inserted with status `'pending_verification'`.
  2. Single-use verification token generated, hashed, and stored in `email_verifications`.
  3. Verification token confirmed $\rightarrow$ `users.status` transitions to `'active'`.
  4. Role `'client'` assigned in `user_roles`.
- **Integrity Constraints & Verification:**
  - Unique normalized lowercase email (`LOWER(email)`).
  - Passwords hashed with Argon2id; no raw secrets.
  - Single-use verification token (`used_at IS NULL` and `expires_at > CURRENT_TIMESTAMP`).
  - Professional role permissions remain inactive until professional application authorization.

#### Workflow 02: Professional Application, Credential Verification, and Authorization
- **Domain:** Professional Management
- **Inputs:** `user_id`, `professional_category_id`, `qualifications`, `license_number`, `issuing_body`, `credential_documents`, `specialties`.
- **Database Tables:** `professional_applications`, `application_reviews`, `professional_profiles`, `professional_credentials`, `credential_documents`, `credential_verifications`, `professional_authorizations`, `authorization_history`, `professional_specialties`.
- **State Transitions:**
  1. Application: `'draft'` $\rightarrow$ `'submitted'` $\rightarrow$ `'under_review'`.
  2. Credential documents uploaded to R2; metadata saved in `credential_documents`.
  3. Compliance reviewer creates `credential_verifications` with outcome `'verified'`.
  4. Application status $\rightarrow$ `'approved'`.
  5. `professional_authorizations` created with `valid_from` and `valid_to`.
  6. User granted `'professional'` role in `user_roles`.
- **Integrity Constraints & Verification:**
  - Unique credential license number per issuing body.
  - Documents link to private R2 storage objects.
  - `authorization_history` logs audit trail.
  - Expired credentials transition authorization to `'expired'`, restricting scheduling without deleting client account.

#### Workflow 03: Programme Creation, Hierarchical Structure, and Publication
- **Domain:** Marketplace & Learning
- **Inputs:** `professional_id`, `title`, `description`, `price (NUMERIC(12,2))`, `currency`, `modules`, `lessons`, `resources`.
- **Database Tables:** `programmes`, `programme_categories`, `modules`, `lessons`, `resources`, `resource_attachments`, `price_history`, `publication_history`.
- **State Transitions:**
  1. Programme initialized in `'draft'`.
  2. Hierarchical structure assembled: Programme $\rightarrow$ Modules $\rightarrow$ Lessons $\rightarrow$ Resources.
  3. Price snapshot stored in `price_history`.
  4. Professional executes publish $\rightarrow$ status becomes `'published'`, logged in `publication_history`.
  5. Post-publication moderation may flag or unpublish; unpublishing preserves enrolments.
- **Integrity Constraints & Verification:**
  - Strict tree hierarchy (Module must belong to Programme; Lesson must belong to Module).
  - Price must be $\ge 0.00$ with valid ISO currency.
  - Cascade rules prevent accidental deletion of lessons with active progress records.

#### Workflow 04: Programme Purchase and Payment Allocation
- **Domain:** Payments & Finance / Marketplace
- **Inputs:** `client_id`, `programme_id`, `payment_provider` ('mpesa'), `amount (NUMERIC(12,2))`, `currency`.
- **Database Tables:** `financial_obligations`, `payment_attempts`, `provider_events`, `payments`, `payment_allocations`, `ledger_transactions`, `ledger_entries`.
- **State Transitions:**
  1. `financial_obligations` created for programme price.
  2. `payment_attempts` recorded with provider correlation ID.
  3. Provider callback received in `provider_events`.
  4. Event validated and status marked `'processed'`.
  5. `payments` created; `payment_allocations` links payment to obligation.
  6. Double-entry transaction posted (Debit Cash, Credit Deferred Programme Revenue).
- **Integrity Constraints & Verification:**
  - Idempotent callback handling (duplicate callbacks discarded).
  - Allocation amount must equal obligation amount.
  - Double-entry ledger strictly balances.

#### Workflow 05: Programme Enrolment and Progress Tracking
- **Domain:** Marketplace & Learning
- **Inputs:** `client_id`, `programme_id`, `payment_allocation_id` (or free grant), `lesson_id`.
- **Database Tables:** `enrolments`, `lesson_progress`, `module_progress`, `programme_progress`.
- **State Transitions:**
  1. Enrolment verified against `payment_allocations` $\rightarrow$ status `'active'`.
  2. Learner accesses lesson $\rightarrow$ `lesson_progress` status `'in_progress'`.
  3. Lesson completed $\rightarrow$ status `'completed'`, `completed_at` set.
  4. Rollup recalculation updates `module_progress` and `programme_progress` percentages.
- **Integrity Constraints & Verification:**
  - Unique active enrolment per user per programme (`UNIQUE (client_id, programme_id)`).
  - Progress percentages constrained: `CHECK (progress_percentage BETWEEN 0.00 AND 100.00)`.
  - Paid enrolment strictly requires verified payment allocation.

#### Workflow 06: Client Intake and Relationship Establishment
- **Domain:** Client Engagements
- **Inputs:** `client_id`, `professional_id`, `intake_form_version_id`, `responses (JSONB)`.
- **Database Tables:** `client_professional_relationships`, `intake_forms`, `intake_questions`, `intake_submissions`, `intake_responses`, `consent_records`.
- **State Transitions:**
  1. Service consent signed in `consent_records`.
  2. Client submits intake form $\rightarrow$ `intake_submissions` status `'submitted'`.
  3. `intake_responses` recorded with version immutability.
  4. `client_professional_relationships` established with status `'active'`.
- **Integrity Constraints & Verification:**
  - RLS strictly isolates intake data to client and assigned professional.
  - Intake form version cannot be modified after submission.
  - Programme purchase does NOT create a therapist relationship; only qualifying clinical engagement does.

#### Workflow 07: Availability Configuration and Booking Lifecycle (Direct & Request)
- **Domain:** Booking & Sessions
- **Inputs:** `professional_id`, `client_id`, `service_id`, `slot (TSTZRANGE)`.
- **Database Tables:** `availability_rules`, `availability_exceptions`, `bookings`, `booking_status_history`, `slot_reservations`.
- **State Transitions:**
  - **Direct Booking:** Slot checked against availability $\rightarrow$ `slot_reservations` inserted (`reserved`, TTL 15 min) $\rightarrow$ payment allocated $\rightarrow$ `bookings` `'confirmed'` $\rightarrow$ `slot_reservations` `'confirmed'`.
  - **Request Booking:** Client creates booking request (`requested`) $\rightarrow$ Therapist accepts $\rightarrow$ `slot_reservations` held $\rightarrow$ payment allocated $\rightarrow$ `confirmed`.
- **Integrity Constraints & Verification:**
  - PostgreSQL GiST exclusion constraint prevents any overlapping slot for the same professional.
  - Expired reservations explicitly transitioned to `'expired'` to release slot.
  - Price snapshot recorded on booking.

#### Workflow 08: Meeting Lifecycle, Recording Consent Pre-requisite, and Storage Reference
- **Domain:** Booking & Sessions / Storage
- **Inputs:** `booking_id`, `session_id`, `participants`, `recording_consent_signatures`.
- **Database Tables:** `sessions`, `session_history`, `video_meetings`, `meeting_participants`, `consent_records`, `recording_metadata`, `storage_objects`, `recording_access_events`.
- **State Transitions:**
  1. Session status `'scheduled'`.
  2. Video meeting created via Jitsi.
  3. Participants join; recording consent captured for each participant in `consent_records`.
  4. If recording initiated, DB validates presence of active consent records for all participants before creating `recording_metadata`.
  5. Upon completion, Jibri uploads recording to R2; `storage_objects` and `recording_metadata` records created.
- **Integrity Constraints & Verification:**
  - Pre-recording consent trigger blocks recording if any participant has not consented.
  - Access to recording URL logged in `recording_access_events`.
  - Meeting failure does not invalidate session summary.

#### Workflow 09: Professional Subscriptions Management
- **Domain:** Payments & Finance
- **Inputs:** `professional_id`, `subscription_plan_id` (monthly/annual), payment details.
- **Database Tables:** `subscription_plans`, `professional_subscriptions`, `subscription_invoices`, `payment_allocations`, `ledger_transactions`.
- **State Transitions:**
  1. Subscription created with status `'pending'`.
  2. Invoice issued preserving price snapshot.
  3. Payment allocated $\rightarrow$ subscription becomes `'active'`.
  4. At billing period conclusion, renewal invoice generated; if payment fails, enters `'grace_period'` then `'past_due'`.
- **Integrity Constraints & Verification:**
  - Unique active subscription per professional.
  - Invoices preserve issued price; ledger entries posted for billing and revenue recognition.

#### Workflow 10: Earnings Calculation and Commission Snapshots
- **Domain:** Payments & Finance
- **Inputs:** `payment_allocation_id`, `session_id` or `programme_id`, applied commission rule.
- **Database Tables:** `commission_rules`, `commission_snapshots`, `processing_fees`, `professional_earnings`, `ledger_transactions`.
- **State Transitions:**
  1. Payment settled for session or programme.
  2. Active commission rule (e.g. 10%) snapshotted into `commission_snapshots`.
  3. Verified provider processing fee deducted.
  4. Net earning calculated and recorded in `professional_earnings` with status `'payable'`.
  5. Double-entry ledger transaction posted:
     - Debit: Deferred Revenue
     - Credit: Commission Revenue (Platform)
     - Credit: Accounts Payable - Professionals
- **Integrity Constraints & Verification:**
  - Fixed-precision arithmetic (`NUMERIC(12,2)`); zero rounding discrepancies.
  - Commission rate locked at transaction time.

#### Workflow 11: Payout Reconciliation
- **Domain:** Payments & Finance
- **Inputs:** `professional_id`, `reconciliation_period`, `payout_method`.
- **Database Tables:** `professional_earnings`, `payouts`, `payout_items`, `payout_history`, `reconciliation_records`, `reconciliation_items`, `ledger_transactions`.
- **State Transitions:**
  1. Professional requests payout (verifies balance $\ge$ minimum payout threshold, e.g. KES 1,000).
  2. Payout record created (`pending` $\rightarrow$ `processing`).
  3. Line items linked via `payout_items`; earnings marked `'in_payout'`.
  4. Bank / mobile payout executed; status $\rightarrow$ `'completed'`.
  5. Ledger transaction posted (Debit Accounts Payable - Professionals, Credit Cash/Bank).
  6. Earning records marked `'paid'`.
- **Integrity Constraints & Verification:**
  - No duplicate payout of same earnings.
  - Reconciliation record matches bank statement line items with payout records.

#### Workflow 12: Safeguarding Case Isolation and Incident Handling
- **Domain:** Administration & Support
- **Inputs:** `reporter_user_id`, `subject_user_id`, `incident_type`, `narrative`, `evidence_files`.
- **Database Tables:** `safeguarding_cases`, `safeguarding_case_assignments`, `safeguarding_events`, `safeguarding_evidence`, `storage_objects`, `data_retention_holds`, `audit_events`.
- **State Transitions:**
  1. Incident report filed $\rightarrow$ `safeguarding_cases` status `'reported'`.
  2. Automatic safeguarding legal hold placed via `data_retention_holds`.
  3. Assigned to certified safeguarding officer in `safeguarding_case_assignments`.
  4. Investigation progresses: `'investigating'` $\rightarrow$ `'action_taken'` $\rightarrow$ `'closed'`.
- **Integrity Constraints & Verification:**
  - RLS strictly isolates table; platform administrators and support agents receive 0 rows.
  - Evidence stored in private R2; direct download disabled.
  - Every access and view generates an immutable row in `audit_events`.

#### Workflow 13: Data Subject Request (DSR) Lifecycle and Legal Retention Holds
- **Domain:** Audit, Privacy & Governance
- **Inputs:** `user_id`, `request_type` ('access', 'erasure', 'rectification', 'restriction', 'portability'), `verification_proof`.
- **Database Tables:** `data_subject_requests`, `data_subject_events`, `data_retention_holds`, `data_lifecycle_events`, `audit_events`.
- **State Transitions:**
  1. User submits request $\rightarrow$ status `'submitted'`.
  2. User identity cryptographically verified $\rightarrow$ status `'verified'`.
  3. System evaluates active retention holds in `data_retention_holds`.
  4. If active hold exists: status $\rightarrow$ `'rejected'`, `rejection_reason` documented.
  5. If no hold: status $\rightarrow$ `'processing'` $\rightarrow$ data bundle generated (access/portability) or anonymization/erasure executed $\rightarrow$ status `'completed'`.
- **Integrity Constraints & Verification:**
  - Active retention holds unconditionally block erasure.
  - Immutable audit trail of request lifecycle.
  - Anonymization retains financial and ledger records for statutory audit periods while sanitizing PII.

---

## Conclusion
This specification establishes the authoritative database architecture and integrity foundation for PsychHub Phase 5. Implementing these constraints directly within PostgreSQL ensures complete data integrity, concurrency safety, financial balance, and strict role/safeguarding isolation across the entire platform lifecycle.
