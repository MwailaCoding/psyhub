# TEST_INFRA.md — PsychHub Phase 6 Batch 2 Wave 8 (Group F) E2E Test Infrastructure

**Document Reference**: `.agents/teamwork/test_writer_f_e2e/TEST_INFRA.md`  
**Target Milestone**: Dual-Track E2E Test Suite Creation & Coverage (Group F: Administration, Safeguarding, Communications, Privacy and Platform Operations)  
**Author**: `test_writer_f_e2e` (Dedicated E2E Testing Specialist)  
**Date**: 2026-11-11  
**Status**: APPROVED & ACTIVE  

---

## 1. Test Philosophy & Engineering Principles

The Group F End-to-End (E2E) Test Suite operates as the ultimate governance and integration gatekeeper for PsychHub Phase 6 Batch 2. The platform's mission requires treating administration, clinical safeguarding, customer support, data protection (Kenya DPA 2019), and multi-channel communications with rigorous, opaque-box verification.

### Core Testing Pillars:
1. **Zero-Superadmin & Default-Deny RBAC**:
   Monolithic `super_admin` access is strictly prohibited. Every administrative action must be evaluated against the 8 discrete operational roles (`platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer`). Unauthorized attempts must fail closed with HTTP 403 or database RLS row-level zeroing.
2. **Absolute Safeguarding Air-Gap**:
   Confidential safeguarding cases and evidence are strictly air-gapped from ordinary staff and general support agents. Even `platform_admin` cannot view or query safeguarding cases. Only `safeguarding_lead` and explicitly assigned `safeguarding_officer` principals are permitted access.
3. **Statutory Retention Overrides Erasure**:
   Pursuant to Kenya Data Protection Act 2019 Section 40(3) and clinical governance rules, active legal, safeguarding, or regulatory retention holds strictly override and block data subject right (DSR) erasure requests and account destruction.
4. **Non-Destructive Governance**:
   Content moderation unpublishing (`publication_status = 'suspended'`) must preserve curriculum hierarchies (modules, lessons, resources intact). Professional practice suspension must freeze public directory listings and booking eligibility while strictly preserving the professional's personal learner/student accounts.
5. **Architectural & Financial Boundaries**:
   Group F must never create financial ledger mutations or alternative payment authorities (APP-02 compliance). Financial remedies must emit signals to Group E. No therapist-client relationships may be silently generated (APP-01 compliance). No unapproved clinical recording may be enabled (APP-04 compliance).
6. **Defense-in-Depth 4-Tier Verification**:
   Testing progresses hierarchically from isolated feature validation (Tier 1), boundary & security resistance (Tier 2), pairwise cross-feature dynamics (Tier 3), to realistic end-to-end operational user journeys (Tier 4).

---

## 2. Comprehensive Feature Inventory (40 Features)

Mapped directly from `PROJECT.md`, `16_Test_Scenarios_and_Acceptance_Criteria.md`, `14_Authorization_Matrix.md`, and `12_API_and_Event_Contract_Catalogue.md`:

