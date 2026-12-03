# Project: PsychHub Phase 6 Batch 1 — Group B: Identity and Professional Management

## Architecture
- **Domain Scope**: Identity, Authentication & Sessions (B01 / BE-WS02); Roles, Permissions & Authorization (B02 / BE-WS02); Professional Applications & Credential Evidence (B03 / BE-WS03); Professional Verification & Authorization (B04 / BE-WS03); Professional Profiles & Public Discovery (B05 / BE-WS04); Professional Services & Pricing Catalogue (B06 / BE-WS04); Independent Group B Quality Assurance (B07).
- **Core Technology Stack**:
  - Python 3.12, FastAPI, PostgreSQL 18.6, SQLAlchemy 2.0 (mapped columns), psycopg 3, Pydantic v2.
  - Authoritative independent database package: `database/src/psychhub_db/` (version 0.1.0, 58 models across 10 domains).
  - Backend application root: `backend/app/`.
- **Governing Architectural & Business Invariants**:
  1. **Single Identity Root & Multi-Role**: A single `users` record represents a human person. Roles (`client`, `professional`, etc.) are assigned via `user_roles`. Multi-role permissions resolve via in-memory union from `ROLE_PERMISSIONS_MAP`.
  2. **Absolute Decoupling of Account Status from Professional Authorization**:
     - `User.account_status` (`pending_verification`, `active`, `suspended`, `deactivated`)
     - `ProfessionalAuthorization.authorization_status` (`pending`, `authorized`, `restricted`, `suspended`, `expired`, `revoked`)
     - Revoking, suspending, or expiring a professional authorization NEVER mutates `users.account_status` or revokes client/learner access.
  3. **3-Factor Visibility Conjunction**:
     $$\text{PubliclyVisible}(P) \iff (\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land \text{expires\_at} > \text{now}()) \land (\text{is\_published} = \text{True}) \land (\text{active\_services} \ge 1)$$
     If any factor is false, the practitioner is hidden from public discovery and direct access returns HTTP 404.
  4. **Zero Binaries in PostgreSQL (Cloudflare R2 Integration)**:
     - All credential evidence and documents are stored in private Cloudflare R2 bucket (`psychhub-production-media`).
     - Access via 15-minute presigned PUT/GET URLs. PostgreSQL stores only `storage_ref`, MIME type, byte size, and SHA-256 checksum.
  5. **Sensitive Access Logging**:
     - Every access to credential documents by administrative staff synchronously logs to `sensitive_access_events` with mandatory $\ge 10$-character reason. HMAC signature tokens are stripped before logging.
  6. **Anti-Scope Clinical Relationship Barrier**:
     - Profile browsing, directory searching, and course purchasing NEVER create a `client_professional_relationships` record or establish clinical duty of care.
  7. **Strict Child Protection Boundary**:
     - Self-registration is strictly barred for under-13 ($< 13$, HTTP 422 `INELIGIBLE_AGE`).
     - No guardian accounts, guardian dashboards, or guardian-management modules.
  8. **Zero Database Modifications**:
     - Consume existing `psychhub_db` models and Alembic baseline (`031e6e8c762e_initial_schema.py`). Zero duplicate models or secondary migrations.
  9. **Financial Scope Isolation**:
     - Group B defines services and pricing guardrails (KES 0.00 or KES 500.00–50,000.00, duration in `{30, 50, 60, 90}`). Zero payment processing or hardcoded commission calculation in Group B (managed by Group E).

