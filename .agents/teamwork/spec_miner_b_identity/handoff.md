# Handoff Report: BE-WS02 Specification Survey (Identity, Authentication & Authorization)

**Agent:** `spec_miner_b_identity` (Representative for Agents B01/B02)  
**Task:** Exhaustive Specification Survey for Workstream BE-WS02  
**Handoff Type:** Hard (Task Complete)  
**Deliverable Path:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md`  

---

## 1. Observation

Direct code and specification observations made during the survey:

1. **Database Identity Models (`database/src/psychhub_db/models/identity/__init__.py:33-170`)**:
   - `User` table defines: `id` (UUID PK), `email` (VARCHAR(255), unique index `ix_users_lower_email` on `func.lower(email)`), `password_hash` (VARCHAR(255)), `account_status` (VARCHAR(32), CheckConstraint `ck_user_status` across `'pending_verification'`, `'active'`, `'suspended'`, `'deactivated'`), `email_verified` (BOOL, default False), `phone_number` (VARCHAR(32)), `phone_verified` (BOOL, default False), `failed_login_attempts` (INT, default 0), `locked_until` (TIMESTAMPTZ).
   - `UserProfile` table defines: `id` (UUID PK), `user_id` (UUID FK `users.id` UNIQUE, CASCADE), `first_name` (VARCHAR(100)), `last_name` (VARCHAR(100)), `display_name` (VARCHAR(100)), `date_of_birth` (DATE), `age_bracket` (VARCHAR(16)), `timezone` (VARCHAR(64), default `'Africa/Nairobi'`), `locale` (VARCHAR(10), default `'en'`), `bio` (TEXT).
   - `Role` table defines: `id` (UUID PK), `name` (VARCHAR(64), unique), `description` (TEXT), `is_system_role` (BOOL, default True).
   - `UserRole` table defines: `id` (UUID PK), `user_id` (UUID FK `users.id`), `role_id` (UUID FK `roles.id`), `assigned_at` (TIMESTAMPTZ), `assigned_by_user_id` (UUID), with `UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role")`.
   - `AuthSession` table defines: `id` (UUID PK), `user_id` (UUID FK `users.id`), `session_token_hash` (VARCHAR(255), unique), `ip_address` (VARCHAR(45)), `user_agent` (TEXT), `expires_at` (TIMESTAMPTZ), `is_revoked` (BOOL, default False), `revoked_at` (TIMESTAMPTZ), `revocation_reason` (VARCHAR(128)).
   - `EmailVerification` table defines: `id` (UUID PK), `user_id` (UUID FK `users.id`), `email` (VARCHAR(255)), `token_hash` (VARCHAR(255), unique), `expires_at` (TIMESTAMPTZ), `is_used` (BOOL, default False), `used_at` (TIMESTAMPTZ).
   - `AccountStatusHistory` table defines: `id` (UUID PK), `user_id` (UUID FK `users.id`), `old_status` (VARCHAR(32)), `new_status` (VARCHAR(32)), `reason` (TEXT), `changed_by_user_id` (UUID), `changed_at` (TIMESTAMPTZ).
   - `SecurityEvent` table defines: `id` (UUID PK), `user_id` (UUID FK `users.id`, ondelete='SET NULL'), `event_type` (VARCHAR(64)), `ip_address` (VARCHAR(45)), `user_agent` (TEXT), `details` (TEXT), `occurred_at` (TIMESTAMPTZ).

2. **Schema Absence of Permissions and Password Resets (`database/alembic/versions/031e6e8c762e_initial_schema.py`)**:
   - `031e6e8c762e_initial_schema.py` lines 154-206 create `roles`, `users`, and `account_status_history`. Lines 258-272 create `auth_sessions`. Lines 342-354 create `email_verifications`. Lines 577-587 create `security_events`. Lines 626-650 create `user_profiles` and `user_roles`.
   - No `permissions` table or `role_permissions` join table exists in Alembic or `psychhub_db.models`.
   - No `password_resets` table was created in Alembic or `psychhub_db.models`, despite being referenced in `database/scripts/setup_roles.py:115` and `database/src/psychhub_db/security/roles.sql:164`.