| # | Feature Identifier | Domain | Milestone | Description | Coverage Tier |
|---|--------------------|--------|-----------|-------------|---------------|
| 1 | Superadmin Deprecation & Least Privilege | Admin / RBAC | M1 | Complete removal of monolithic `super_admin` in favor of 8 bounded operational roles | Tier 1, 2 |
| 2 | Eight Operational Role Definitions | Admin / RBAC | M1 | Formal registration and validation of the 8 canonical operational role slugs | Tier 1 |
| 3 | Server-Side Default-Deny RBAC | Admin / RBAC | M1 | Default-deny route guards, role and permission checks on all administrative endpoints | Tier 1, 2 |
| 4 | Staff Lifecycle Management | Staff Admin | M1 | Staff onboarding, status transitions (`active`, `suspended`, `deactivated`), and status history | Tier 1, 4 |
| 5 | Immediate Session Revocation | Auth / Identity | M1 | Instant invalidation of active sessions in `auth_sessions` upon staff suspension/deactivation | Tier 1, 3, 4 |
| 6 | Anti-Self-Elevation & Duty Separation | Security / RBAC | M1 | Prohibiting self-role assignment, self-unlocking, and unauthorized elevation to safeguarding | Tier 1, 2 |
| 7 | Brute-Force Lockout Management | Security / Admin | M1 | Account lockout at $\ge 5$ consecutive failures; administrative unlock resetting counter and lock | Tier 1, 2, 4 |
| 8 | Platform Configuration Settings | Platform Ops | M1 | Managing `platform_settings` with sensitivity flags, type validation, and audit tracking | Tier 1, 2 |
| 9 | System Announcements Engine | Platform Ops | M1 | Creating, updating, and audience-targeting announcements (`all`, `professionals`, `clients`, `staff`) | Tier 1, 2 |
| 10 | Administrative Actions Log | Audit / Admin | M1 | Immutable record of all administrative configuration and staff lifecycle changes | Tier 1, 3 |
| 11 | Content Moderation Queues | Moderation | M2 | Triaging flagged content across 4 entity types (`programme`, `lesson`, `resource`, `profile`) | Tier 1, 4 |
| 12 | Moderation Assignment & Review | Moderation | M2 | Moderator case claiming, review notes, reason codes, and attributable review timestamps | Tier 1, 4 |
| 13 | Non-Destructive Programme Suspension | Moderation | M2 | Unpublishing programmes (`publication_status = 'suspended'`) while preserving curriculum hierarchy | Tier 1, 3, 4 |
| 14 | Professional Practice Suspension Decoupling | Moderation | M2 | Freezing directory listings and bookings while strictly preserving user student/client accounts | Tier 1, 3, 4 |
| 15 | Non-Clinical & Non-Financial Guardrails | Governance | M2 | Prohibiting clinical diagnosis modification and direct financial ledger tampering | Tier 1, 2 |
| 16 | Support Ticket Lifecycle & SLAs | Support Ops | M3 | Ticket intake, collision-resistant reference generation (`TICK-YYYYMMDD-XXXX`), priority SLAs | Tier 1, 2, 4 |
| 17 | Support Ticket Assignment & Status | Support Ops | M3 | Routing tickets to agents, tracking status transitions (`open`, `in_progress`, `awaiting_user`, `resolved`, `closed`) | Tier 1, 4 |
| 18 | Internal Staff Notes Isolation | Support Ops | M3 | `is_internal_note = True` messages restricted to staff, completely hidden from clients/professionals | Tier 1, 2, 3 |
| 19 | Complaints Intake & Investigation | Complaints | M3 | Formal grievance filing between users, categorization, and review logging | Tier 1, 4 |
| 20 | Disciplinary Sanctions & Remedies | Complaints | M3 | Warning letters, practice suspension referrals, and financial refund recommendations (Group E) | Tier 1, 3 |
| 21 | Isolated Safeguarding Case Boundary | Safeguarding | M3 | Air-gapped `/api/v1/safeguarding/` router accessible exclusively to `safeguarding_lead` & `safeguarding_officer` | Tier 1, 2, 4 |
| 22 | Safeguarding RLS & Lead Oversight | Safeguarding | M3 | Global visibility for `safeguarding_lead`; case-assigned visibility for `safeguarding_officer`; 0 rows for admin/support | Tier 1, 2, 3 |
| 23 | Private Evidence Metadata & R2 Storage | Safeguarding | M3 | Evidence metadata recording with SHA-256 hashes, short-lived presigned URLs, and private bucket isolation | Tier 1, 4 |
| 24 | Blind Escalation Protocol | Safeguarding | M3 | Transferring support ticket to safeguarding, redacting ticket notes, placing legal hold, withholding case ID from agent | Tier 1, 3, 4 |
| 25 | Immutable Safeguarding Event Timeline | Safeguarding | M3 | Chronological event logging with tamper prevention, crisis interventions, and statutory reporting (Childline 116/Police) | Tier 1, 4 |
| 26 | Event-Driven Notification Ingestion | Comms | M4 | Consuming domain events via Group A transactional outbox without introducing duplicate queues | Tier 1, 3 |
| 27 | 21-Event Production Catalogue | Comms | M4 | Complete template catalogue covering Security, Clinical, Financial, Admin, Operational, Marketing events | Tier 1 |
| 28 | Hardened Jinja2 Sandboxing | Comms | M4 | Safe template compilation preventing private attribute access, code execution, and enforcing strict variables | Tier 1, 2 |
| 29 | Multi-Channel Delivery State Machine | Comms | M4 | Delivery tracking across `in_app`, `email`, `sms`, `push` (`pending`, `sent`, `delivered`, `failed`, `bounced`) | Tier 1, 4 |
| 30 | Exponential Backoff with Jitter | Comms | M4 | Retry scheduling: $\text{Delay} = \min(1800, T_{\text{base}} \times 2^a + \text{Uniform}(0, 5.0))$ and DLQ routing | Tier 1, 2 |
| 31 | Strict Notification Data Minimization | Comms | M4 | Excluding diagnostic labels, clinical narratives, safeguarding details, and payment secrets from payloads | Tier 1, 2 |
| 32 | Universal Audit Event Ingestion | Audit | M5 | Standardized logging of high-impact events with actor, role, action, resource, outcome, and metadata | Tier 1, 3 |
| 33 | Cryptographic Audit Forward Integrity | Audit | M5 | Forward SHA-256 hash chaining encapsulated in `metadata_json._integrity` for tamper detection | Tier 1, 2 |
| 34 | Synchronous Sensitive-Access Logging | Privacy / Audit | M5 | "No Unlogged Read" invariant on safeguarding, intake, recording, credential data requiring >=10 char reason | Tier 1, 2, 4 |
| 35 | Sensitive Access Token Stripping | Privacy / Audit | M5 | Removing HMAC signatures and presigned URL parameters before logging sensitive access events | Tier 1, 2 |
| 36 | Privacy Notice Versioning & Consent | Privacy | M5 | Publishing active privacy notices and tracking user acknowledgements across version updates | Tier 1, 4 |
| 37 | 30-Day Statutory DSR Lifecycle | Privacy | M5 | Managing `access`, `erasure`, `rectification`, `restriction`, `portability` requests with 30-day countdown | Tier 1, 4 |
| 38 | Lawful Account Erasure & Pseudonymization | Privacy | M5 | Anonymizing user identity, scrubbing profiles, revoking sessions, while preserving statutory financial/clinical records | Tier 1, 3, 4 |
| 39 | Legal & Retention Hold Governance | Privacy / Holds | M5 | Applying `legal_hold`, `safeguarding_hold`, `regulatory_hold` on user entities; justification-backed release | Tier 1, 2, 3 |
| 40 | Absolute Retention Invariant | Privacy / Holds | M5 | Active retention holds strictly override and block DSR erasure requests and user deactivations | Tier 1, 3, 4 |