## Feature Inventory
Every feature from the Survey phase is catalogued below with its assigned milestone:

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| F00 | Shared Foundation Scaffolding | AppSettings, RFC 7807 responses, DB session provider consuming `psychhub_db`, R2 storage protocol, audit logger, FastAPI app factory, test harness fix | M0 | Code Survey & Group A specs |
| F01 | Account Self-Registration | Single identity creation with case-insensitive unique email, under-13 barrier, client role | M1 | Blueprint §4, Deliverable 01 §2.1 |
| F02 | Password Hashing (Argon2id) | OWASP-compliant Argon2id parameters ($m=65536\text{ KiB}, t=3, p=4$) and constant-time verification | M1 | Blueprint §4, Deliverable 01 §3.1 |
| F03 | Email Verification Lifecycle | Single-use 32-byte token (24h TTL), status transition to `active`, status history audit | M1 | Deliverable 01 §2.2, `test_workflow_01` |
| F04 | Credential Authentication | Login endpoint, password verification, constant-time dummy hashing against timing attacks | M1 | Blueprint §4, Deliverable 01 §3.1 |
| F05 | Server-Managed Sessions | Cookie `psychhub_session` (HttpOnly, Secure, SameSite=Lax), SHA-256 DB storage in `auth_sessions` | M1 | Blueprint §4, Deliverable 01 §4 |
| F06 | Dual-Expiry & Session Revocation | 24h idle sliding timeout, 7d absolute ceiling, explicit logout (`Max-Age=0`), bulk revocation | M1 | Blueprint §4, Deliverable 01 §4 |
| F07 | Brute-Force Lockout | 5 consecutive failures triggers 15-minute lockout (`locked_until`), emits `auth.account.locked` | M1 | Blueprint §4, Deliverable 01 §3.1 |
| F08 | Password Recovery & Reset | Ephemeral 15-min token, zero-enumeration response, atomic password reset & global session purge | M1 | Deliverable 01 §3.2 |
| F09 | Multi-Role Possession & RBAC | One identity with multiple roles in `user_roles`, unified in-memory permission resolution | M1 | Blueprint §2 & §4, Deliverable 01 §5 |
| F10 | Declarative Route Guards | Default-deny FastAPI dependencies (`require_authenticated_user`, `require_roles`, `require_permissions`) | M1 | Deliverable 01 §5.3 |
| F11 | Transaction-Local PostgreSQL RLS | Session context injection (`set_transaction_rls_context`) on checked-out connection, pool reset | M1 | Blueprint §4, Deliverable 01 §6.1 |
| F12 | Professional Application Lifecycle | State machine: `draft` -> `submitted` -> `under_review` <-> `changes_requested` -> `approved`/`rejected`/`withdrawn` | M2 | Blueprint §4, Deliverable 02 §3 |
| F13 | Credential Metadata Registration | Registration of degree, license, board certification, malpractice insurance, supervision contract | M2 | Deliverable 02 §4 |
| F14 | Presigned Upload Intent (Cloudflare R2) | 15-minute presigned PUT URL generation (20MB limit, PDF/JPEG/PNG, zero binaries in DB) | M2 | Blueprint §4, Deliverable 02 §5 |
| F15 | Upload Confirmation & SHA-256 Binding | Checksum validation, binding to `credential_documents`, virus scan enqueue hook | M2 | Deliverable 02 §5.1 |
| F16 | Application Withdrawal | Voluntary withdrawal while in `draft`, `submitted`, or `changes_requested`; no cooldown | M2 | Deliverable 02 §9.3 |
| F17 | Review Queue & Claiming | Compliance officer FIFO queue, claim action, strict self-review prohibition (`SELF_REVIEW_PROHIBITED`) | M2 | Deliverable 02 §7.2 |
| F18 | Secure Document Inspection & Sensitive Audit | 15-minute presigned GET URL, synchronous `sensitive_access_events` log ($\ge 10$-char reason, HMAC stripped) | M2 | Blueprint §4, Deliverable 02 §6 |
| F19 | Primary-Source Verification Logging | Manual statutory registry check logging in `credential_verifications` with verification method & notes | M2 | Blueprint §4, Deliverable 02 §7.3 |
| F20 | Information Request & Resubmission | Verifier requests changes for deficient credentials; applicant updates and resubmits | M2 | Deliverable 02 §8 |
| F21 | Application Approval & Authorization | Approves application, creates `ProfessionalAuthorization(status='authorized')`, grants `professional` role | M2 | Deliverable 02 §9.1 |
| F22 | Application Rejection & Cooldown | Rejection with documented rationale, 90-day cooldown enforcement, preserves active user account | M2 | Deliverable 02 §9.2 |
| F23 | Decoupled Practice Lifecycle | Restrict, suspend, or revoke authorization; unpublishes profile while `users.account_status` remains `active` | M2 | Blueprint §2 & §4, Deliverable 02 §10 |
| F24 | Automated Expiration Sweeper | Hourly background sweep for `expires_at <= now()`, auto-transitions to `expired`, unpublishes profile | M2 | Deliverable 02 §11.2 |
| F25 | Professional Profile Biographical Modeling | Title, headline, bio, languages, experience, consultation duration, default hourly rate | M3 | Deliverable 03 §3 |
| F26 | Practitioner Avatar Upload | Presigned PUT URL for public R2 bucket (`psychhub-public-media`), image MIME/size validation | M3 | Deliverable 03 §3.2 |
| F27 | 3-Factor Visibility Conjunction Enforcement | Public discovery and profile access enforce `authorized` + `is_published` + $\ge 1$ active service | M3 | Blueprint §4, Deliverable 03 §4 |
| F28 | Public Directory Search & Filtering | Multi-attribute search (category, specialties, language, fee, format), sorting, pagination capped at 100 | M3 | Deliverable 03 §6 |
| F29 | Vanity URL Routing & Public Profile View | Composite routing `/p/{slug}-{short_uuid}`, 3-factor visibility check, HTTP 404 on failure | M3 | Deliverable 03 §10 |
| F30 | Credential Privacy Guard | Public endpoints strictly exclude credentials, review notes, verifier IDs, and internal documents | M3 | Deliverable 03 §5 |
| F31 | Anti-Scope Clinical Duty Barrier | Viewing profiles and search browsing strictly barred from creating clinical relationships | M3 | Blueprint §2, Deliverable 03 §12 |
| F32 | Professional Services Catalogue | Service creation, update, activation; duration `{30, 50, 60, 90}` min; price $\ge 0.00$ | M3 | Blueprint §4, Deliverable 03 §7 |
| F33 | Pro-Bono Consultation Support | KES 0.00 introductory/pro-bono consultation services bypassing platform commission | M3 | Deliverable 03 §8.2 |
| F34 | Immutable Booking Price Snapshotting | Contract with Group D: booking creation freezes service price and currency snapshot | M3 | Deliverable 03 §8.4 |
| F35 | Group E Financial Sync Contract | Commission rule synchronization without hardcoding percentages in Group B code | M3 | Blueprint §4, Deliverable 13 §5 |
| F36 | Practitioner Dashboard Aggregation | Profile completion percentage, verification banner, active services count, onboarding checklist | M3 | Deliverable 03 §9 |
| F37 | Independent Multi-Tier QA & Verification | Unit, integration, PostgreSQL RLS, workflow E2E, adversarial stress tests, and forensic audit | M4 | Blueprint §14, Deliverable 14 |

