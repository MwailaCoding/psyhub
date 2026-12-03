# PsychHub Phase 6 Wave 1 — Group D Consolidated Specification Package
## Therapist–Client Engagement, Availability & Scheduling, Live Video & Recording

**Domain Group:** Group D  
**Governing Workstreams:** BE-WS07, BE-WS08, BE-WS09  
**Target Quality Gate:** Gate G1 (Wave 1 Architectural Ratification)  
**Chief Foundation Architect:** Agent 00  
**Package Lead / Domain Architect:** Agent D00  
**Status:** COMPLETE & IMPLEMENTATION-READY SPECIFICATION PACKAGE  

---

## 1. Executive Summary & Domain Scope

The **Group D Integrated Engineering Specification Package** establishes the architectural foundation, relational schemas, state machines, API contracts, security policies, concurrency test harnesses, and failure recovery runbooks for three mission-critical clinical telehealth domains in PsychHub:

1. **BE-WS07: Therapist–Client Engagement**
   - Governing the clinical and legal relationship between clients and licensed mental health practitioners.
   - 5-state relationship machine (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`).
   - Dynamic clinical intake questionnaire engine with immutable submission locking.
   - Versioned informed consent tracking (differentiating general clinical consent from telehealth consent).
   - Collaborative treatment objectives co-viewing and high-level administrative session summaries.
   - Formal evaluation and deferral of the unfinalized relationship-creation trigger (`DEC-D-01`).
2. **BE-WS08: Availability, Booking & Scheduling**
   - Unified booking engine managing both instant direct bookings and professional-negotiated booking requests.
   - Practitioner weekly working hours, recurring schedules, and buffer intervals.
   - Temporal double-booking prevention physically enforced by the PostgreSQL `btree_gist` exclusion constraint (`ex_slot_reservations_no_overlap`).
   - 15-minute temporary slot reservation engine with dual-tier TTL expiration (background sweeper + lazy evaluation).
   - Tripartite lifecycle decoupling: **Booking $\neq$ Payment $\neq$ Session**.
3. **BE-WS09: Live Telehealth, Jitsi Meet & Recording**
   - 6-state clinical consultation lifecycle (`scheduled`, `waiting_room`, `active`, `completed`, `failed`, `cancelled`).
   - Cryptographically random room naming and role-gated WebRTC JWT provisioning (`moderator` vs `participant`).
   - Disabled-by-default recording with a 4-tier informed consent hierarchy (participate, record, access, download) and mandatory dual affirmative grant.
   - Database-level trigger enforcement via `trg_check_recording_consent` blocking unauthorized recording creation.
   - Headless containerized Jibri recording orchestration with presigned streaming to Cloudflare R2 private bucket (`psychhub-production-media`).
   - Zero video binaries in PostgreSQL.
   - **The Completed Session Validity Invariant**: A clinical session that completes is 100% valid regardless of whether Jibri recording fails, crashes, or encounters upload errors.

---

## 2. Master Deliverable Navigation Index

The Group D specification suite consists of 17 exhaustive, production-grade engineering deliverables and an independent QA audit report, organized below:

| # | Deliverable File Name | Type | Primary Workstream | Description |
| :---: | :--- | :--- | :--- | :--- |
| **01** | [`be_ws07_therapist_client_engagement_spec.md`](./be_ws07_therapist_client_engagement_spec.md) | Spec | BE-WS07 | Detailed engineering specification for clinical engagement, dynamic intake, versioned consent, and objectives. |
| **02** | [`be_ws08_availability_booking_scheduling_spec.md`](./be_ws08_availability_booking_scheduling_spec.md) | Spec | BE-WS08 | Detailed engineering specification for availability schedules, slot reservations, GiST exclusion, and unified booking. |
| **03** | [`be_ws09_live_sessions_jitsi_recording_spec.md`](./be_ws09_live_sessions_jitsi_recording_spec.md) | Spec | BE-WS09 | Detailed engineering specification for Jitsi Meet, role JWTs, dual consent, headless Jibri, R2 storage, and fault tolerance. |
| **04** | [`therapist_client_relationship_lifecycle_diagram.md`](./therapist_client_relationship_lifecycle_diagram.md) | Diagram | BE-WS07 | Mermaid.js 5-state relationship machine and 4 sequence diagrams (DEC-D-01 creation triggers, intake flow, pause/resume, closure). |
| **05** | [`intake_and_consent_architecture.md`](./intake_and_consent_architecture.md) | Arch Spec | BE-WS07 | Dynamic intake JSONSchema engine, versioned consent records, immutable submission locking, and sensitive access auditing. |
| **06** | [`booking_lifecycle_diagram.md`](./booking_lifecycle_diagram.md) | Diagram | BE-WS08 | Mermaid.js booking state machine, slot reservation lifecycle, and 3 sequence diagrams (direct booking, negotiation, late payment race). |
| **07** | [`availability_and_slot_reservation_architecture.md`](./availability_and_slot_reservation_architecture.md) | Arch Spec | BE-WS08 | Working hours interval math, GiST temporal algebra, dual-tier 15m expiration sweeps, and RFC 7807 409 conflict handling. |
| **08** | [`jitsi_meeting_lifecycle_diagram.md`](./jitsi_meeting_lifecycle_diagram.md) | Diagram | BE-WS09 | Mermaid.js session state machine, JWT provisioning sequence, waiting room protocol, and 10m WebRTC dropout grace window. |
| **09** | [`jibri_recording_lifecycle_diagram.md`](./jibri_recording_lifecycle_diagram.md) | Diagram | BE-WS09 | Mermaid.js Jibri orchestration state machine, dual consent affirmative sequence, trigger rejection flow, and crash watchdog. |
| **10** | [`r2_recording_storage_contract.md`](./r2_recording_storage_contract.md) | Contract | BE-WS09 / Group A | Cloudflare R2 S3-compatible presigned PUT/GET contract, zero-binary database invariant, and automated lifecycle purge hooks. |
| **11** | [`api_endpoint_catalogue.md`](./api_endpoint_catalogue.md) | API Spec | All Workstreams | Exhaustive OpenAPI 3.1 endpoint catalogue across WS07, WS08, and WS09 with complete request/response schemas and RFC 7807 errors. |
| **12** | [`database_entity_mapping_phase5.md`](./database_entity_mapping_phase5.md) | DB Spec | All Workstreams | Relational mapping of 14 Group D entities to Phase 5 schema (`031e6e8c762e_initial_schema.py`), indexes, constraints, and triggers. |
| **13** | [`authorization_and_privacy_matrix.md`](./authorization_and_privacy_matrix.md) | Security | All Workstreams | Fine-grained RBAC/ABAC matrix, Row-Level Security (RLS) policies, HIPAA/KDPA compliance boundaries, and audit logging. |
| **14** | [`concurrency_and_idempotency_test_scenarios.md`](./concurrency_and_idempotency_test_scenarios.md) | QA / Test | All Workstreams | 5 rigorous test scenarios (GiST double booking, 5-way race, 15m sweep race, idempotency replay/mismatch, dual consent race) + pytest. |
| **15** | [`failure_and_recovery_scenarios.md`](./failure_and_recovery_scenarios.md) | SRE / Ops | All Workstreams | Completed session invariant, Jibri crash watchdog, Cloudflare R2 upload timeout & DLQ, late payment race, and operator runbooks. |
| **16** | [`unresolved_decision_register.md`](./unresolved_decision_register.md) | Governance | All Workstreams | Formal ADR register for DEC-D-01 (4 creation trigger alternatives deferred), DEC-D-02 (retention), DEC-D-03 (cancellation), DEC-D-04 (safeguarding). |
| **17** | [`acceptance_criteria.md`](./acceptance_criteria.md) | QA / AC | All Workstreams | Traceable acceptance criteria matrix, verification of all 9 mandatory restrictions, requirement traceability (R1–R5), and sign-off. |
| **QA** | [`independent_qa_audit_report.md`](./independent_qa_audit_report.md) | Audit | Domain QA | Independent audit sign-off report by Agent D07 certifying package consistency, integrity, and zero TODOs. |

---

## 3. Core Architectural Lifecycles & State Machines

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 GROUP D TRI-WORKSTREAM DOMAIN ARCHITECTURE                                   │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────┘

  BE-WS07: THERAPIST–CLIENT ENGAGEMENT
  ┌────────┐       Intake / Consent       ┌────────┐      Pause Care      ┌────────┐
  │ DRAFT  ├─────────────────────────────►│ ACTIVE ├─────────────────────►│ PAUSED │
  └────────┘  (Governed by DEC-D-01)      └───┬────┘                      └───┬────┘
                                              │                               │
                                              ▼ Discharge / Close             │ Resume Care
                                          ┌────────┐                          │
                                          │ CLOSED ├──────────────────────────┘
                                          └────────┘

  BE-WS08: AVAILABILITY & BOOKING (GiST EXCLUSION CONSTRAINT)
  ┌──────────┐  15m Hold   ┌──────────────┐   payment.fulfilled    ┌───────────┐
  │ VACANT   ├────────────►│ HELD (TTL)   ├───────────────────────►│ CONFIRMED │
  └──────────┘             └──────┬───────┘                        └─────┬─────┘
                                  │ TTL Expired                          │ Rescheduled
                                  ▼                                      ▼
                           ┌──────────────┐                        ┌───────────┐
                           │ EXPIRED      │                        │ RELEASED  │
                           └──────────────┘                        └───────────┘

  BE-WS09: LIVE TELEHEALTH & JITSI RECORDING (COMPLETED SESSION INVARIANT)
  ┌───────────┐   T - 10m   ┌──────────────┐  Both Join   ┌────────┐  Session Finishes  ┌───────────┐
  │ SCHEDULED ├────────────►│ WAITING_ROOM ├─────────────►│ ACTIVE ├───────────────────►│ COMPLETED │
  └───────────┘             └──────────────┘              └───┬────┘                    └───────────┘
                                                              │ Jibri Crashes
                                                              ▼
                                                        ┌───────────┐
                                                        │ RECORDING │ (Live session continues uninterrupted!
                                                        │  FAILED   │  Session completes normally.)
                                                        └───────────┘
```

---

## 4. Cross-Group Integration Architecture & Interface Contracts

Group D coordinates with neighboring Phase 6 groups via strict, versioned API and event boundaries:

```
[Client / Professional Browser / Mobile App]
       │
       │ (REST / OpenAPI 3.1 & WebSockets)
       ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        PSYCHHUB API GATEWAY & SECURITY INTERCEPTOR                     │
│  - JWT Bearer Validation (Group B Central Identity)                                     │
│  - Set RLS Context: app.current_user_id, app.current_role (Group A)                    │
│  - Idempotency Interceptor: X-Idempotency-Key validation                               │
└──────┬───────────────────────────────┬───────────────────────────────┬─────────────────┘
       │                               │                               │
       ▼                               ▼                               ▼
┌──────────────┐               ┌──────────────┐               ┌──────────────┐
│   BE-WS07    │               │   BE-WS08    │               │   BE-WS09    │
│  Engagement  │◄─────────────►│ Availability │◄─────────────►│ Telehealth & │
│   & Intake   │               │  & Booking   │               │  Recording   │
└──────┬───────┘               └──────┬───────┘               └──────┬───────┘
       │                              │                              │
       │ (Transactional Outbox)       │ (CloudEvents Outbox)         │ (Presigned S3 API)
       ▼                              ▼                              ▼
┌──────────────┐               ┌──────────────┐               ┌──────────────────────────┐
│   GROUP F    │               │   GROUP E    │               │   GROUP A STORAGE TIER   │
│Notifications │               │  Financial   │               │ Cloudflare R2 Private    │
│   & Audit    │               │ Obligations  │               │ psychhub-production-media│
└──────────────┘               └──────────────┘               └──────────────────────────┘
```

### Key Integration Contracts:
1. **Group A (Storage & Database Architecture)**:
   - PostgreSQL 18 extensions: `btree_gist` (exclusion constraints) and `pgcrypto` (UUID generation).
   - Storage Contract: Cloudflare R2 private bucket `psychhub-production-media`. S3 presigned PUT URLs for Jibri recording uploads; presigned GET URLs (TTL 15m) for authorized playback. Zero video binaries in PostgreSQL.
2. **Group B (Identity, Authentication & Roles)**:
   - Central authentication tokens (JWT) bearing `user_id`, `role` (`client`, `professional`, `supervisor`, `admin`), and verified professional status.
   - Professional profile resolution: Group D links availability and bookings to `professional_profiles.id`.
3. **Group E (Financial Obligations & Payments)**:
   - Decoupled payment obligation pattern: Creating a booking reservation emits `psychhub.clinical.booking.reserved`.
   - Group E creates a `financial_obligation` with `target_type = 'booking'` and 15-minute expiration.
   - Upon payment settlement, Group E emits `psychhub.financial.payment.fulfilled`. WS08 receives event and confirms booking.
   - Late payment races are handled without orphan states (auto-reconfirm if slot vacant; automated wallet credit/B2C refund if slot occupied).
4. **Group F (Notifications & Audit Logging)**:
   - All critical domain lifecycle mutations emit transactional outbox events (`outbox_events`).
   - Group F dispatches SMS (Africa's Talking), email (SendGrid), and real-time push notifications.
   - All access to confidential documents (intake questionnaires, recording download URLs, emergency contact co-viewing) generates immutable `sensitive_access_events`.

---

## 5. Mandatory Architectural Restrictions Compliance Attestation

The Group D specification strictly enforces all 9 mandatory architectural constraints:

| # | Mandatory Restriction | Implementation & Verification Status |
| :---: | :--- | :--- |
| **1** | **Zero Guardian Accounts / Dashboards** | **FULLY SATISFIED**. Zero guardian user roles, guardian dashboards, or minor-management modules. Minors under 13 strictly excluded. |
| **2** | **Zero Psychotherapy Notes / Full EHR** | **FULLY SATISFIED**. Schema models only high-level administrative session summaries and attendance; psychotherapy process notes strictly prohibited. |
| **3** | **Programme Purchase $\neq$ Relationship** | **FULLY SATISFIED**. Digital self-help programme purchases create financial entitlements in Group E; zero therapeutic relationships created. |
| **4** | **Booking Request $\neq$ Confirmed Session** | **FULLY SATISFIED**. Booking requests require explicit therapist acceptance; temporary slot reservations require payment settlement before session provisioning. |
| **5** | **Tripartite Lifecycle Decoupling** | **FULLY SATISFIED**. Booking, Payment, and Session lifecycles operate as independent state machines isolated via asynchronous Outbox events. |
| **6** | **Disabled-by-Default Recording & Dual Consent** | **FULLY SATISFIED**. Recording disabled by default; 4-tier consent model enforced at database level by trigger `trg_check_recording_consent`. |
| **7** | **Zero Video Binaries in PostgreSQL** | **FULLY SATISFIED**. All video binaries stored in Cloudflare R2 private bucket (`psychhub-production-media`); database stores alphanumeric string references only. |
| **8** | **Zero Invented Retention / Cancellation Policies** | **FULLY SATISFIED**. Unresolved Decision Register (`DEC-D-01`, `DEC-D-02`, `DEC-D-03`, `DEC-D-04`) explicitly defers policies with parameterized configuration hooks. |
| **9** | **Zero Code Modified During Wave 1** | **FULLY SATISFIED**. Git repository audit confirms zero commits or alterations to backend source code during Wave 1 execution. |

---

## 6. Implementation Readiness & Wave 2 Handover

The Group D specification suite provides complete, unambiguous implementation blueprints:
- **Database Migrations**: Existing Alembic migration `031e6e8c762e_initial_schema.py` defines all necessary tables, constraints (`ex_slot_reservations_no_overlap`), and triggers (`trg_check_recording_consent`).
- **Pydantic & FastAPI Models**: Ready for direct translation from `api_endpoint_catalogue.md` into FastAPI routers and schemas.
- **Test Harnesses**: Full `pytest` concurrency and failure test scenarios ready for direct execution in `tests/concurrency/` and `tests/failures/`.
- **Operator Runbooks**: Standard operating procedures for SREs handling Jibri container crashes, R2 upload DLQ drainage, and late payment reconciliation.

**Submission Target:** Gate G1 Architectural Sign-Off by Agent 00.
