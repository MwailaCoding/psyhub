# Project: Group B Backend Implementation (PsychHub Phase 6 Batch 1)

## Architecture
- **Package Architecture**:
  - Persistence Layer: `database/src/psychhub_db/` (`psychhub-db 0.1.0`), models in `psychhub_db.models.identity`, `psychhub_db.models.professionals`, `psychhub_db.models.audit`.
  - Application Service Layer: `database/src/psychhub_db/services/` or `backend/app/modules/`:
    - `auth/`: Registration, Argon2id hashing, login, logout, password reset, session management, lockouts, tokens.
    - `rbac/`: Role management, permission evaluation (`ROLE_PERMISSION_MAP`), default-deny dependency, RLS context injection.
    - `onboarding/`: Professional applications FSM, reviews, Cloudflare R2 presigned storage client, credential metadata.
    - `verification/`: Credential verification workflows, professional authorization FSM, expiry sweeper, sensitive access audit logging.
    - `profiles/`: Professional profile CRUD, 3-factor visibility conjunction, public directory search/filter/pagination.
    - `services/`: Professional service catalogue CRUD, duration/price validation, Group E contract integration.
  - Security Architecture:
    - PostgreSQL RLS policy `p_credential_documents_access` (FORCE RLS) on `credential_documents`.
    - Session context via parameter-bound `SELECT set_config('app.current_user_id', :uid, true), set_config('app.current_role', :role, true)`.
    - Connection pool checkin hook `RESET ALL;`.
    - Private Cloudflare R2 bucket with 15m presigned PUT/GET URLs, mandatory `X-Access-Reason` ($\ge 10$ chars) logging to `sensitive_access_events`.
    - Under-13 registration blocked (HTTP 422 `INELIGIBLE_AGE`); zero guardian accounts/dashboards.
    - Practice authorization decoupled from user account status (`users.account_status` remains `active` on license expiry/suspension).
    - Clinical anti-scope boundary: browsing/services never create a `ClientProfessionalRelationship`.

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | F01_REG_NOMINAL | User registration with email, password, profile info | M1 | B01, WS02 |
| 2 | F02_REG_AGE_SAFEGUARD | Under-13 age check blocking registration (HTTP 422); no guardian accounts | M1 | B01, WS02 |
| 3 | F03_REG_EMAIL_LOWERCASE | Case-insensitive unique email handling (`ix_users_lower_email`) | M1 | B01, WS02 |
| 4 | F04_REG_EMAIL_VERIFY | Single-use email verification token lifecycle | M1 | B01, WS02 |
| 5 | F05_AUTH_ARGON2ID | Argon2id password hashing ($m=65536, t=3, p=4$) | M1 | B01, WS02 |
| 6 | F06_AUTH_LOGIN_NOMINAL | Login verifying password, generating secure session token | M1 | B01, WS02 |
| 7 | F07_AUTH_LOCKOUT | Brute-force lockout: 5 failed attempts -> 15m lock, HTTP 423 | M1 | B01, WS02 |
| 8 | F08_AUTH_SESSION_MGMT | Stateful sessions in `auth_sessions`, dual-expiry (sliding 24h, max 7d) | M1 | B01, WS02 |
| 9 | F09_AUTH_SESSION_ROTATION | Session rotation on privilege elevation | M1 | B01, WS02 |
| 10 | F10_AUTH_LOGOUT | Logout invalidating session in DB and clearing cookie | M1 | B01, WS02 |
| 11 | F11_AUTH_PASSWORD_RESET | Global session revocation on password reset | M1 | B01, WS02 |
| 12 | F12_AUTH_TOKEN_COMPAT | Cookie (`psychhub_session`) and `Authorization: Bearer` compatibility | M1 | B01, WS02 |
| 13 | F13_RBAC_MULTI_ROLE | Multi-role assignment per identity via `user_roles` | M1 | B02, WS02 |
| 14 | F14_RBAC_PERMISSION_EVAL | In-memory dynamic permission evaluation (`ROLE_PERMISSION_MAP`, default-deny) | M1 | B02, WS02 |
| 15 | F15_RBAC_PRO_ZERO_PRIV | Professional privileges not granted merely by selecting role | M1 | B02, WS02 |
| 16 | F16_RLS_GUC_INJECTION | Transaction-local RLS context injection (`app.current_user_id`, `app.current_role`) | M1 | B02, WS02 |
| 17 | F17_RLS_CONN_CLEANUP | Connection pool checkin hook `RESET ALL;` preventing GUC leakage | M1 | B02, WS02 |
| 18 | F18_APP_CREATE_DRAFT | Practitioner application creation in `draft` state | M2 | B03, WS03 |
| 19 | F19_APP_SUBMIT | Application submission transitioning `draft` -> `submitted` | M2 | B03, WS03 |
| 20 | F20_APP_REVIEW_START | Reviewer starts review: `submitted` -> `under_review` | M2 | B03, WS03 |
| 21 | F21_APP_INFO_REQUEST | Reviewer requests info: `under_review` -> `resubmission_requested` | M2 | B03, WS03 |
| 22 | F22_APP_RESUBMIT | Practitioner resubmits: `resubmission_requested` -> `under_review` | M2 | B03, WS03 |
| 23 | F23_APP_DECISION | Review decision: `approved` or `rejected` (90-day cooldown) | M2 | B03, WS03 |
| 24 | F24_CRED_UPLOAD_PRESIGNED | Cloudflare R2 presigned PUT URL (15m TTL, <=20MB, PDF/PNG/JPEG) | M2 | B03, WS03 |
| 25 | F25_CRED_NO_PUBLIC_URL | Zero binary in DB, zero public URLs for credential docs | M2 | B03, WS03 |
| 26 | F26_CRED_VERIF_WORKFLOW | Primary-source credential verification recording method | M2 | B04, WS03 |
| 27 | F27_CRED_VERIF_DECISION | Credential decision (`verified`, `rejected`, `inconclusive`) with recheck date | M2 | B04, WS03 |
| 28 | F28_AUTH_GRANT | Granting professional authorization (`pending` -> `authorized`) | M2 | B04, WS03 |
| 29 | F29_AUTH_RESTRICT_SUSPEND | Applying restrictions/suspension without altering user account_status | M2 | B04, WS03 |
| 30 | F30_AUTH_EXPIRY_SWEEPER | License expiry: `authorized` -> `expired`, unpublishing profile | M2 | B04, WS03 |
| 31 | F31_AUTH_AUDIT_LOG | Sensitive access logging of document views with >=10 char reason | M2 | B04, WS03 |
| 32 | F32_PROFILE_MANAGE | Professional profile CRUD (bio, headline, rates, currency, duration) | M3 | B05, WS04 |
| 33 | F33_PROFILE_3FACTOR_VIS | 3-factor visibility conjunction: authorized & published & active services | M3 | B05, WS04 |
| 34 | F34_PROFILE_DISCOVERY | Public directory search, filter (category, rate), pagination (<=100) | M3 | B05, WS04 |
| 35 | F35_PROFILE_VANITY_URL | Vanity URL slug generation without exposing private IDs | M3 | B05, WS04 |
| 36 | F36_PROFILE_PRIVACY_GUARD | Excluding private credentials & verification notes from public DTOs | M3 | B05, WS04 |
| 37 | F37_SERVICE_CREATE | Professional service creation linked to verified profile | M3 | B06, WS04 |
| 38 | F38_SERVICE_DURATION_VAL | Service duration validation strictly in {30, 50, 60, 90} mins | M3 | B06, WS04 |
| 39 | F39_SERVICE_PRICE_VAL | Service price validation: KES 0.00 or KES 500.00 - 50,000.00 | M3 | B06, WS04 |
| 40 | F40_SERVICE_ACTIVATION | Service toggle activation impacting profile visibility | M3 | B06, WS04 |
| 41 | F41_SERVICE_GROUP_E_CONTRACT | Group E pricing integration without hardcoded commission/tariffs | M3 | B06, WS04 |
| 42 | F42_CLINICAL_ANTISCOPE | Browsing/services strictly do not create therapist-client relationship | M3 | B06, WS04 |
| 43 | F43_TEST_TIER1_FEATURE | Unit & isolated feature test suite | M4 | B07, WS14 |
| 44 | F44_TEST_TIER2_BOUNDARY | Boundary, corner case, and lockout test suite | M4 | B07, WS14 |
| 45 | F45_TEST_TIER3_COMBINATION | Cross-feature combination test suite (multi-role, RLS, session) | M4 | B07, WS14 |
| 46 | F46_TEST_TIER4_WORKFLOW | End-to-end multi-actor workflow tests on PostgreSQL | M4 | B07, WS14 |
| 47 | F47_QA_ACCEPTANCE_REPORT | Consolidated Group B handoff report conforming to Deliverable 14 template | M4 | B07, WS14 |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | Identity, Auth & RBAC/RLS Context | F01–F17 (B01, B02) | none | IN_PROGRESS |
| M2 | Professional Onboarding & Verification | F18–F31 (B03, B04) | M1 | PLANNED |
| M3 | Profiles, Discovery & Services Catalogue | F32–F42 (B05, B06) | M2 | PLANNED |
| M4 | Independent QA, Verification & Acceptance Report | F43–F47 (B07) | M1, M2, M3 | PLANNED |

