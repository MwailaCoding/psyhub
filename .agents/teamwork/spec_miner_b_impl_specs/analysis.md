# PsychHub Phase 6 Batch 1 Group B (Identity & Professional Management)
## Authoritative Specification Mining & Engineering Requirements Analysis

**Author**: `spec_miner_b_impl_specs` (Specification Investigator)  
**Target Milestone**: Phase 6 Batch 1 Group B (Workstreams BE-WS02, BE-WS03, BE-WS04 / B01–B06)  
**Authoritative Specification Source**: `docs/specifications/wave1/group_b/` (Deliverables 01–15 & Master Consolidated Package)  
**Governing Codebase Baseline**: `database/src/psychhub_db/` (Phase 5 PostgreSQL Models, Initial Migration `031e6e8c762e_initial_schema.py`)  
**Timestamp**: 2026-11-10T22:00:00Z  

---

## 1. Executive Summary & Authoritative Specification Baseline

This analysis extracts the definitive, binding technical requirements, data models, state machines, business invariants, and API contracts for **Group B (Identity and Professional Management)** of PsychHub.

The specification suite spans three primary workstreams across six functional modules (B01–B06):
- **BE-WS02: Identity, Authentication & Authorization (B01 & B02)**:
  - Account registration, OWASP Argon2id password hashing, email verification, server-managed stateful sessions, dual-expiry lifecycle (24-hour idle, 7-day absolute), lockout protection, and Bearer token fallback.
  - Multi-role identity rooted in a single `User` record, in-memory RBAC permission mapping conforming to Group A Contract 2 (`AuthenticatedPrincipal`), PostgreSQL transaction-scoped Row-Level Security (RLS) via GUCs (`app.current_user_id`, `app.current_role`), and strict separation between possessing a `professional` role vs. active clinical practice authorization.
- **BE-WS03: Professional Onboarding, Credential Verification & Practice Authorization (B03 & B04)**:
  - Professional application lifecycle (draft, submitted, under_review, changes_requested, approved, rejected, withdrawn).
  - Private Cloudflare R2 object storage integration (zero binary in PostgreSQL, 15-minute presigned PUT/GET, ClamAV antivirus queue).
  - Primary-source statutory regulatory verification (manual lookup portals without fabricated APIs), sensitive access logging to `sensitive_access_events` (mandatory $\ge 10$-character reason, redaction of HMAC query parameters).
  - Decoupled practice authorization lifecycle (`pending`, `authorized`, `restricted`, `suspended`, `expired`, `revoked`), where suspending/revoking clinical authorization never alters `users.account_status` (preserves personal client/learner access).
- **BE-WS04: Professional Profiles, Services & Discovery (B05 & B06)**:
  - Public directory discovery governed strictly by the **3-Factor Visibility Conjunction**:
    $$\text{Visible} \iff (\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land \text{expires\_at} > \text{now}()) \land (\text{is\_published} = \text{True}) \land (\text{active\_services} \ge 1)$$
  - Multi-attribute search, filtering, and pagination without schema modification.
  - Consultation catalogue (`individual_therapy`, `couples_therapy`, `consultation`, `psychiatric_evaluation`, `group_session`) with strict duration validation `{30, 50, 60, 90}` minutes, price guardrails ($\ge 0$, $\le 50,000$ KES), and pro-bono ($0.00) anti-abuse rules.
  - Group E financial integration contracts (no hardcoded commission/tariffs/payment in Group B).
- **Core Architectural & Domain Invariants**:
  - **Under-13 Barred**: Absolute rejection of registrations for age $< 13$.
  - **No Guardian Modules**: Zero guardian roles, guardian dashboards, or parent-child proxy models.
  - **Adolescents (13–17)**: Categorized as `13-17` with legal/consent gates on 1:1 teleconsultations.
  - **Clinical Anti-Scope Boundary**: Browsing profiles, viewing services, and purchasing courses strictly never establish a `ClientProfessionalRelationship` or clinical duty of care.

---

## 2. Master Feature Inventory

### Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | B01: Auth | Account Registration | Registers central user identity, user profile, and assigns default `client` role | `email`, `password`, `first_name`, `last_name`, `phone_number`, `account_intent`, `date_of_birth`, `timezone`, `locale` | User UUID, `account_status='pending_verification'`, `email_verified=False` | 409 Conflict if email exists; 422 if age < 13 or password weak | `01_BE_WS02` §2.1, `11_API` §2.1 |
| 2 | B01: Auth | Email Verification | Validates single-use 24h verification token and activates user account | Raw token string | `account_status='active'`, `email_verified=True`, security event | 400 Bad Request if token consumed; 410 Gone if expired; 400 if invalid | `01_BE_WS02` §2.2, `11_API` §2.2 |
| 3 | B01: Auth | User Authentication & Login | Authenticates credentials via Argon2id, verifies lockout/status, issues session | `email`, `password` | `psychhub_session` cookie (`HttpOnly; Secure; SameSite=Lax`), user summary | 401 Unauthorized on mismatch (dummy hash on missing user); 423 Locked if attempts >= 5; 403 if suspended | `01_BE_WS02` §3.1, `05_Lifecycle` §3 |
| 4 | B01: Auth | Brute-Force Lockout Defense | Locks account for 15 minutes after 5 consecutive failed login attempts | Failed login trigger | `users.locked_until = now() + 15m`, `security_events` logged | Returns 423 Locked with `Retry-After` header | `01_BE_WS02` §3.1, `05_Lifecycle` §3 |
| 5 | B01: Auth | Stateful Session Management | Server-tracked sessions via SHA-256 token hash in `auth_sessions` | `psychhub_session` cookie or `Authorization: Bearer <token>` | `AuthenticatedPrincipal` in request context | 401 Unauthorized if revoked, idle expired (>24h), or absolute expired (>7d) | `01_BE_WS02` §4.1-4.3 |
| 6 | B01: Auth | Sliding Inactivity Idle Timeout | Extends session activity window on valid requests; expires after 24 hours of inactivity | Authenticated request | `last_activity` updated if >5 min elapsed since last update | 401 Unauthorized (`SESSION_IDLE_TIMEOUT`) if inactive > 24h | `01_BE_WS02` §4.3, `05_Lifecycle` §4 |
| 7 | B01: Auth | Absolute Session Ceiling | Terminates session unconditionally after 7 days from creation | Session verification | Active session valid if `now() < created_at + 7d` | 401 Unauthorized (`SESSION_EXPIRED`) after 7 days | `01_BE_WS02` §4.3, `05_Lifecycle` §4 |
| 8 | B01: Auth | User Logout & Revocation | Explicitly revokes server session record and clears client cookie | Authenticated logout request | `auth_sessions.is_revoked=True`, cookie expired with `Max-Age=0` | 401 Unauthorized if already invalid | `01_BE_WS02` §4.4, `11_API` §2.4 |
| 9 | B01: Auth | Password Recovery (Forgot) | Dispatches 15-minute reset token via email with zero enumeration leak | `email` | Generic success message (zero account existence leak) | Returns 200 OK regardless of whether email exists | `01_BE_WS02` §3.2, `11_API` §2.5 |
| 10 | B01: Auth | Password Reset & Global Revocation | Updates Argon2id password hash and revokes all active sessions across all devices | Reset token, new password | `users.password_hash` updated, all `auth_sessions` marked revoked | 400 Bad Request if token invalid/expired or password fails complexity | `01_BE_WS02` §3.2, `05_Lifecycle` §5 |
| 11 | B01: Auth | Security Telemetry Logging | Persists authentication audit events (`login_failed`, `lockout`, etc.) | Client IP, user agent, event type, metadata | New row in `security_events` | Never blocks core flow on telemetry error | `01_BE_WS02` §7.1 |
| 12 | B02: RBAC | Multi-Role Identity Resolution | Maps single user to multiple active roles via `user_roles` junction | User UUID | Combined roles list in `AuthenticatedPrincipal` | N/A (Default to `client` if none assigned) | `01_BE_WS02` §5.1, `04_Architecture` §3 |
| 13 | B02: RBAC | Code-Defined Permission Mapping | Maps roles to granular permission tokens in-memory conforming to Group A Contract 2 | Set of assigned roles | `AuthenticatedPrincipal.permissions` (frozenset of permission strings) | Unknown roles resolve to empty permission set | `01_BE_WS02` §5.2, `10_Matrix` §3 |
| 14 | B02: RBAC | Route Dependency Guards | FastAPI dependencies enforcing authentication, roles, and permissions | AuthenticatedPrincipal | Permitted execution or 403 Forbidden | 401 Unauthorized if unauthenticated; 403 Forbidden if missing role/perm | `01_BE_WS02` §5.3, `10_Matrix` §1 |
| 15 | B02: RBAC | Transaction-Local RLS GUC Injection | Injects `app.current_user_id` and `app.current_role` into PostgreSQL session | User ID, primary role | Transaction-local settings (`set_config(..., true)`) | Automatic rollback/reset on connection release | `01_BE_WS02` §6.1, `13_Contracts` §2.1 |
| 16 | B02: RBAC | User Profile Owner RLS Policy | PostgreSQL RLS policy restricting profile edits/reads to record owner | `app.current_user_id` | Enforced query filter at SQL engine layer | Evaluates to 0 rows if querying another user's profile | `01_BE_WS02` §6.2, `10_Matrix` §5.1 |
| 17 | B02: RBAC | Safeguarding Case Isolation RLS Policy | Restrictive RLS policy blocking ordinary platform admins from safeguarding tables | `app.current_role` | Permitted only for `safeguarding_lead` and `safeguarding_officer` | Platform admins receive exactly 0 rows | `01_BE_WS02` §6.2, `10_Matrix` §5.3 |
| 18 | B03: Onboarding | Initialize Professional Application | Creates draft application for verified adult user; rejects under-18s or duplicates | `category_code`, `personal_statement`, `years_of_experience` | `ProfessionalApplication` (status='draft') | 403 if unverified email or age < 18; 409 if active application exists; 429 if in cooldown | `02_BE_WS03` §3.1, §12.1.1 |
| 19 | B03: Onboarding | Credential Record Attachment | Adds academic degree, license, or insurance credential to profile | `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date` | `ProfessionalCredential` (verification_status='unverified') | 422 if expiry_date <= issue_date; 409 if credential number duplicated | `02_BE_WS03` §4, §12.1.3 |
| 20 | B03: Onboarding | Presigned Upload Intent (Cloudflare R2) | Generates 15-minute presigned PUT URL for Cloudflare R2 private bucket upload | `file_name`, `mime_type`, `file_size_bytes` | Presigned PUT URL, deterministic `storage_ref`, 900s TTL | 422 if MIME not PDF/JPEG/PNG or size > 20 MB or size < 1 KB | `02_BE_WS03` §5.1, §12.1.4 |
| 21 | B03: Onboarding | Upload Confirmation & Checksum Binding | Verifies object presence in R2, verifies SHA-256 checksum, creates metadata record | `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum` | `CredentialDocument` record, enqueues ClamAV malware scan | 400 Bad Request if object missing in R2 or checksum mismatch | `02_BE_WS03` §5.1, §12.1.5 |
| 22 | B03: Onboarding | Application Submission | Validates mandatory category credentials and transitions application to `submitted` | Application UUID | `status='submitted'`, applicant fields locked, review queued | 422 if missing mandatory license, expired license, or statement < 50 chars | `02_BE_WS03` §3.2, §12.1.6 |
| 23 | B03: Onboarding | Voluntary Application Withdrawal | Applicant withdraws draft or submitted application without punitive cooldown | Application UUID | `status='withdrawn'`, reviewer claim released | 400 Bad Request if application already approved or rejected | `02_BE_WS03` §9.3, §12.1.8 |
| 24 | B03: Onboarding | Changes Requested & Resubmission Loop | Verifier requests corrections; applicant replaces flagged documents and resubmits | Verifier notes, flagged credential IDs; replacement documents | Status changes to `changes_requested`, then returns to `under_review` on resubmit | 400 if applicant resubmits without uploading replacement for all flagged credentials | `02_BE_WS03` §8, §12.1.7 |
| 25 | B03: Onboarding | Abandoned Request Auto-Sweeper | Automated background sweeper withdraws applications inactive for 30 days in changes_requested | Inactive application (> 30 days since request) | `status='withdrawn'`, audit event emitted, notification dispatched | N/A (Internal automated sweeper) | `02_BE_WS03` §8.3 |
| 26 | B04: Verification | Review Queue Triage & Claiming | Verifier claims submitted application with strict self-review prohibition | Application UUID, Verifier principal | `status='under_review'`, `reviewer_user_id` assigned | 403 Forbidden if verifier is applicant (`SELF_REVIEW_PROHIBITED`); 409 if already claimed | `02_BE_WS03` §7.2, §12.2.2 |
| 27 | B04: Verification | Sensitive Access Document Inspection | Issues 15-min presigned GET URL for credential viewing with mandatory synchronous audit | Document ID, `access_reason` (min 10 chars) | Presigned download URL, synchronous entry in `sensitive_access_events` | 422 if `access_reason` missing, < 10 chars, or trivial; strips HMAC tokens from audit | `02_BE_WS03` §6, §12.2.3 |
| 28 | B04: Verification | Record Primary-Source Verification | Records regulatory registry check or direct registrar inquiry outcome | `credential_id`, `verification_method`, `verification_status`, `notes`, `recheck_required_at` | `CredentialVerification` inserted, `professional_credentials.verification_status` updated | 400 if invalid verification method | `02_BE_WS03` §7.3, §12.2.4 |
| 29 | B04: Verification | Application Approval & Authorization Issuance | Approves application, creates `ProfessionalAuthorization`, grants `professional` role | Application UUID, approval notes, decision reason | `professional_applications.status='approved'`, `ProfessionalAuthorization(status='authorized')` | 400 Bad Request if mandatory credentials remain unverified | `02_BE_WS03` §9.1, §12.2.6 |
| 30 | B04: Verification | Application Rejection & 90-Day Cooldown | Rejects unqualified/fraudulent applicant, initiates 90-day cooldown; preserves account | Application UUID, mandatory `decision_reason` | `status='rejected'`, 90-day cooldown set, `users.account_status` remains `active` | 429 if applicant attempts to reapply before 90-day cooldown expires | `02_BE_WS03` §9.2, §12.2.7 |
| 31 | B04: Verification | Practice Scope Restriction | Imposes clinical practice conditions (e.g., Adults Only, Mandated Supervision) | Profile ID, restriction conditions, clinical justification | `authorization_status='restricted'`, `restrictions` JSONB populated | 403 if caller lacks clinical director/compliance authority | `02_BE_WS03` §10.2, `08_Matrix` §5 |
| 32 | B04: Verification | Practice Authorization Suspension | Temporarily freezes practice privileges during disciplinary inquiry; decouples account | Profile ID, suspension reason, disciplinary reference | `authorization_status='suspended'`, `is_published=False`, calendar frozen; **`users.account_status` remains `active`** | 403 if unauthorized | `02_BE_WS03` §10.3, §12.2.8 |
| 33 | B04: Verification | Practice Authorization Reinstatement | Restores practice authorization after ethics clearance if license is still valid | Profile ID, reinstatement justification | `authorization_status='authorized'`, `is_published=True` | 400 Bad Request if underlying statutory license expired during suspension | `02_BE_WS03` §10.4, §12.2.9 |
| 34 | B04: Verification | Practice Authorization Revocation | Permanently revokes clinical privileges following statutory council strike-off | Profile ID, statutory order reference, reason | `authorization_status='revoked'`, `professional` role revoked; **`users.account_status` remains `active`** | 403 if unauthorized | `02_BE_WS03` §10.5, §12.2.10 |
| 35 | B04: Verification | Automated License Expiration Sweeper | Hourly cron task marks lapsed authorizations expired and unpublishes directory profiles | Authorization where `expires_at <= now()` | `authorization_status='expired'`, `is_published=False`; **`users.account_status` remains `active`** | N/A (Internal background task) | `02_BE_WS03` §11.2 |
| 36 | B04: Verification | License Renewal Reminder Alerts | Scheduled alerts dispatched to practitioner prior to credential expiration | Time triggers: T-60d, T-30d, T-7d, T-0d | Outbox domain events triggering email/SMS renewal reminders | N/A (Background cron schedule) | `02_BE_WS03` §11.3 |
| 37 | B05: Profiles | Professional Profile Management | Practitioner configures clinical title, headline, bio, consultation duration, rates | `professional_title`, `headline`, `bio`, `languages`, `consultation_duration_minutes`, `default_hourly_rate` | Updated `ProfessionalProfile` record | 422 if duration not in `{30, 50, 60, 90}` or rate < 0; 403 if not profile owner | `03_BE_WS04` §3.1, `11_API` §4.2 |
| 38 | B05: Profiles | Practitioner Avatar Presigned Upload | Generates presigned PUT URL for Cloudflare R2 public avatar storage | `file_name`, `mime_type`, `file_size_bytes`, `sha256_checksum` | Presigned PUT URL, CDN reference URL, 900s TTL | 422 if MIME not JPEG/PNG/WebP or size > 5 MB | `03_BE_WS04` §3.2, `09_Contract` §3.1 |
| 39 | B05: Profiles | 3-Factor Profile Visibility Enforcement | Controls public directory discovery via conjunction of authorization, publish toggle, and services | Query evaluation: Auth valid AND `is_published=True` AND active services >= 1 | Included in public search / returned by public endpoints | Excluded from search / HTTP 404 on direct lookup if any factor fails | `03_BE_WS04` §4.1, `08_Matrix` §6.1 |
| 40 | B05: Profiles | Profile Publication Toggle | Allows verified practitioner to toggle `is_published` subject to 3-factor checks | Toggle command | `is_published=True` or `False` | 403 if authorization not active; 422 if no active services defined | `03_BE_WS04` §4.1, `11_API` §4.3 |
| 41 | B05: Profiles | Public Directory Search & Discovery | Multi-faceted search over published profiles with deterministic ranking | `category`, `specialty`, `language`, `min_price`, `max_price`, `session_type`, `page`, `limit` | `PaginatedResponse[ProfessionalDirectoryItemDTO]` | 422 if price range invalid or limit > 100 | `03_BE_WS04` §6, `11_API` §4.4 |
| 42 | B05: Profiles | Composite Vanity URL Resolution | Resolves public profile via slug `/p/{title}-{name}-{category}-{short_uuid}` | Composite slug path string | Public profile detail DTO | 404 if profile not found or fails 3-factor visibility; 301 redirect if slug text edited | `03_BE_WS04` §10.1, `11_API` §4.5 |
| 43 | B05: Profiles | Professional Operational Dashboard | Aggregates onboarding checklist, verification status banner, and service summary | Authenticated practitioner | Dashboard JSON with completion %, status banner, booking counts | 403 if unauthenticated | `03_BE_WS04` §11, `11_API` §4.7 |
| 44 | B06: Services | Service Catalogue Creation & Management | Practitioner creates discrete consultation packages with duration and pricing | `title`, `description`, `service_type`, `duration_minutes`, `price`, `currency`, `is_active` | `ProfessionalService` record | 422 if duration not in `{30, 50, 60, 90}` or price < 0 or price > 50,000 | `03_BE_WS04` §7, §8.1, `11_API` §4.6 |
| 45 | B06: Services | Pro-Bono ($0.00) Consultation Support | Configures free introductory consultation with commission bypass and anti-abuse | `price = Decimal("0.00")` | Zero commission in Group E; client limited to 1 free session per pro | 422 if non-consultation service configured as 0.00 | `03_BE_WS04` §8.2 |
| 46 | B06: Services | Immutable Booking Price Snapshotting Contract | Interface contract ensuring Group D freezes service price at booking creation | Service price and currency query | `Booking.price_snapshot` frozen; subsequent pro edits do not affect bookings | N/A (Cross-group interface contract with Group D) | `03_BE_WS04` §8.4, `13_Contracts` §4.2 |
| 47 | B06: Services | Automatic Unpublishing on Last Service Deactivation | Unpublishes practitioner profile if practitioner deactivates their last active service | Service deactivation event | `ProfessionalProfile.is_published = False`, domain event emitted | N/A (Synchronous application hook) | `03_BE_WS04` §4.2 |

