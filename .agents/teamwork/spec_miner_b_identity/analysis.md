# Specification Survey Report: Workstream BE-WS02 (Identity, Authentication & Authorization)

**Document Version:** 1.0.0  
**Phase:** Phase 6 Backend Engineering Programme — Wave 1 Survey Phase  
**Authoring Agent:** `spec_miner_b_identity` (Representative for Agents B01/B02)  
**Governing Documents:**  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- Phase 5 Database Engineering Baseline (`psychhub_db.models.identity`, `psychhub_db.security`)
- Alembic Initial Schema Migration `031e6e8c762e_initial_schema.py`
- Group A Shared Contract Catalogue (`docs/specifications/wave1_group_a/shared_contract_catalogue.md`)
- Group A Security Foundation Specification (`docs/specifications/wave1_group_a/security_foundation_specification.md`)
- Group A Group B–F Downstream Dependency Guide (`docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md`)
- Group A API & Dependency Architecture (`docs/specifications/wave1_group_a/api_and_dependency_architecture.md`)
- Group F Notification Catalogue & Event Mapping (`docs/specifications/wave1_group_f/07_Notification_Catalogue_and_Event_Mapping.md`)
- Group F Audit Event Architecture (`docs/specifications/wave1_group_f/08_Audit_Event_Architecture.md`)

---

## 1. Executive Summary & Specification Scope

Workstream **BE-WS02 (Identity, Authentication & Authorization)** provides the central identity, credential verification, session lifecycle, role-based access control (RBAC), and resource-level isolation foundation for the entire PsychHub platform. 

Every subsequent capability—including professional onboarding (BE-WS03), public practitioner profiles (BE-WS04), course marketplace (BE-WS05/06), teleconsultation bookings (BE-WS07/08/09), payment processing (BE-WS10/11), and safeguarding governance (BE-WS12/13/14)—depends directly on the security, integrity, and non-repudiation guarantees established in BE-WS02.

### Core Architectural Principles
1. **Single Central Identity with Decoupled Roles:** A physical individual is represented by exactly one `User` entity and one associated `UserProfile` entity. Professional, administrative, clinical, and client capabilities are modeled through distinct `roles` and dynamic relationships, never parallel user records.
2. **Zero Inherent Privilege upon Creation:** Account registration creates a baseline identity in `pending_verification` status. Creation of an account does NOT grant professional practice rights, administrative permissions, or establish a therapist-client relationship.
3. **OWASP/Argon2id Password Security:** Passwords are never stored in plaintext, never logged, and hashed strictly using state-of-the-art Argon2id with parameters aligned to OWASP recommendations ($m=65536\text{ KiB}, t=3, p=4$).
4. **Secure, Server-Managed Stateful Sessions:** Client authentication state is governed through server-side `auth_sessions` linked via cryptographically secure, random tokens stored in `HttpOnly`, `Secure`, `SameSite=Lax` browser cookies. Database records store only the SHA-256 hash of the token.
5. **Multi-Tenant & Row-Level Security (RLS) Alignment:** The application layer propagates caller identity and active roles into transaction-local PostgreSQL configuration variables (`app.current_user_id`, `app.current_role`), activating PostgreSQL RESTRICTIVE RLS policies with zero connection pool leakage.
6. **Strict Age and Guardian Boundaries:** Absolute adherence to platform boundaries: **NO guardian accounts, NO guardian dashboards, and NO assumption of under-13 eligibility**.

---

## 2. Features Discovered

