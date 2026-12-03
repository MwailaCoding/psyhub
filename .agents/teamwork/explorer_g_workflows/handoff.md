# Handoff Report — Workflow, Security and Privacy Explorer (Agent G03/G05)

**Document Identifier:** `PSYCHHUB-QA-EXP-G-HANDOFF-v1.0`  
**Author:** Agent G03/G05 — Workflow, Security & Privacy Explorer  
**Recipient:** Agent G00 (Independent QA Lead) & Agent 00 (Backend Lead / Chief Architect)  
**Date:** 2026-11-10  
**Status:** Task Complete (Hard Handoff)  
**Referenced Deliverable:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_g_workflows\analysis.md`

---

## 1. Observation

Direct observations from the PsychHub workspace:

1. **Alembic Initial Schema (`database/alembic/versions/031e6e8c762e_initial_schema.py`):**
   - **Line 317:** Check constraint on `data_retention_holds`:  
     `sa.CheckConstraint("hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')", name=op.f('ck_data_retention_holds_ck_hold_type'))`
   - **Lines 554–576:** Creates table `safeguarding_cases` with unique constraint `case_reference` and foreign keys to `users.id`.
   - **Lines 872–885:** Creates table `safeguarding_assignments` with foreign keys `case_id` and `officer_user_id`.
   - **Lines 901–910:** Creates table `safeguarding_evidence` with foreign key `case_id`.
   - **Lines 1301–1309:** Adds GiST exclusion constraint on `slot_reservations`:
     ```sql
     ALTER TABLE slot_reservations
     ADD CONSTRAINT ex_slot_reservations_no_overlap
     EXCLUDE USING gist (
         professional_profile_id WITH =,
         tstzrange(start_time, end_time) WITH &&
     )
     WHERE (status IN ('reserved', 'confirmed'));
     ```
   - **Lines 1314–1351:** Creates PostgreSQL trigger `trg_ledger_transaction_balance` enforcing $\sum \text{Debits} == \sum \text{Credits}$ and entry count $\ge 2$ when `is_posted` becomes `TRUE`.
   - **Lines 1356–1383:** Creates PostgreSQL trigger `trg_ledger_entry_immutable` preventing updates or deletions on entries belonging to posted transactions.
   - **Lines 1388–1410:** Creates PostgreSQL trigger `trg_check_recording_consent` enforcing that before inserting into `recordings`, the referenced `recording_consent_id` must have `decision = 'granted'`.

2. **Database Role Script (`database/src/psychhub_db/security/roles.sql`):**
   - **Lines 155–167:** Defines `sensitive_tables`:
     ```sql
     sensitive_tables text[] := ARRAY[
         'safeguarding_cases',
         'safeguarding_case_assignments',
         'safeguarding_events',
         'safeguarding_evidence_references',
         ...
     ];
     ```
   - **Lines 169–174:** Checks `IF EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public' AND tablename = tbl) THEN EXECUTE format('REVOKE ALL ON TABLE public.%I FROM db_reporting;', tbl);`
   - Observed that `safeguarding_case_assignments` and `safeguarding_evidence_references` do NOT match Alembic table names `safeguarding_assignments` and `safeguarding_evidence`.

3. **Row-Level Security Policies (`database/src/psychhub_db/security/apply_rls.py`):**
   - **Lines 22–33:** Enables and forces RLS on `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents`.
   - **Lines 40–54:** Defines restrictive policy `p_safeguarding_cases_access` requiring `app.current_role = 'super_admin'` OR (`app.current_role = 'safeguarding_officer'` AND active assignment in `safeguarding_assignments`).
   - **Lines 78–97:** Restricts `intake_responses` to submitting client, assigned active professional, or `super_admin`.

4. **Security Foundation Specification (`docs/specifications/wave1_group_a/security_foundation_specification.md`):**
   - **Lines 503–539:** Defines `AuthenticatedPrincipal` and route dependency injection guards.
   - **Lines 604–607:** Mandates zero superadmin bypass for safeguarding data in application runtime (`db_app` user has `NOBYPASSRLS`).
   - **Lines 675–742:** Defines `SensitiveDataRedactor` masking 24 blocklisted dictionary keys and regex patterns for Kenyan National IDs (`\b\d{7,9}\b`), Kenyan phone numbers (`(?:\+254|0)?(7\d{8}|1\d{8})`), and JWT tokens.

5. **Storage Specification (`docs/specifications/wave1_group_a/storage_abstraction_architecture_diagram.md`):**
   - **Lines 408–415 & 495–500:** Defines tiered signed URL lifespans: 5 mins for safeguarding, 10 mins for clinical intake, 15 mins for credentials/recordings, 24 hours for public learning materials.
   - Presigned upload PUT URLs bind `Content-Type` and `x-amz-checksum-sha256`.

6. **Financial & Payout Specifications (`docs/specifications/phase6/group_e/`):**
   - `callback_verification_and_idempotency_design.md` lines 43–64: Sub-3,000ms two-stage M-Pesa webhook ingestion with `provider_events.idempotency_key = SHA256(...)`.
   - `be_ws11_detailed_engineering_specification.md` lines 231–271: Minimum payout threshold $\ge 1,000.00$ KES (`ck_payout_minimum_amount`), single payout inclusion (`uq_payout_items_earning_id`), maker-checker approval workflow.
   - Lines 80–90: Absence of `invoices` table resolved via dynamic synthesis joining obligations and allocations.