---

## 3. Comprehensive Edge Cases & Boundary Conditions

| # | Feature | Input / Scenario | Observed / Required Behavior |
|---|---------|------------------|------------------------------|
| 1 | B01: Registration | `date_of_birth` evaluates to age 12 years and 364 days | Immediately rejected with HTTP 422 Unprocessable Entity (`INELIGIBLE_AGE`). Zero database rows created. |
| 2 | B01: Registration | `date_of_birth` evaluates to age 13 years and 0 days | Accepted. Account created with `account_status='pending_verification'` and `user_profiles.age_bracket='13-17'`. |
| 3 | B01: Registration | Inbound payload contains guardian details or `role='guardian'` | HTTP 400 Bad Request. Guardian models, dashboards, and proxy links are explicitly rejected. |
| 4 | B01: Registration | Email `" Jane.Doe@Example.COM "` with leading/trailing spaces | Normalized to `"jane.doe@example.com"`. Matches unique functional index `ix_users_lower_email`. |
| 5 | B01: Login | Password verification fails 4 times, 5th attempt succeeds | Failed login counter resets to 0. Session issued normally. |
| 6 | B01: Login | Password verification fails 5 consecutive times | `users.locked_until` set to `now() + 15 minutes`. Returns HTTP 423 Locked with `Retry-After: 900`. |
| 7 | B01: Login | Valid credentials submitted while `locked_until > now()` | Rejected immediately with HTTP 423 Locked without verifying password. |
| 8 | B01: Login | Non-existent email submitted for authentication | System executes dummy Argon2id hash computation to eliminate timing discrepancies; returns generic HTTP 401. |
| 9 | B01: Login | User in `pending_verification` attempts login | Permitted to authenticate to access email verification banner and resend token; blocked from booking or services. |
| 10 | B01: Login | User in `suspended` or `deactivated` attempts login | Rejected with HTTP 403 Forbidden (`ACCOUNT_SUSPENDED` or `ACCOUNT_DEACTIVATED`). |
| 11 | B01: Sessions | Request submitted with valid cookie at 23 hours 59 minutes since last activity | Session accepted; `last_activity` updated to current timestamp; idle window extended. |
| 12 | B01: Sessions | Request submitted at 24 hours 01 minutes since last activity | Rejected with HTTP 401 Unauthorized (`SESSION_IDLE_TIMEOUT`). Session marked `is_revoked=True`. |
| 13 | B01: Sessions | Request submitted at 7 days 1 hour since creation (even if continuously active) | Rejected with HTTP 401 Unauthorized (`SESSION_EXPIRED`). Hard 7-day ceiling enforced. |
| 14 | B01: Password Reset | Password reset completed for user with 3 active browser sessions | All 3 sessions marked `is_revoked=True` with `revocation_reason='password_reset'`. Cookie tokens invalidated. |
| 15 | B02: RBAC | Multi-role user has `client` and `professional` roles | Permissions evaluate to mathematical union of both roles in `AuthenticatedPrincipal.permissions`. |
| 16 | B02: RLS | User A attempts `SELECT * FROM user_profiles WHERE user_id = :user_b_id` | Database returns 0 rows via PostgreSQL RLS `p_user_profiles_owner` (`user_id = app.current_user_id`). |
| 17 | B02: RLS | Platform Admin attempts `SELECT * FROM safeguarding_cases` | Database returns 0 rows. RESTRICTIVE RLS policy limits safeguarding tables exclusively to safeguarding roles. |
| 18 | B03: Onboarding | User aged 16 attempts to initialize `ProfessionalApplication` | Rejected with HTTP 403 Forbidden (`ADULT_ELIGIBILITY_REQUIRED`). Practitioners must be $\ge 18$. |
| 19 | B03: Onboarding | Applicant attempts to submit application without statutory license for licensing-required category | Rejected with HTTP 422 Unprocessable Entity (`MISSING_MANDATORY_CREDENTIALS`). |
| 20 | B03: Evidence | Applicant attempts upload of `.exe`, `.sh`, or `.zip` file | Rejected with HTTP 422 Unprocessable Entity (`DISALLOWED_MIME_TYPE`). Only PDF, PNG, JPEG permitted. |
| 21 | B03: Evidence | Applicant attempts upload of 21 MB file | Rejected before presigned URL generation with HTTP 422 (`FILE_EXCEEDS_MAX_SIZE_20MB`). |
| 22 | B03: Evidence | Binary upload confirms with checksum mismatch | API verifies object with Cloudflare R2; returns HTTP 400 Bad Request; document not bound. |
| 23 | B03: Resubmission | Verifier requests changes for 2 credentials; applicant uploads replacement for 1 | Resubmission endpoint rejects with HTTP 400 Bad Request (`UNRESOLVED_DEFICIENT_CREDENTIALS`). |
| 24 | B04: Verification | Compliance officer attempts to review their own professional application | HTTP 403 Forbidden (`SELF_REVIEW_PROHIBITED`). Self-vetting is strictly barred. |
| 25 | B04: Audit | Verifier calls document view link with reason `"checking"` (8 chars) | Rejected with HTTP 422 Unprocessable Entity (`ACCESS_REASON_TOO_SHORT`). Minimum 10 characters required. |
| 26 | B04: Decoupling | Professional authorization suspended due to ethics complaint | `authorization_status='suspended'`, `is_published=False`; **`users.account_status` remains `active`**. |
| 27 | B04: Decoupling | Professional authorization revoked following regulatory board strike-off | `authorization_status='revoked'`, `professional` role revoked; **`users.account_status` remains `active`**. |
| 28 | B04: Expiration | Statutory license reaches expiration date at midnight | Background sweeper sets `authorization_status='expired'`, `is_published=False`; `users.account_status` remains `active`. |
| 29 | B05: Visibility | Practitioner is `authorized` and `is_published=True` but has 0 active services | Profile is excluded from public directory and returns HTTP 404 on direct public lookups (Factor 3 failed). |
| 30 | B05: Visibility | Practitioner is `authorized` and has 3 active services, but `is_published=False` | Profile is hidden from public directory and returns HTTP 404 on direct public lookups (Factor 2 failed). |
| 31 | B05: Discovery | Public directory search query with `limit=500` | Pagination parameter `page_size` clamped to maximum ceiling of `100`. |
| 32 | B05: Anti-Scope | Client views therapist profile and reads comprehensive clinical narrative | Creates zero rows in `client_professional_relationships`; creates zero clinical duty of care. |
| 33 | B06: Services | Practitioner creates service with `duration_minutes=45` | Rejected with HTTP 422 Unprocessable Entity. Allowed durations restricted strictly to `{30, 50, 60, 90}`. |
| 34 | B06: Services | Practitioner creates service with `price=Decimal("-10.00")` | Rejected by Pydantic validation and PostgreSQL CheckConstraint `ck_pro_service_price: price >= 0`. |
| 35 | B06: Services | Client attempts to book second pro-bono ($0.00) session with same practitioner | Rejected by booking engine anti-abuse rule: clients are limited to 1 free introductory session per practitioner. |
| 36 | B06: Services | Practitioner updates service price from KES 4,000 to KES 6,000 | Existing confirmed booking remains frozen at `price_snapshot = 4000.00 KES`. |