The following table provides an exhaustive enumeration of all capabilities and interfaces discovered across authoritative models, test suites, and upstream specifications for BE-WS02.

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Identity Registration | Central User Account Creation | Creates primary identity with case-insensitive unique email and pending status | `email: str`, `password: str`, `phone_number: Optional[str]`, `account_intent: Optional[str]` | `User` object (`id`, `email`, `account_status='pending_verification'`, `email_verified=False`) | HTTP 409 Conflict if email exists (case-insensitive); HTTP 422 if invalid email or weak password | `psychhub_db.models.identity.User`, `test_workflow_01_registration_rbac.py:40-58` |
| 2 | Identity Registration | User Biographical Profile Setup | Initializes mandatory personal biographical profile attached 1:1 to User | `user_id: UUID`, `first_name: str`, `last_name: str`, `display_name: Optional[str]`, `timezone: str`, `locale: str`, `date_of_birth: Optional[Date]` | `UserProfile` record created | HTTP 409 on duplicate user profile (`user_id` unique constraint); HTTP 422 on missing required names | `psychhub_db.models.identity.UserProfile`, `test_workflow_01_registration_rbac.py:59-71` |
| 3 | Identity Verification | Single-Use Email Verification Token Issuance | Generates a cryptographically random, 32-byte URL-safe verification token, computes SHA-256 hash, stores hash with TTL | `user_id: UUID`, `email: str` | `EmailVerification` record (`token_hash`, `expires_at=now+24h`, `is_used=False`) | HTTP 429 if rate limit exceeded; HTTP 404 if user not found | `psychhub_db.models.identity.EmailVerification`, `test_workflow_01_registration_rbac.py:72-86` |
| 4 | Identity Verification | Email Verification Confirmation | Consumes raw verification token, verifies hash and expiration, updates user status to active, marks token used | `raw_token: str` | `user.account_status='active'`, `user.email_verified=True`, `verification.is_used=True`, `verification.used_at=now()` | HTTP 400 Bad Request or HTTP 410 Gone if token expired, used, or invalid; no status change | `psychhub_db.models.identity.EmailVerification`, `test_workflow_01_registration_rbac.py:87-106` |
| 5 | Identity Lifecycle | Account Status State Machine | Manages valid transitions between `pending_verification`, `active`, `suspended`, and `deactivated` | `user_id: UUID`, `target_status: str`, `reason: str`, `changed_by_user_id: Optional[UUID]` | Updated `User.account_status`, new `AccountStatusHistory` row | SQL CheckConstraint violation `ck_user_status` if status invalid; HTTP 400 on invalid state transition | `psychhub_db.models.identity.AccountStatusHistory`, `psychhub_db.models.identity.User` |
| 6 | Authentication | Credential Validation via Argon2id | Verifies cleartext password against stored Argon2id hash using constant-time comparison | `email: str`, `password: str` | Authenticated boolean / Principal context | Increments `failed_login_attempts`; logs `security_events`; applies lockout if limit reached | `test_workflow_01_registration_rbac.py:31-35`, `security_foundation_specification.md` |
| 7 | Authentication | Brute-Force Defense & Account Lockout | Enforces 5-attempt failed login ceiling, locks account for 15-30 minutes | `user_id: UUID` or `email: str` | `User.locked_until = now() + 15m`, `auth.lockout.applied` audit event, critical lockout notification | HTTP 423 Locked with `locked_until` timestamp header; rejects further login attempts | `User.failed_login_attempts`, `User.locked_until`, `07_Notification_Catalogue_and_Event_Mapping.md:87` |
| 8 | Session Management | Server-Managed Session Issuance | Generates cryptographically secure session token, stores SHA-256 hash in DB, issues HttpOnly cookie | `user_id: UUID`, `ip_address: str`, `user_agent: str` | `AuthSession` record, `Set-Cookie: psychhub_session=...; HttpOnly; Secure; SameSite=Lax` | HTTP 500 if database session generation fails | `psychhub_db.models.identity.AuthSession`, `shared_contract_catalogue.md:214-363` |
| 9 | Session Management | Inactivity & Absolute Session Expiration | Evaluates session validity against 24-hour idle timeout and 7-day absolute duration ceiling | Inbound `psychhub_session` cookie | Active principal resolution or rejection | HTTP 401 Unauthorized with `WWW-Authenticate: Bearer` and cookie clearance header | `AuthSession.expires_at`, `SecurityConfig.session_duration_days` |
| 10 | Session Management | Session Invalidation & Revocation | Explicit logout or administrative revocation marking session `is_revoked=True` | `session_id: UUID`, `revocation_reason: str` | `AuthSession.is_revoked=True`, `revoked_at=now()`, cleared client cookie | HTTP 404 if session not found; HTTP 400 if already revoked | `psychhub_db.models.identity.AuthSession`, `08_Audit_Event_Architecture.md:209` |
| 11 | Session Management | Global Session Termination on Password Reset | Automatically invalidates all active sessions for a user upon credential change or reset | `user_id: UUID`, `reason='password_reset'` | All user sessions set to `is_revoked=True`, `revoked_at=now()` | DB transaction rollback on failure | `ORIGINAL_REQUEST.md:22`, `AuthSession` |
| 12 | Password Recovery | Password Reset Request Initiation | Accepts user email, verifies existence without leaking enumeration, generates reset token | `email: str` | Generic success response; emits `auth_password_reset` notification with single-use link | Always returns generic HTTP 200/202 to prevent user enumeration | `07_Notification_Catalogue_and_Event_Mapping.md:122-171`, `roles.sql:164` |
| 13 | Password Recovery | Password Reset Execution | Validates single-use reset token hash and TTL (15-60 min), updates `password_hash`, revokes sessions | `reset_token: str`, `new_password: str` | Updated `User.password_hash`, invalidated tokens, invalidated sessions | HTTP 400 Bad Request or HTTP 410 Gone on invalid/expired/used token | `ORIGINAL_REQUEST.md:19`, `security_foundation_specification.md` |
| 14 | Authorization & RBAC | Role Definition & System Seed | Authoritative database role catalog (`client`, `professional`, `safeguarding_lead`, etc.) | `name: str`, `description: str`, `is_system_role: bool` | `Role` record | HTTP 409 on duplicate role name (`uq_roles_name`) | `psychhub_db.models.identity.Role`, `setup_roles.py` |
| 15 | Authorization & RBAC | Multi-Role User Assignment | Maps central User to one or more Role records with tracking of assigner | `user_id: UUID`, `role_id: UUID`, `assigned_by_user_id: Optional[UUID]` | `UserRole` record | HTTP 409 Conflict if role already assigned to user (`uq_user_roles_user_role`) | `psychhub_db.models.identity.UserRole`, `test_workflow_01_registration_rbac.py:186-243` |
| 16 | Authorization & RBAC | Granular Permission Resolution | Maps active DB roles to granular permission set strings on `AuthenticatedPrincipal` | `roles: List[str]` | `permissions: Set[str]` (e.g., `{"profile:read", "intake:submit"}`) | Fallback to empty permission set if no roles match | `contracts.auth.principal.v1`, `shared_contract_catalogue.md:265-287` |
| 17 | Authorization & RBAC | Route-Level Role & Permission Guards | FastAPI dependency factories enforcing caller active status, roles, and permissions | `allowed_roles: List[str]`, `required_permissions: List[str]` | Injected `AuthenticatedPrincipal` | HTTP 401 if unauthenticated; HTTP 403 if role/permission missing or account suspended | `contracts.auth.principal.v1:288-312`, `security_foundation_specification.md:540-565` |
| 18 | Resource-Level Isolation | Transaction-Local PostgreSQL RLS Injection | Injects caller identity and role into PostgreSQL session GUCs with automatic cleanup | `user_id: UUID`, `role: str`, `tenant_id: Optional[UUID]` | Connection with `SET LOCAL app.current_user_id` & `app.current_role` active | HTTP 503 if connection pool timeout; GUCs automatically revert on commit/rollback | `contracts.database.session.v1`, `apply_rls.py`, `test_rls_isolation.py:181-197` |
| 19 | Security Telemetry | Security Event Logging | Records operational auth events (`login_failed`, `email_verified`, `session_created`) | `user_id: Optional[UUID]`, `event_type: str`, `ip_address: str`, `user_agent: Optional[str]`, `details: Optional[str]` | `SecurityEvent` record created | Fails gracefully without blocking main authentication flow | `psychhub_db.models.identity.SecurityEvent`, `test_workflow_01_registration_rbac.py:125-134` |
| 20 | Compliance Auditing | Immutable Audit Event Emission | Synchronously records governance/state mutations to cryptographically hash-chained audit log | `event_type: str`, `actor_user_id: UUID`, `actor_role: str`, `action: str`, `resource_type: str`, `resource_id: str` | `AuditEvent` record with SHA-256 hash in `metadata_json._integrity` | Aborts parent transaction if audit insert fails (guaranteed auditability) | `psychhub_db.models.audit.AuditEvent`, `08_Audit_Event_Architecture.md:76-83` |
| 21 | Abuse Mitigation | Sliding-Window Auth Rate Limiter | Redis-backed token bucket limiting sensitive auth requests (10 req/min per IP+Email) | `key: f"auth:{ip}:{sha256(email)}"`, `limit=10`, `window=60s` | `RateLimitResult(allowed, remaining, retry_after)` | HTTP 429 Too Many Requests with `Retry-After` header; fails closed (HTTP 503) on Redis drop | `IRateLimiter`, `security_foundation_specification.md:245-451` |
| 22 | Age-Aware Boundaries | Date of Birth & Age Bracket Validation | Checks user age against platform eligibility; rejects under-13 registrations | `date_of_birth: Date`, `age_bracket: Optional[str]` | Validated age metadata in `UserProfile` | HTTP 422 Unprocessable Entity if calculated age < 13; flags 13-17 for adolescent policy | `ORIGINAL_REQUEST.md:71-72`, `UserProfile.date_of_birth`, `UserProfile.age_bracket` |

