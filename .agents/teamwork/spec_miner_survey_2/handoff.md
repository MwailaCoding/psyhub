# Phase 5 Technical Architecture & Integrity Constraints Handoff Report

**Agent:** `teamwork_spec_miner` (Spec Miner 2: Technical Architecture & Integrity Constraints)  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_2\`  
**Date:** 2026-11-10T10:24:00Z  
**Primary Deliverable:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_2\constraints_report.md`

---

## 1. Observation
1. **Document Inspection**:
   - `C:\Users\Ledisha\Downloads\PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf` was examined in full across all 9 pages.
   - Baseline PDF §8 (Page 5): *"Both direct booking and booking requests use one booking engine. Professionals configure services, availability and exceptions. Bookings preserve price snapshots. Booking, payment and session states are separate. A PostgreSQL range/exclusion constraint with GiST and btree_gist is proposed to prevent overlapping active/confirmed reservations for a professional. Expired reservations require an explicit release transition."*
   - Baseline PDF §8 (Page 5): *"Required correction: recording consent must be captured before a recording exists. The physical model must support meeting- or session-level consent and link the resulting recording to the relevant consent evidence. Recording is disabled by default and requires explicit consent from all required participants."*
   - Baseline PDF §9 (Page 5): *"Separate payments, attempts, obligations, allocations, refunds, commissions, processing fees, professional earnings, ledger transactions, payouts and reconciliation... Provider callbacks are untrusted until validated. Correlate events to attempts, verify amount/currency/reference and process idempotently... An append-oriented double-entry ledger is recommended. Posted transactions balance by currency and are immutable; corrections use reversal/adjustment entries."*
   - Baseline PDF §10 (Page 5): *"Support tickets, complaints and safeguarding cases are separate records and lifecycles. Safeguarding is highly restricted and must not be a support-ticket category with ordinary access. Explicit assignment-based access is required; ordinary support staff and administrators do not receive access solely from their general role. Evidence binaries remain private in R2."*
   - Baseline PDF §11 (Page 6): *"Data classifications: Public, Internal, Confidential and Highly Sensitive. Highly sensitive examples include intake responses, engagement records, safeguarding evidence, consent details and private recordings. Use least-privilege PostgreSQL roles: migration, application, read-only reporting, backup and test. The application must not connect as superuser. RLS is to be evaluated for selected sensitive tables. It supplements backend authorization and must be tested with SQLAlchemy connection pooling and transaction-local authorization context to prevent cross-request context leakage."*
   - Baseline PDF §12 (Page 6): *"Money: NUMERIC(12,2) proposed, plus explicit ISO currency; Rates: Fixed-precision NUMERIC; never floating-point; Timestamps: TIMESTAMPTZ for absolute event times; Recurring local time: TIME plus explicit IANA timezone; Primary keys: UUID recommended by default."*
   - Baseline PDF §14 (Page 7): *"Enforce integrity in PostgreSQL wherever practical: unique normalized email; valid role assignments; unique public slugs; programme hierarchy and resource parent consistency; unique active enrolments; valid progress ranges; booking period validity; reservation conflict prevention; unique provider references; refund ceilings; balanced posted ledger; payout allocation integrity; unique notification attempts."*

2. **Project Specification Inspection**:
   - `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` lines 27–35: Detailed Requirements R1 through R5, specifying:
     - R3: PostgreSQL-level concurrency-safe reservation integrity using `tstzrange`, GiST, and exclusion constraints (`btree_gist`); fixed-precision `NUMERIC(12,2)` and ISO currency; balanced, immutable double-entry ledger; idempotent payment event handling; distinct versioned consent with pre-recording consent requirement; private Cloudflare R2 object metadata.
     - R4: Least-privilege PostgreSQL roles (migration, runtime app, read-only reporting, backup, test); RLS policies for intake responses, engagement records, consent records, safeguarding cases/evidence, sensitive credentials using transaction-local context (`SET LOCAL app.current_user_id`, role, tenant) to prevent cross-connection leakage; Argon2id password hashing; token hashing.
   - Lines 58–67: Verbatim inventory of Acceptance Criteria Workflows 01 through 13.

