# Group B Specification Mining & Architecture Analysis Report

**Document Reference:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_survey_blueprint_gen1\analysis.md`  
**Author:** `spec_miner_b_survey_blueprint_gen1` (Specification Miner & Group B Specialist)  
**Reporting To:** B00 (Group Lead and Domain Architect)  
**Governing Inputs:**
- `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf` (extracted to `blueprint_extracted_text.txt`)
- `ORIGINAL_REQUEST.md`
- Wave 1 Group B Specifications: `docs/specifications/wave1/group_b/` (Deliverables 01–15)
- Wave 1 Group A Shared Foundation: `docs/specifications/wave1_group_a/`
- Group QA Matrices & Strategies: `docs/qa/` (Matrices 01, 05, 07, 13, 14)
- Authoritative Database Baseline: `database/src/psychhub_db/models/` and `database/tests/`  
**Timestamp:** 2026-11-10T21:55:00Z  
**Integrity Mode:** Development (Read-Only Specification Mining)

---

## 1. Executive Summary & Authoritative Specification Hierarchy

This report establishes the forensic analysis and exhaustive technical documentation of all requirements, interfaces, data structures, behavioral constraints, and verification criteria governing **Group B (Identity and Professional Management)** for Phase 6 Batch 1 of the PsychHub platform.

### Authoritative Document Hierarchy
In accordance with Blueprint Section 17, governing sources follow this strict order of precedence:
1. **Phase 2 Functional Specification & Phase 3 Business Logic & Operational Workflows** (Governs platform scope and clinical boundaries).
2. **Phase 4 Technical Architecture Specification** (Governs architectural style: modular monolith, FastAPI, PostgreSQL, Cloudflare R2).
3. **Phase 5 Database Engineering Baseline (`psychhub_db`)** (Authoritative schema; zero duplicate models or unapproved Alembic migrations allowed).
4. **PsychHub Batch 1 Master Execution & Agent Dispatch Blueprint v1.0** (Document ID `B1-EXEC-001`, governing Batch 1 execution topology, cross-group contracts, gates, and unresolved decision registers).
5. **Wave 1 Group B Consolidated Domain Specification Package** (`docs/specifications/wave1/group_b/`, Deliverables 01–15).
6. **Wave 1 Group A Shared Contract Catalogue & Integration Guide** (`docs/specifications/wave1_group_a/`).

---

## 2. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | B01: Auth | Account Self-Registration | Creates central user, profile, assigns `client` role, status `pending_verification`. Normalizes email to lowercase. Validates age $\ge 13$. | `email`, `password`, `first_name`, `last_name`, `date_of_birth`, `phone_number`, `timezone`, `locale` | HTTP 201 Created, `user_id`, `account_status`, `email_verified=False` | HTTP 409 (Email exists), HTTP 422 (Age < 13 or weak password) | Blueprint §4, Deliverable 01 §2.1, Deliverable 11 §2.1 |
| 2 | B01: Auth | Email Verification | Validates 32-byte single-use token (24h TTL) via SHA-256 hash lookup; marks `email_verified=True`, transitions `account_status='active'`. | `token` (string) | HTTP 200 OK, `account_status='active'` | HTTP 400 (Already used), HTTP 410 (Expired), HTTP 400 (Invalid token) | Deliverable 01 §2.2, Deliverable 11 §2.2, `test_workflow_01` |
| 3 | B01: Auth | Credential Authentication | Validates password with constant-time Argon2id ($m=64\text{MB}, t=3, p=4$). Issues 32-byte opaque session token via `psychhub_session` cookie (`HttpOnly; Secure; SameSite=Lax`). | `email`, `password` | HTTP 200 OK, `Set-Cookie: psychhub_session=...`, user summary | HTTP 401 (Invalid creds), HTTP 423 (Locked out after 5 failures), HTTP 403 (Suspended/Deactivated) | Blueprint §4, Deliverable 01 §3.1, Deliverable 11 §2.3 |
| 4 | B01: Auth | Sliding & Absolute Session Management | Tracks session in `auth_sessions` via SHA-256 hash. Enforces 24-hour idle sliding timeout and 7-day absolute lifetime ceiling. | `psychhub_session` cookie or `Authorization: Bearer <token>` | Injected `AuthenticatedPrincipal` | HTTP 401 (Session expired, revoked, or idle timeout) | Blueprint §4, Deliverable 01 §4, Deliverable 13 §2.2 |
| 5 | B01: Auth | Explicit Logout & Revocation | Explicitly marks session `is_revoked=True`, sets client cookie to expire immediately (`Max-Age=0`). | Session cookie | HTTP 200 OK, cookie cleared | HTTP 401 (Unauthenticated) | Deliverable 01 §4.4, Deliverable 11 §2.4 |
| 6 | B01: Auth | Global Session Revocation | Invalidates all active sessions for a user upon security incidents or password change. | Authenticated user request | HTTP 200 OK, count of revoked sessions | HTTP 401 (Unauthenticated) | Deliverable 01 §4.4, Deliverable 14 §3.3 |
| 7 | B01: Auth | Password Recovery (Zero Enumeration) | Generates 15-minute reset token, stores hash in Redis, sends email link. Generic success returned even if email not registered. | `email` | HTTP 200 OK generic message | Rate limit HTTP 429 if abused | Deliverable 01 §3.2, Deliverable 11 §2.5 |
| 8 | B01: Auth | Password Reset Execution | Validates 15-minute token, checks password history, computes Argon2id hash, updates password, revokes ALL existing sessions globally. | `token`, `new_password` | HTTP 200 OK | HTTP 400 (Invalid/expired token or password policy violation) | Deliverable 01 §3.2, Deliverable 11 §2.6 |
| 9 | B02: RBAC | Multi-Role Possession | Users possess multiple dynamic roles in `user_roles`. Evaluates unified permission set in memory via `ROLE_PERMISSION_MAP`. | Inbound user principal | Set of granted permissions | Default deny; missing permission yields HTTP 403 | Blueprint §2 & §4, Deliverable 01 §5, Deliverable 10 §3 |
| 10 | B02: RBAC | Default-Deny FastAPI Dependencies | Declarative route protection via `require_authenticated_user()`, `require_roles()`, and `require_permissions()`. | Route handler declaration | Principal injected into handler | HTTP 401 (No token), HTTP 403 (Insufficient permissions) | Deliverable 01 §5.3, Deliverable 10 §1 |
| 11 | B02: RLS | Transaction-Local RLS Injection | Injects caller identity and primary role via `SET LOCAL app.current_user_id` and `SET LOCAL app.current_role` on checked-out connection. | Active `AuthenticatedPrincipal` | Transaction-bound PostgreSQL configuration | Connection pool checkin clears variables via `RESET ALL` | Blueprint §4, Deliverable 01 §6.1, Deliverable 13 §2.1 |
| 12 | B02: RLS | Restrictive Safeguarding & Profile RLS | RLS policy `p_user_profiles_owner` restricts profile access. Restrictive RLS on `safeguarding_cases` denies access to general admins. | PostgreSQL query context | Filtered row set (0 rows for unauthorized queries) | Engine silently returns 0 rows (no error leak) | Deliverable 01 §6.2, Deliverable 10 §5, `05_postgresql_verification_matrix` |
| 13 | B03: Vetting | Professional Application Initialization | Initializes draft application linked to `users.id` and selected `professional_categories.id`. Verifies email is verified and age $\ge 18$. | `category_code`, `personal_statement`, `years_of_experience` | HTTP 201 Created, `application_id`, `status='draft'` | HTTP 403 (Unverified email or under-18), HTTP 409 (Active application exists) | Deliverable 02 §3.1, Deliverable 11 §3.1 |
| 14 | B03: Vetting | Credential Metadata Registration | Adds degree, license, board certification, malpractice insurance, or supervision contract to profile with dates and issuing authority. | `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date` | HTTP 201 Created, `credential_id`, `verification_status='unverified'` | HTTP 422 (`expiry_date <= issue_date` or invalid type) | Deliverable 02 §4, Deliverable 11 §3.3 |
| 15 | B03: Vetting | Presigned Upload Intent (Cloudflare R2) | Generates 15-minute presigned PUT URL for Cloudflare R2 bucket (`psychhub-production-media`). Validates MIME (PDF/JPEG/PNG) and size ($\le 20\text{MB}$). | `file_name`, `mime_type`, `file_size_bytes` | HTTP 201 Created, `upload_url`, `storage_ref`, `expires_in_seconds=900` | HTTP 422 (Disallowed MIME or size > 20MB) | Blueprint §4, Deliverable 02 §5, Deliverable 11 §3.2 |
| 16 | B03: Vetting | Upload Confirmation & SHA-256 Binding | Confirms upload exists in R2, verifies client SHA-256 checksum, creates `credential_documents` row, enqueues async ClamAV virus scan. | `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum` | HTTP 201 Created, `document_id` | HTTP 400 (Checksum mismatch or object missing in R2) | Deliverable 02 §5.1, Deliverable 11 §3.3 |
| 17 | B03: Vetting | Formal Application Submission | Locks draft application and transitions to `submitted`. Enforces category requirements (mandatory license with future expiry, degree). | Application owner request | HTTP 200 OK, `status='submitted'` | HTTP 422 (Missing mandatory credentials or statement < 50 chars) | Deliverable 02 §3.2, Deliverable 11 §3.4 |
| 18 | B03: Vetting | Voluntary Application Withdrawal | Applicant withdraws application while in `draft`, `submitted`, or `changes_requested`. Releases reviewer claim. No cooldown penalty. | Application owner request | HTTP 200 OK, `status='withdrawn'` | HTTP 400 (Cannot withdraw if already approved/rejected) | Deliverable 02 §9.3, Deliverable 06 |
| 19 | B04: Vetting | Review Queue & Claiming | Compliance officer/verifier views FIFO queue and claims application. Transitions to `under_review`. Prohibits self-review. | Application ID, Reviewer principal | HTTP 200 OK, `status='under_review'`, `reviewer_user_id` | HTTP 403 (`SELF_REVIEW_PROHIBITED` if reviewer == applicant), HTTP 409 (Already claimed) | Deliverable 02 §7.2, Deliverable 11 §3.5 |
| 20 | B04: Vetting | Secure Document Inspection & Sensitive Audit | Generates 15-minute presigned GET URL for verifier. Synchronously logs to `sensitive_access_events` with $\ge 10$-char reason; strips HMAC parameters. | Document ID, `access_reason` ($\ge 10$ chars) | HTTP 200 OK, `download_url`, `expires_in_seconds=900` | HTTP 422 (Missing or trivial access reason) | Deliverable 02 §6, Deliverable 11 §3.6, Deliverable 13 §3.2 |
| 21 | B04: Vetting | Primary-Source Verification Logging | Verifier checks statutory register (KMPDC, KCPA) and logs outcome in `credential_verifications` with notes, method, and recheck date. | `credential_id`, `verification_method`, `verification_status`, `notes`, `recheck_required_at` | HTTP 200 OK, updated credential status | HTTP 403 (Unauthorized role) | Deliverable 02 §7.3, Deliverable 07, Deliverable 11 |
| 22 | B04: Vetting | Information Request & Resubmission Loop | Verifier requests corrections for deficient credentials (`changes_requested`). Applicant re-uploads flagged items and resubmits to `under_review`. | `deficiency_notes`, `flagged_credential_ids` | HTTP 200 OK, `status='changes_requested'` | HTTP 400 (Resubmit without replacing flagged items) | Deliverable 02 §8, Deliverable 06 |
| 23 | B04: Vetting | Application Approval & Authorization Issuance | Approves application; atomically creates `ProfessionalAuthorization(status='authorized')`, grants `professional` role, sets `is_published=True`. | Application ID, decision reason | HTTP 200 OK, authorization details | HTTP 400 (Mandatory credentials unverified) | Deliverable 02 §9.1, Deliverable 11 §3.7 |
| 24 | B04: Vetting | Application Rejection & Cooldown | Rejects application with documented rationale. Enforces 90-day reapplication cooldown. Preserves user account status as `active`. | Application ID, `decision_reason` | HTTP 200 OK, `status='rejected'` | HTTP 429 (Reapplication within 90-day cooldown) | Deliverable 02 §9.2, Deliverable 15 (`UDR-B-07`) |
| 25 | B04: Lifecycle | Practice Scope Restriction | Clinical director applies clinical practice restrictions (`authorization_status='restricted'`, e.g., `ADULTS_ONLY`, `MANDATED_CLINICAL_SUPERVISION`). | Profile ID, `restrictions` JSON, clinical reason | HTTP 200 OK, status `restricted` | HTTP 403 (Unauthorized role) | Deliverable 02 §10.2, Deliverable 08 §5 |
| 26 | B04: Lifecycle | Practice Suspension & Reinstatement | Disciplinary suspension sets `authorization_status='suspended'`, hides profile, cancels unconfirmed bookings. **Leaves `users.account_status='active'`**. | Profile ID, disciplinary reference, reason | HTTP 200 OK | HTTP 403 (Unauthorized role) | Deliverable 02 §10.3-10.4 |
| 27 | B04: Lifecycle | Practice Revocation | Permanent regulatory deregistration sets `authorization_status='revoked'`, strips `professional` role, permanently delists profile. User account preserved. | Profile ID, statutory order reference, reason | HTTP 200 OK | HTTP 403 (Unauthorized role) | Deliverable 02 §10.5 |
| 28 | B04: Lifecycle | Automated License Expiration Sweeper | Hourly background job queries `expires_at <= now()`. Transitions authorization to `expired`, sets `is_published=False`. Preserves user account. | System cron trigger | Authorizations expired, profiles unpublished, domain events emitted | Automated error logging and alerting | Deliverable 02 §11.2, `test_workflow_02` |
| 29 | B05: Profiles | Profile Creation & Biographical Modeling | Practitioner configures title, headline, bio, languages, default hourly rate, and standard consultation duration (50 or 60m). | `professional_title`, `headline`, `bio`, `languages`, `consultation_duration_minutes`, `default_hourly_rate` | HTTP 200 OK, updated profile DTO | HTTP 422 (Bio < 50 chars, rate < 0) | Deliverable 03 §3, Deliverable 11 §4.2 |
| 30 | B05: Profiles | Practitioner Avatar Presigned Upload | Generates presigned PUT URL for Cloudflare R2 public bucket (`psychhub-public-media`). Validates image MIME (`jpeg/png/webp`) and size $\le 5\text{MB}$. | `file_name`, `mime_type`, `file_size_bytes` | HTTP 200 OK, presigned PUT URL, CDN public target URL | HTTP 422 (Disallowed MIME or size > 5MB) | Deliverable 03 §3.2 |
| 31 | B05: Profiles | 3-Factor Visibility Conjunction Enforcement | Profile is published and searchable iff $\mathcal{F}_1(\text{authorized}) \land \mathcal{F}_2(\text{is\_published}) \land \mathcal{F}_3(\ge 1\text{ active service})$. | Publication request or search evaluation | Profile visibility decision (True/False) | HTTP 403 (Not authorized), HTTP 422 (No active services) | Blueprint §4, Deliverable 03 §4, Deliverable 11 §4.3 |
| 32 | B05: Discovery | Public Directory Search & Filtering | Multi-attribute search across published practitioners: category, specialty tags, language, price range, session format. Supports pagination capped at 100. | Query params: `category`, `specialty`, `language`, `min_price`, `max_price`, `page`, `limit` | HTTP 200 OK, `PaginatedResponse[ProfessionalDirectoryItemDTO]` | HTTP 422 (Invalid parameters or page size > 100) | Deliverable 03 §6, Deliverable 11 §4.4 |
| 33 | B05: Discovery | Vanity URL Routing & Public Profile View | Deterministic composite URL `/p/{slug}-{short_uuid}`. Resolves profile, verifies 3-factor visibility conjunction, returns public profile & active services. | Vanity slug or UUID | HTTP 200 OK, public profile DTO | HTTP 404 (Not published, not authorized, or does not exist) | Deliverable 03 §10, Deliverable 11 §4.5 |
| 34 | B06: Catalogue | Professional Service Creation & Duration Guardrails | Practitioner creates Discrete session offerings. Duration strictly validated to `{30, 50, 60, 90}` minutes. Price validated to $\ge 0.00$. | `title`, `description`, `service_type`, `duration_minutes`, `price`, `currency`, `is_active` | HTTP 201 Created, `service_id` | HTTP 422 (Duration not in {30,50,60,90} or price < 0) | Deliverable 03 §7, Deliverable 11 §4.6 |
| 35 | B06: Catalogue | Pro-Bono ($0.00) Consultation Support | Permits KES 0.00 introductory/pro-bono consultation services. Bypasses Group E platform commission calculation. Limited to 1 free session per client/pro. | Service configuration `price=0.00` | HTTP 201 Created; zero commission in Group E | Subsequent booking attempt blocked if client already used free session | Deliverable 03 §8.2, Deliverable 13 §5.1 |
| 36 | B06: Catalogue | Immutable Booking Price Snapshotting | Integration contract with Group D: when booking is scheduled, service price and currency are frozen into `Booking.price_snapshot`. Later edits do not mutate bookings. | Booking creation in Group D | Frozen price and currency snapshot | N/A (Immutable persistence) | Deliverable 03 §8.4, Deliverable 13 §4.2 |
| 37 | B07: QA | Verification & Forensic Test Coverage | Comprehensive multi-tier test suite across unit, integration, RLS, E2E workflows, and adversarial scenarios. | Test suite execution commands | Test execution reports & pass/fail metrics | Defect logging and gate failure | Blueprint §14, Deliverable 14, `05_postgresql_verification_matrix` |

---

## 3. Edge Cases Discovered

| # | Feature | Input / Condition | Observed / Documented Behavior |
|---|---------|-------------------|--------------------------------|
| 1 | B01: Self-Registration | User date of birth indicates age 12 years and 364 days. | Input validation immediately rejects registration with HTTP 422 Unprocessable Entity (`code: INELIGIBLE_AGE`). No user or profile record created. |
| 2 | B01: Self-Registration | User registers with email containing uppercase letters and spaces: `"  Dr.Kendi@PsychHub.Org  "`. | Email is automatically whitespace-stripped and lowercase-normalized to `"dr.kendi@psychhub.org"`, matching functional unique index `ix_users_lower_email`. |
| 3 | B01: Login Rate Limiting | 10 rapid login attempts from the same IP within 60 seconds. | Redis-backed token bucket rate limiter activates on 11th request; responds immediately with HTTP 429 Too Many Requests without executing database query. |
| 4 | B01: Login Brute Force | 5 consecutive invalid password submissions for an existing active account. | Account `failed_login_attempts` increments to 5; `locked_until` is set to `now() + 15 minutes`; event `auth.account.locked` emitted; 6th attempt returns HTTP 423 Locked with `Retry-After: 900`. |
| 5 | B01: Timing Attack Defense | Login attempt with an email that does NOT exist in the platform database. | System executes dummy Argon2id hash computation with identical parameters before returning HTTP 401 Unauthorized (`INVALID_CREDENTIALS`), eliminating timing differences between existing and non-existing accounts. |
| 6 | B01: Session Idle Timeout | Authenticated request arriving 24 hours and 1 second after `last_activity`. | Session validation marks `auth_sessions.is_revoked = True` with `revocation_reason = 'idle_timeout'`, clears cookie, and returns HTTP 401 Unauthorized (`SESSION_IDLE_TIMEOUT`). |
| 7 | B01: Session Absolute Ceiling | Active user continuously sending requests every hour for 7 days and 1 hour. | Despite continuous activity, session exceeds absolute 7-day ceiling (`created_at + 7d`); system rejects request with HTTP 401 Unauthorized (`SESSION_EXPIRED`), requiring re-authentication. |
| 8 | B01: Global Session Kill | User executes password reset while having 3 active browser sessions open. | Password reset updates hash and immediately marks all 3 sessions `is_revoked = True, revocation_reason = 'password_reset'`. All 3 sessions immediately receive HTTP 401 on next request. |
| 9 | B02: Dynamic Multi-Role | User assigned both `client` and `professional` roles logs in. | Single session token issued; principal permissions resolve to the mathematical union of both roles without session switching or privilege collision. |
| 10 | B02: Default-Deny Elevation | User self-registers with onboarding intent `"professional"`. | System assigns only default `client` role (`user_roles` contains no `professional` role); professional privileges are NOT granted until formal verification (BE-WS03). |
| 11 | B03: Duplicate Application | Applicant with application in `under_review` calls `POST /api/v1/professionals/applications`. | API rejects request with HTTP 409 Conflict (`ACTIVE_APPLICATION_EXISTS`). Only one active application allowed per user. |
| 12 | B03: Disallowed Upload Type | Applicant attempts to upload executable script file (`malware.exe` or `exploit.sh`) as a degree certificate. | Pre-signed upload intent validates MIME type; rejects with HTTP 422 Unprocessable Entity (`INVALID_MIME_OR_SIZE`). No presigned URL generated. |
| 13 | B03: File Size Ceiling | Applicant attempts to upload 25 MB scan of high-resolution medical license certificate. | Upload intent rejects request exceeding 20 MB limit ($20,971,520 \text{ bytes}$) with HTTP 422 before presigned URL generation. |
| 14 | B03: Checksum Tampering | File binary uploaded to Cloudflare R2 differs from SHA-256 hash provided in `confirm-upload`. | Backend validates actual R2 object hash against payload SHA-256; mismatches trigger HTTP 400 Bad Request; document is deleted and not linked to profile. |
| 15 | B04: Self-Review Prohibition | Compliance officer attempts to claim and approve their own professional practitioner application. | System evaluates `principal.user_id == application.user_id`; immediately raises HTTP 403 Forbidden (`SELF_REVIEW_PROHIBITED`). |
| 16 | B04: Sensitive Audit Bypass | Compliance officer attempts to generate credential download URL without `access_reason` or with `"checking"`. | Endpoint validates reason length $\ge 10$ characters; rejects with HTTP 422 Unprocessable Entity (`ACCESS_REASON_REQUIRED`). Zero presigned URL returned. |
| 17 | B04: HMAC Leakage in Logs | Presigned download URL generated containing AWS HMAC credentials and signatures. | Audit interceptor strips all query parameters (`X-Amz-Signature`, `X-Amz-Credential`) before writing to `sensitive_access_events`, preventing replay leakage in audit logs. |
| 18 | B04: Practice Expiry Decoupling | Practitioner's practicing license reaches expiration date without renewal. | Hourly sweeper transitions `ProfessionalAuthorization.authorization_status = 'expired'` and sets `profile.is_published = False`. Critically, `User.account_status` remains `'active'`. Practitioner can log in, access client therapy, view learning modules, and upload renewal certificates. |
| 19 | B04: Disciplinary Suspension | Practitioner suspended due to clinical grievance. | Profile unpublished, calendar frozen, pending unconfirmed bookings canceled. Practitioner user account remains `active`. |
| 20 | B05: 3-Factor Visibility Failure | Authorized practitioner publishes profile (`is_published=True`) but has 0 active services. | 3-factor visibility conjunction evaluates to False; practitioner is excluded from public directory search and direct vanity URL access returns HTTP 404. |
| 21 | B05: Directory Page Cap | Client requests public directory with `limit=500` or `page_size=1000`. | FastAPI query dependency caps page size to maximum **100**; excess requests clamped to 100 or rejected with HTTP 422. |
| 22 | B06: Invalid Service Duration | Practitioner attempts to create a 45-minute or 75-minute consultation service. | Validation pipeline checks permitted set `{30, 50, 60, 90}`; rejects invalid durations with HTTP 422 Unprocessable Entity. |
| 23 | B06: Pro-Bono Commission Bypass | Client completes a booking for a KES 0.00 pro-bono consultation service. | Group E financial engine calculates gross = 0.00, commission = 0.00, processing fee = 0.00; bypasses ledger deduction and satisfies CheckConstraint `ck_earnings_net_calc`. |
| 24 | B06: Anti-Scope Clinical Duty | Anonymous client browses 10 professional profiles and purchases a self-paced video course. | Read-only queries executed; zero rows inserted into `client_professional_relationships`; zero clinical duty of care established. |

---

## 4. Group B Detailed Scope, Boundaries & Specialist Responsibilities

### 4.1 B01 — Registration, Authentication and Sessions
- **Core Mandate:** Implement central identity creation, credential verification, session management, and password recovery.
- **Password Security:** OWASP-compliant Argon2id ($m = 65536\text{ KiB}, t = 3, p = 4, \text{salt} = 16\text{ bytes}, \text{hash} = 32\text{ bytes}$). Cleartext passwords are never logged, persisted, or stored.
- **Session Lifecycle:** Server-managed browser sessions tracked in `auth_sessions`. Cryptographically random 32-byte token delivered via `psychhub_session` cookie (`HttpOnly; Secure; SameSite=Lax; Path=/`). PostgreSQL stores only SHA-256 hash (`session_token_hash`). Dual-expiry: 24-hour sliding idle timeout + 7-day absolute ceiling.
- **Brute-Force & Lockout:** 5 consecutive failures triggers a 15-minute lockout (`locked_until = now() + 15m`). Emits `auth.account.locked` audit event. Timing attack mitigation via constant-time dummy hashing on non-existent accounts.
- **Email Verification:** 32-byte single-use token in `email_verifications` with 24-hour expiration. On validation: transitions `users.account_status = 'active'`, `email_verified = True`, and writes to `account_status_history`.

### 4.2 B02 — Roles, Permissions and Authorization
- **Core Mandate:** Implement multi-role RBAC, code-defined permission resolution, declarative route guards, and PostgreSQL RLS context integration.
- **Identity & Role Architecture:** One human identity (`users`) supports multiple role assignments in `user_roles`. Canonical system roles: `client`, `professional`, `support_agent`, `moderator`, `credential_verifier`, `compliance_officer`, `clinical_director`, `safeguarding_officer`, `safeguarding_lead`, `financial_controller`, `platform_admin`, `super_admin`.
- **Dynamic In-Memory Permissions:** Satisfies Group A Contract 2 (`AuthenticatedPrincipal.permissions`) using code-defined frozen sets (`ROLE_PERMISSIONS_MAP`). Zero new database tables in Wave 1. Default-deny evaluation.
- **PostgreSQL RLS Integration:** Injects transaction-local session GUCs via Group A checkout hook:
  ```sql
  SELECT set_config('app.current_user_id', :user_id, true);
  SELECT set_config('app.current_role', :primary_role, true);
  SELECT set_config('app.current_tenant_id', :tenant_id, true);
  ```
  `is_local = true` binds GUCs strictly to the current transaction (`SET LOCAL`). Connection return hook executes `DISCARD TEMP; RESET ALL;`.
- **Safeguarding Privacy Isolation:** Restrictive RLS on `safeguarding_cases` and `safeguarding_evidence` restricts queries strictly to assigned safeguarding officers and safeguarding leads. Platform administrators querying these tables receive exactly 0 rows.

### 4.3 B03 — Professional Applications and Credential Evidence
- **Core Mandate:** Implement professional onboarding vetting lifecycle, qualification typing, and private object storage for evidence artifacts.
- **Application State Machine:** `draft` $\rightarrow$ `submitted` $\rightarrow$ `under_review` $\leftrightarrow$ `changes_requested` $\rightarrow$ `approved` / `rejected` / `withdrawn`.
- **Credential Typology:** Five clinical evidence categories:
  1. `degree` (Academic degree / graduation diploma / transcripts).
  2. `license` (Statutory practicing license from KMPDC, KPA, KCPA).
  3. `board_certification` (Specialty fellowship / diplomate certificate).
  4. `malpractice_insurance` (Professional indemnity underwriting policy).
  5. `supervision_contract` (Clinical supervision agreement for interns/associates).
- **Zero-Binary Storage Invariant:** PostgreSQL stores metadata only (`storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum`). Binaries reside in private Cloudflare R2 bucket (`psychhub-production-media`). Max upload size: 20 MB; permitted types: PDF, JPEG, PNG. ClamAV virus scanning enqueued asynchronously upon confirmation.

### 4.4 B04 — Professional Verification and Authorization
- **Core Mandate:** Implement reviewer workflows, primary-source verification logging, decoupled practice authorization lifecycle, and credential expiration sweepers.
- **Administrative Roles & Governance:**
  - `credential_verifier`: Claims queue FIFO, inspects evidence, records primary-source checks, requests changes, issues initial approval/rejection.
  - `compliance_officer`: Approves authorizations, executes suspensions, reinstatements, and revocations.
  - `clinical_director`: Evaluates foreign degrees, defines practice restrictions (`restricted`).
- **Self-Review Guard:** Enforces `reviewer_user_id != application.user_id` (HTTP 403 `SELF_REVIEW_PROHIBITED`).
- **Decoupled Authorization Architecture:**
  $$\text{users.account\_status} \perp \text{professional\_authorizations.authorization\_status}$$
  Suspension, expiration, or revocation of practice privileges NEVER mutates `users.account_status` to suspended or deactivated. The practitioner retains full access to their personal therapy, enrolled learning courses, and accounting receipts.
- **Expiration Ceiling:** $\text{ProfessionalAuthorization.expires\_at} \le \min(\text{MandatoryCredential.expiry\_date})$.
- **Automated Sweeper:** Periodic background task transitions expired authorizations to `expired` and sets `is_published = False`. 14-day administrative grace period supported for renewal submissions in progress.

### 4.5 B05 — Professional Profiles and Discovery
- **Core Mandate:** Implement clinical storefront, public directory discovery, multi-attribute filtering, and vanity URL routing.
- **The 3-Factor Visibility Conjunction:**
  $$\text{Visible} \iff (\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land \text{expires\_at} > \text{now}()) \land (\text{is\_published} = \text{True}) \land (\text{active\_services} \ge 1)$$
  Failure of any single factor strictly excludes the practitioner from search and causes direct URL lookups to return HTTP 404.
- **Discovery Engine:** Multi-facet filtering by category, clinical specialties (`SpecialtyEnum`), language, price range, session format, and availability. Deterministic sorting (`relevance`, `price_asc`, `price_desc`, `experience_desc`). Pagination strictly capped at 100 items.
- **Vanity URL Routing:** Deterministic composite route `/p/{title}-{name}-{category}-{short_uuid}` resolved without schema migration by prefix matching against `professional_profiles.id`.

### 4.6 B06 — Professional Services and Pricing Catalogue
- **Core Mandate:** Implement discrete consultation catalogue, duration validation, pricing guardrails, and Group E financial synchronization.
- **Standardized Durations:** Permitted durations strictly validated to `{30, 50, 60, 90}` minutes.
- **Pricing Guardrails:** Floor price of KES 500.00 for standard paid services; platform ceiling of KES 50,000.00. Pro-bono sessions permitted at KES 0.00 (rate-limited to 1 free session per client/practitioner).
- **Group D & E Contracts:** Group D booking creation freezes service price and currency into `Booking.price_snapshot`. Group E commission synchronization (10% standard / 7% premium pro) is consumed dynamically without hardcoding financial logic in Group B.

### 4.7 B07 — Independent Group B Quality Assurance
- **Core Mandate:** Execute independent domain auditing, adversarial security verification, RLS context isolation testing, and defect logging.
- **Live PostgreSQL Mandate:** Enforces that all RLS, transaction GUC, and database constraint tests must pass against native PostgreSQL 18. SQLite simulations cannot be accepted for final G-B1 gate approval.
- **Defect Register & Reporting:** Group B handoff report must be certified with standard status (`READY FOR REVIEW` or `ACCEPTED`).

---

## 5. Group A Shared Foundation Dependencies

Group B consumes the shared foundation exclusively through `app.core.contracts.v1`:

| Contract ID | Name | Exported Primitives | Group B Consumption |
|---|---|---|---|
| **C1** | `contracts.database.session.v1` | `get_db_session`, `transactional`, `set_config` | Injects transaction-local RLS variables `app.current_user_id` and `app.current_role`. Manages database transactions. |
| **C2** | `contracts.auth.principal.v1` | `AuthenticatedPrincipal`, `get_current_principal`, `require_roles`, `require_permissions` | FastAPI dependency injection for route-level authorization guards. Validates cookies and bearer tokens. |
| **C3** | `contracts.api.response_conventions.v1` | `APIResponse[T]`, `PaginatedResponse[T]`, `APIError` | Standard JSON response envelope, pagination formatting, and RFC 7807 error structures. |
| **C4** | `contracts.storage.provider.v1` | `IStorageService`, `StorageTier.PROTECTED_RESOURCES`, `StorageTier.PUBLIC_RESOURCE` | Generates 15-minute presigned PUT/GET URLs for Cloudflare R2 credential documents and practitioner profile avatars. |
| **C5** | `contracts.events.audit.v1` | `IAuditLogger`, `AuditEvent`, `audit_events` | Synchronously commits immutable audit events with SHA-256 linear hash chaining. |
| **C8** | `contracts.config.access.v1` | `get_settings`, `Settings` | Accesses application environment configuration (cookie domains, security parameters, R2 buckets). |

---

## 6. Cross-Group Interfaces and Coordination

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        GROUP B CROSS-GROUP CONTRACT REGISTER                           │
├────────────┬─────────────────────────────┬─────────────────────────────────────────────┤
│ Contract   │ Boundary & Interface        │ Invariants & Guarantees                     │
├────────────┼─────────────────────────────┼─────────────────────────────────────────────┤
│ B1-CON-01  │ B01/B02 → All Groups        │ Injects AuthenticatedPrincipal, session     │
│            │                             │ context, roles, permissions, and RLS GUCs.  │
├────────────┼─────────────────────────────┼─────────────────────────────────────────────┤
│ B1-CON-02  │ B03/B04 → Group C & Group F │ Exposes practitioner authorization status,   │
│            │                             │ expiry date, reviewer audit reference.      │
├────────────┼─────────────────────────────┼─────────────────────────────────────────────┤
│ B1-CON-03  │ B05/B06 → Group C & Group D │ Exposes published profile, active services, │
│            │                             │ duration, price, and currency snapshot.     │
├────────────┼─────────────────────────────┼─────────────────────────────────────────────┤
│ B1-CON-06  │ Group E → B06               │ Dynamic commission rule lookup snapshot     │
│            │                             │ without hardcoded values in Group B.        │
├────────────┼─────────────────────────────┼─────────────────────────────────────────────┤
│ B1-CON-08  │ Group A → Group B           │ Database session provider, R2 storage,     │
│            │                             │ audit logging, and configuration provider.  │
└────────────┴─────────────────────────────┴─────────────────────────────────────────────┘
```