---

## 3. Edge Cases & Boundary Behaviors

The following table documents the exact observable behaviors under edge conditions, malformed inputs, concurrency stress, and adversarial probing.

| # | Feature | Input / Condition | Observed Behavior |
|---|---------|-------------------|-------------------|
| 1 | Email Registration | Email casing variations: registering `Jane.Doe@Example.com` then `jane.doe@example.com` | Second registration fails with `IntegrityError` / HTTP 409 Conflict via `ix_users_lower_email` (`lower(email)` unique index) and model validator `validate_email`. |
| 2 | Email Registration | Empty string or whitespace-only email | Pydantic validation rejects with HTTP 422; SQLAlchemy `@validates("email")` raises `ValueError("Email cannot be empty")`. |
| 3 | Password Storage | Plaintext password submission during registration | Password is never written to DB or logs; immediately hashed into `$argon2id$v=19$m=65536,t=3,p=4$...` format. Raw password discarded from memory. |
| 4 | Verification Token | Reusing a previously consumed verification token | Query filters by `is_used == False`. Consumed token evaluates to null/expired; system returns HTTP 400/410 Bad Request. Token reuse is blocked. |
| 5 | Verification Token | Verification token submitted after 24-hour expiration window | Evaluation against `expires_at < now()` fails; system returns HTTP 410 Gone with recommendation to request a fresh token. |
| 6 | Role Assignment | Assigning the same role twice to the same user (e.g. `client` + `client`) | Unique constraint `uq_user_roles_user_role` raises `IntegrityError` / HTTP 409 Conflict. Duplicate assignment rejected. |
| 7 | Multi-Role Possession | Assigning distinct roles (`client` + `professional` or `client` + `moderator`) | Both rows persist in `user_roles`; user possesses union of permissions across both roles. Central identity remains unified. |
| 8 | Professional Privileges | Newly registered user with `intent="professional"` querying therapist endpoints | User receives HTTP 403 Forbidden. User has only `client` role until formal verification (BE-WS03) and authorization approval occurs. |
| 9 | Authentication Lockout | 5 consecutive invalid password submissions within 15 minutes | On 5th failure, `failed_login_attempts=5`, `locked_until=now()+15m`. 6th attempt immediately rejected with HTTP 423 Locked before Argon2id calculation. |
| 10 | Authentication Lockout | Valid password submitted while `now() < locked_until` | System rejects with HTTP 423 Locked; does not evaluate password or clear lockout until expiration window passes or admin clears. |
| 11 | Authentication Lockout | Successful login following 4 failed attempts (before lockout threshold) | On successful password match, `failed_login_attempts` counter resets to `0`. Lockout avoided. |
| 12 | Session Hijack Detection | Inbound request on active session with mismatched User-Agent or completely different IP subnet | Session invalidated immediately (`is_revoked=True`, `revocation_reason='session_hijack_detected'`), `security_events` row logged, returns HTTP 401. |
| 13 | Session Expiry | Request arriving after 24 hours of inactivity on a 7-day session | Idle timeout check fails (`last_activity + 24h < now()`); session marked expired, client cookie cleared, returns HTTP 401. |
| 14 | Session Expiry | Active user submitting requests continuously past 7 days from session creation | Absolute ceiling reached (`created_at + 7d < now()`); session expired despite active usage, requiring fresh authentication. |
| 15 | Password Reset | User successfully completes password reset while logged in on multiple devices | All active `auth_sessions` for that `user_id` are batch-revoked with `revocation_reason='password_reset'`. All devices forced to log in again. |
| 16 | Account Suspension | User account transitioned to `account_status='suspended'` by administrative staff | Immediate session revocation; subsequent requests receive HTTP 403 Forbidden with machine-readable code `ACCOUNT_SUSPENDED`. |
| 17 | Account Deactivation | User account transitioned to `account_status='deactivated'` | Login rejected with HTTP 403 Forbidden `ACCOUNT_DEACTIVATED`; historical data retained in database under statutory retention holds. |
| 18 | RLS Context Isolation | Worker pool connection checkin after serving an RLS-scoped transaction | PostgreSQL `RESET ALL` event listener sanitizes connection; subsequent request checking `current_setting('app.current_user_id')` receives empty string `""`. |
| 19 | Safeguarding RLS Bypass | Platform administrator (`app.current_role='platform_admin'`) querying `safeguarding_cases` | PostgreSQL RESTRICTIVE RLS policy evaluates to false; query returns exactly `0 rows`. Administrator cannot bypass safeguarding isolation. |
| 20 | Age Verification | Date of birth entered indicating applicant is under 13 years old (e.g. 11 years) | Immediate validation failure: HTTP 422 Unprocessable Entity `INELIGIBLE_AGE`. Account creation rejected. |
| 21 | Age Verification | Date of birth entered indicating applicant is 13–17 years old | Registration accepted into standard user identity, but flagged with `age_bracket='13-17'`; clinical teleconsultation booking gated pending unresolved adolescent policy. |
| 22 | Guardian Module Request | Request attempting to create a "guardian account" or link child to parent dashboard | Request rejected with HTTP 404 Not Found / 400 Bad Request. System explicitly prohibits guardian accounts or dashboards. |

---

## 4. Authoritative Database Schema & Model Analysis