## Interface Contracts
### M1 ↔ M2
- `get_current_user` / `AuthenticatedPrincipal`: Provides authenticated identity UUID, primary role, and roles set.
- `set_transaction_rls_context(session, user_id, role)`: Injects transaction-local PostgreSQL GUCs for RLS enforcement.
- `require_permission(permission)`: Decorator/dependency asserting specific capability before accessing endpoints.

### M2 ↔ M3
- `get_professional_authorization(profile_id)`: Returns current authorization status (`authorized`, `restricted`, `suspended`, `expired`, `revoked`) and expiry date.
- `assert_professional_authorized(profile_id)`: Raises HTTP 403 / Domain error if practitioner is not actively authorized.
- Decoupled lifecycle: License expiration marks profile unpublishable but does not deactivate user account.

### M3 ↔ Group E (Finance)
- Service pricing model exposes `id`, `title`, `duration_minutes`, `price` (Decimal), `currency` (ISO 4217, default "KES").
- Zero hardcoded commission percentages, payout rules, or tariffs in Group B services.

## Code Layout
- Existing models: `database/src/psychhub_db/models/identity/` and `database/src/psychhub_db/models/professionals/`
- Existing core/session: `database/src/psychhub_db/core/session.py` and `database/src/psychhub_db/security/`
- Group B Services Layer:
  - `database/src/psychhub_db/services/identity_service.py` (M1: auth, sessions, lockout, tokens, age check)
  - `database/src/psychhub_db/services/rbac_service.py` (M1: roles, permissions map, RLS dependencies)
  - `database/src/psychhub_db/services/onboarding_service.py` (M2: applications, reviews, presigned R2 storage)
  - `database/src/psychhub_db/services/verification_service.py` (M2: credential verifications, authorizations, audit log)
  - `database/src/psychhub_db/services/profile_service.py` (M3: profiles, 3-factor visibility, discovery, search)
  - `database/src/psychhub_db/services/catalogue_service.py` (M3: professional services, duration/price validation, Group E contract)
- Test Suites:
  - `database/tests/unit/test_identity_service.py` (M1)
  - `database/tests/unit/test_onboarding_verification.py` (M2)
  - `database/tests/unit/test_profiles_catalogue.py` (M3)
  - `database/tests/e2e/test_workflow_01_registration_rbac.py` (M1, M4)
  - `database/tests/e2e/test_workflow_02_professional_verification.py` (M2, M4)
  - `database/tests/e2e/test_workflow_03_profile_discovery_service.py` (M3, M4)
  - `database/tests/security/test_rls_isolation.py` (M1, M2, M4)
