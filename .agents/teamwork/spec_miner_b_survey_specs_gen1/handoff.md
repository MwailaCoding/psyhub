# Group B Survey Specification Mining Handoff Report

**Document Reference:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_survey_specs_gen1\handoff.md`  
**Specialist:** `spec_miner_b_survey_specs_gen1` (Specification Miner & Group B Domain Expert)  
**Reporting To:** Agent B00 (Group Lead & Domain Architect)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Batch 1  
**Milestone:** Phase 6 Batch 1 Group B Specification Analysis  
**Handoff Type:** Hard Handoff (Task Complete)  
**Timestamp:** 2026-11-10T21:52:00Z  

---

## 1. Observation

Direct forensic examination of governing specifications, repository models, and integration contracts yielded the following verified findings:

### 1.1 Governing Specifications Examined
1. **User Request Record (`ORIGINAL_REQUEST.md`)**:
   - Lines 13–36 & 44–70: Defines core requirements R1 through R8, delegating B01 (Identity & Auth), B02 (Roles & RBAC), B03 (Applications & Evidence), B04 (Verification & Authorization), B05 (Profiles & Discovery), B06 (Services Catalogue & Pricing), and B07 (Independent Domain QA).
   - Invariants explicitly commanded: Under-13 registration blocked (no guardian accounts/dashboards); selection of professional role does not grant practice privileges; credential documents stored in private R2; account status decoupled from authorization status; zero ORM duplication or unapproved migrations; no payment collection or commission calculations hardcoded in Group B.
2. **Wave 1 Group B Specifications (`docs/specifications/wave1/group_b/`)**:
   - All 15 specification files (`01` through `15`) and `GROUP_B_CONSOLIDATED_SPECIFICATION_PACKAGE.md` reviewed.
   - `01_BE_WS02...` (lines 27–32, 61–71, 132–158): Documents Argon2id parameters ($m=65536\text{ KiB}, t=3, p=4, \text{salt}=16\text{B}$), cookie parameters (`psychhub_session`, HttpOnly, Secure, SameSite=Lax), 5-failure lockout (15 minutes), and dual-expiry (24h idle, 7d absolute).
   - `02_BE_WS03...` (lines 44–85, 69, 78–84): Documents professional application lifecycle (`draft` -> `submitted` -> `under_review` -> `changes_requested` -> `approved`/`rejected`/`withdrawn`), reviewer self-review guard (`reviewer_user_id != applicant_user_id`), and decoupled authorization lifecycle (`authorized`, `restricted`, `suspended`, `expired`, `revoked`).
   - `03_BE_WS04...` (lines 33–35, 156–188, 335–354, 403–417): Documents 3-factor visibility conjunction, duration increments `{30, 50, 60, 90}`, price boundaries (KES 0.00 or KES 500.00–50,000.00), and composite vanity routing (`/p/{slug}-{short_uuid}`).
3. **Wave 1 Group A Shared Contracts (`docs/specifications/wave1_group_a/shared_contract_catalogue.md`)**:
   - Contracts C1 (`contracts.database.session.v1`), C2 (`contracts.auth.principal.v1`), C3 (`contracts.api.response_conventions.v1`), C4 (`contracts.storage.provider.v1`), C5 (`contracts.events.audit.v1`), C6 (`contracts.events.domain.v1`).
4. **Physical Database Models (`database/src/psychhub_db/models/`)**:
   - `identity/__init__.py`:
     - Line 39: `account_status: Mapped[str] = mapped_column(String(32), default="pending_verification", nullable=False)` with CheckConstraint `ck_user_status`.
     - Line 53: Unique functional index `ix_users_lower_email` on `func.lower(email)`.
     - Line 114: `session_token_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)`. Note: Column name is `session_token_hash`, NOT `token_hash`. `last_activity` is NOT present.
     - Line 158: `occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)`. Note: Column name is `occurred_at`, NOT `created_at`.
   - `professionals/__init__.py`:
     - Line 98: `verification_status: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)`. Note: Default is `"unverified"`, NOT `"pending"`.
     - Line 135: `authorized_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`. Note: Explicitly non-nullable.
     - Lines 161–162: `ck_pro_service_duration` (`duration_minutes > 0`) and `ck_pro_service_price` (`price >= 0`).

---

## 2. Logic Chain

1. **Identity & Role Architecture (B01, B02)**:
   - Observation 1.1 & 1.4: `users` stores the single human identity; capabilities are conferred via `user_roles`.
   - Deduction: Multi-role possession is implemented by querying all active roles for `user_id` and constructing `AuthenticatedPrincipal.roles` as a list and `permissions` as the code-defined union set from `ROLE_PERMISSIONS_MAP`.
   - Deduction: Self-service role assignment must be blocked; selecting `account_intent = 'professional'` assigns only `client` until BE-WS03 approval.
   - Observation 1.4: `AuthSession.session_token_hash` stores the SHA-256 hex digest. In the absence of a `last_activity` column in the Phase 5 schema, B01 must track idle activity timestamps via Redis key `auth:session:last_activity:{session_id}` (or fall back to absolute expiration via `expires_at`), preventing schema drift under the zero-migration rule.

2. **Onboarding & Credential Storage (B03)**:
   - Observation 1.2 & 1.3: Credential binaries must never touch PostgreSQL (`BYTEA` prohibited).
   - Deduction: B03 must negotiate presigned PUT URLs with Cloudflare R2 via Group A Contract 4 (`StorageProviderProtocol.generate_presigned_upload()`). Upon client PUT confirmation, B03 creates a `CredentialDocument` row with `storage_ref`, MIME type, file size ($\le 20\text{ MB}$), and SHA-256 checksum. Initial credential status is initialized as `verification_status = 'unverified'`.

3. **Compliance Review & Authorization FSM (B04)**:
   - Observation 1.2: Verifiers inspect credential documents via presigned GET URLs requiring a mandatory $\ge 10$-character reason.
   - Deduction: B04 must reject download URL requests lacking `access_reason` with HTTP 422, write synchronously to `sensitive_access_events` with HMAC query parameters stripped, and enforce `reviewer_user_id != applicant_user_id` (HTTP 403 `SELF_REVIEW_PROHIBITED`).
   - Deduction: When approving applications, B04 creates a `ProfessionalAuthorization` passing the compliance officer's ID as `authorized_by_user_id` (satisfying the `nullable=False` constraint) and grants the `professional` role in `user_roles`.
   - Deduction: When authorizations expire, suspend, or revoke, B04 unpublishes the profile and freezes booking availability, but leaves `users.account_status = 'active'`.

4. **Profiles, 3-Factor Visibility & Services Catalogue (B05, B06)**:
   - Observation 1.2: Public discovery requires $\text{PubliclyVisible}(P) \iff (\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land \text{expires\_at} > \text{now}()) \land (\text{is\_published} = \text{True}) \land (\text{COUNT}(\text{active\_services}) \ge 1)$.
   - Deduction: B05 must implement this 3-factor conjunction in direct SQL filters for search and single lookups, returning HTTP 404 if any factor fails. Composite vanity routing (`/p/{slug}-{short_uuid}`) extracts the trailing 8-character hex prefix to look up the profile ID, redirecting with HTTP 301 if slug text is modified.
   - Deduction: B06 validates duration in `{30, 50, 60, 90}` minutes and price in KES 0.00 or KES 500.00–50,000.00. Per `ORIGINAL_REQUEST.md` R6, B06 omits commission calculations and payment processing, leaving those exclusively to Group E.

5. **Independent Domain QA (B07)**:
   - Observation 1.1 & 1.2: Quality assurance must validate all Tiers 1 through 5, verifying 72 discovered features and 45 edge cases across unit, integration, RLS isolation, E2E vetting, and adversarial attack scenarios.

---

## 3. Caveats

1. **Statutory Regulatory Registries in Kenya (`UDR-B-01`)**:
   - Automated direct API integration with Kenyan regulatory boards (KMPDC, KCPA, NCK) is not available; primary-source verification relies on verifiers performing manual lookups against online registrar portals and entering verification reference notes.
2. **Session Idle Tracking without Schema Migration**:
   - `auth_sessions` in `psychhub_db` lacks a `last_activity` column. If a deployment environment lacks Redis for sliding window idle tracking, the session validator must rely on the absolute expiration ceiling (`expires_at`), and this architectural gap should be logged for Wave 2 schema enhancement.
3. **Financial Scope Separation**:
   - Although Spec 03 outlines platform commission percentages (10% standard, 7% premium), `ORIGINAL_REQUEST.md` commands that Group B must not implement payment collection or commission calculations. B06 strictly manages service definitions and price snapshots.

---

## 4. Conclusion

1. The comprehensive analysis document `analysis.md` in this directory provides an exhaustive, authoritative baseline covering:
   - All 4 state machines (User Account Status, Lockout FSM, AuthSession Dual-Expiry, Professional Application & Practice Authorization).
   - The 3-factor visibility conjunction specification and automated unpublishing hooks.
   - Full Argon2id password hashing parameters and session cookie security configuration.
   - In-memory RBAC permission mapping for 11 canonical system roles.
   - Transaction-local PostgreSQL RLS context injection and restrictive policies.
   - Zero-binary Cloudflare R2 storage protocol with presigned URLs and sensitive access logging.
   - Group A shared contracts integration (C1–C6).
   - Master API catalogue across all 35 endpoints.
   - Clear task breakdown for workers B01 through B07.
   - Forensic analysis of 6 physical schema discrepancies with drop-in adaptations.
   - A 72-item **Features Discovered** inventory and a 45-item **Edge Cases** matrix.
2. Group B is fully prepared to execute Phase 6 Batch 1 implementation tasks without blocking ambiguities.

---

## 5. Verification Method

To independently verify the findings and conclusions of this report:

1. **Inspect Analysis and Schema Alignments**:
   - Verify `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_survey_specs_gen1\analysis.md`
   - Compare with physical models:
     - `database/src/psychhub_db/models/identity/__init__.py`
     - `database/src/psychhub_db/models/professionals/__init__.py`
2. **Execute Existing Test Suites**:
   - Run registration and RBAC workflow tests:
     ```powershell
     pytest database/tests/e2e/test_workflow_01_registration_rbac.py
     ```
   - Run professional verification workflow tests:
     ```powershell
     pytest database/tests/e2e/test_workflow_02_professional_verification.py
     ```
   - Run PostgreSQL RLS isolation tests:
     ```powershell
     pytest database/tests/integration/test_rls_isolation.py
     ```
3. **Invalidation Conditions**:
   - Any attempt to introduce new database migration files or modify `psychhub_db` models invalidates the zero-migration baseline.
   - Any code coupling practice authorization suspension to user account deactivation invalidates the core decoupled identity invariant.