### 4.1 Master Entity Mapping in `psychhub_db.models.identity`

The Phase 5 database baseline exports eight physical entities within Domain 1. In compliance with programme constraints, **no database models or Alembic migrations are modified during Wave 1**.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              DOMAIN 1: IDENTITY & ACCESS                               │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│        ┌─────────────────────────┐               ┌───────────────────────────────┐     │
│        │          users          │1             1│         user_profiles         │     │
│        ├─────────────────────────┤───────────────┤───────────────────────────────┤     │
│        │ id (UUID, PK)           │               │ id (UUID, PK)                 │     │
│        │ email (VARCHAR, UQ)     │               │ user_id (UUID, FK, UQ)        │     │
│        │ password_hash (VARCHAR) │               │ first_name (VARCHAR)          │     │
│        │ account_status (VARCHAR)│               │ last_name (VARCHAR)           │     │
│        │ email_verified (BOOL)   │               │ display_name (VARCHAR)        │     │
│        │ phone_number (VARCHAR)  │               │ date_of_birth (DATE)          │     │
│        │ phone_verified (BOOL)   │               │ age_bracket (VARCHAR)         │     │
│        │ failed_login_attempts   │               │ timezone (VARCHAR)            │     │
│        │ locked_until (TIMESTAMPTZ)              │ locale (VARCHAR)              │     │
│        │ created_at / updated_at │               │ bio (TEXT)                    │     │
│        └────────────┬────────────┘               └───────────────────────────────┘     │
│                     │                                                                  │
│         ┌───────────┼───────────┬───────────────┬───────────────┐                      │
│         │1          │1          │1              │1              │1                     │
│         ▼*          ▼*          ▼*              ▼*              ▼*                     │
│  ┌────────────┐┌───────────┐┌──────────────┐┌───────────────┐┌──────────────────────┐ │
│  │ user_roles ││auth_sess- ││email_verifi- ││security_events││account_status_history│ │
│  │            ││  ions     ││  cations     ││               ││                      │ │
│  ├────────────┤├───────────┤├──────────────┤├───────────────┤├──────────────────────┤ │
│  │ id (PK)    ││ id (PK)   ││ id (PK)      ││ id (PK)       ││ id (PK)              │ │
│  │ user_id(FK)││ user_id   ││ user_id (FK) ││ user_id (FK)  ││ user_id (FK)         │ │
│  │ role_id(FK)││ token_hash││ token_hash   ││ event_type    ││ old_status (VARCHAR) │ │
│  │ assigned_at││ ip_address││ email        ││ ip_address    ││ new_status (VARCHAR) │ │
│  │ assigned_by││ expires_at││ expires_at   ││ user_agent    ││ reason (TEXT)        │ │
│  └─────┬──────┘│ is_revoked││ is_used      ││ details       ││ changed_by_user_id   │ │
│        │*      │ revoked_at││ used_at      ││ occurred_at   ││ changed_at           │ │
│        ▼1      └───────────┘└──────────────┘└───────────────┘└──────────────────────┘ │
│  ┌────────────┐                                                                        │
│  │   roles    │                                                                        │
│  ├────────────┤                                                                        │
│  │ id (PK)    │                                                                        │
│  │ name (UQ)  │                                                                        │
│  │ description│                                                                        │
│  │ is_system  │                                                                        │
│  └────────────┘                                                                        │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

#### Detailed Column Specifications & Physical Table Layout

1. **`users` (Primary Identity Anchor)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `email`: `VARCHAR(255)`, `UNIQUE`, `NOT NULL`. Case-insensitively indexed via `ix_users_lower_email` on `lower(email)`. Model-level validator strips whitespace and converts to lowercase.
   - `password_hash`: `VARCHAR(255)`, `NOT NULL`. Stores Argon2id hash representation.
   - `account_status`: `VARCHAR(32)`, `NOT NULL`, default `'pending_verification'`. Governed by CheckConstraint `ck_user_status`: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`.
   - `email_verified`: `BOOLEAN`, `NOT NULL`, default `FALSE`.
   - `phone_number`: `VARCHAR(32)`, `NULLABLE`. Kenyan MSISDN in E.164 format.
   - `phone_verified`: `BOOLEAN`, `NOT NULL`, default `FALSE`.
   - `failed_login_attempts`: `INTEGER`, `NOT NULL`, default `0`.
   - `locked_until`: `TIMESTAMP WITH TIME ZONE`, `NULLABLE`.
   - `created_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`, default `UTC now`.
   - `updated_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`, default `UTC now`.

2. **`user_profiles` (Biographical & Cultural Scoping)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `user_id`: `UUID`, `UNIQUE`, `NOT NULL`. Foreign Key referencing `users.id` with `ON DELETE CASCADE`.
   - `first_name`: `VARCHAR(100)`, `NOT NULL`.
   - `last_name`: `VARCHAR(100)`, `NOT NULL`.
   - `display_name`: `VARCHAR(100)`, `NULLABLE`. Public-facing handle or abbreviated name.
   - `date_of_birth`: `DATE`, `NULLABLE`.
   - `age_bracket`: `VARCHAR(16)`, `NULLABLE` (e.g. `'13-17'`, `'18-24'`, `'25-64'`, `'65+'`).
   - `timezone`: `VARCHAR(64)`, `NOT NULL`, default `'Africa/Nairobi'`.
   - `locale`: `VARCHAR(10)`, `NOT NULL`, default `'en'`.
   - `bio`: `TEXT`, `NULLABLE`.
   - `created_at`, `updated_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.

3. **`roles` (Role Catalog)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `name`: `VARCHAR(64)`, `UNIQUE`, `NOT NULL`.
   - `description`: `TEXT`, `NOT NULL`.
   - `is_system_role`: `BOOLEAN`, `NOT NULL`, default `TRUE`.
   - `created_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.

4. **`user_roles` (Identity-to-Role Junction)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `user_id`: `UUID`, `NOT NULL`, Foreign Key `users.id` `ON DELETE CASCADE`.
   - `role_id`: `UUID`, `NOT NULL`, Foreign Key `roles.id` `ON DELETE CASCADE`.
   - `assigned_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`, default `UTC now`.
   - `assigned_by_user_id`: `UUID`, `NULLABLE`. Foreign Key to admin assigner.
   - Table constraint: `UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role")`.