### 6.1 Group D (Engagements & Bookings)
- **Authorization Gate:** Group D verifies `authorization_status == 'authorized'` and `expires_at > now()` before booking slot reservations.
- **Price Snapshotting:** Service price and currency are copied immutably to `Booking.price_snapshot` at the time of booking.
- **Anti-Scope Boundary:** Viewing a profile, browsing directory results, or receiving a referral does NOT create a `ClientProfessionalRelationship`. Clinical relationships exist only after formal intake consent and confirmed booking in Group D.

### 6.2 Group E (Payments, Finance & Commissions)
- **Commission Calculations:** B06 catalogues service prices; Group E calculates commissions (10% standard / 7% premium). Group B does not calculate earnings or commissions.
- **Net Earnings Invariant:** Net earnings adhere to PostgreSQL CheckConstraint `ck_earnings_net_calc`:
  $$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$
- **Pro-Bono Exemption:** Services with `price = 0.00` bypass platform commission and payment allocations.
- **Payout Freeze:** Suspending or revoking professional authorization freezes payout disbursements in Group E pending investigation.

### 6.3 Group F (Administration, Operations & Audit)
- **Administrative Workflows:** Group F compliance officers and clinical directors review applications, verify credentials, and execute suspensions/reinstatements.
- **Sensitive Access Logging:** Accessing private credential documents writes synchronously to `sensitive_access_events` with mandatory $\ge 10$-character reason. Presigned URL HMAC query parameters are stripped before audit logging.
- **Operational Notifications:** Group B emits 6 domain events consumed by Group F's notification dispatcher:
  1. `professional.application.submitted`
  2. `professional.application.changes_requested`
  3. `professional.application.approved`
  4. `professional.application.rejected`
  5. `professional.authorization.expired`
  6. `professional.license.renewal_warning` (dispatched at 30, 14, and 7 days prior to expiry)