---

## 4. Requirement Matrix & Cross-Workstream Breakdown

### Workstream BE-WS02: Identity, Authentication & Authorization

#### B01: Registration, Authentication & Session Lifecycle
- **Authoritative Citations**: `01_BE_WS02` §2.1–§4.4; `05_Lifecycle` §1–§5; `11_API` §2.1–§2.6; `12_Entity_Mapping` §2.1–§2.5.
- **Key Implementation Items**:
  1. `UserRegistrationService`: Normalizes email to lowercase; validates password complexity (12–128 chars, 1 uppercase, 1 lowercase, 1 digit, 1 special); validates date of birth ($\ge 13$ years old); creates `User`, `UserProfile`, and `UserRole(client)` atomically.
  2. `Argon2idHasher`: Constant-time password verification using OWASP parameters ($m=65536, t=3, p=4, \text{salt}=16\text{B}$).
  3. `EmailVerificationService`: Generates 32-byte CSPRNG token; stores SHA-256 hash in `email_verifications` with 24h TTL; confirms token and updates `account_status='active'`.
  4. `AuthSessionService`: Stateful browser sessions via `psychhub_session` cookie; stores SHA-256 hash in `auth_sessions`; dual expiration engine (24h idle sliding window, 7d absolute ceiling); Bearer token fallback for programmatic clients.
  5. `AccountLockoutManager`: Tracks consecutive failed attempts in `users.failed_login_attempts`; locks account for 15 minutes upon 5th failure (`locked_until = now() + 15m`).
  6. `PasswordResetService`: Zero user enumeration reset request (constant generic response); stores 15-minute token; resets password and executes global session revocation (`UPDATE auth_sessions SET is_revoked = True WHERE user_id = :id`).