5. **`auth_sessions` (Server-Side Session Store)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `user_id`: `UUID`, `NOT NULL`, Foreign Key `users.id` `ON DELETE CASCADE`.
   - `session_token_hash`: `VARCHAR(255)`, `UNIQUE`, `NOT NULL`. Hex-encoded SHA-256 digest of random session token.
   - `ip_address`: `VARCHAR(45)`, `NOT NULL`. IPv4 or IPv6 client address.
   - `user_agent`: `TEXT`, `NULLABLE`. Client browser string.
   - `expires_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.
   - `is_revoked`: `BOOLEAN`, `NOT NULL`, default `FALSE`.
   - `revoked_at`: `TIMESTAMP WITH TIME ZONE`, `NULLABLE`.
   - `revocation_reason`: `VARCHAR(128)`, `NULLABLE`.
   - `created_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.

6. **`email_verifications` (Verification Tokens)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `user_id`: `UUID`, `NOT NULL`, Foreign Key `users.id` `ON DELETE CASCADE`.
   - `email`: `VARCHAR(255)`, `NOT NULL`.
   - `token_hash`: `VARCHAR(255)`, `UNIQUE`, `NOT NULL`. SHA-256 digest of verification token.
   - `expires_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.
   - `is_used`: `BOOLEAN`, `NOT NULL`, default `FALSE`.
   - `used_at`: `TIMESTAMP WITH TIME ZONE`, `NULLABLE`.
   - `created_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.