## Milestones
| # | Name | Scope / Deliverables | Dependencies | Status |
|---|------|----------------------|-------------|--------|
| M0 | Shared Foundation Scaffolding & Test Harness | `backend/app/core/` (config, responses, database session provider, auth contracts, storage protocol, audit logger, app factory `create_app()`), `conftest.py` fix | None | PLANNED |
| M1 | Identity, Authentication, Sessions & RBAC/RLS | `backend/app/modules/identity/` (B01 & B02: registration, verification, Argon2id, session cookies, lockout, password recovery, multi-role RBAC, RLS context injection) | M0 | PLANNED |
| M2 | Professional Applications, Credentials & Verification | `backend/app/modules/professionals/` (B03) & `backend/app/modules/compliance/` (B04) (application lifecycle, R2 presigned PUT/GET, sensitive access audit, reviewer queue, authorization lifecycle, decoupled status, expiration sweeper) | M0, M1 | PLANNED |
| M3 | Professional Profiles, Discovery & Services Catalogue | `backend/app/modules/professionals/` (B05 & B06: biographical profile, 3-factor visibility conjunction, public search & filtering, vanity routing, credential privacy guard, services catalogue, pro-bono support, Group D/E contracts) | M0, M1, M2 | PLANNED |
| M4 | Group-Level Integration, E2E Verification & Final QA | Consolidated router mounting, PostgreSQL integration test execution, 100% E2E test pass, B07 independent QA sign-off, adversarial challenge, forensic audit gate | M1, M2, M3 | PLANNED |

## Interface Contracts