---

## 3. Test Architecture & Harness Layout

### 3.1 Database & Fixture Layer
- **Runner**: `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe`
- **Execution Isolation**: Session-level PostgreSQL connection pool with transaction-level savepoint rollbacks (`test_engine`, `db_session`).
- **PostgreSQL RLS Simulation**: Context variable scoping via `set_transaction_rls_context(session=db, user_id=principal.id, role=principal.primary_role)` with dialect compatibility for SQLite fallback.
- **Factory Fixtures**:
  - `e2e_user_factory`: Self-registering, verifying, and logging in user principals via public auth endpoints.
  - Role-specific authenticated test fixtures: `platform_admin_client`, `compliance_officer_client`, `credential_verifier_client`, `content_moderator_client`, `support_agent_client`, `complaints_officer_client`, `safeguarding_lead_client`, `safeguarding_officer_client`, `client_user_client`, `professional_user_client`.

### 3.2 Opaque-Box Test Harness
- Mounts FastAPI application instance via `create_app()`.
- Wires all Group F domain services, repositories, and routers under `/api/v1/admin`, `/api/v1/support`, `/api/v1/safeguarding`, `/api/v1/compliance`, `/api/v1/notifications`, and `/api/v1/privacy`.
- Dependency overrides provide exact transactional session scoping for the active test client.

---

## 4. Tier Coverage Goals & Criteria

### Tier 1: Isolated Feature Coverage (Happy Paths)
- **Target**: 100% of the 40 features verified in single-feature happy paths.
- **Pass Criteria**: Standard valid inputs yield expected outputs (HTTP 200/201, expected database state mutations, valid audit records, correct state machine transitions).