---

## 2. Logic Chain
1. **Concurrency Control (GiST Exclusion Constraints)**:
   - *Premise:* Based on Observation 1 (§8, §14) and Observation 2 (R3), multiple concurrent booking transactions must not allow overlapping active or confirmed reservations for the same professional.
   - *Deduction:* Application-level checks and standard relational unique constraints cannot evaluate continuous time range overlaps ($[s_1, e_1) \cap [s_2, e_2) \ne \emptyset$). Row locks (`SELECT FOR UPDATE`) fail on non-existent overlapping ranges (phantom reads) unless serializable isolation or whole-table locks are used.
   - *Design Decision:* Must enable `btree_gist` extension in PostgreSQL and define a conditional GiST exclusion constraint on `slot_reservations`:
     `EXCLUDE USING gist (professional_id WITH =, period WITH &&) WHERE (status IN ('reserved', 'confirmed'))`. Half-open interval `[)` guarantees consecutive back-to-back appointments (e.g. 10:00–11:00 and 11:00–12:00) succeed without artificial gaps, while any actual overlap triggers an immediate database-level `exclusion_violation` (PostgreSQL error code `23P01`).

2. **Financial Precision, Immutability & Double-Entry Ledger**:
   - *Premise:* Based on Observation 1 (§9, §12) and Observation 2 (R3), monetary calculations must avoid floating-point errors, balance to zero per currency, maintain append-only immutability, and cap refunds at allocated amounts.
   - *Deduction:* IEEE 754 floating-point representations (`FLOAT`, `DOUBLE PRECISION`) cause binary fraction rounding anomalies. A strict `NUMERIC(12,2)` type with ISO 4217 currency code guarantees exact decimal arithmetic up to 9.99 billion.
   - *Design Decision:* Double-entry system structured across `ledger_accounts`, `ledger_transactions`, and `ledger_entries`. A database trigger (`verify_ledger_balance`) validates that $\sum \text{Debits} = \sum \text{Credits}$ per currency before any transaction reaches `POSTED` status. Once `POSTED`, triggers prohibit any `UPDATE` or `DELETE` on entries or transaction headers. Financial corrections require reversing journal entries. A trigger on `refunds` validates that cumulative refunds against an allocation never exceed `allocated_amount`.

3. **Security & Row-Level Security Architecture**:
   - *Premise:* Based on Observation 1 (§10, §11) and Observation 2 (R4), safeguarding cases and clinical intake responses must be completely inaccessible to unauthorized staff and ordinary administrators, and connection pooling must not leak identity context.
   - *Deduction:* When connection pooling (e.g. SQLAlchemy QueuePool) is active, persistent session settings (`SET app.current_user_id`) remain in the database session after the HTTP request finishes, exposing the next checkout to the previous user's credentials.
   - *Design Decision:* All context must be set using transaction-local `SET LOCAL app.current_user_id` and `SET LOCAL app.current_role` within each `BEGIN ... COMMIT` block. PostgreSQL RLS policies evaluate `current_setting('app.current_user_id', true)`. Safeguarding tables (`safeguarding_cases`, `safeguarding_evidence`) enforce RLS policies that reject `platform_admin` and `support_agent` roles, allowing access only to users possessing explicit `safeguarding_lead` role or active case assignment in `safeguarding_case_assignments`.

4. **Consent Pre-requisites & R2 Storage Lifecycle**:
   - *Premise:* Based on Observation 1 (§8, §11) and Observation 2 (R3), media binaries reside in Cloudflare R2, consent must be versioned and distinct, and recording consent must be verified prior to creating recording metadata.
   - *Deduction:* Since PostgreSQL and Cloudflare R2 lack distributed atomic transactions (2PC), a decoupled state machine (`upload_pending`, `verified`, `restricted`, `deletion_pending`, `deleted`) is necessary to ensure retryable lifecycle consistency.
   - *Design Decision:* Database trigger `verify_pre_recording_consent` intercepts insertions into `recording_metadata` and confirms that all participants in the associated video meeting have signed active recording consent records. Data retention holds (`data_retention_holds`) intercept DSR erasure requests to enforce legal preservation.

