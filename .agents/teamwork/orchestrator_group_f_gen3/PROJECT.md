# Project: PsychHub Phase 6 Batch 2 — Wave 8 (Group F: Administration, Safeguarding, Communications, Privacy and Platform Operations)

## Architecture Overview
Group F delivers the operational and governance core of PsychHub:
1. **Administrative RBAC & Staff Management (F01 / R1)**: Explicit 8 operational role definitions, server-side authorization enforcement, default-deny access control, staff lifecycle management, immediate session revocation upon suspension/deactivation, anti-self-elevation checks, and brute-force lockout resets.
2. **Moderation & Platform Governance (F02 / R2)**: Moderation queues, review assignments, attributable decisions with reason codes, non-destructive programme unpublishing/suspension preserving curriculum hierarchies, and professional practice suspension preserving student/client accounts.
3. **Support, Complaints & Safeguarding Case Management (F03 / R3)**: Support ticketing with priority SLAs, internal notes isolation (`is_internal_note=True`), formal complaints review, and isolated safeguarding case boundary with dedicated guards, cross-client isolation, private R2 evidence metadata, and blind escalation protocol air-gapped from ordinary staff.
4. **Communications & Event-Driven Notifications (F04 / R4)**: Multi-channel notifications consuming Group A outbox events, Jinja2 hardened sandboxing, 21-event catalogue, delivery state machines, truncated exponential backoff with full jitter, and Kenya DPA data minimization (no diagnostic labels or safeguarding facts in external payloads).
5. **Audit, Sensitive Access, Privacy & Retention Governance (F05 & F06 / R5)**: Tamper-evident audit event ingestion, synchronous sensitive-access logging (requiring >=10 char justification and presigned URL token stripping), 30-day statutory DSR lifecycle (access, erasure, rectification, portability) with identity verification, and legal retention hold overrides preventing unlawful record erasure.
6. **Integration, Independent Verification & Consolidated Handoff (F07 & F00 / R6)**: Deep integration with Group A foundation and Group B identity without parallel auth or duplicate queues, strict enforcement of approval gates APP-01 through APP-05, independent verification across 4-tier test suites, and consolidated handoff report to B2-FINAL-00.

---