7. **Governance & Retention Specifications (`docs/specifications/wave1_group_f/`):**
   - `10_Privacy_and_Data_Subject_Request_Lifecycle.md` lines 205–214: DSR 30-day statutory countdown deadline.
   - `11_Retention_and_Legal_Hold_Specification.md` lines 21–23: Active legal hold strictly overrides erasure requests.
   - Lines 62–70: Lists 6 hold types, conflicting with Alembic's 3 allowed types.

8. **Existing Test Suite (`database/tests/security/test_rls_isolation.py`):**
   - **Lines 76–86 & 160–170:** RLS access was tested by constructing application-level python queries rather than testing native PostgreSQL RLS policies directly under `db_app`.

---

## 2. Logic Chain

1. **Premise 1 (Workflow Coverage):** The 15 core workflows defined in `ORIGINAL_REQUEST.md` (registration, vetting, profile publishing, programme authoring, fulfilment, intake, direct booking, booking requests, payment verification, session auth, recording, subscription billing, commission/ledger, payouts, moderation/DSR) require cross-module touchpoints across Groups A through F.
   - *Evidence:* Mapped completely in Section 3 of `analysis.md` with explicit database constraints, state machines, and API entry points.

2. **Premise 2 (Security & Privacy Invariants):** Healthcare systems processing clinical therapy, safeguarding cases, and M-Pesa transactions must enforce zero-trust default-deny across BOLA/IDOR, vertical escalation, RLS context omission, credential access, and PII logging.
   - *Evidence:* Verified in Section 4 of `analysis.md`. Group A's `SensitiveDataRedactor` and `TrustedHostMiddleware`, combined with Group F's legal hold override engine, provide comprehensive structural coverage.

3. **Premise 3 (PostgreSQL-Specific Invariant Verification):** BE-WS14 acceptance criteria explicitly mandate PostgreSQL verification for RLS, GiST exclusion constraints, and triggers, rejecting SQLite or Python-simulated tests.
   - *Evidence:* Observation 8 demonstrates that Phase 5 tests simulated RLS logic in Python (`test_rls_isolation.py:76`). The Group G test strategy must mandate true PostgreSQL engine execution using `SET LOCAL` and `db_app`.

4. **Premise 4 (Discrepancy Remediation):** Inconsistencies between migrations and specifications represent high-risk failure points for Phase 6 backend integration.
   - *Evidence:* Observation 1 vs Observation 2 shows `roles.sql` misnaming safeguarding tables, preventing revocation of `db_reporting`. Observation 1 vs Observation 7 shows `data_retention_holds` check constraint rejecting 3 of the 6 hold types listed in the Group F specification. Observation 1 shows that trigger `trg_check_recording_consent` verifies single-consent presence but cannot enforce dual-party consensus without application-layer guards.

---

## 3. Caveats

1. **Wave 1 Read-Only Constraint:** In accordance with Wave 1 governance, no source code or database migrations were modified during this investigation. All discrepancies are documented as findings for the QA matrices and architectural lead.
2. **Third-Party External Services:** Safaricom Daraja M-Pesa API, Jitsi Meet, and Cloudflare R2 were evaluated based on their engineering specifications, contracts, and test fixtures in the repository; live external sandbox connections were not executed.
3. **Database Engine Availability:** Investigation verified the schema against the Alembic migration files and SQLAlchemy models; runtime execution against a live PostgreSQL 18 instance will be performed by Group G test execution workers in subsequent milestones.

---

## 4. Conclusion

The 15 core cross-module workflows and 11 security/privacy invariants have been comprehensively mapped, analyzed, and synthesized into an authoritative, implementation-ready document (`analysis.md`). 

The system architecture possesses strong foundational safeguards (PostgreSQL exclusion constraints for double-booking, double-entry ledger triggers, and private R2 signed URL lifespans). However, independent QA assurance must immediately address the **five identified discrepancies (DISC-01 through DISC-05)**, particularly the `roles.sql` table name bug and the requirement for true PostgreSQL native RLS policy verification.

This analysis provides the exact technical baseline required to author Group G's Deliverables 5 (PostgreSQL Verification Matrix), 6 (Cross-Module Workflow Test Catalogue), and 7 (Security and Privacy Test Matrix).

---

## 5. Verification Method

To independently verify the observations and findings in this report, execute the following commands and inspect the target code references:

1. **Verify Discrepancy DISC-01 (Table Name Mismatch in roles.sql):**
   - Inspect `database/src/psychhub_db/security/roles.sql` lines 156–159: Note `'safeguarding_case_assignments'` and `'safeguarding_evidence_references'`.
   - Inspect `database/alembic/versions/031e6e8c762e_initial_schema.py` lines 872 and 901: Note tables are created as `'safeguarding_assignments'` and `'safeguarding_evidence'`.

2. **Verify Discrepancy DISC-02 (Hold Type Check Constraint Mismatch):**
   - Inspect `database/alembic/versions/031e6e8c762e_initial_schema.py` line 317: Note `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`.
   - Compare with `docs/specifications/wave1_group_f/11_Retention_and_Legal_Hold_Specification.md` lines 62–70.

3. **Verify Discrepancy DISC-03 (Single vs Dual Consent Trigger):**
   - Inspect `database/alembic/versions/031e6e8c762e_initial_schema.py` lines 1388–1410: Note trigger `check_recording_consent_before_insert()` only evaluates `WHERE id = NEW.recording_consent_id AND decision = 'granted'`.

4. **Verify Discrepancy DISC-05 (RLS Python Simulation in Tests):**
   - Inspect `database/tests/security/test_rls_isolation.py` lines 76–86: Note `is_authorized = (current_role in ...)`.

5. **Examine Master Analysis File:**
   - Inspect `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_g_workflows\analysis.md`.
