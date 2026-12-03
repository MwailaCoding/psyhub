# Workstream BE-WS02: Identity, Authentication & Authorization Detailed Engineering Specification

**Document Reference:** `docs/specifications/wave1/group_b/01_BE_WS02_Identity_Authentication_Authorization_Specification.md`  
**Workstream:** BE-WS02 (Identity, Authentication & Authorization)  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B00 (Group Lead / Domain Architect), Agent B01 (Registration, Authentication & Sessions), Agent B02 (Roles, Permissions & Authorization)  
**Governing Baseline:** Phase 5 Database Models (`psychhub_db.models.identity`, `psychhub_db.security`), Alembic Initial Schema `031e6e8c762e_initial_schema.py`, Group A Security Foundation (`security_foundation_specification.md`, `shared_contract_catalogue.md`), Group F Audit & Access Governance (`08_Audit_Event_Architecture.md`, `09_Sensitive_Access_Logging_Specification.md`, `14_Authorization_Matrix.md`), E2E Test Suite (`test_workflow_01_registration_rbac.py`, `test_rls_isolation.py`).  
**Document Version:** 1.0.0 (Production-Ready Engineering Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T17:30:00Z  

---

## 1. Executive Summary & Core Architectural Invariants

### 1.1 Executive Summary
Workstream **BE-WS02** establishes the authoritative foundation for identity registration, multi-factor credential authentication, server-managed stateful session orchestration, role-based access control (RBAC), fine-grained permission resolution, and resource-level isolation for the PsychHub digital mental health and clinical wellness platform.

Every subsequent platform capability—including professional credential verification (BE-WS03), public clinical directories (BE-WS04), course marketplace (BE-WS05/06), clinical teleconsultations (BE-WS07/08/09), payment processing (BE-WS10/11), and clinical safeguarding governance (BE-WS12/13/14)—directly depends upon the guarantees defined in this specification.

### 1.2 Core Architectural Invariants

1. **Single Central Identity with Multi-Role Possession**:
   A natural person possesses exactly one central `User` identity and one associated `UserProfile` record. Client, learner, professional practitioner, clinical supervisor, and administrative capabilities are modeled strictly via dynamic role assignments in `user_roles`. Multi-role users log in once and operate with the union of their assigned permissions.
2. **Zero Inherent Professional Privilege on Creation**:
   Account creation assigns the default `client` role and sets `account_status = 'pending_verification'`. Selecting professional intent during onboarding does NOT confer professional practice permissions, does not create an active `ProfessionalAuthorization`, and does NOT establish a therapist-client relationship.
3. **OWASP-Compliant Argon2id Password Hashing**:
   All passwords are encrypted using Argon2id with memory cost $m = 65536\text{ KiB}$ (64 MiB), iteration count $t = 3$, parallelism factor $p = 4$, salt length $16\text{ bytes}$, and hash output length $32\text{ bytes}$. Cleartext passwords are never persisted to disk, logged, or included in memory dumps.
4. **Secure Server-Managed Stateful Browser Sessions**:
   Session state is tracked server-side in `auth_sessions`. Clients store an opaque, cryptographically random 32-byte URL-safe session token transmitted strictly via `HttpOnly`, `Secure`, `SameSite=Lax` cookies named `psychhub_session`. PostgreSQL persists only the SHA-256 hash of the session token.
5. **Dual-Expiry Session Lifecycle**:
   Sessions enforce an inactivity idle timeout of 24 hours (`last_activity + 24h < now()`) and a mandatory absolute lifetime ceiling of 7 days (`created_at + 7d < now()`). Expired sessions are rejected with HTTP 401 Unauthorized and client cookies are immediately invalidated.
6. **Transaction-Local PostgreSQL Row-Level Security (RLS)**:
   The application connection pool injects caller identity and role into transaction-scoped PostgreSQL session configuration variables (`SET LOCAL app.current_user_id = ...` and `SET LOCAL app.current_role = ...`), preventing data leakage across pooled connections.
7. **Strict Safeguarding Isolation**:
   Safeguarding incidents (`safeguarding_cases`) enforce restrictive RLS policies preventing ordinary platform administrators, customer support, and unassigned staff from accessing sensitive clinical disclosures.
8. **Age-Aware Registration Boundaries**:
   The platform strictly rejects registrations for individuals under 13 years of age ($< 13$ years old). No guardian accounts, guardian dashboards, or guardian-management modules exist in PsychHub. Adolescents aged 13–17 are flagged for specialized safeguarding policies without altering central identity structure.

---

## 2. Identity Registration & Biographical Profile Lifecycle

### 2.1 Account Creation & Unique Email Indexing
- **Endpoint**: `POST /api/v1/auth/register`
- **Request Payload**:
  ```json
  {
    "email": "user@example.com",
    "password": "SecurePassword123!",
    "first_name": "Wanjiku",
    "last_name": "Kamau",
    "phone_number": "+254712345678",
    "account_intent": "client",
    "date_of_birth": "1995-06-15",
    "timezone": "Africa/Nairobi",
    "locale": "en-KE"
  }
  ```
- **Validation Pipeline**:
  1. **Email Normalization & Uniqueness**: Email addresses are stripped of leading/trailing whitespace and converted to lowercase. The database enforces case-insensitive uniqueness via functional index `ix_users_lower_email` (`ON users (lower(email))`).
  2. **Password Strength Validation**:
     - Minimum length: 12 characters.
     - Maximum length: 128 characters (prevention of DoS via password hashing).
     - Must contain at least one uppercase letter, one lowercase letter, one numeric digit, and one special symbol.
     - Rejection of breached password lists (OWASP Top 100,000 dictionary check).
  3. **Age Validation**:
     - Evaluates `age = (CURRENT_DATE - date_of_birth) / 365.25`.
     - If `age < 13`: Immediately return HTTP 422 Unprocessable Entity (`{"code": "INELIGIBLE_AGE", "message": "Users under 13 years of age are not eligible for self-registration."}`).
     - If $13 \le \text{age} \le 17$: Assign `age_bracket = "13-17"`.
     - If $\text{age} \ge 18$: Assign `age_bracket = "18+"`.
- **Atomic Creation Transaction**:
  In a single atomic database transaction:
  1. Insert into `users`:
     - `id`: UUIDv4
     - `email`: Normalized email string
     - `password_hash`: Argon2id encoded string
     - `phone_number`: Optional E.164 string
     - `account_status`: `'pending_verification'`
     - `email_verified`: `False`
     - `failed_login_attempts`: `0`
     - `created_at`: Current UTC timestamp
  2. Insert into `user_profiles`:
     - `id`: UUIDv4
     - `user_id`: FK to `users.id`
     - `first_name`: Sanitized string
     - `last_name`: Sanitized string
     - `display_name`: Optional string (defaults to `"{first_name} {last_name[0]}."`)
     - `date_of_birth`: Parsed date
     - `age_bracket`: `"13-17"` or `"18+"`
     - `timezone`: Valid IANA timezone string (default `"Africa/Nairobi"`)
     - `locale`: BCP 47 language tag (default `"en-KE"`)
  3. Query `roles` for default role `client` (`is_system_role = True`), then insert into `user_roles`:
     - `user_id`: Created user UUID
     - `role_id`: Client role UUID
     - `assigned_by_user_id`: `None` (system assigned)
  4. Emit audit event `auth.user.registered` and trigger asynchronous email verification delivery.

### 2.2 Email Verification Subsystem
- **Token Generation**:
  - The system generates 32 bytes of cryptographically secure random entropy (`secrets.token_urlsafe(32)`).
  - Computes SHA-256 hash: `token_hash = sha256(raw_token.encode()).hexdigest()`.
  - Persists record in `email_verifications`:
    - `id`: UUIDv4
    - `user_id`: Target user UUID
    - `token_hash`: 64-character hex string
    - `expires_at`: `now() + INTERVAL '24 hours'`
    - `is_used`: `False`
- **Verification Endpoint**: `POST /api/v1/auth/verify-email`
  - Accepts `{"token": "<raw_token_string>"}`.
  - Computes SHA-256 hash of inbound token.
  - Queries `email_verifications` WHERE `token_hash = :hash` AND `is_used = False` AND `expires_at > now()`.
  - If record not found:
    - If hash matches used record: HTTP 400 Bad Request (`{"code": "TOKEN_ALREADY_USED"}`).
    - If hash matches expired record: HTTP 410 Gone (`{"code": "TOKEN_EXPIRED"}`).
    - Otherwise: HTTP 400 Bad Request (`{"code": "INVALID_VERIFICATION_TOKEN"}`).
  - On valid token match:
    - Sets `email_verifications.is_used = True`, `used_at = now()`.
    - Updates `users`: `email_verified = True`, `account_status = 'active'`.
    - Records entry in `account_status_history`: `previous_status = 'pending_verification'`, `new_status = 'active'`, `reason = 'email_verification_completed'`.
    - Emits security event `email_verified` in `security_events`.
    - Emits compliance audit event `auth.email.verified` in `audit_events`.

---

## 3. Authentication, Lockouts & Password Lifecycle

### 3.1 Authentication Pipeline
- **Endpoint**: `POST /api/v1/auth/login`
- **Request Payload**: `{"email": "user@example.com", "password": "SecurePassword123!"}`
- **Security Check Sequence**:
  1. **Sliding-Window Rate Limiting**: Redis-backed token bucket checks requests per `auth:rate:{ip}:{sha256(email)}` (limit 10 req/minute). If exceeded: HTTP 429 Too Many Requests.
  2. **Account Lockout Evaluation**:
     - Query user by `lower(email)`. If not found: execute dummy Argon2id hash computation to prevent timing attacks; return generic HTTP 401 Unauthorized (`{"code": "INVALID_CREDENTIALS"}`).
     - Inspect `locked_until`. If `locked_until > now()`:
       - Compute remaining seconds: `retry_after = ceil(locked_until - now())`.
       - Return HTTP 423 Locked with header `Retry-After: {retry_after}`.
  3. **Account Status Check**:
     - If `account_status == 'suspended'`: Return HTTP 403 Forbidden (`{"code": "ACCOUNT_SUSPENDED"}`).
     - If `account_status == 'deactivated'`: Return HTTP 403 Forbidden (`{"code": "ACCOUNT_DEACTIVATED"}`).
     - Note: Users in `pending_verification` CAN authenticate to access verification banners, resend tokens, and edit draft profiles, but are restricted from booking or transacting.
  4. **Password Verification**:
     - Evaluate stored `password_hash` using constant-time Argon2id comparison (`argon2.PasswordHasher().verify(stored_hash, password)`).
     - **On Verification Failure**:
       - Increment `failed_login_attempts += 1`.
       - If `failed_login_attempts >= 5`:
         - Set `locked_until = now() + INTERVAL '15 minutes'`.
         - Record `security_events`: `event_type = 'account_locked_out'`, `severity = 'critical'`.
         - Emit audit event `auth.account.locked`.
         - Trigger user notification `auth_account_locked`.
       - Record `security_events`: `event_type = 'login_failed'`.
       - Return HTTP 401 Unauthorized (`{"code": "INVALID_CREDENTIALS"}`).
     - **On Verification Success**:
       - Reset `failed_login_attempts = 0`, `locked_until = None`.
       - Issue server-managed session (Section 4).
       - Record `security_events`: `event_type = 'login_successful'`.
       - Return user profile summary and set session cookie.

### 3.2 Password Recovery & Reset Lifecycle
- **Step 1: Password Reset Request** (`POST /api/v1/auth/forgot-password`):
  - Inbound payload: `{"email": "user@example.com"}`.
  - System normalizes email and queries `users`.
  - **Zero User Enumeration Guarantee**: The API returns HTTP 200 OK with `{"message": "If an account exists with that email, a password reset link has been dispatched."}` regardless of whether the email exists.
  - If user exists and account is not deactivated:
    - Generate 32-byte cryptographically secure random reset token.
    - Store SHA-256 hash in Redis cache key `auth:pw_reset:{token_hash}` with TTL = 900 seconds (15 minutes).
    - Dispatch transactional email with reset link containing raw token.
    - Emit security event `password_reset_requested`.
- **Step 2: Password Reset Execution** (`POST /api/v1/auth/reset-password`):
  - Inbound payload: `{"token": "<raw_token>", "new_password": "NewSecurePassword456!"}`.
  - Validate new password against complexity policy and check history (cannot match previous hash).
  - Compute SHA-256 hash of token; query Redis for `user_id`.
  - If not found or expired: Return HTTP 400 Bad Request (`{"code": "INVALID_OR_EXPIRED_RESET_TOKEN"}`).
  - On valid token match:
    - Compute new Argon2id hash.
    - Update `users.password_hash = :new_hash`, `users.updated_at = now()`.
    - Delete token from Redis.
    - **Global Session Invalidation**: Immediately execute `UPDATE auth_sessions SET is_revoked = True, revoked_at = now(), revocation_reason = 'password_reset' WHERE user_id = :user_id AND is_revoked = False`.
    - Record `security_events`: `event_type = 'password_reset_completed'`.
    - Emit compliance audit event `auth.password.reset`.
    - Return HTTP 200 OK.

---

## 4. Server-Managed Session Architecture

### 4.1 Cookie Parameters & Storage
| Attribute | Specification Value | Security Rationale |
|---|---|---|
| **Cookie Name** | `psychhub_session` | Domain-isolated session identifier. |
| **Value** | 32-byte cryptographically secure URL-safe token | $256\text{ bits}$ of entropy prevents brute-force guessing. |
| **HttpOnly** | `True` | Completely prohibits client JavaScript execution (`document.cookie`) from accessing session tokens, eliminating XSS token theft. |
| **Secure** | `True` | Enforces browser transmission exclusively over encrypted TLS connections. |
| **SameSite** | `Lax` | Protects against Cross-Site Request Forgery (CSRF) on state-mutating requests while permitting top-level navigation. |
| **Path** | `/` | Accessible across entire platform API surface. |
| **Database Hash** | SHA-256 (`token_hash`) | If database is dumped, cleartext session tokens are never exposed. |

### 4.2 Session Database Schema (`auth_sessions`)
- `id`: UUIDv4 (Primary Key)
- `user_id`: UUID (Foreign Key `users.id` ON DELETE CASCADE)
- `token_hash`: VARCHAR(64) UNIQUE (SHA-256 hex digest)
- `ip_address`: VARCHAR(45) (Client IPv4/IPv6 address)
- `user_agent`: VARCHAR(512) (Sanitized client user-agent header)
- `is_revoked`: BOOLEAN (Default `False`)
- `revocation_reason`: VARCHAR(64) NULLable
- `created_at`: TIMESTAMPTZ (Session creation timestamp)
- `last_activity`: TIMESTAMPTZ (Updated on authenticated requests)
- `expires_at`: TIMESTAMPTZ (`created_at + INTERVAL '7 days'`)

### 4.3 Session Validation Pipeline & Invalidation Triggers
On every authenticated request:
1. Extract `psychhub_session` cookie. If missing: Fallback to `Authorization: Bearer <token>` for non-browser programmatic clients.
2. Compute `token_hash = sha256(raw_token.encode()).hexdigest()`.
3. Query `auth_sessions` joined with `users` and `user_roles`.
4. Validate session invariants:
   - `is_revoked == False` (if True: HTTP 401 `SESSION_REVOKED`).
   - `now() < expires_at` (Absolute 7-day ceiling: if expired, HTTP 401 `SESSION_EXPIRED`).
   - `now() < last_activity + INTERVAL '24 hours'` (Idle 24-hour timeout: if idle, mark `is_revoked = True, revocation_reason = 'idle_timeout'`, return HTTP 401 `SESSION_IDLE_TIMEOUT`).
5. Slide idle window: If `now() - last_activity > INTERVAL '5 minutes'`, execute asynchronous update `UPDATE auth_sessions SET last_activity = now() WHERE id = :id`.
6. Construct `AuthenticatedPrincipal` and inject into request context.

### 4.4 Explicit Logout & Session Revocation
- **Endpoint**: `POST /api/v1/auth/logout`
  - Marks current session `is_revoked = True`, `revoked_at = now()`, `revocation_reason = 'user_logout'`.
  - Sets response cookie `psychhub_session=""` with `Max-Age=0`, `Expires=Thu, 01 Jan 1970 00:00:00 GMT`.
  - Emits security event `logout_successful`.
- **Endpoint**: `POST /api/v1/auth/sessions/revoke-all`
  - Inbound authenticated request revokes all sessions belonging to `current_user_id` except optional current session.
  - Used for compromised device mitigation.

---

## 5. Roles, Permissions & Authorization Framework

### 5.1 System Roles Hierarchy
PsychHub implements a structured Role-Based Access Control (RBAC) model anchored by the `roles` and `user_roles` database tables. The canonical system roles are:

| Role Code | Description | Default Privileges |
|---|---|---|
| `client` | Standard platform consumer/learner. Assigned on registration. | Personal profile management, booking intake, course enrollment, review posting. |
| `professional` | Verified clinical practitioner. Granted ONLY upon BE-WS03 approval. | Service publishing, calendar availability, appointment management, clinical notes. |
| `supervisor` | Senior clinical supervisor. | Supervision case reviews, trainee logbook approvals, clinical escalation handling. |
| `credential_verifier` | Compliance operations verifier. | Application review, registry lookups, credential status updates, document viewing. |
| `compliance_officer` | Senior compliance lead. | Professional authorization issuance, practice restriction, suspension, deregistration. |
| `safeguarding_lead` | Dedicated clinical crisis and safeguarding officer. | Safeguarding case management, crisis intervention, statutory welfare referrals. |
| `platform_admin` | Technical operations administrator. | System configuration, feature flags, role management (strictly barred from clinical notes & safeguarding cases). |

### 5.2 Dynamic In-Memory Permission Set Mapping
In strict alignment with Group A Contract 2 (`contracts.auth.principal.v1`), database roles resolve dynamically into application-level permissions:

```python
ROLE_PERMISSION_MAP = {
    "client": {
        "profile:read", "profile:write",
        "services:browse", "professionals:search",
        "bookings:create", "bookings:read_own",
        "intake:submit", "courses:enroll",
    },
    "professional": {
        "profile:read", "profile:write",
        "professional_profile:write", "services:manage",
        "availability:manage", "bookings:read_assigned",
        "clinical_notes:write", "earnings:read_own",
    },
    "credential_verifier": {
        "admin:professionals:read_applications",
        "admin:professionals:verify_license",
        "admin:credentials:view_private_documents",
        "admin:applications:request_changes",
    },
    "compliance_officer": {
        "admin:professionals:read_applications",
        "admin:professionals:verify_license",
        "admin:credentials:view_private_documents",
        "admin:authorizations:issue",
        "admin:authorizations:restrict",
        "admin:authorizations:suspend",
        "admin:authorizations:revoke",
    },
    "safeguarding_lead": {
        "safeguarding:read", "safeguarding:write",
        "safeguarding:escalate", "crisis:intervene",
    },
    "platform_admin": {
        "admin:users:manage", "admin:roles:assign",
        "admin:audit:view", "admin:system:configure",
    }
}
```

### 5.3 FastAPI Authorization Dependencies
Route handlers enforce authorization using standardized dependency factories:
```python
def require_authenticated_user() -> AuthenticatedPrincipal:
    ...

def require_role(allowed_roles: List[str]) -> Callable:
    ...

def require_permission(required_permissions: List[str]) -> Callable:
    ...
```

---

## 6. Resource-Level Authorization & PostgreSQL Row-Level Security (RLS)

### 6.1 Database Session Context Injection
To enforce row-level security without leaking context across pooled database connections, every request checkout executes transaction-scoped configuration settings via Group A Contract 1:
```sql
SELECT set_config('app.current_user_id', :user_id, true);
SELECT set_config('app.current_role', :primary_role, true);
SELECT set_config('app.current_tenant_id', :tenant_id, true);
```
Setting the third parameter to `true` binds the configuration variables strictly to the current database transaction (`SET LOCAL`). When the transaction commits or rolls back, PostgreSQL automatically resets variables to defaults.

### 6.2 PostgreSQL Restrictive RLS Policies
1. **User Profile Self-Access Policy**:
   ```sql
   CREATE POLICY user_profile_owner_policy ON user_profiles
   FOR ALL
   USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
   ```
2. **Safeguarding Case Isolation Policy**:
   ```sql
   CREATE POLICY safeguarding_lead_isolation_policy ON safeguarding_cases
   FOR ALL
   USING (
       current_setting('app.current_role', true) IN ('safeguarding_lead', 'clinical_director')
   );
   ```
   Ordinary platform administrators (`app.current_role = 'platform_admin'`) querying `safeguarding_cases` receive exactly `0 rows`.

---

## 7. Security Events, Telemetry & Rate Limiting

### 7.1 Security Events Table (`security_events`)
Operational authentication and authorization telemetry is persisted in `security_events`:
- `id`: UUIDv4
- `user_id`: UUID NULLable
- `event_type`: VARCHAR(64) (`login_successful`, `login_failed`, `account_locked_out`, `session_created`, `session_revoked`, `password_changed`, `token_expired`)
- `ip_address`: VARCHAR(45)
- `user_agent`: VARCHAR(512)
- `details`: JSONB
- `severity`: VARCHAR(16) (`info`, `warning`, `critical`)
- `created_at`: TIMESTAMPTZ

### 7.2 Immutable Audit Event Integration
High-governance mutations (e.g. role assignment, status transition, password recovery) synchronously emit structured events to `audit_events` conforming to Group F Contract 1 (`08_Audit_Event_Architecture.md`), with SHA-256 cryptographic chain validation.

---

## 8. Anti-Scope Boundaries & Verification Gates

1. **NO Guardian Dashboards or Accounts**:
   Any incoming request attempting to create parent-child linked records or guardian roles is rejected with HTTP 400 Bad Request.
2. **NO Under-13 Eligibility**:
   Age $< 13$ fails registration validation.
3. **NO Automatic Clinical Privileges**:
   Registering an account does not authorize a user to practice.
4. **NO Therapist-Client Relationship on Registration**:
   Account creation establishes zero clinical duty of care.
5. **No Phase 5 Repository Code Modifications**:
   All specifications maintain strict backward compatibility with existing Phase 5 tables (`users`, `user_profiles`, `user_roles`, `roles`, `auth_sessions`, `email_verifications`, `account_status_history`, `security_events`).