7. **`account_status_history` (State Transition Audit)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `user_id`: `UUID`, `NOT NULL`, Foreign Key `users.id` `ON DELETE CASCADE`.
   - `old_status`: `VARCHAR(32)`, `NOT NULL`.
   - `new_status`: `VARCHAR(32)`, `NOT NULL`.
   - `reason`: `TEXT`, `NOT NULL`.
   - `changed_by_user_id`: `UUID`, `NULLABLE`.
   - `changed_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.

8. **`security_events` (Auth Telemetry)**:
   - `id`: `UUID` (Primary Key, default `uuid.uuid4`).
   - `user_id`: `UUID`, `NULLABLE`, Foreign Key `users.id` `ON DELETE SET NULL`.
   - `event_type`: `VARCHAR(64)`, `NOT NULL`.
   - `ip_address`: `VARCHAR(45)`, `NOT NULL`.
   - `user_agent`: `TEXT`, `NULLABLE`.
   - `details`: `TEXT`, `NULLABLE`. Sanitized operational details.
   - `occurred_at`: `TIMESTAMP WITH TIME ZONE`, `NOT NULL`.

---

## 5. Detailed Capability Mapping for Workstream BE-WS02

### 5.1 Registration & Account Creation
- **Central Identity Anchor:** Every registrant creates a `User` and linked `UserProfile`. No separate "therapist user" or "admin user" tables exist.
- **Account Creation Intent:** Registrants declare an intended persona (e.g. `intent="client"`, `intent="professional"`) during registration. This intent flags the onboarding path, but **confers zero automatic privileges**. Professional capabilities remain locked until the application and vetting pipeline (BE-WS03) is formally completed.
- **Initial Account Status:** All newly registered users begin strictly in `pending_verification`.
- **Case-Insensitive Uniqueness:** Emails are indexed via `lower(email)`. Submitting `USER@domain.com` when `user@domain.com` exists returns HTTP 409 Conflict without leaking security errors.

### 5.2 Login, Logout & Credential Validation (Argon2id)
- **Password Hashing Parameters (RFC 9106 / OWASP Recommendation)**:
  - Algorithm: Argon2id (variant $v=19$).
  - Memory Cost: $m = 65536\text{ KiB} (64\text{ MB})$.
  - Time Cost: $t = 3\text{ iterations}$.
  - Parallelism: $p = 4\text{ threads/lanes}$.
  - Salt: 16 cryptographically random bytes generated via OS CSPRNG.
  - Output Key Length: 32 bytes (256 bits).
- **Authentication Flow**:
  1. Inbound POST `/api/v1/auth/login` evaluated against Redis sliding window rate limiter (Tier `auth_sensitive`, 10 req/min).
  2. If rate limit exceeded, return HTTP 429 Too Many Requests.
  3. Query user by `lower(email)`. If not found, run dummy Argon2id hash verification to prevent timing attack enumeration, log failed attempt in `security_events`, and return generic HTTP 401.
  4. If user is locked (`locked_until > now()`), reject with HTTP 423 Locked.
  5. Validate password using constant-time string comparison.
  6. If password matches:
     - Reset `failed_login_attempts = 0` and `locked_until = NULL`.
     - Generate server session, store SHA-256 hash in `auth_sessions`.
     - Emit `auth.session.created` audit event and `login_success` security event.
     - Emit `auth_new_login_alert` notification if unrecognized device or IP.
     - Return `Set-Cookie` with session token.

### 5.3 Email Verification Lifecycle
- **Token Generation:** 32 bytes cryptographically secure random (`secrets.token_urlsafe(32)`).
- **Storage:** Database table `email_verifications` stores `token_hash = sha256(raw_token).hexdigest()`.
- **Validity Window:** Standard 24 hours (`expires_at = now() + interval '24 hours'`).
- **Confirmation Action:** Calling `/api/v1/auth/verify-email?token={raw}`:
  1. Computes `sha256(raw_token)`.
  2. Finds matching `EmailVerification` where `token_hash == computed_hash` and `is_used == False` and `expires_at > now()`.
  3. Sets `is_used = True` and `used_at = now()`.
  4. Updates `User.email_verified = True` and transitions `User.account_status = 'active'`.
  5. Appends transition record in `account_status_history` (`old_status='pending_verification'`, `new_status='active'`, `reason='Email verification confirmed'`).
  6. Automatically assigns default `'client'` role in `user_roles`.
  7. Emits `email_verified` security event and `user.account.status_changed` audit event.

### 5.4 Password Recovery & Reset Tokens
- **Initiation (`/api/v1/auth/password-reset/request`)**:
  - Rate limited to 5 requests per 15 minutes per IP + email.
  - Generates single-use 32-byte URL-safe reset token.
  - Token validity window: Strictly 15 to 30 minutes (max 60 minutes).
  - Emits `auth_password_reset` notification (Notification Event 01, CRITICAL tier) via Group F.
  - Endpoint returns generic HTTP 202 Accepted regardless of whether email exists to prevent enumeration.
- **Execution (`/api/v1/auth/password-reset/confirm`)**:
  - Validates token hash and unexpired TTL.
  - Computes fresh Argon2id hash of new password.
  - Updates `User.password_hash`.
  - Marks reset token used.
  - **Global Session Revocation:** Immediately executes batch revocation of all active `auth_sessions` for that user (`is_revoked = True`, `revoked_at = now()`, `revocation_reason = 'password_reset'`).
  - Emits `password_reset_completed` security event.

### 5.5 Secure Server-Managed Browser Sessions
- **Transport & Storage Flags**:
  - `Cookie Name`: `psychhub_session`
  - `HttpOnly`: `True` (strictly prevents JavaScript `document.cookie` access; immune to XSS token theft).
  - `Secure`: `True` (enforced on HTTPS in all production/staging environments).
  - `SameSite`: `"Lax"` (provides robust CSRF defense for top-level navigations; state mutations require explicit custom headers `X-Requested-With` or `X-Correlation-ID`).
  - `Path`: `/`
  - `Domain`: Standard root or API subdomain.
- **Dual Expiration Mechanics**:
  - **Idle Inactivity Timeout:** 24 hours of client inactivity. Tracked via `last_accessed_at` or sliding `expires_at`.
  - **Absolute Expiration Ceiling:** 7 days (`SESSION_DURATION_DAYS = 7`). Even if actively used, sessions terminate at day 7, requiring re-authentication.
- **Session Revocation Triggers**:
  - Explicit user logout (`revocation_reason='user_logout'`).
  - User password reset or credential change (`revocation_reason='password_reset'`).
  - Administrative user suspension or deactivation (`revocation_reason='account_status_change'`).
  - Session anomaly / hijack detection (`revocation_reason='session_hijack_detected'`).

### 5.6 Account Profiles & Status Lifecycle State Machine
- **State Machine Transitions**:
  - `pending_verification` $\to$ `active` (Trigger: Email verification confirmed).
  - `active` $\to$ `suspended` (Trigger: Administrative sanction, safeguarding hold, or security lockout).
  - `suspended` $\to$ `active` (Trigger: Administrative clearance, verification approved).
  - `active` $\to$ `deactivated` (Trigger: User self-service closure or statutory request).
  - `suspended` $\to$ `deactivated` (Trigger: Compliance termination).
- **Status Invariants**:
  - Suspended accounts cannot authenticate; active sessions are instantly revoked.
  - Deactivated accounts cannot be re-registered with the same email while retention holds apply.
  - Every status change writes an immutable audit record to `account_status_history` and emits an audit event.

### 5.7 Role & Permission Assignment (RBAC)
- **Role Inventory**:
  1. `client`: Default platform user role.
  2. `professional`: Verified practitioner authorized for directory publishing and clinical consultations.
  3. `support_agent`: Customer support ticket handling.
  4. `moderator`: Programme and forum content moderation.
  5. `safeguarding_officer`: Assigned minor/vulnerable adult case investigations.
  6. `safeguarding_lead` / `safeguarding_director`: Highest safeguarding tier.
  7. `compliance_officer`: Professional credential verification.
  8. `financial_controller`: Payout approvals and ledger reconciliation.
  9. `platform_admin`: General operational management.
  10. `super_admin`: System technical administrator.
- **Permission Resolution Strategy (Phase 5 Compatibility)**:
  - Phase 5 database has `roles` and `user_roles`, but no `permissions` or `role_permissions` tables.
  - In Group A Contract 2 (`contracts.auth.principal.v1`), `AuthenticatedPrincipal` exposes `permissions: Set[str]`.
  - BE-WS02 maps roles to permissions via a frozen, code-defined **RBAC Permission Matrix** (e.g. `ROLE_PERMISSION_MAP[role_name] -> Set[str]`).
  - This satisfies Contract 2 without violating the constraint against modifying Phase 5 database models.

### 5.8 Resource-Level Authorization (PostgreSQL RLS Alignment)
- **FastAPI Request Lifecycle Alignment**:
  ```mermaid
  sequenceDiagram
      autonumber
      participant Router as Route Handler
      participant PrincipalDep as get_current_principal
      participant RlsDB as get_rls_db
      participant Pool as QueuePool (PostgreSQL)
      
      Router->>PrincipalDep: Resolve session cookie
      PrincipalDep-->>Router: AuthenticatedPrincipal (uid, role)
      Router->>RlsDB: Request Transactional DB Session
      RlsDB->>Pool: Checkout physical connection
      RlsDB->>Pool: BEGIN TRANSACTION
      RlsDB->>Pool: SELECT set_config('app.current_user_id', :uid, true), set_config('app.current_role', :role, true)
      RlsDB-->>Router: Yield scoped SQLAlchemy Session
      Router->>Pool: Execute domain SQL queries (RLS enforced by PG engine)
      alt Success
          Router-->>RlsDB: Return response
          RlsDB->>Pool: COMMIT (GUCs automatically discarded)
      else Error
          Router-->>RlsDB: Exception raised
          RlsDB->>Pool: ROLLBACK (GUCs automatically discarded)
      end
      RlsDB->>Pool: Checkin connection
      Pool->>Pool: RESET ALL (Sanitization hook)
  ```
- **RLS Boundary Invariants**:
  - `safeguarding_cases` & `safeguarding_evidence`: Inaccessible to `platform_admin` and `support_agent`. Only accessible to assigned safeguarding officers (`p_safeguarding_cases_access`).
  - `intake_responses`: Isolated to submitting client and assigned professional with active relationship (`p_intake_responses_access`).
  - `credential_documents`: Isolated to owning professional and compliance officers (`p_credential_documents_access`).
  - `consent_records`: Isolated to owning user and compliance officers (`p_consent_records_access`).

### 5.9 Security Events Telemetry & Audit Logging
- **Dual Telemetry Architecture**:
  1. **Operational Security Telemetry (`security_events`)**: High-volume, auth-specific telemetry tracking IP address, user-agent, event types (`login_success`, `login_failed`, `lockout`, `session_revoked`), and sanitized details.
  2. **Statutory Compliance Audit Log (`audit_events`)**: Cryptographically hash-chained, immutable audit events covering all identity and role mutations (`auth.session.created`, `auth.lockout.applied`, `user.account.status_changed`, `user.role.assigned`). Protected by PostgreSQL trigger `trg_audit_events_immutability`.

### 5.10 Age-Aware Eligibility & Mandatory Boundaries
- **Strict Boundary: Under-13 Prohibition**:
  - PsychHub does NOT allow registration of children under 13 years old.
  - If `date_of_birth` calculates to $< 13\text{ years}$, registration is rejected immediately with HTTP 422 `INELIGIBLE_AGE`.
- **Strict Boundary: Zero Guardian Accounts**:
  - The platform contains **no guardian accounts, no guardian dashboards, and no guardian-management module**.
  - No parent/guardian proxy accounts may be registered or linked to child profiles.
- **Adolescent Boundary (13–17 Years)**:
  - Users aged 13–17 may hold a standard central identity with `age_bracket='13-17'`.
  - Clinical teleconsultation bookings for adolescents remain restricted until statutory consent rules under the Kenya Children Act 2022 are confirmed. This is tracked in the Unresolved Decision Register.

---

## 6. Security & Cryptographic Invariants

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        BE-WS02 CRYPTOGRAPHIC & SECURITY INVARIANTS                     │
├─────────────────────────┬──────────────────────────────────┬───────────────────────────┤
│ Security Domain         │ Specification Parameter          │ Value / Invariant         │
├─────────────────────────┼──────────────────────────────────┼───────────────────────────┤
│ Password Hashing        │ Algorithm                        │ Argon2id (variant 0x13)   │
│ Password Hashing        │ Memory Cost ($m$)                │ 65,536 KiB (64 MiB)       │
│ Password Hashing        │ Time Iterations ($t$)            │ 3 passes                  │
│ Password Hashing        │ Parallelism ($p$)                │ 4 threads                 │
│ Password Hashing        │ Salt Generation                  │ 16 bytes OS CSPRNG        │
│ Password Hashing        │ Output Length                    │ 32 bytes (256 bits)       │
│ Session Tokens          │ Raw Token Entropy                │ 256 bits (32 bytes base64)│
│ Session Tokens          │ Database Storage Format          │ Hex-encoded SHA-256 digest│
│ Session Cookies         │ Transport Flags                  │ HttpOnly=True, Secure=True│
│ Session Cookies         │ SameSite Flag                    │ Lax (Strict on mutations) │
│ Session Lifetimes       │ Idle Inactivity Timeout          │ 24 hours (86,400 seconds) │
│ Session Lifetimes       │ Absolute Maximum Duration        │ 7 days (604,800 seconds)  │
│ Verification Tokens     │ Raw Token Entropy                │ 256 bits (32 bytes base64)│
│ Verification Tokens     │ Storage Format                   │ Hex-encoded SHA-256 digest│
│ Verification Tokens     │ Validity TTL                     │ 24 hours                  │
│ Password Reset Tokens   │ Validity TTL                     │ 15 to 30 minutes (max 60m)│
│ Brute-Force Defense     │ Max Consecutive Failed Logins    │ 5 attempts                │
│ Brute-Force Defense     │ Lockout Duration                 │ 15 minutes                │
│ Rate Limiting (Auth)    │ Tier Quota                       │ 10 requests / 60 seconds  │
│ Rate Limiting (Auth)    │ Key Resolution                   │ IP + ":" + SHA256(Email)  │
│ Rate Limiting (Auth)    │ Outage Failure Mode              │ FAIL-CLOSED (HTTP 503)    │
│ RLS Context Isolation   │ Session Configuration Scope      │ is_local = True (Tx-bound)│
│ RLS Context Isolation   │ Pool Checkin Sanitization        │ RESET ALL                 │
│ Telemetry Redaction     │ Sensitive Key Masking            │ 24 blocked keys masked    │
│ Audit Trail Integrity   │ Immutability Mechanism           │ Trigger + SHA-256 Chain   │
└─────────────────────────┴──────────────────────────────────┴───────────────────────────┘
```