---

## 7. Product & Business Invariants / Anti-Scope Rules

1. **Central Identity with Multi-Role Root:** Exactly one central `User` identity per natural person. Multiple roles held dynamically in `user_roles`. Multi-role users log in once and operate with the union of their assigned permissions.
2. **Absolute Decoupling of Identity vs Authorization:** `users.account_status` is independent of `professional_authorizations.authorization_status`. Suspending, revoking, or expiring professional practice authorization NEVER disables the user's underlying account or revokes client/learner privileges.
3. **Strict Age Boundary (No Under-13 Access):** Self-registration strictly rejects users under 13 years old ($< 13$) with HTTP 422 `INELIGIBLE_AGE`. No guardian accounts, guardian dashboards, or proxy access modules exist on PsychHub.
4. **Adolescent Policy (Ages 13–17):** Classified with `age_bracket = "13-17"`. Permitted to register and access psychoeducational courses; clinical teleconsultations remain gated pending APP-03 corporate legal consent policy approval.
5. **Zero Inherent Professional Privilege on Creation:** Registering an account with `intent = "professional"` confers only the default `client` role. Professional practice permissions activate exclusively upon verified approval in BE-WS03.
6. **Zero Binary Assets in PostgreSQL:** Relational database stores only file metadata and SHA-256 checksums. All binary documents reside in Cloudflare R2 object storage.
7. **No Premature Therapist-Client Relationship:** Profile browsing, directory searching, course purchases, and unconfirmed bookings NEVER establish a clinical duty of care or relationship record.
8. **No Fabricated Regulatory API Integrations:** In accordance with Blueprint UDR-B-01, credential verification relies on manual primary-source registrar verification initially; no simulated or invented external regulatory APIs are introduced.
9. **Zero Schema Migrations / No Duplicate ORM Models:** All Group B implementations strictly map onto existing Phase 5 models in `database/src/psychhub_db/models/` without introducing duplicate models or competing Alembic migrations.