## Feature Inventory
Every feature identified during specification mining and technical survey is enumerated here with its designated milestone assignment:

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Superadmin Deprecation & Least Privilege | Complete removal of monolithic `super_admin` in favor of 8 bounded operational roles | M1 | BE-WS12 §3.1 |
| 2 | Eight Operational Role Definitions | `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer` | M1 | BE-WS12 §3.2 |
| 3 | Server-Side Default-Deny RBAC | Default-deny route guards, role and permission checks on all administrative endpoints | M1 | BE-WS12 §3.3 |
| 4 | Staff Lifecycle Management | Staff onboarding, status transitions (`active`, `suspended`, `deactivated`), and status history recording | M1 | BE-WS12 §3.4 |
| 5 | Immediate Session Revocation | Instant invalidation of active sessions in `auth_sessions` upon staff suspension/deactivation | M1 | BE-WS12 §3.4 |
| 6 | Anti-Self-Elevation & Duty Separation | Prohibiting self-role assignment, self-unlocking, and unauthorized elevation to safeguarding | M1 | BE-WS12 §3.5 |
| 7 | Brute-Force Lockout Management | Account lockout at $\ge 5$ consecutive failures; administrative unlock resetting counter and clearing lock | M1 | BE-WS12 §3.6 |
| 8 | Platform Configuration Settings | Managing `platform_settings` with sensitivity flags, type validation, and audit tracking | M1 | BE-WS12 §3.7 |
| 9 | System Announcements Engine | Creating, updating, and audience-targeting platform announcements (`all`, `professionals`, `clients`, `staff`) | M1 | BE-WS12 §3.8 |
| 10 | Administrative Actions Log | Immutable record of all administrative configuration and staff lifecycle changes | M1 | BE-WS12 §3.9 |
| 11 | Content Moderation Queues | Triaging flagged content across 4 entity types (`programme`, `lesson`, `resource`, `profile`) | M2 | Doc 04 §2.1 |
| 12 | Moderation Assignment & Review | Moderator case claiming, review notes, reason codes, and attributable review timestamps | M2 | Doc 04 §2.2 |
| 13 | Non-Destructive Programme Suspension | Unpublishing programmes (`publication_status = 'suspended'`) while preserving curriculum hierarchy | M2 | Doc 04 §2.3 |
| 14 | Professional Practice Suspension Decoupling | Freezing directory listings and bookings while strictly preserving user student/client accounts | M2 | Doc 04 §1.3 |
| 15 | Non-Clinical & Non-Financial Guardrails | Prohibiting clinical diagnosis modification and direct financial ledger tampering | M2 | Doc 04 §3.1 |
| 16 | Support Ticket Lifecycle & SLAs | Ticket intake, collision-resistant reference generation, priority SLAs (urgent, high, medium, low) | M3 | Doc 05 §1.1 |
| 17 | Support Ticket Assignment & Status | Routing tickets to agents, tracking status transitions (`open`, `in_progress`, `awaiting_user`, `resolved`, `closed`) | M3 | Doc 05 §1.2 |
| 18 | Internal Staff Notes Isolation | `is_internal_note = True` messages restricted to staff, completely hidden from clients/professionals | M3 | Doc 05 §2.1 |
| 19 | Complaints Intake & Investigation | Formal grievance filing between users, categorization, and review logging | M3 | Doc 05 §3.1 |
| 20 | Disciplinary Sanctions & Remedies | Warning letters, practice suspension referrals, and financial refund recommendations (Group E) | M3 | Doc 05 §3.2 |
| 21 | Isolated Safeguarding Case Boundary | Air-gapped `/api/v1/safeguarding/` router accessible exclusively to `safeguarding_lead` & `safeguarding_officer` | M3 | Doc 06 §1.1 |
| 22 | Safeguarding RLS & Lead Oversight | Global visibility for `safeguarding_lead`; case-assigned visibility for `safeguarding_officer`; 0 rows for admin/support | M3 | Doc 06 §2.1 |
| 23 | Private Evidence Metadata & R2 Storage | Evidence metadata recording with SHA-256 hashes, short-lived presigned URLs, and private bucket isolation | M3 | Doc 06 §3.1 |
| 24 | Blind Escalation Protocol | Transferring support ticket to safeguarding, redacting ticket notes, placing legal hold, withholding case ID from agent | M3 | Doc 06 §4.1 |
| 25 | Immutable Safeguarding Event Timeline | Chronological event logging with tamper prevention, crisis interventions, and statutory reporting (Childline 116/Police) | M3 | Doc 06 §5.1 |
| 26 | Event-Driven Notification Ingestion | Consuming domain events via Group A transactional outbox without introducing duplicate queues | M4 | Doc 07 §1.1 |
| 27 | 21-Event Production Catalogue | Complete template catalogue covering Security, Clinical, Financial, Admin, Operational, Marketing events | M4 | Doc 07 §2.1 |
| 28 | Hardened Jinja2 Sandboxing | Safe template compilation preventing private attribute access, code execution, and enforcing strict variables | M4 | Doc 07 §3.1 |
| 29 | Multi-Channel Delivery State Machine | Delivery tracking across `in_app`, `email`, `sms`, `push` (`pending`, `sent`, `delivered`, `failed`, `bounced`) | M4 | Doc 07 §4.1 |
| 30 | Exponential Backoff with Jitter | Retry scheduling: Delay = min(1800, T_base * 2^a + Uniform(0, 5.0)) and DLQ routing | M4 | Doc 07 §4.2 |
| 31 | Strict Notification Data Minimization | Excluding diagnostic labels, clinical narratives, safeguarding details, and payment secrets from payloads | M4 | Doc 07 §5.1 |
| 32 | Universal Audit Event Ingestion | Standardized logging of high-impact events with actor, role, action, resource, outcome, and metadata | M5 | Doc 08 §1.1 |
| 33 | Cryptographic Audit Forward Integrity | Forward SHA-256 hash chaining encapsulated in `metadata_json._integrity` for tamper detection | M5 | Doc 08 §2.1 |
| 34 | Synchronous Sensitive-Access Logging | "No Unlogged Read" invariant on safeguarding, intake, recording, credential data requiring >=10 char reason | M5 | Doc 09 §1.1 |
| 35 | Sensitive Access Token Stripping | Removing HMAC signatures and presigned URL parameters before logging sensitive access events | M5 | Doc 09 §2.1 |
| 36 | Privacy Notice Versioning & Consent | Publishing active privacy notices and tracking user acknowledgements across version updates | M5 | Doc 10 §1.1 |
| 37 | 30-Day Statutory DSR Lifecycle | Managing `access`, `erasure`, `rectification`, `restriction`, `portability` requests with 30-day countdown | M5 | Doc 10 §2.1 |
| 38 | Lawful Account Erasure & Pseudonymization | Anonymizing user identity, scrubbing profiles, revoking sessions, while preserving statutory financial/clinical records | M5 | Doc 10 §3.1 |
| 39 | Legal & Retention Hold Governance | Applying `legal_hold`, `safeguarding_hold`, `regulatory_hold` on user entities; justification-backed release | M5 | Doc 11 §1.1 |
| 40 | Absolute Retention Invariant | Active retention holds strictly override and block DSR erasure requests and user deactivations | M5 | Doc 11 §2.1 |