---

## 7. RBAC & Resource-Level Authorization Matrix

The table below outlines the core platform roles and their default permission scoping for Identity, Authentication, and Account operations.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              ROLE & PERMISSION MATRIX                                  │
├──────────────────────┬─────────────┬──────────────┬─────────────┬────────────┬─────────┤
│ Action / Resource    │ Anonymous   │ Client       │ Professional│ Staff/Admin│ S-Lead  │
├──────────────────────┼─────────────┼──────────────┼─────────────┼────────────┼─────────┤
│ Register Account     │ ALLOWED     │ BLOCKED      │ BLOCKED     │ BLOCKED    │ BLOCKED │
│ Login / Session Init │ ALLOWED     │ ALLOWED      │ ALLOWED     │ ALLOWED    │ ALLOWED │
│ Verify Email         │ ALLOWED     │ ALLOWED      │ ALLOWED     │ ALLOWED    │ ALLOWED │
│ Request Pwd Reset    │ ALLOWED     │ ALLOWED      │ ALLOWED     │ ALLOWED    │ ALLOWED │
│ Read Own Profile     │ DENIED      │ ALLOWED      │ ALLOWED     │ ALLOWED    │ ALLOWED │
│ Update Own Profile   │ DENIED      │ ALLOWED      │ ALLOWED     │ ALLOWED    │ ALLOWED │
│ Read Other Profile   │ DENIED      │ DENIED (RLS) │ DENIED (RLS)│ ALLOWED    │ ALLOWED │
│ Apply as Pro (WS03)  │ DENIED      │ ALLOWED      │ N/A         │ DENIED     │ DENIED  │
│ View Pro Credentials │ DENIED      │ DENIED (RLS) │ OWN ONLY    │ COMPLIANCE │ ALLOWED │
│ Change User Status   │ DENIED      │ DENIED       │ DENIED      │ ADMIN ONLY │ ALLOWED │
│ Assign User Role     │ DENIED      │ DENIED       │ DENIED      │ ADMIN ONLY │ ADMIN   │
│ Access Safeguarding  │ DENIED      │ DENIED (RLS) │ DENIED (RLS)│ DENIED(RLS)│ ASSIGNED│
│ View Security Events │ DENIED      │ DENIED       │ DENIED      │ ADMIN ONLY │ ALLOWED │
│ View Audit Trail     │ DENIED      │ DENIED       │ DENIED      │ COMPLIANCE │ ALLOWED │
└──────────────────────┴─────────────┴──────────────┴─────────────┴────────────┴─────────┘
```

---

## 8. Upstream & Cross-Group Dependencies Matrix

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        CROSS-GROUP ARCHITECTURE DEPENDENCY MAP                         │
├─────────────────┬───────────────────┬──────────────────────────────────────────────────┤
│ Group / Source  │ Contract / System │ Specific Dependency on BE-WS02                   │
├─────────────────┼───────────────────┼──────────────────────────────────────────────────┤
│ Group A         │ Contract C1 (DB)  │ Provides `get_rls_db` and `transaction_context`   │
│                 │                   │ to propagate caller RLS context to PostgreSQL.   │
│ Group A         │ Contract C2 (Auth)│ Defines canonical `AuthenticatedPrincipal` and   │
│                 │                   │ authorization guards (`require_roles`, etc.).    │
│ Group A         │ Contract C3 (API) │ Standardizes `StandardResponse`, `ErrorResponse`.│
│ Group A         │ Contract C5 (Aud) │ Defines `IAuditLogger` and `AuditEventEnvelope`. │
│ Group A         │ Contract C8 (Cfg) │ Supplies `SecurityConfig` (session, cookies).    │
│ Group A         │ Sec Foundation    │ Implements `IRateLimiter` Redis Lua sliding      │
│                 │                   │ window and HTTP perimeter security middleware.   │
│ Group F         │ WS13 Notifications│ Implements `auth_password_reset`, `auth_mfa_code`,│
│                 │                   │ `auth_new_login_alert`, `account_locked_alert`.  │
│ Group F         │ WS14 Safeguarding │ Safeguarding cases isolated from general admin.  │
│ Group F         │ WS13 Audit Trail  │ Receives and verifies hash-chained audit events. │
│ Group B (WS03)  │ Pro Applications  │ Requires verified `User` before onboarding.      │
│ Group B (WS04)  │ Pro Profiles      │ Requires authorized `User` to publish profile.   │
│ Group D (WS07)  │ Bookings/Engage   │ Account creation does NOT create relationships;  │
│                 │                   │ relationships require explicit booking/intake.   │
└─────────────────┴───────────────────┴──────────────────────────────────────────────────┘
```