#### B02: Roles, Permissions, Multi-Role & Authorization
- **Authoritative Citations**: `01_BE_WS02` §5.1–§6.2; `04_Architecture` §1–§3; `10_Matrix` §1–§6; `13_Contracts` §2.1–§2.2.
- **Key Implementation Items**:
  1. `Single Identity / Multi-Role Topology`: Central `User` record mapped 1:N to `roles` via `user_roles`.
  2. `In-Memory RBAC Permission Registry`: Code-defined `ROLE_PERMISSION_MAP` mapping roles (`client`, `professional`, `compliance_officer`, `clinical_director`, `safeguarding_lead`, etc.) to structured permission tokens (`domain:action[:scope]`). Satisfies Group A Contract 2 without new database tables.
  3. `AuthenticatedPrincipal Dependency`: Injects caller principal (user_id, email, status, roles, permissions, session_id) into FastAPI routes.
  4. `RLS Context Injection Hook`: Transaction-scoped `set_config('app.current_user_id', :id, true)` and `set_config('app.current_role', :role, true)` on connection checkout.
  5. `PostgreSQL RLS Policies`: Enforces user self-ownership on `user_profiles` and restrictive isolation on `safeguarding_cases`.

---

### Workstream BE-WS03: Professional Onboarding & Credential Verification

#### B03: Professional Application Lifecycle & Evidence Ingestion
- **Authoritative Citations**: `02_BE_WS03` §2–§5, §8; `06_Lifecycle` §1–§2; `11_API` §3.1–§3.4; `12_Entity_Mapping` §3.1–§3.4.
- **Key Implementation Items**:
  1. `ProfessionalApplication FSM`: Supports states `draft`, `submitted`, `under_review`, `changes_requested`, `approved`, `rejected`, `withdrawn`.
  2. `Pre-Submission Eligibility Guards`: Verifies adult status ($\ge 18$), active user account, verified email, category selection, personal statement ($\ge 50$ chars), and presence of mandatory credentials.
  3. `Cloudflare R2 Presigned Upload Provider`: Issues 15-minute presigned PUT URLs for private bucket `psychhub-production-media`; enforces MIME types (`application/pdf`, `image/jpeg`, `image/png`) and size limit (1 KB to 20 MB).
  4. `Credential Evidence Binding`: Confirms binary existence in R2; verifies SHA-256 checksum; binds metadata into `credential_documents` and `professional_credentials`.
  5. `Information Request & Resubmission Loop`: Verifier triggers `changes_requested` with deficiency notes; applicant replaces flagged documents and resubmits to `under_review`.
  6. `Abandoned Request Auto-Sweeper`: Hourly/daily cron task sweeps applications inactive for 30 days in `changes_requested` to `withdrawn`.

#### B04: Credential Verification & Practice Authorization Lifecycle
- **Authoritative Citations**: `02_BE_WS03` §6–§7, §9–§11; `06_Lifecycle` §3; `07_Workflow` §1–§5; `08_Matrix` §1–§6; `11_API` §3.5–§3.7, §12.2.1–§12.2.10.
- **Key Implementation Items**:
  1. `Queue Claiming & Self-Review Guard`: Verifiers claim submitted applications (`POST .../claim`); API enforces `principal.user_id != application.user_id`.
  2. `Sensitive Access Logging Interceptor`: Synchronously logs document view requests to `sensitive_access_events` with `target_data_domain = 'credential_document'`, mandatory $\ge 10$-character reason, and strips HMAC signatures from persisted logs.
  3. `Primary-Source Verification Recording`: Records verification method (`registry_lookup`, `direct_contact`, `notarized_document`, `third_party_service`) and status in `credential_verifications` without fabricating external APIs.
  4. `Professional Authorization FSM`: Manages states `pending`, `authorized`, `restricted`, `suspended`, `expired`, `revoked`.
  5. `Decoupled Identity Invariant`: Practice suspension, expiration, or revocation NEVER alters `users.account_status` (preserves client/learner access).
  6. `Automated Authorization Expiration Sweeper`: Sweeps authorizations where `expires_at <= now()` to `expired` and forces `is_published = False`.
  7. `90-Day Reapplication Cooldown`: Bars rejected applicants from reapplying for 90 days.