---

## Milestones

| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| **M1** | Administrative RBAC, Staff Management & Privilege Protection | Features 1–10 (F01 / R1): 8 operational roles, default-deny RBAC, staff lifecycle, session revocation, brute-force lockout, platform settings, announcements, admin action logging | None | DONE (All gates passed) |
| **M2** | Moderation & Platform Governance | Features 11–15 (F02 / R2): Moderation queues, review assignments, attributable decisions, non-destructive programme suspension, practice suspension decoupling, non-clinical/financial guardrails | M1 | IN_PROGRESS (worker_f_m2_gen3: 87587fac-fc22-47b9-b0cb-1a5d87ed6f1a) |
| **M3** | Support, Complaints & Isolated Safeguarding Case Management | Features 16–25 (F03 / R3): Support ticketing with SLAs, internal notes isolation, formal complaints, air-gapped safeguarding router, safeguarding RLS/lead oversight, private evidence storage, blind escalation | M1 | PLANNED |
| **M4** | Communications & Event-Driven Notification Infrastructure | Features 26–31 (F04 / R4): Outbox event consumption, 21-event catalogue, Jinja2 sandboxing, delivery state machine, jittered exponential backoff, data minimization | M1 | PLANNED |
| **M5** | Audit, Sensitive-Access Logging, Privacy, DSR & Retention Governance | Features 32–40 (F05 & F06 / R5): Universal audit ingestion, SHA-256 hash chaining, synchronous sensitive access logging, privacy notices, 30-day DSR lifecycle, lawful pseudonymization, legal holds override | M1 | PLANNED |
| **E2E** | Dual-Track E2E Test Suite Creation & Coverage | Comprehensive 4-tier opaque-box test suite covering all 40 features; publishes `TEST_INFRA.md` and `TEST_READY.md` (F07 / R6) | M1–M5 specs | DONE (48/48 passed) |
| **FINAL** | Integration Verification & Consolidated Group F Handoff | 100% E2E test pass, adversarial coverage hardening (Tier 5), forensic audit verification, and consolidated handoff to B2-FINAL-00 | M1–M5, E2E | PLANNED |

---

## Interface Contracts