---

## 9. Unresolved Decision Register & Architectural Discrepancies

During this exhaustive survey, four critical items were identified requiring explicit architectural clarification and tracking:

### Discrepancy 1: `password_resets` Table Schema Presence
- **Observation:** Table `password_resets` is explicitly named in PostgreSQL least-privilege security scripts (`database/src/psychhub_db/security/roles.sql:164` and `database/scripts/setup_roles.py:115`) alongside `auth_sessions` and `email_verifications`. However, in the Phase 5 baseline ORM package (`psychhub_db.models.identity`) and Alembic migration `031e6e8c762e_initial_schema.py`, no `password_resets` table was created!
- **Specification Resolution:** BE-WS02 must specify password reset token storage. Options:
  1. *Option A (Recommended for Wave 1)*: Ephemeral token storage in Redis with deterministic TTL (`SETEX auth:pwd_reset:{token_hash} 1800 {user_id}`), avoiding schema modifications during Wave 1.
  2. *Option B*: Reusing the `email_verifications` table schema pattern with a `token_type` attribute.
  3. *Option C*: Proposing a formal Alembic migration in Wave 2 to create table `password_resets` (`id, user_id, token_hash, expires_at, is_used, used_at, created_at`).
- **Status:** OPEN DECISION (Flagged for Agent B00 / Architect confirmation).

### Discrepancy 2: Permission Model Resolution (RBAC vs. PBAC)
- **Observation:** Group A Contract 2 (`contracts.auth.principal.v1`) requires `AuthenticatedPrincipal.permissions: Set[str]` and `require_permissions([...])`. However, Phase 5 database models define `Role` and `UserRole`, with NO `permissions` table or `role_permissions` join table.
- **Specification Resolution:** BE-WS02 adopts a **Code-Defined RBAC-to-Permission Mapping**. A static, frozen Python dictionary maps each database role (`client`, `professional`, `safeguarding_lead`, etc.) to its corresponding set of granular permission strings during `get_current_principal` resolution. This preserves Phase 5 database model immutability while satisfying Contract 2.
- **Status:** APPROVED WORKING RESOLUTION.

### Discrepancy 3: Adolescent Eligibility (13–17 Years) and Clinical Consent Policy
- **Observation:** The mandatory boundary strictly prohibits guardian accounts/dashboards and prohibits under-13 registrations. However, under the Kenyan Children Act 2022 and medical ethics guidelines, the age of legal consent for independent mental health teletherapy without parental involvement requires statutory policy confirmation.
- **Specification Resolution:** BE-WS02 allows 13–17 year olds to register a basic client identity (`age_bracket='13-17'`) for psychoeducational programmes (Group C), but gates clinical teleconsultations (Group D) until regulatory board approval confirms independent teleconsultation consent thresholds.
- **Status:** OPEN DECISION (Marked for regulatory confirmation).

### Discrepancy 4: Sliding-Window vs. Absolute Session Expiration Parameterization
- **Observation:** Group A `SecurityConfig` specifies `session_duration_days = 7`, but does not declare an idle inactivity timeout parameter.
- **Specification Resolution:** BE-WS02 establishes a **dual-expiry model**: an idle timeout of 24 hours (`idle_timeout_seconds = 86400`) combined with an absolute ceiling of 7 days (`max_duration_seconds = 604800`).
- **Status:** APPROVED WORKING RESOLUTION.

---

## 10. Conclusion & Handoff Readiness

This specification survey provides a comprehensive, verified, and mathematically grounded foundation for the implementation-ready drafting of **BE-WS02 (Identity, Authentication & Authorization)**. All models, constraints, interfaces, security invariants, cross-group contracts, and open decisions are thoroughly documented and ready for formal incorporation into Deliverable 1.