5. **End-to-End Workflows 01 through 13**:
   - *Premise:* Based on Observation 2 (Acceptance Criteria), automated tests will verify 13 end-to-end workflows.
   - *Deduction:* Each workflow requires exact entity mapping, input definitions, valid state progressions, and deterministic verification criteria to guide domain engineers.
   - *Design Decision:* Documented each of the 13 workflows with inputs, affected tables, state machine transitions, and explicit pass/fail verification rules in Section 5 of `constraints_report.md`.

---

## 3. Caveats
1. **PostgreSQL Environment Testing**:
   - Sandbox restrictions prevented direct invocation of `psql` or network package installation during this turn. Explorer 3 (`explorer_survey_3`) is actively inspecting host PostgreSQL availability, extensions (`btree_gist`), and database version.
2. **Commercial Fee Schedules**:
   - The commercial fee numbers mentioned in Baseline PDF §9 (e.g., KES 1,000 monthly subscription, 10% commission) are designated as working proposals rather than final business contracts; the schema supports variable fee configuration via `commission_rules` and `subscription_plans` rather than hardcoded SQL constants.
3. **No Discrepancies Unaddressed**:
   - All 5 focus areas and all 13 end-to-end workflows have been fully analyzed and documented without omission.

---

## 4. Conclusion
The technical architecture, integrity constraints, and workflow specifications for PsychHub Phase 5 are completely surveyed, mathematically defined, and documented in:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_2\constraints_report.md`

Key architectural pillars established:
1. Concurrency: GiST exclusion constraint with `btree_gist` over half-open `tstzrange` intervals for slot reservations.
2. Financial Precision: Strict `NUMERIC(12,2)` + ISO currency, balanced double-entry ledger, immutable posted records, idempotent provider event handling, and refund ceiling checks.
3. Security & RLS: Least-privilege PostgreSQL roles, transaction-local `SET LOCAL` context scoping, strict safeguarding case isolation, Argon2id passwords, and hashed token storage.
4. Governance & Storage: Versioned independent consents, mandatory pre-recording consent checks, private R2 metadata decoupled lifecycle, and legal retention hold overrides for DSR.
5. Workflows: Complete specifications for Workflows 01 through 13.

The Lead Architect and domain engineers have an unambiguous, mathematically sound, and PostgreSQL-enforceable blueprint to guide the physical schema design, migrations, and model implementation.

---

## 5. Verification Method
1. **Inspection of Deliverable**:
   - Open and review `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_2\constraints_report.md`.
   - Verify presence of:
     - Features Discovered Table (24 features categorized with inputs, outputs, errors, and discovery sources).
     - Edge Cases Table (13 concrete scenarios with observed/expected behaviors).
     - Detailed Architectural Specifications for Sections 1 through 4 (complete SQL schemas, triggers, and mathematical rules).
     - Comprehensive specifications for Workflows 01 through 13.
2. **Database Verification Commands (for subsequent implementation test phases)**:
   - Check `btree_gist` availability: `SELECT * FROM pg_available_extensions WHERE name = 'btree_gist';`
   - Test GiST exclusion constraint on concurrent slot insert: execute two concurrent transactions inserting overlapping `tstzrange` intervals with status `'reserved'` and verify error `23P01`.
   - Test double-entry balance check: insert unbalanced `ledger_entries` and attempt `UPDATE ledger_transactions SET status = 'POSTED'` — verify transaction rejection.
   - Test RLS isolation: execute `SET LOCAL app.current_role = 'platform_admin'; SELECT COUNT(*) FROM safeguarding_cases;` — verify result is `0`.