### Group A (Foundation) ↔ Group F (Operations)
- **Database Session**: Sync SQLAlchemy `Session` provided via FastAPI dependency `get_db`. All transactions committed or rolled back via `transaction_context()`.
- **Row-Level Security Context**: Transaction-local RLS variables configured using `set_transaction_rls_context(session=db, user_id=principal.id, role=principal.primary_role)` with `is_local = True`.
- **Outbox Integration**: Domain events emitted via `FallbackTransactionalOutboxService` inside the active business transaction.
- **Background Worker**: Async tasks registered using `@register_task` for external communications fan-out and retry execution.
- **Storage**: Binary evidence and export bundles managed via `StorageProviderProtocol` (`CloudflareR2StorageProvider` / `MockStorageProvider`). All presigned URLs stripped of HMAC tokens prior to audit logging.

### Group B (Identity & Auth) ↔ Group F (Operations)
- **Principal Resolution**: Direct reuse of `AuthenticatedPrincipal` and `get_current_principal` dependency.
- **Account Status**: `users.account_status` strictly checked (`AccountStatusError` HTTP 403 on suspended or deactivated accounts).
- **Session Revocation**: Invocation of `IdentityService.revoke_all_user_sessions(db, user_id, reason)` on staff suspension or account deactivation.
- **Administrative RBAC**: Roles mapped to `roles` table and assigned via `user_roles` without introducing duplicate admin tables.
- **Safeguarding Guard Isolation**: Dedicated guards `require_safeguarding_lead` and `require_safeguarding_access` prevent `platform_admin` wildcard bypass.

### Group C (Marketplace & Programmes) ↔ Group F (Operations)
- **Moderation Actions**: Group F suspends programmes via `programmes.publication_status = 'suspended'`. Child modules and lessons remain fully intact.
- **Learner Continuity**: Active enrolments remain valid; existing students can access already-enrolled materials.

### Group D (Bookings & Consultations) ↔ Group F (Operations)
- **Professional Suspension**: Group F freezes directory visibility (`is_published = False`) on suspended professionals; Group D rejects new bookings.
- **Clinical Boundary**: Administrative tickets cannot access clinical session notes or video recordings.

### Group E (Payments & Finance) ↔ Group F (Operations)
- **Refund Invariant**: Group F cannot modify financial ledgers. Complaints requiring financial remedy emit a `RefundRecommendedSignal`; Group E processes the refund.
- **Financial Notifications**: Receipts and payout notices consume payment events; notification payloads never contain card or bank account credentials.

---

## Code Layout

Target runtime files in the repository:

```
backend/
├── app/
│   ├── api/v1/
│   │   └── api_router.py                                  # Mount administration, safeguarding, communication routers
│   └── modules/
│       ├── administration/
│       │   ├── __init__.py                                # Export routers, dependencies, and services
│       │   ├── schemas.py                                 # Pydantic schemas for F01, F02, F03, F05, F06
│       │   ├── service.py                                 # Core administration domain service
│       │   ├── router.py                                  # Staff RBAC, Moderation, Support, Privacy endpoints
│       │   ├── safeguarding_router.py                     # Dedicated, air-gapped safeguarding endpoints
│       │   ├── safeguarding_service.py                    # Safeguarding domain logic & RLS enforcement
│       │   ├── moderation_service.py                      # Moderation service logic
│       │   ├── privacy_service.py                         # DSR lifecycle & retention hold service
│       │   └── interfaces.py                              # Public contracts and signal definitions
│       └── communication/
│           ├── __init__.py                                # Export router and communication service
│           ├── schemas.py                                 # Notification and template schemas
│           ├── service.py                                 # Jinja2 sandboxing, rendering, dispatch service
│           ├── tasks.py                                   # ARQ background worker tasks
│           └── router.py                                  # Notification and template endpoints
└── tests/
    ├── unit/
    │   ├── test_f01_admin_rbac.py                         # F01 unit & integration tests
    │   ├── test_f02_moderation.py                         # F02 moderation tests
    │   ├── test_f03_support_safeguarding.py               # F03 support & safeguarding tests
    │   ├── test_f04_communication.py                      # F04 communication & outbox tests
    │   └── test_f05_f06_audit_privacy_retention.py         # F05/F06 audit, DSR, retention tests
    └── e2e/
        └── test_group_f_e2e.py                            # Comprehensive 4-tier E2E test suite
```