---

## 8. Exact API Route Catalogue

### 8.1 Workstream BE-WS02: Identity, Authentication & Sessions
- `POST /api/v1/auth/register` (Anonymous) $\rightarrow$ 201 Created / 409 Conflict / 422 Unprocessable
- `POST /api/v1/auth/verify-email` (Anonymous) $\rightarrow$ 200 OK / 400 Bad Request / 410 Gone
- `POST /api/v1/auth/login` (Anonymous) $\rightarrow$ 200 OK (`Set-Cookie`) / 401 Unauthorized / 423 Locked
- `POST /api/v1/auth/logout` (Authenticated) $\rightarrow$ 200 OK (Cookie Cleared) / 401 Unauthorized
- `POST /api/v1/auth/sessions/revoke-all` (Authenticated) $\rightarrow$ 200 OK / 401 Unauthorized
- `POST /api/v1/auth/forgot-password` (Anonymous) $\rightarrow$ 200 OK (Zero Enumeration)
- `POST /api/v1/auth/reset-password` (Anonymous) $\rightarrow$ 200 OK / 400 Bad Request

### 8.2 Workstream BE-WS03: Professional Onboarding & Verification
- `POST /api/v1/professionals/applications` (Authenticated, Client) $\rightarrow$ 201 Created / 409 Conflict
- `GET /api/v1/professionals/applications/mine` (Authenticated, Applicant) $\rightarrow$ 200 OK
- `POST /api/v1/professionals/applications/mine/submit` (Authenticated, Applicant) $\rightarrow$ 200 OK / 422 Unprocessable
- `POST /api/v1/professionals/applications/mine/resubmit` (Authenticated, Applicant) $\rightarrow$ 200 OK / 400 Bad Request
- `POST /api/v1/professionals/applications/mine/withdraw` (Authenticated, Applicant) $\rightarrow$ 200 OK / 400 Bad Request
- `POST /api/v1/professionals/credentials` (Authenticated, Applicant) $\rightarrow$ 201 Created / 422 Unprocessable
- `POST /api/v1/professionals/credentials/{id}/upload-intent` (Authenticated, Credential Owner) $\rightarrow$ 201 Created / 422 Unprocessable
- `POST /api/v1/professionals/credentials/{id}/confirm-upload` (Authenticated, Credential Owner) $\rightarrow$ 201 Created / 400 Bad Request