### Tier 2: Boundary & Corner Cases (Negative & Security Bounds)
- **Target**: Rigorous edge conditions and adversary models across all domains.
- **Pass Criteria**:
  - String limits (e.g. access reason <10 chars fails with HTTP 422/400).
  - Empty/zero inputs and invalid UUIDs rejected cleanly.
  - Check constraint validation (invalid risk levels, illegal status transitions, unapproved channels).
  - Anti-self-elevation prevention (support agent attempting self-role assignment fails 403).
  - Lockout barrier (login blocked after 5 failures).
  - Mandatory notifications non-opt-out (unsubscribing from statutory security alerts fails 400).
  - Hardened Jinja2 sandbox rejects forbidden template constructs (`__class__`, `__mro__`, `attr`, `lipsum`).

### Tier 3: Cross-Feature Combinations (Pairwise & System Interactions)
- **Target**: Multi-domain state propagation and side-effects.
- **Pass Criteria**:
  - Staff Suspension $\rightarrow$ Immediate Session Revocation across `auth_sessions`.
  - Professional Practice Suspension $\rightarrow$ Public Directory Delisting while preserving student accounts.
  - Programme Moderation Suspension $\rightarrow$ Programme Unpublishing while preserving child modules and lessons.
  - Support Ticket Blind Escalation $\rightarrow$ Ticket Sanitization (`[REDACTED]`) $\rightarrow$ Safeguarding Case Generation $\rightarrow$ Non-Safeguarding RLS Lockout $\rightarrow$ Automatic Safeguarding Retention Hold.
  - Active Retention Hold $\rightarrow$ DSR Erasure Request Block & Rejection (`LEGAL_HOLD_ACTIVE`).
  - Disciplinary Complaint Remedy $\rightarrow$ Financial Refund Signal emitted without altering ledger balance.

### Tier 4: Real-World Application Scenarios (End-to-End User Journeys)
- **Target**: Complete end-to-end multi-step operational workflows.
- **Pass Criteria**:
  - **Journey 1: Staff Onboarding, Multi-Role Governance & Immediate Suspension**:
    Recruit staff $\rightarrow$ assign `compliance_officer` role $\rightarrow$ perform audit inspection $\rightarrow$ detect anomaly $\rightarrow$ suspend staff member $\rightarrow$ assert all active sessions instantly revoked $\rightarrow$ assert blocked from all subsequent actions.
  - **Journey 2: Programme Moderation Takedown with Curriculum Preservation**:
    Creator publishes programme with modules and lessons $\rightarrow$ user flags programme for clinical violation $\rightarrow$ moderator claims queue case $\rightarrow$ reviews lesson content $\rightarrow$ executes takedown $\rightarrow$ assert programme suspended, modules and lessons preserved, enrolled learners maintain access.
  - **Journey 3: Crisis Support Ticket Blind Escalation & Safeguarding Case Lifecyle**:
    Client files urgent distress ticket $\rightarrow$ support agent triages $\rightarrow$ invokes blind escalation protocol $\rightarrow$ ticket redacted and closed to support $\rightarrow$ safeguarding lead accesses confidential case $\rightarrow$ assigns safeguarding officer $\rightarrow$ officer logs crisis intervention event $\rightarrow$ attaches private evidence with SHA-256 $\rightarrow$ reports to statutory authority (Childline 116) $\rightarrow$ places safeguarding hold.
  - **Journey 4: DSR Right to Erasure Lifecycle with Legal Hold Conflict Resolution**:
    Client submits DSR erasure request $\rightarrow$ system calculates 30-day statutory deadline $\rightarrow$ compliance officer verifies identity $\rightarrow$ discovers active legal hold $\rightarrow$ rejects erasure with statutory citation $\rightarrow$ legal dispute concludes $\rightarrow$ officer releases hold with documented reason $\rightarrow$ client resubmits erasure $\rightarrow$ system pseudonymizes profile, revokes credentials, and preserves statutory records.

---

## 5. Test Execution Commands

To execute the complete Group F test suite locally:

```powershell
# 1. Full Group F E2E Test Suite Execution
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -v

# 2. Tier-specific executions
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -k "TestTier1" -v
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -k "TestTier2" -v
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -k "TestTier3" -v
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -k "TestTier4" -v
```
