# PsychHub Workstream BE-WS14: Group A–F Inter-Workstream Test Dependency Register

**Document Reference:** `PSYCHHUB-QA-WS14-13-GROUP-A-F-DEPENDENCY-REGISTER`  
**Classification:** Quality Assurance Architecture & Cross-Group Integration Register  
**Author:** Agent G07 — Independent Acceptance Reviewer & Governance Specialist  
**Governing Document:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
**Target Program:** PsychHub Phase 6 Backend Engineering — Workstream BE-WS14 (QA & Acceptance Architecture)  
**Status:** Approved Engineering Register  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Purpose

In a modular monolith architecture composed of six collaborative engineering workstreams (Groups A through F), integration defects arise predominantly at the operational seams between modules. A failure in Group A's database session management breaks Row-Level Security across Groups D and F; an unhandled state in Group E's payment processing permanently blocks Group C's educational enrolments and Group D's clinical consultations; and an omission in Group B's identity token claims prevents Group F from attributing administrative audit events.

This **Inter-Workstream Test Dependency Register** maps every architectural, contract, and test dependency across Groups A through F. It specifies:
1. **The Component Topology & Inter-Workstream Interaction Flow**.
2. **Exhaustive Dependency Specifications** covering contracts, artifacts, mock statuses, live prerequisites, and failure impacts.
3. **Circular Dependency Analysis & Resolution Protocols**.
4. **Independent Verification Commands** for each dependency boundary.

---

## 2. Cross-Workstream Interaction Topology

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        PSYCHHUB CROSS-WORKSTREAM TOPOLOGY                              │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                     GROUP A                                            │
│                 Foundation, Shared Contracts (C1-C8), Storage, DB Pool                 │
└────────────┬────────────────────────────┬─────────────────────────────┬────────────────┘
             │                            │                             │
             ▼                            ▼                             ▼
   ┌───────────────────┐        ┌───────────────────┐        ┌────────────────────┐
   │      GROUP B      │        │      GROUP D      │        │      GROUP F       │
   │  Identity, Auth,  │───────>│  Engagements,     │<──────>│  Admin, Ops,       │
   │  RBAC, Profiles   │        │  Bookings, Jitsi  │        │  Safeguarding, RLS │
   └─────────┬─────────┘        └─────────┬─────────┘        └──────────┬─────────┘
             │                            │                             │
             ▼                            ▼                             │
   ┌───────────────────┐        ┌───────────────────┐                   │
   │      GROUP C      │───────>│      GROUP E      │<──────────────────┘
   │  Marketplace &    │        │  Payments, M-Pesa,│
   │  Learning Modules │        │  Ledger & Payouts │
   └───────────────────┘        └───────────────────┘