---

## Disjoint File Ownership Matrix

| Milestone / Worker | Exclusive Write Ownership Files | Read-Only Files |
|---|---|---|
| **M1 Worker** (F01 Admin RBAC) | `backend/app/modules/administration/schemas.py`<br>`backend/app/modules/administration/service.py`<br>`backend/app/modules/administration/router.py`<br>`backend/app/modules/administration/__init__.py`<br>`backend/app/modules/administration/interfaces.py`<br>`backend/app/api/v1/api_router.py`<br>`backend/tests/unit/test_f01_admin_rbac.py` | `psychhub_db/models/`, `backend/app/core/`, `backend/app/modules/identity/` |
| **M2 Worker** (F02 Moderation) | `backend/app/modules/administration/moderation_service.py`<br>`backend/tests/unit/test_f02_moderation.py` | `backend/app/modules/administration/schemas.py`, `router.py`, `psychhub_db/models/` |
| **M3 Worker** (F03 Support & Safeguarding) | `backend/app/modules/administration/safeguarding_router.py`<br>`backend/app/modules/administration/safeguarding_service.py`<br>`backend/tests/unit/test_f03_support_safeguarding.py` | `backend/app/modules/administration/schemas.py`, `router.py`, `psychhub_db/models/` |
| **M4 Worker** (F04 Communications) | `backend/app/modules/communication/schemas.py`<br>`backend/app/modules/communication/service.py`<br>`backend/app/modules/communication/tasks.py`<br>`backend/app/modules/communication/router.py`<br>`backend/app/modules/communication/__init__.py`<br>`backend/tests/unit/test_f04_communication.py` | `backend/app/core/events/`, `psychhub_db/models/`, `backend/app/api/v1/api_router.py` |
| **M5 Worker** (F05 & F06 Privacy/Audit) | `backend/app/modules/administration/privacy_service.py`<br>`backend/tests/unit/test_f05_f06_audit_privacy_retention.py` | `backend/app/modules/administration/schemas.py`, `router.py`, `psychhub_db/models/` |
| **E2E Test Writer** (F07) | `backend/tests/e2e/test_group_f_e2e.py`<br>`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen1\TEST_INFRA.md`<br>`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen1\TEST_READY.md` | All backend modules, all specifications |

---

## Mandatory Regulatory & Integrity Rules (Non-Negotiable)
1. **APP-01 Gate Compliance**: Administrative and complaints actions NEVER automatically create therapist-client relationships.
2. **APP-02 Gate Compliance**: Group F CANNOT alter financial ledgers or unapproved commercial tariffs. Financial remedies are emitted as signals to Group E.
3. **APP-03 Gate Compliance**: Support and safeguarding handling respects the under-13 prohibition and 13–17 minor safeguarding restrictions.
4. **APP-04 Gate Compliance**: Session recording metadata is treated as sensitive domain; administrative actions cannot enable unauthorized recording.
5. **APP-05 Gate Compliance**: Single repository modular monolith boundaries preserved without parallel auth or duplicate message brokers.
6. **Zero Superadmin**: `super_admin` role is completely eliminated; platform operations rely on the 8 bounded operational roles.
7. **Safeguarding Air-Gap**: `platform_admin` and general support staff are strictly locked out of safeguarding cases and evidence.
8. **Absolute Retention Invariant**: Active legal and safeguarding retention holds strictly override and reject DSR erasure requests.
9. **Zero Cheating**: Hardcoded test results, facade implementations, or bypassing verification checks are strictly prohibited and result in immediate milestone failure.