---

### Workstream BE-WS04: Professional Profiles & Services

#### B05: Professional Profiles & Directory Discovery
- **Authoritative Citations**: `03_BE_WS04` §1–§6, §9–§11; `09_Contract` §1–§4; `11_API` §4.1–§4.5; `12_Entity_Mapping` §3.2.
- **Key Implementation Items**:
  1. `ProfessionalProfile Modeling`: 1:1 anchor to `users.id`; manages `professional_title`, `headline`, `bio`, `languages`, `consultation_duration_minutes`, `default_hourly_rate`, `currency`.
  2. `Avatar Storage Integration`: Presigned upload flow targeting Cloudflare R2 public bucket (`psychhub-public-media`); max 5 MB, JPEG/PNG/WebP.
  3. `3-Factor Visibility Conjunction Engine`: Enforces public visibility if and only if:
     - `authorization_status in ('authorized', 'restricted')` AND `expires_at > now()`
     - `is_published == True`
     - Active services count $\ge 1$
  4. `Multi-Facet Discovery Search`: Filters by category, clinical specialty (`SpecialtyEnum`), language, price range, and delivery format with deterministic ranking (`relevance`, `price_asc`, `experience_desc`).
  5. `Composite Vanity URL Routing`: Implements routing `/p/{title}-{name}-{category}-{short_uuid}` resolving against trailing UUID prefix without database schema modifications.
  6. `Professional Operational Dashboard`: Aggregates profile completion percentage, licensing status banner, active services count, and financial summary.

#### B06: Professional Services & Pricing Catalogue
- **Authoritative Citations**: `03_BE_WS04` §7–§8; `09_Contract` §3.2; `11_API` §4.6; `12_Entity_Mapping` §3.6; `13_Contracts` §4.2, §5.1.
- **Key Implementation Items**:
  1. `ProfessionalService Management`: CRUD for consultation packages; validates permitted durations strictly to `{30, 50, 60, 90}` minutes; validates price $\ge 0.00$ and $\le 50,000.00$ KES.
  2. `Pro-Bono ($0.00) Consultation Engine`: Supports free introductory calls; bypasses platform commission deduction; enforces client limit of 1 free session per practitioner.
  3. `Immutable Booking Price Snapshotting Contract`: Guarantees Group D freezes service price and currency at booking creation (`Booking.price_snapshot`).
  4. `Group E Commission Decoupling`: Group B defines service prices but does NOT implement payment collection, commission calculations, or hardcode tariffs. Group E computes commission via `ck_earnings_net_calc`.
  5. `Service Deactivation Profile Sync`: Automatically unpublishes profile (`is_published = False`) if the last active service is deactivated.

---

## 5. Required Database Entities, Enums & Schema Constraints

All models are mapped 1:1 against Phase 5 baseline (`database/src/psychhub_db/models/`). Zero new tables or column alterations are permitted.

### Entity & Schema Specification Matrix

```
┌─────────────────────────────────┬────────────────────────────────┬───────────────────────────┬────────────────────────────────────────────────────────┐
│ Entity / SQLAlchemy Model       │ Table Name                     │ Primary Key               │ Key Constraints, Foreign Keys & Indexes                │
├─────────────────────────────────┼────────────────────────────────┼───────────────────────────┼────────────────────────────────────────────────────────┤
│ User                            │ users                          │ id (UUID)                 │ UNIQUE ix_users_lower_email (lower(email))             │
│                                 │                                │                           │ ck_user_status ('pending_verification', 'active', etc.)│
│ UserProfile                     │ user_profiles                  │ id (UUID)                 │ FK users.id (CASCADE), UNIQUE uq_user_profiles_user_id │
│ Role                            │ roles                          │ id (UUID)                 │ UNIQUE uq_roles_name (name)                            │
│ UserRole                        │ user_roles                     │ id (UUID)                 │ FK users.id (CASCADE), FK roles.id (RESTRICT)          │
│                                 │                                │                           │ UNIQUE uq_user_roles_user_role (user_id, role_id)      │
│ AuthSession                     │ auth_sessions                  │ id (UUID)                 │ FK users.id (CASCADE), UNIQUE uq_auth_sessions_token   │
│ EmailVerification               │ email_verifications            │ id (UUID)                 │ FK users.id (CASCADE), UNIQUE token_hash               │
│ AccountStatusHistory            │ account_status_history         │ id (UUID)                 │ FK users.id (CASCADE)                                  │
│ SecurityEvent                   │ security_events                │ id (UUID)                 │ FK users.id (SET NULL)                                 │
│ SensitiveAccessEvent            │ sensitive_access_events        │ id (UUID)                 │ Immutability Trigger (trg_sensitive_access_immutability)│
│ ProfessionalCategory            │ professional_categories        │ id (UUID)                 │ UNIQUE uq_pro_cat_code (code)                          │
│ ProfessionalProfile             │ professional_profiles          │ id (UUID)                 │ FK users.id (CASCADE), UNIQUE uq_pro_profiles_user_id  │
│ ProfessionalApplication         │ professional_applications      │ id (UUID)                 │ FK users.id (CASCADE), FK professional_categories.id   │
│                                 │                                │                           │ ck_application_status ('draft', 'submitted', etc.)     │
│ ApplicationReview               │ application_reviews            │ id (UUID)                 │ FK professional_applications.id (CASCADE)              │
│                                 │                                │                           │ FK reviewer_user_id -> users.id                        │
│ ProfessionalCredential          │ professional_credentials       │ id (UUID)                 │ FK professional_profiles.id (CASCADE)                  │
│                                 │                                │                           │ ck_pro_cred_dates (expiry_date > issue_date)           │
│                                 │                                │                           │ ck_cred_ver_status ('pending', 'verified', etc.)       │
│ CredentialDocument              │ credential_documents           │ id (UUID)                 │ FK professional_credentials.id (CASCADE)               │
│                                 │                                │                           │ ck_doc_file_size (0 < bytes <= 20971520)               │
│ CredentialVerification          │ credential_verifications       │ id (UUID)                 │ FK professional_credentials.id (CASCADE)               │
│                                 │                                │                           │ FK verified_by_user_id -> users.id                    │
│ ProfessionalAuthorization       │ professional_authorizations    │ id (UUID)                 │ FK professional_profiles.id (CASCADE), UNIQUE profile  │
│                                 │                                │                           │ ck_pro_auth_status ('authorized', 'suspended', etc.)   │
│ ProfessionalService             │ professional_services          │ id (UUID)                 │ FK professional_profiles.id (CASCADE)                  │
│                                 │                                │                           │ ck_pro_service_duration (duration_minutes > 0)         │
│                                 │                                │                           │ ck_pro_service_price (price >= 0)                      │
└─────────────────────────────────┴────────────────────────────────┴───────────────────────────┴────────────────────────────────────────────────────────┘
```