3. **E2E Registration and Argon2id Test Suite (`database/tests/e2e/test_workflow_01_registration_rbac.py`)**:
   - Verifies case-insensitive email uniqueness (lines 135-150): registering duplicate uppercase email raises `IntegrityError`.
   - Demonstrates Argon2id mock hash format (lines 31-35): `$argon2id$v=19$m=65536,t=3,p=4$...`.
   - Validates single-use token lifecycle (lines 151-185): used token querying returns null.
   - Validates multi-role possession on central identity (lines 186-219): user holds both `client` and `moderator` roles.
   - Validates duplicate role assignment blocking (lines 220-243): assigning same role twice violates unique constraint.

4. **Row-Level Security Policies (`database/src/psychhub_db/security/apply_rls.py:17-129`)**:
   - RLS enabled and forced (`FORCE ROW LEVEL SECURITY`) on `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents`.
   - Policies evaluate `current_setting('app.current_user_id', true)` and `current_setting('app.current_role', true)`.
   - `safeguarding_cases` access policy (`lines 39-54`) restricts access to assigned active safeguarding officers or super_admin. Platform admin and support roles are strictly blocked.

5. **Upstream Architecture & Security Specifications (`docs/specifications/wave1_group_a/`)**:
   - `shared_contract_catalogue.md:214-363`: Contract 2 (`contracts.auth.principal.v1`) defines `AuthenticatedPrincipal(id, email, account_status, roles, permissions, is_email_verified, is_phone_verified, current_session_id, tenant_id)` with `has_role` and `has_permission`.
   - `security_foundation_specification.md:129-212`: Defines `SecurityConfig` (`session_cookie_name="psychhub_session"`, `session_duration_days=7`, `hsts_max_age_seconds=31536000`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`).
   - `security_foundation_specification.md:245-451`: Implements `IRateLimiter` sliding window with atomic Redis Lua script; tier `auth_sensitive` enforces 10 req/min with fail-closed behavior.

6. **Notification and Audit Catalogues (`docs/specifications/wave1_group_f/`)**:
   - `07_Notification_Catalogue_and_Event_Mapping.md:83-88`: Event 01 `auth_password_reset` (CRITICAL, 5-60 min TTL), Event 02 `auth_mfa_code` (CRITICAL), Event 03 `auth_new_login_alert` (HIGH), Event 04 `account_locked_alert` (CRITICAL).
   - `08_Audit_Event_Architecture.md:205-214`: Taxonomy includes `auth.session.created`, `auth.session.failed`, `auth.session.revoked`, `auth.lockout.applied`, `auth.lockout.cleared`, `user.account.status_changed`, `user.role.assigned`, `user.role.revoked`.

---

## 2. Logic Chain

1. **Single Central Identity with Decoupled Roles:**
   - From Observation 1 and 3, `User` is the unique root anchor with a 1:1 `UserProfile` and a 1:N `UserRole`.
   - From `ORIGINAL_REQUEST.md:29`, the system must "preserve one central identity with multiple roles" and "account creation does not automatically create professional authorization or a therapist-client relationship."
   - Therefore, BE-WS02 must model all registrants as baseline `User` entities with default status `pending_verification` and assigned role `client` upon email verification. Professional status requires downstream application and verification (BE-WS03).

2. **Resolving Permissions without Phase 5 Model Mutation:**
   - From Observation 2, Phase 5 DB contains `roles` and `user_roles`, but no `permissions` or `role_permissions` tables.
   - From Observation 5, Group A Contract 2 requires `AuthenticatedPrincipal.permissions: Set[str]` and `require_permissions`.
   - Programme constraint strictly forbids repository model changes or parallel migrations during Wave 1 (`ORIGINAL_REQUEST.md:76-77`).
   - Therefore, BE-WS02 must adopt a code-defined RBAC-to-Permission mapping (in-memory dictionary evaluated during principal construction), satisfying Contract 2 without altering the database schema.

3. **Handling Password Reset Token Storage Discrepancy:**
   - From Observation 1 and 2, `roles.sql` and `setup_roles.py` mention `password_resets`, but no such table exists in Phase 5 baseline.
   - From Observation 6, Notification Event 01 requires a single-use token with 5-60 min TTL.
   - Therefore, BE-WS02 must document this discrepancy in the Unresolved Decision Register, specifying Redis-backed ephemeral token storage for Wave 1 while preserving the single-use cryptographic hash requirement.

4. **Argon2id and Session Security Guarantees:**
   - From Observation 1, `password_hash` is VARCHAR(255) and `session_token_hash` is VARCHAR(255) unique.
   - From Observation 3 and 5, Argon2id parameters are $m=65536\text{ KiB}, t=3, p=4$, and session tokens are raw 256-bit random tokens stored hashed in DB and delivered via `HttpOnly`, `Secure`, `SameSite=Lax` cookies.
   - Therefore, BE-WS02 guarantees that neither plaintext passwords nor raw session tokens are stored in PostgreSQL or logged in telemetry.

5. **PostgreSQL RLS Context Injection and Safeguarding Protection:**
   - From Observation 4, RLS policies on sensitive tables evaluate `current_setting('app.current_user_id', true)` and `current_setting('app.current_role', true)`.
   - In `test_rls_isolation.py:181-197`, connection context must not leak across pooled sessions.
   - Therefore, BE-WS02 must mandate that session checkout invokes `set_config` with `is_local=true`, and connection checkin executes `RESET ALL`.

---

## 3. Caveats

1. **Adolescent Consent Threshold (13–17 Years):**
   - While under-13 registration is strictly prohibited and guardian accounts are barred, legal consent thresholds for independent adolescent therapy under the Kenya Children Act 2022 require statutory confirmation from regulatory bodies (KMPDC/KCPA). BE-WS02 flags this as an open decision.
2. **Phase 5 Schema Immutability:**
   - The absence of physical `permissions` and `password_resets` tables in Phase 5 baseline is accommodated via application-level mapping and Redis caching to respect the Wave 1 zero-code-modification boundary.
3. **MFA Protocol Specifics:**
   - While `auth_mfa_code` notification event is defined in Group F, specific TOTP vs SMS fallback mechanics will require provider selection in Wave 2.

---

## 4. Conclusion

The specification survey for **BE-WS02 (Identity, Authentication & Authorization)** is complete, exhaustive, and fully documented in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md`. 

All 10 core capabilities requested in the dispatch have been mapped directly to authoritative database models, e2e test cases, and Group A/F shared contracts. Four specific architectural decisions/discrepancies have been logged in the Unresolved Decision Register with clear, actionable recommendations. The domain team (Agents B01/B02) has all necessary inputs to proceed with drafting Deliverable 1.

---

## 5. Verification Method

To independently verify the observations, schema mappings, and assertions contained in this report:

1. **Verify Database Model Definitions:**
   ```powershell
   Get-Content database\src\psychhub_db\models\identity\__init__.py | Select-String -Pattern "class (User|UserProfile|Role|UserRole|AuthSession|EmailVerification|AccountStatusHistory|SecurityEvent)"
   ```
2. **Verify Absence of Permissions and Password Resets Tables in Migrations:**
   ```powershell
   Get-Content database\alembic\versions\031e6e8c762e_initial_schema.py | Select-String -Pattern "op.create_table\('(password_resets|permissions|role_permissions)'"
   ```
   *(Expected result: No matches found).*
3. **Run E2E Registration and RBAC Test Suite:**
   ```powershell
   pytest database/tests/e2e/test_workflow_01_registration_rbac.py -v
   ```
4. **Verify PostgreSQL RLS Isolation and Safeguarding Blocking:**
   ```powershell
   pytest database/tests/security/test_rls_isolation.py -v
   ```
5. **Verify Group A Contract 2 and Security Foundation Alignment:**
   ```powershell
   Get-Content docs\specifications\wave1_group_a\shared_contract_catalogue.md | Select-String -Pattern "contracts.auth.principal.v1"
   Get-Content docs\specifications\wave1_group_a\security_foundation_specification.md | Select-String -Pattern "Argon2id|SLIDING_WINDOW_LUA_SCRIPT|psychhub_session"
   ```