```

---

## 3. Comprehensive Inter-Workstream Dependency Register

The following register catalogues all 32 critical dependencies governing Phase 6 backend acceptance:

| Dependency ID | Workstream / Domain | Component / Interface | Upstream Provider | Consumer Groups | Required Artifacts / Models | Mock Status (Wave 1) | Live Verification Prerequisites | Impact of Unavailability / Failure Mode |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|
| **DEP-A01** | Foundation | Database Session & Transaction Context (`contracts.database.session.v1`) | Group A | B, C, D, E, F | `get_db()`, `get_rls_db()`, `transaction_context()` | Real PostgreSQL Required | Live PostgreSQL 15+ with `psychhub-db>=0.1.0` installed | Complete persistence failure; all API routes fail with 500. RLS context omitted. |
| **DEP-A02** | Foundation | Authenticated Principal Dependency (`contracts.auth.principal.v1`) | Group A | B, C, D, E, F | `AuthenticatedPrincipal`, `require_roles()`, `require_permissions()` | In-Memory Mock Principal available for unit tests | Valid JWT signing keys (ES256/HS256) | Security guards fail; all authenticated endpoints fail with 401 or allow unauthorized access. |
| **DEP-A03** | Foundation | Response & Error Conventions (`contracts.api.response_conventions.v1`) | Group A | B, C, D, E, F | `StandardResponse[T]`, `OffsetPaginatedResponse[T]`, `ErrorResponse` | Schema Validator | FastAPI application factory mounted | Response serialization fails; frontend receives unparsed payloads or non-standard errors. |
| **DEP-A04** | Foundation | Cloudflare R2 Storage Provider (`contracts.storage.provider.v1`) | Group A | B, C, D, F | `StorageProviderProtocol`, presigned URL generators | Local S3 / Moto Mock | Valid Cloudflare R2 credentials & bucket configuration | File uploads (credentials, safeguarding evidence, recordings) completely blocked. |
| **DEP-A05** | Foundation | Audit Event Envelope (`contracts.events.audit.v1`) | Group A | B, C, D, E, F | `AuditEventEnvelope`, `SensitiveAccessEventEnvelope`, `audit_events` | In-Memory Event Sink | Live PostgreSQL with trigger `trg_audit_events_immutability` | Non-compliance with statutory audit laws; administrative mutations unrecorded. |
| **DEP-A06** | Foundation | Domain Event Bus & Outbox (`contracts.events.domain.v1`) | Group A | C, D, E, F | `DomainEventEnvelope[T]`, `outbox_events`, `publish_transactional` | Direct synchronous bus mock | PostgreSQL outbox table + Redis ARQ worker polling daemon | Asynchronous workflows (booking settlement, notifications) fail to trigger. |
| **DEP-A07** | Foundation | Background Job Interface (`contracts.jobs.background.v1`) | Group A | C, D, E, F | `BackgroundJobServiceProtocol`, `JobSubmission`, ARQ client | Async mock worker | Redis 7+ instance running | Background jobs (email dispatch, slot expiration, dunning retries) halt. |
| **DEP-A08** | Foundation | Configuration Provider (`contracts.config.access.v1`) | Group A | B, C, D, E, F | `AppSettings`, `get_settings()` | Default test settings container | Valid `.env.test` environment variable matrix | Application fails fast during startup with `ValidationError`. |
| **DEP-A09** | Foundation | Security Middleware Pipeline | Group A | B, C, D, E, F | `SecurityHeadersMiddleware`, `CorrelationIdMiddleware`, `RateLimiter` | Passthrough middleware | Redis running for rate-limiter tests | Security defense headers missing; DDoS/brute-force attacks unmitigated. |
| **DEP-A10** | Foundation | Database Connection Pool Sanitization | Group A | B, C, D, E, F | SQLAlchemy `QueuePool` checkin listener executing `RESET ALL` | Real Engine Required | Live PostgreSQL instance | Connection pool poisoning; GUC context leaked across subsequent user requests. |
| **DEP-B01** | Identity & Access | User Account & Verification State | Group B | C, D, E, F | `User`, `UserProfile`, `email_verifications` | Seeded fixture users | Alembic migration `031e6e8c762e` executed | Inability to resolve user identities, verify emails, or track account statuses. |
| **DEP-B02** | Identity & Access | RBAC Role Assignment & Guards | Group B | C, D, E, F | `Role`, `UserRole`, `account_status_history` | Seeded role permissions | Alembic seed data for canonical 8 roles | Vertical privilege escalation; admin routes inaccessible or open to clients. |
| **DEP-B03** | Identity & Access | Server Session Lifecycle & Blacklist | Group B | C, D, E, F | `AuthSession`, Redis token revocation blacklist | Local Redis instance | Redis running with `blacklist:<jti>` prefix | Compromised tokens cannot be revoked upon logout or account suspension. |
| **DEP-B04** | Identity & Access | Professional Credential Ingestion | Group B | F | `ProfessionalApplication`, `ProfessionalCredential`, `CredentialDocument` | Mock R2 presigned URLs | Cloudflare R2 bucket + RLS on `credential_documents` | Professional onboarding blocked; regulatory licensing verification halted. |
| **DEP-B05** | Identity & Access | Professional Authorization Lifecycle | Group B | C, D | `ProfessionalAuthorization`, status expiry daemon | Seeded active authorizations | Live PostgreSQL with valid authorization rows | Unverified practitioners could publish profiles; expired licenses remain active. |
| **DEP-B06** | Identity & Access | Professional Profile & Service Catalogue | Group B | D | `ProfessionalProfile`, `ProfessionalService` | Seeded practitioner fixtures | Active practice authorization linked | Clients cannot discover therapists or select consultation services for booking. |
| **DEP-C01** | Marketplace | Educational Programme Hierarchy | Group C | E, F | `Programme`, `Module`, `Lesson`, `ResourceAttachment` | Seeded course fixtures | Alembic schema executed with contiguous order constraints | Learner curriculum unavailable; checkout cannot resolve course details. |
| **DEP-C02** | Marketplace | Programme Pricing & Versioning | Group C | E | `PriceHistory`, `PublicationHistory` | Course pricing fixtures | Valid numerical price snapshot in KES | Pricing calculation fails during checkout obligation creation. |
| **DEP-C03** | Marketplace | Learner Enrolment State Machine | Group C | E | `Enrolment`, `ProgrammeProgress`, `enrolment_type` | Enrolment test harness | Domain event `payment.fulfilled` from Group E | Learners unable to access paid courses post-settlement. |
| **DEP-C04** | Marketplace | Curriculum-Preserving Takedown | Group C | F | `moderation_cases`, `programmes.publication_status` | Mock moderation trigger | Operational admin moderation service | Course suspensions delete underlying lessons, causing learner data loss. |
| **DEP-D01** | Engagements | Slot Reservation & GiST Exclusion | Group D | E | `SlotReservation`, `ex_slot_reservations_no_overlap` | Real PostgreSQL Required | Live PostgreSQL 15+ with `btree_gist` extension | Double-booking occurs under concurrent requests; scheduling corrupts. |
| **DEP-D02** | Engagements | Appointment Booking & Price Snapshot | Group D | E | `Booking`, `price_snapshot`, `slot_reservation_id` | Booking test fixtures | Confirmed reservation hold within 15-minute window | Bookings created with mutable prices or unconfirmed reservations. |
| **DEP-D03** | Engagements | Clinical Intake & RLS Protection | Group D | F | `IntakeForm`, `IntakeSubmission`, `IntakeResponse` | Real PostgreSQL Required | Live PostgreSQL with RLS policy `p_intake_responses_access` | Psychotherapy disclosures exposed to unauthorized staff (BOLA breach). |
| **DEP-D04** | Engagements | Dual-Party Recording Consent & Trigger | Group D | A | `RecordingConsent`, `recordings`, `trg_check_recording_consent` | Real PostgreSQL Required | Live PostgreSQL with consent validation trigger | Illegal recording of clinical sessions without participant consent. |
| **DEP-D05** | Engagements | Jitsi Consultation Room Token | Group D | B | `VideoMeeting`, `MeetingParticipant`, Jitsi JWT Secret | Mock Jitsi server | Valid cryptographic Jitsi app secret | Therapists and clients unable to enter secure telehealth video rooms. |
| **DEP-E01** | Finance | Financial Obligation & 15m Booking TTL | Group E | C, D | `FinancialObligation`, `obligation_type`, `due_date` | Obligation generator | Live PostgreSQL instance | Unpaid liabilities untracked; expired reservations remain locked. |
| **DEP-E02** | Finance | Daraja M-Pesa STK Push Ingress | Group E | C, D | `ProviderEvent`, Safaricom CIDR whitelist | Mock Safaricom Daraja Server | HTTPS webhook ingress URL with trusted CIDR filtering | Clients unable to pay via mobile money; checkout fails. |
| **DEP-E03** | Finance | 4-Tier Defensive Idempotency Strategy | Group E | C, D | `uq_provider_events_idempotency_key`, row locks | Concurrency replay suite | Live PostgreSQL with unique constraint | Duplicate Safaricom callbacks double-credit user or duplicate earnings. |
| **DEP-E04** | Finance | Payment Allocation & Fulfilment Signal | Group E | C, D | `PaymentAllocation`, domain event `payment.fulfilled` | Event subscriber harness | Transactional outbox polling daemon | Bookings remain unconfirmed and enrolments locked despite paid funds. |
| **DEP-E05** | Finance | Commission Calculation & Net Earning | Group E | F | `CommissionRule`, `ProfessionalEarning`, `ck_earning_net_calculation` | Financial test matrix | Check constraint verified on PostgreSQL | Incorrect therapist revenue calculation; platform commission distorted. |
| **DEP-E06** | Finance | Double-Entry General Ledger Balance | Group E | F | `LedgerAccount`, `LedgerTransaction`, `LedgerEntry` | Real PostgreSQL Required | Triggers `trg_ledger_transaction_balance` and `trg_ledger_entry_immutable` | Unbalanced books; accounting reconciliation fails; financial audit breach. |
| **DEP-E07** | Finance | Payout Processing & Maker-Checker | Group E | F | `Payout`, `PayoutItem`, `ck_payout_minimum_amount` | Mock M-Pesa B2C | Segregation of duties: distinct Maker & Checker user accounts | Fraudulent or unapproved treasury disbursements; duplicate payouts. |
| **DEP-F01** | Operations | Administrative Staff RBAC & Session Kill | Group F | B | `administrative_actions`, `auth_sessions.is_revoked` | RBAC test harness | Canonical 8 administrative roles seeded | Compromised staff accounts cannot be immediately suspended or revoked. |
| **DEP-F02** | Operations | Operational Notification Catalogue (21) | Group F | B, C, D, E | `Notification`, `NotificationDelivery`, Jinja2 templates | In-Memory Mailer / SMS transport | ARQ background queue running | Users do not receive password reset codes, booking alerts, or receipts. |
| **DEP-F03** | Operations | Air-Gapped Safeguarding Case Isolation | Group F | D | `SafeguardingCase`, `SafeguardingEvidence`, RLS | Real PostgreSQL Required | Live PostgreSQL with RLS policy `p_safeguarding_cases_access` | Confidential crisis reports exposed to general support or administrators. |
| **DEP-F04** | Operations | Blind Escalation Protocol | Group F | D | `/api/v1/support/tickets/{id}/escalate-to-safeguarding` | Ticket escalation fixture | Support and Safeguarding modules loaded | Staff retain visibility into cases after escalation, violating air-gap. |
| **DEP-F05** | Operations | SHA-256 Audit Event Hash Chaining | Group F | A | `audit_events`, `metadata_json._integrity` | Hash verification suite | Live PostgreSQL with trigger `trg_audit_events_immutability` | Tampered audit logs go undetected during forensic security reviews. |
| **DEP-F06** | Operations | Sensitive Access Logging & Redaction | Group F | D, B | `sensitive_access_events`, `access_reason` | Sensitive route tester | Table `sensitive_access_events` provisioned | Access to clinical records unlogged; PII printed to console logs. |
| **DEP-F07** | Operations | Privacy Notice Versioning & Gate | Group F | B | `PrivacyNoticeVersion`, `PrivacyAcknowledgement` | Auth middleware gate | Seeded active privacy notice | Clients access services without legal consent under Kenya DPA 2019. |
| **DEP-F08** | Operations | Statutory Legal Hold Override on DSR | Group F | B, D, E | `DataRetentionHold`, `DataSubjectRequest` | DSR test matrix | Check constraint on hold types + active hold evaluation logic | Unlawful erasure of clinical or financial records under active legal dispute. |

---

## 4. Circular Dependency Analysis & Resolution Protocol

Cross-module circular dependencies introduce architectural deadlocks and race conditions. During specification mining, three potential circular paths were identified and resolved:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    CIRCULAR DEPENDENCY MITIGATION ARCHITECTURE                  │
├─────────────────────────────────────────────────────────────────────────────────┤
│ 1. BOOKINGS (D) <---> PAYMENTS (E)                                              │
│    • Hazard: Booking requires Payment confirmation; Payment requires Booking ID.│
│    • Resolution: Decoupled via GROUP E Financial Obligations. Group D creates   │
│      an unpaid obligation with a 15-minute TTL. Payment satisfies the obligation│
│      and emits an asynchronous domain event `payment.fulfilled`. Booking never  │
│      directly invokes Payment tables.                                           │
├─────────────────────────────────────────────────────────────────────────────────┤
│ 2. INTAKE (D) <---> RELATIONSHIPS (D) <---> SAFEGUARDING (F)                    │
│    • Hazard: Safeguarding case created from Intake; Intake queries Safeguarding.│
│    • Resolution: One-Way Blind Escalation. Group D submits an incident payload  │
│      to Group F. Group F creates the case. Group D receives only a boolean      │
│      acknowledgment with ZERO return foreign key or case reference.             │
├─────────────────────────────────────────────────────────────────────────────────┤
│ 3. ENROLMENTS (C) <---> COMMISSIONS (E) <---> LEDGER (E)                        │
│    • Hazard: Enrolment triggers Commission; Commission checks Enrolment status. │
│    • Resolution: Event-Driven Transactional Outbox. Settlement inserts an outbox│
│      event. The background worker evaluates commission rules and posts ledger   │
│      journals in a discrete transaction.                                        │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Dependency Verification Automation & Test Commands

Every workstream lead must run the following automated test suites to independently verify dependency boundaries before requesting Gate G5 signoff:

```bash
# 1. Verify Group A Shared Contracts & Database Session
pytest backend/tests/test_shared_contracts.py -v
pytest database/tests/security/test_rls_isolation.py -v

# 2. Verify Group B Identity, Auth Guards & Session Revocation
pytest backend/tests/test_auth_guards.py -v
pytest backend/tests/test_session_revocation.py -v

# 3. Verify Group C Educational Curricula & Progress State Machines
pytest backend/tests/test_programme_curriculum.py -v
pytest database/tests/e2e/test_workflow_04_programme_enrolment.py -v

# 4. Verify Group D GiST Concurrency & Clinical Intake RLS
pytest database/tests/concurrency/test_booking_concurrency.py -v
pytest database/tests/security/test_intake_isolation.py -v

# 5. Verify Group E M-Pesa Idempotency & General Ledger Invariants
pytest database/tests/payments/test_mpesa_integration.py -v
pytest database/tests/finance/test_ledger_invariants.py -v

# 6. Verify Group F Safeguarding Air-Gap, Audit Chaining & Legal Holds
pytest database/tests/security/test_safeguarding_isolation.py -v
pytest database/tests/audit/test_hash_chain.py -v
pytest backend/tests/test_legal_hold_dsr.py -v
```