### Enumeration & Code Taxonomy

1. **User Account Status (`ck_user_status`)**:
   `'pending_verification'`, `'active'`, `'suspended'`, `'deactivated'`.
2. **Professional Application Status (`ck_application_status`)**:
   `'draft'`, `'submitted'`, `'under_review'`, `'changes_requested'`, `'approved'`, `'rejected'`, `'withdrawn'`.
3. **Credential Verification Status (`ck_cred_ver_status`)**:
   `'pending'`, `'verified'`, `'rejected'`, `'expired'`.
4. **Professional Authorization Status (`ck_pro_auth_status`)**:
   `'pending'`, `'authorized'`, `'restricted'`, `'suspended'`, `'expired'`, `'revoked'`.
5. **Credential Evidence Types**:
   `'degree'`, `'license'`, `'board_certification'`, `'malpractice_insurance'`, `'supervision_contract'`, `'good_standing_cert'`, `'identity_document'`.
6. **Primary-Source Verification Methods**:
   `'registry_lookup'`, `'direct_contact'`, `'notarized_document'`, `'third_party_service'`.
7. **Service Types (`ServiceTypeEnum`)**:
   `'individual_therapy'`, `'couples_therapy'`, `'consultation'`, `'psychiatric_evaluation'`, `'group_session'`.
8. **Permitted Service Durations**:
   `30`, `50`, `60`, `90` minutes.
9. **Clinical Specialties Taxonomy (`SpecialtyEnum`)**:
   `depression`, `bipolar_disorder`, `mood_regulation`, `anxiety_generalized`, `panic_disorder`, `trauma_ptsd`, `complex_trauma`, `ocd`, `couples_therapy`, `marriage_counselling`, `family_systems`, `divorce_separation`, `adolescent_health`, `young_adult_transitions`, `geriatric_mental_health`, `substance_addiction`, `alcohol_recovery`, `behavioral_addiction`, `eating_disorders`, `grief_bereavement`, `career_burnout`, `executive_stress`, `chronic_illness_coping`.

---

## 6. Complete API Endpoint Specification Catalogue

| # | HTTP Method | Endpoint Route | Workstream | Primary Auth / Role | Description & Side Effects |
|---|-------------|----------------|------------|---------------------|----------------------------|
| 1 | `POST` | `/api/v1/auth/register` | BE-WS02 | Public / Anonymous | Self-registration; validates age $\ge 13$; creates user, profile, client role |
| 2 | `POST` | `/api/v1/auth/verify-email` | BE-WS02 | Public / Anonymous | Consumes 24h verification token; transitions account to `active` |
| 3 | `POST` | `/api/v1/auth/login` | BE-WS02 | Public / Anonymous | Authenticates via Argon2id; evaluates lockout; issues `psychhub_session` cookie |
| 4 | `POST` | `/api/v1/auth/logout` | BE-WS02 | Authenticated User | Revokes session in `auth_sessions`; clears cookie with `Max-Age=0` |
| 5 | `POST` | `/api/v1/auth/sessions/revoke-all` | BE-WS02 | Authenticated User | Revokes all active sessions for current user (device compromise mitigation) |
| 6 | `POST` | `/api/v1/auth/forgot-password` | BE-WS02 | Public / Anonymous | Initiates reset token with zero user enumeration leak |
| 7 | `POST` | `/api/v1/auth/reset-password` | BE-WS02 | Public / Anonymous | Consumes 15m reset token; updates password; revokes all user sessions globally |
| 8 | `GET` | `/api/v1/users/me` | BE-WS02 | Authenticated User | Retrieves biographical profile, roles, and status of caller |
| 9 | `PUT` | `/api/v1/users/me` | BE-WS02 | Authenticated User | Updates user profile attributes (display name, timezone, locale) |
| 10 | `POST` | `/api/v1/professionals/applications` | BE-WS03 | Authenticated (`client`) | Initializes or saves draft onboarding application; validates age $\ge 18$ |
| 11 | `GET` | `/api/v1/professionals/applications/mine` | BE-WS03 | Authenticated Applicant | Retrieves applicant's current application, attached credentials, and reviews |
| 12 | `POST` | `/api/v1/professionals/credentials` | BE-WS03 | Authenticated Applicant | Creates credential record (degree, license, insurance) |
| 13 | `POST` | `/api/v1/professionals/credentials/{id}/upload-intent` | BE-WS03 | Authenticated Applicant | Issues 15-min presigned PUT URL for Cloudflare R2 upload |
| 14 | `POST` | `/api/v1/professionals/credentials/{id}/confirm-upload` | BE-WS03 | Authenticated Applicant | Verifies R2 binary presence and checksum; binds `CredentialDocument` |
| 15 | `POST` | `/api/v1/professionals/applications/mine/submit` | BE-WS03 | Authenticated Applicant | Submits application for compliance triage; locks applicant editing |
| 16 | `POST` | `/api/v1/professionals/applications/mine/resubmit` | BE-WS03 | Authenticated Applicant | Resubmits corrected evidence after changes requested; returns to under_review |
| 17 | `POST` | `/api/v1/professionals/applications/mine/withdraw` | BE-WS03 | Authenticated Applicant | Voluntarily withdraws application; releases queue claim |
| 18 | `GET` | `/api/v1/admin/professionals/applications` | BE-WS03 | Verifier / Compliance | Lists applications in triage queue with status/category filters |
| 19 | `POST` | `/api/v1/admin/professionals/applications/{id}/claim` | BE-WS03 | Verifier / Compliance | Claims application; enforces `SELF_REVIEW_PROHIBITED` guard |
| 20 | `POST` | `/api/v1/admin/professionals/credentials/{id}/documents/{doc_id}/download-url` | BE-WS03 | Verifier / Compliance | Presigned GET URL with mandatory synchronous `sensitive_access_events` logging |
| 21 | `POST` | `/api/v1/admin/professionals/credentials/{id}/verify` | BE-WS03 | Verifier | Records primary-source verification decision in `credential_verifications` |
| 22 | `POST` | `/api/v1/admin/professionals/applications/{id}/request-changes` | BE-WS03 | Verifier | Transitions to `changes_requested`; sends itemized deficiency notes |
| 23 | `POST` | `/api/v1/admin/professionals/applications/{id}/approve` | BE-WS03 | Compliance Officer | Approves application; creates `ProfessionalAuthorization`; grants pro role |
| 24 | `POST` | `/api/v1/admin/professionals/applications/{id}/reject` | BE-WS03 | Compliance Officer | Rejects application; enforces 90-day cooldown; preserves user account |
| 25 | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/restrict` | BE-WS03 | Clinical Director | Applies scope restrictions (Adults Only, Supervised Practice) |
| 26 | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/suspend` | BE-WS03 | Compliance Officer | Freezes practice during disciplinary investigation; decouples user account |
| 27 | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/reinstate` | BE-WS03 | Compliance Officer | Restores practice authorization if attached licenses remain unexpired |
| 28 | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/revoke` | BE-WS03 | Compliance Officer | Permanently revokes authorization after board strike-off; strips pro role |
| 29 | `GET` | `/api/v1/professionals/me/profile` | BE-WS04 | Profile Owner | Retrieves practitioner profile details, verification status, and services |
| 30 | `PUT` | `/api/v1/professionals/me/profile` | BE-WS04 | Profile Owner | Modifies clinical title, headline, bio, languages, default rates |
| 31 | `POST` | `/api/v1/professionals/me/profile/avatar/presigned-upload` | BE-WS04 | Profile Owner | Issues 15-min presigned PUT URL for Cloudflare R2 public avatar |
| 32 | `POST` | `/api/v1/professionals/me/profile/avatar/confirm` | BE-WS04 | Profile Owner | Confirms avatar upload and updates public CDN URL |
| 33 | `POST` | `/api/v1/professionals/me/profile/publish` | BE-WS04 | Profile Owner (`professional`) | Toggles profile publication; strictly enforces 3-Factor Conjunction |
| 34 | `POST` | `/api/v1/professionals/me/profile/unpublish` | BE-WS04 | Profile Owner (`professional`) | Voluntarily pauses public directory discovery |
| 35 | `GET` | `/api/v1/public/professionals` | BE-WS04 | Public / Anonymous | Public directory search; enforces 3-factor visibility conjunction |
| 36 | `GET` | `/api/v1/public/professionals/{slug_or_id}` | BE-WS04 | Public / Anonymous | Public practitioner profile detail page; zero clinical relationship created |
| 37 | `GET` | `/api/v1/professionals/me/services` | BE-WS04 | Profile Owner | Lists all services in practitioner catalogue |
| 38 | `POST` | `/api/v1/professionals/me/services` | BE-WS04 | Profile Owner (`professional`) | Creates consultation offering; validates duration in `{30, 50, 60, 90}` and price $\ge 0$ |
| 39 | `PUT` | `/api/v1/professionals/me/services/{id}` | BE-WS04 | Profile Owner (`professional`) | Modifies service details, duration, pricing, or active state |
| 40 | `DELETE` | `/api/v1/professionals/me/services/{id}` | BE-WS04 | Profile Owner (`professional`) | Soft-deletes or deactivates service; triggers auto-unpublish if last active |
| 41 | `GET` | `/api/v1/professionals/me/dashboard` | BE-WS04 | Authenticated Practitioner | Aggregates onboarding score, verification alert banners, upcoming sessions |