### Group B ↔ Database Package (`psychhub_db`)
- **Import convention**: `from psychhub_db.models.identity import User, UserProfile, Role, UserRole, AuthSession, EmailVerification, AccountStatusHistory, SecurityEvent`
- **Import convention**: `from psychhub_db.models.professionals import ProfessionalCategory, ProfessionalProfile, ProfessionalApplication, ApplicationReview, ProfessionalCredential, CredentialDocument, CredentialVerification, ProfessionalAuthorization, ProfessionalService`
- **Session & RLS Injection**:
  ```python
  from psychhub_db.core.session import get_db, get_rls_db, set_transaction_rls_context
  ```
  Executes `SELECT set_config('app.current_user_id', :user_id, true)` and `SELECT set_config('app.current_role', :role, true)`.

### Group B ↔ Group A Shared Foundation (`app.core.contracts.v1`)
- **AuthenticatedPrincipal**:
  ```python
  @dataclass
  class AuthenticatedPrincipal:
      user_id: UUID
      email: str
      account_status: str
      roles: list[str]
      permissions: set[str]
      is_authenticated: bool = True
  ```
- **StorageProviderProtocol** (Cloudflare R2):
  ```python
  def generate_presigned_upload_url(tier: str, key: str, mime_type: str, expires_in: int = 900) -> PresignedUploadResponse: ...
  def generate_presigned_download_url(tier: str, key: str, expires_in: int = 900) -> str: ...
  ```
- **AuditServiceProtocol**:
  ```python
  def log_sensitive_access(user_id: UUID, role: str, target_domain: str, target_id: UUID, access_reason: str, ip_address: str) -> None: ...
  ```

### Group B ↔ Group D (Engagements & Bookings)
- **Booking Prerequisite**: Booking is permitted only if practitioner has `authorization_status == 'authorized'` AND `is_published == True` AND `service.is_active == True`.
- **Price Immutability**: Booking creation captures immutable `Booking.price_snapshot` and `Booking.currency_snapshot` from `ProfessionalService`.

### Group B ↔ Group E (Payments, Finance & Commissions)
- **Zero Calculation Rule**: Group B never calculates platform commissions, fees, or taxes. Group E dynamic rules engine determines fees based on service price.
- **Pro-Bono Invariant**: Services with `price == 0.00` are flagged as pro-bono, bypassing platform commission calculation.

## Code Layout
All new source code must be created cleanly under `backend/`:
```
backend/
├── app/
│   ├── core/
│   │   ├── config.py              # Typed AppSettings (C8)
│   │   ├── database.py            # Session provider & transaction helpers (C1)
│   │   ├── exceptions.py          # Domain & system exception hierarchy
│   │   ├── responses.py           # Standard envelope & RFC 7807 error responses (C3)
│   │   ├── auth/
│   │   │   ├── dependencies.py    # require_authenticated_user, require_roles (C2)
│   │   │   ├── password.py        # Argon2id password hashing
│   │   │   └── permissions.py     # Canonical system roles & permission sets
│   │   ├── storage/
│   │   │   ├── provider.py        # Cloudflare R2 storage protocol & client (C4)
│   │   │   └── mock.py            # Local/test storage provider
│   │   └── audit/
│   │       └── logger.py          # Audit & sensitive access event logging (C5)
│   ├── modules/
│   │   ├── identity/              # B01 & B02
│   │   │   ├── schemas.py         # Registration, login, session, user DTOs
│   │   │   ├── service.py         # Auth & identity business logic
│   │   │   └── router.py          # /api/v1/auth/* endpoints
│   │   ├── professionals/         # B03, B05, B06
│   │   │   ├── schemas.py         # Application, profile, service DTOs
│   │   │   ├── service.py         # Application, profile, service business logic
│   │   │   ├── discovery.py       # Public search & directory filtering
│   │   │   └── router.py          # /api/v1/professionals/* endpoints
│   │   └── compliance/            # B04
│   │       ├── schemas.py         # Review, verification, authorization DTOs
│   │       ├── service.py         # Review queue, verification, authorization logic
│   │       └── router.py          # /api/v1/compliance/* endpoints
│   └── main.py                    # FastAPI application factory create_app()
└── tests/
    ├── unit/                      # Fast unit tests for hashing, RBAC, schemas
    ├── integration/               # Database integration tests against PostgreSQL
    └── e2e/                       # End-to-end HTTP API workflow tests
```
- Existing `database/` package remains untouched except for test configuration helper in `database/tests/conftest.py`.
- No duplicate database models or Alembic migrations.