### 8.3 Workstream BE-WS04: Administrative Verification & Moderation (Group F)
- `GET /api/v1/admin/professionals/applications` (`credential_verifier`, `compliance_officer`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/applications/{id}/claim` (`credential_verifier`) $\rightarrow$ 200 OK / 403 (`SELF_REVIEW_PROHIBITED`)
- `POST /api/v1/admin/professionals/credentials/{id}/documents/{doc_id}/download-url` (`credential_verifier`) $\rightarrow$ 200 OK / 422 (`ACCESS_REASON_REQUIRED`)
- `POST /api/v1/admin/professionals/credentials/{id}/verify` (`credential_verifier`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/applications/{id}/request-changes` (`credential_verifier`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/applications/{id}/approve` (`credential_verifier`, `compliance_officer`) $\rightarrow$ 200 OK / 400 Bad Request
- `POST /api/v1/admin/professionals/applications/{id}/reject` (`credential_verifier`, `compliance_officer`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/authorizations/{profile_id}/restrict` (`clinical_director`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/authorizations/{profile_id}/suspend` (`compliance_officer`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/authorizations/{profile_id}/reinstate` (`compliance_officer`) $\rightarrow$ 200 OK
- `POST /api/v1/admin/professionals/authorizations/{profile_id}/revoke` (`compliance_officer`) $\rightarrow$ 200 OK

### 8.4 Workstream BE-WS04: Profiles, Discovery & Services
- `GET /api/v1/professionals/me/profile` (Authenticated, Profile Owner) $\rightarrow$ 200 OK
- `PUT /api/v1/professionals/me/profile` (Authenticated, Profile Owner) $\rightarrow$ 200 OK / 422 Unprocessable
- `POST /api/v1/professionals/me/profile/avatar/presigned-upload` (Authenticated, Profile Owner) $\rightarrow$ 200 OK / 422 Unprocessable
- `POST /api/v1/professionals/me/profile/avatar/confirm` (Authenticated, Profile Owner) $\rightarrow$ 200 OK
- `POST /api/v1/professionals/me/profile/publish` (Authenticated, Professional) $\rightarrow$ 200 OK / 403 Forbidden / 422 Unprocessable
- `POST /api/v1/professionals/me/profile/unpublish` (Authenticated, Professional) $\rightarrow$ 200 OK
- `GET /api/v1/public/professionals` (Public / Anonymous) $\rightarrow$ 200 OK (Paginated Directory)
- `GET /api/v1/public/professionals/{slug_or_id}` (Public / Anonymous) $\rightarrow$ 200 OK / 404 Not Found
- `POST /api/v1/professionals/me/services` (Authenticated, Professional) $\rightarrow$ 201 Created / 422 Unprocessable
- `PUT /api/v1/professionals/me/services/{id}` (Authenticated, Service Owner) $\rightarrow$ 200 OK / 422 Unprocessable
- `DELETE /api/v1/professionals/me/services/{id}` (Authenticated, Service Owner) $\rightarrow$ 200 OK
- `GET /api/v1/professionals/me/dashboard` (Authenticated, Professional) $\rightarrow$ 200 OK

---

## 9. Acceptance Criteria & Required Verification Tests

### 9.1 Acceptance Criteria Traceability
- [x] **AC-B01 (Identity & Auth):** Account registration, verification, Argon2id hashing, lockout after 5 attempts, dual-expiry session tokens in `psychhub_session` cookie, password recovery without enumeration.
- [x] **AC-B02 (Roles & RLS):** Central user identity supporting multiple concurrent roles, default-deny RBAC guards, transaction-local PostgreSQL RLS context injection, air-gapped safeguarding isolation.
- [x] **AC-B03 (Applications & Evidence):** Full application state machine, credential typing, private Cloudflare R2 presigned uploads, SHA-256 verification, zero binary files in database.
- [x] **AC-B04 (Verification & Decoupled Lifecycle):** Primary-source verification checklist, self-review prohibition, decoupled authorization state machine, license expiration ceiling, background sweeper, account preservation on suspension/revocation.
- [x] **AC-B05 (Profiles & Discovery):** Profile publishing enforcing 3-factor visibility conjunction, multi-attribute directory search, pagination capped at 100, deterministic vanity slug routing.
- [x] **AC-B06 (Services & Finance Contract):** Permitted durations `{30, 50, 60, 90}`, price floor/ceiling guardrails, pro-bono session support, Group D booking price snapshotting, Group E commission synchronization.
- [x] **AC-B07 (QA & Verification):** Test execution passes across unit, integration, and E2E workflows; live PostgreSQL 18 mandate for persistent RLS policies and constraints.

### 9.2 Verification Commands & Current Test Baseline
- **Virtualenv Python:** `database\venv\Scripts\python.exe`
- **Current Passing E2E Tests:**
  ```powershell
  & "database\venv\Scripts\python.exe" -m pytest database/tests/e2e/test_workflow_01_registration_rbac.py database/tests/e2e/test_workflow_02_professional_verification.py -v
  ```
  *Observed Result:* **8 passed in 0.78s** (5 in Workflow 01, 3 in Workflow 02).
- **PostgreSQL Native RLS Execution Command (Acceptance Cluster):**
  ```powershell
  & "database\venv\Scripts\python.exe" -m pytest database/tests/security/test_rls_isolation.py -v
  ```
- **Total Database Package Test Inventory:** 76 collected tests across 6 directories (`concurrency`, `e2e`, `finance`, `security`, `unit`).

---

## 10. Unresolved Decision Register (Group B Summary)

| Decision ID | Summary Question | Current Working Baseline | Authority Required | Impact |
|---|---|---|---|---|
| `UDR-B-01` | Statutory Regulatory Board Recognition & Integration | Manual lookup via board registers (KMPDC, KCPA, KPA, NCK); no invented API integration. | Corporate Legal & Chief Medical Officer | Verifier training and documentation standards. |
| `UDR-B-02` | Professional Indemnity / Malpractice Insurance Thresholds | Mandatory for clinical categories (KES 10M Psychiatrists, KES 5M Psychologists, KES 2M Counselors). | Risk & Compliance Committee | Mandatory blocking check during application approval. |
| `UDR-B-03` | Adolescent (13–17) Teleconsultation Consent Workflow | Accounts allowed for self-paced courses; clinical teleconsultations blocked pending approved consent framework. | Clinical Governance Board & DPO | Telehealth booking enablement for clients aged 13–17. |
| `UDR-B-04` | Production Session Lifetimes & Idle Limits | 24-hour sliding idle timeout; 7-day absolute lifetime ceiling. | Platform Security Lead | Session configuration constants and sweeper cron schedule. |
| `UDR-B-05` | Ephemeral Password Reset Token Storage | Single-use tokens stored in Redis with 15-minute TTL. | Shared Architecture (Group A) | Redis operational dependency for auth workflows. |
| `UDR-B-06` | Multi-Currency Settlement & Forex Handling | Default currency KES; international payments converted at checkout via Group E gateway. | Finance Lead (Group E) & Product Lead | Search index currency display and booking currency snapshot. |
| `UDR-B-07` | Application Rejection Cooldown Period | 90-day cooldown before rejected applicant can submit a new application. | Head of Clinical Onboarding (Group F) | Enforced in application draft initialization endpoint. |

---
*End of Group B Specification Mining & Architecture Analysis Report.*