---

## 7. Architectural Constraints, Safeguards & Regulatory Notice

### 7.1 Age-Aware Eligibility & Child Safeguarding
1. **Under-13 Barred**: Registration strictly asserts $\text{age} \ge 13$. Any user below 13 is denied account creation at input validation.
2. **Prohibition of Guardian Modules**: The backend architecture explicitly excludes parent/guardian dashboards, parent accounts, and proxy access.
3. **Adolescent Controls (13–17)**: Users aged 13–17 are flagged with `age_bracket='13-17'`. They possess standard client privileges for educational programmes but are gated from unconfirmed 1:1 clinical teleconsultations.

### 7.2 Clinical Scope Boundary
Browsing a professional profile, viewing services, or purchasing educational courses **NEVER** establishes a `ClientProfessionalRelationship` or clinical duty of care. Clinical relationships exist exclusively when initiated via Group D teleconsultation intake and booking workflows.

### 7.3 Decoupled Identity vs Practice Authorization
A human user account (`users.account_status`) is strictly decoupled from their professional practice authorization (`professional_authorizations.authorization_status`). Suspending, expiring, or revoking a practitioner's clinical authorization immediately hides their profile and freezes booking calendars, but leaves `users.account_status = 'active'`, allowing them to continue accessing personal therapy and learning courses.

### 7.4 Zero-Binary Storage Architecture
All credential evidence artifacts and practitioner avatars reside in private Cloudflare R2 object storage (`psychhub-production-media`). PostgreSQL stores only audited metadata (`storage_ref`, `sha256_checksum`, `file_size_bytes`, `mime_type`).

### 7.5 Primary-Source Regulatory Verification Notice
In accordance with Wave 1 boundaries, all statutory accreditation bodies (KMPDC, KPA, KCPA, KNASW, ICF, GMC, BPS, APA) and insurance coverage thresholds are marked with `[NEEDS CONFIRMATION & APPROVAL]`. Verification workflows rely on manual registrar queries and public registries without fabricating automated APIs.

---

## 8. Summary Assessment & Traceability Verification

| Workstream | Modules | Requirement Coverage | Specification Sources | Baseline Alignment | Status |
|---|---|---|---|---|---|
| BE-WS02 | B01, B02 | 100% | `01_BE_WS02`, `04_Diagram`, `05_Diagram`, `10_Matrix`, `11_API`, `12_Entity` | Phase 5 `psychhub_db.models.identity` | **AUTHORITATIVE & VERIFIED** |
| BE-WS03 | B03, B04 | 100% | `02_BE_WS03`, `06_Diagram`, `07_Workflow`, `08_Matrix`, `11_API`, `12_Entity` | Phase 5 `psychhub_db.models.professionals` | **AUTHORITATIVE & VERIFIED** |
| BE-WS04 | B05, B06 | 100% | `03_BE_WS04`, `09_Contract`, `11_API`, `12_Entity`, `13_Contracts` | Phase 5 `psychhub_db.models.professionals` | **AUTHORITATIVE & VERIFIED** |
| Cross-Cutting | Invariants | 100% | `GROUP_B_CONSOLIDATED`, `13_Contracts`, `14_Acceptance`, `15_UDR` | Group A, D, E, F Shared Contracts | **AUTHORITATIVE & VERIFIED** |

This concludes the authoritative specification mining analysis for PsychHub Phase 6 Batch 1 Group B.
