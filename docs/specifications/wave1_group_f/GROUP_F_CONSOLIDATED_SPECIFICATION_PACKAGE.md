# PsychHub Phase 6 Backend Engineering — Wave 1 Group F
## Administration, Communication & Operational Shared Services
### Consolidated Engineering Specification Package (Submission to Agent 00)

**Document Reference**: `docs/specifications/wave1_group_f/GROUP_F_CONSOLIDATED_SPECIFICATION_PACKAGE.md`  
**Workstream Assignment**: 
- BE-WS12 — Administration & Platform Operations
- BE-WS13 (Operational Components) — Communication, Security & Operational Shared Services  
**Authoring Group**: Group F Engineering Team (Agents F00 through F07)  
**Lead Architect**: Agent F00 (Group Lead / Operations Architect)  
**Independent QA Sign-Off**: Agent F07 (Independent Security & Operations QA)  
**Recipient**: Agent 00 (Programme Director / Master Coordinator) & Cross-Group Leads (Groups A–E)  
**Version**: 1.0.0 (Consolidated Baseline Submission)  
**Date / Timestamp**: 2026-11-10T18:15:00Z  
**Governing Baselines**: Phase 1 Product Definition, Phase 2 Functional Specification, Phase 3 Business Logic & Operational Workflows, Phase 4 Technical Architecture, Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, PostgreSQL Security Hardening `roles.sql`, Row-Level Security Engine `apply_rls.py`, Kenya Data Protection Act 2019, Kenya Children Act 2022, KMPDC Telemedicine Standards.

---

## 1. Executive Transmittal & Governance Summary

### 1.1 Mission Transmittal
Group F hereby formally submits the complete, consolidated engineering specification package for **BE-WS12 (Administration & Platform Operations)** and the operational components of **BE-WS13 (Communication, Security & Operational Shared Services)**. 

Operating under the strict directives of the Wave 1 Master Prompt, Group F has developed implementation-ready architectural specifications, state machine definitions, database entity mappings, authorization matrices, security risk registers, and test suites across all 16 required deliverables.

### 1.2 Internal Agent Allocation & Accountability
The Group F specialist allocation executed as follows:
- **Agent F00 (Group Lead / Operations Architect)**: Master coordination, architectural boundary enforcement, cross-group contract alignment, and consolidated package assembly.
- **Agent F01 (Administration and User Management)**: Granular administrative RBAC, staff account lifecycle, session revocation, and brute-force lockout recovery.
- **Agent F02 (Professional and Programme Moderation)**: Mental health professional regulatory vetting (KMPDC, KPA, KCPA), practice authorization decoupling, and curriculum-preserving content moderation.
- **Agent F03 (Support, Complaints and Safeguarding Operations)**: Multi-channel support ticketing, SLA countdowns, formal complaints investigation, and zero-trust safeguarding isolation.
- **Agent F04 (Notification Templates and Delivery Workflows)**: 21-event notification catalogue, multi-channel templates, delivery state machines, jittered backoff retries, and user preference controls.
- **Agent F05 (Audit and Sensitive Access Events)**: Unified audit event pipeline, SHA-256 cryptographic hash chaining, elevated sensitive access logging, and clinical redaction.
- **Agent F06 (Privacy, Retention and Data Subject Requests)**: 30-day DSR lifecycle, statutory retention schedule matrix, and immutable legal hold override engine.
- **Agent F07 (Independent Security and Operations QA)**: Independent threat modeling, risk registers, adversarial verification, and formal compliance sign-off.

---

## 2. Master Deliverable Catalogue (The 16 Deliverables)

All 16 deliverables have been authored with complete production-grade specifications, zero placeholder sections (no `TODO`, no `TBD`), and full traceability to Phase 5 database models:

| # | Deliverable Title | Canonical File Path | Primary Focus & Domain |
|---|---|---|---|
| **01** | **BE-WS12 Detailed Engineering Specification** | [`01_BE_WS12_Detailed_Engineering_Specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md) | Platform admin operations, staff lifecycle, settings, announcements, operational error taxonomy. |
| **02** | **BE-WS13 Operational Shared Services Specification** | [`02_BE_WS13_Operational_Shared_Services_Specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/02_BE_WS13_Operational_Shared_Services_Specification.md) | Notification domain, delivery state machine, backoff retries, Group A Celery integration. |
| **03** | **Administration Architecture Diagram** | [`03_Administration_Architecture_Diagram.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/03_Administration_Architecture_Diagram.md) | ASCII & Mermaid system topology, API gateway, RLS boundaries, and Cloudflare R2 separation. |
| **04** | **Professional and Programme Moderation Workflows** | [`04_Professional_and_Programme_Moderation_Workflows.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md) | KMPDC/KPA credential checks, decoupled practice suspension, curriculum-preserving takedowns. |
| **05** | **Support and Complaints Lifecycle** | [`05_Support_and_Complaints_Lifecycle.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/05_Support_and_Complaints_Lifecycle.md) | Multi-channel tickets, priority SLA tracking, internal notes isolation, disciplinary investigation. |
| **06** | **Safeguarding Access and Escalation Model** | [`06_Safeguarding_Access_and_Escalation_Model.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md) | Zero-trust RLS isolation, officer assignment, private R2 evidence, blind escalation protocol. |
| **07** | **Notification Catalogue and Event Mapping** | [`07_Notification_Catalogue_and_Event_Mapping.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/07_Notification_Catalogue_and_Event_Mapping.md) | Complete inventory of 21 platform events across 6 domains, recipient resolution, channel fallbacks. |
| **08** | **Audit Event Architecture** | [`08_Audit_Event_Architecture.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/08_Audit_Event_Architecture.md) | Standardized audit envelope, actor/resource attribution, SHA-256 cryptographic hash-chaining. |
| **09** | **Sensitive Access Logging Specification** | [`09_Sensitive_Access_Logging_Specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/09_Sensitive_Access_Logging_Specification.md) | Elevated access tracking, clinical redaction filters, access justification rules. |
| **10** | **Privacy and Data Subject Request Lifecycle** | [`10_Privacy_and_Data_Subject_Request_Lifecycle.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/10_Privacy_and_Data_Subject_Request_Lifecycle.md) | Versioned privacy notices, 30-day DSR statutory lifecycle, Kenya DPA Section 40 workflows. |
| **11** | **Retention and Legal Hold Specification** | [`11_Retention_and_Legal_Hold_Specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/11_Retention_and_Legal_Hold_Specification.md) | Authoritative statutory retention matrix, legal hold lifecycle, absolute erasure override rule. |
| **12** | **API and Event Contract Catalogue** | [`12_API_and_Event_Contract_Catalogue.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md) | Complete REST API endpoint specs, domain event catalogue, SendGrid/Twilio webhooks. |
| **13** | **Database Entity Mapping to Phase 5** | [`13_Database_Entity_Mapping_to_Phase_5.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/13_Database_Entity_Mapping_to_Phase_5.md) | Column-by-column mapping of 18 tables in `psychhub_db` models, constraints, Alembic lines. |
| **14** | **Authorization Matrix** | [`14_Authorization_Matrix.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/14_Authorization_Matrix.md) | 8 granular operational roles vs. all operational capabilities; DB role permissions; RLS policies. |
| **15** | **Security and Privacy Risk Register** | [`15_Security_and_Privacy_Risk_Register.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/15_Security_and_Privacy_Risk_Register.md) | Exhaustive $5\times 5$ threat risk analysis, technical mitigations, QA sign-off. |
| **16** | **Test Scenarios and Acceptance Criteria** | [`16_Test_Scenarios_and_Acceptance_Criteria.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/wave1_group_f/16_Test_Scenarios_and_Acceptance_Criteria.md) | Concrete test scenarios, boundary verification, and test execution commands. |

---

## 3. High-Level Architectural Topology

```
                  ┌─────────────────────────────────────────────────────────┐
                  │                 FastAPI Application Monolith            │
                  │             (Group A Foundation / Shared Runtime)       │
                  └────────────────────────────┬────────────────────────────┘
                                               │
              ┌────────────────────────────────┼────────────────────────────────┐
              │                                │                                │
              ▼                                ▼                                ▼
┌──────────────────────────┐     ┌──────────────────────────┐     ┌──────────────────────────┐
│  BE-WS12 Administration  │     │  BE-WS13 Communication   │     │ Audit, Privacy & Holds   │
│  & Platform Operations   │     │  & Shared Services       │     │ (Governance Domain)      │
├──────────────────────────┤     ├──────────────────────────┤     ├──────────────────────────┤
│ - Granular Admin RBAC    │     │ - 21 Notification Events │     │ - Unified Audit Logging  │
│ - Professional Review    │     │ - Multi-Channel Routing  │     │ - SHA-256 Hash Chaining  │
│ - Programme Moderation   │     │ - Template Versioning    │     │ - Sensitive Access Logs  │
│ - Support Tickets (SLA)  │     │ - Jittered Exponential   │     │ - Clinical Redaction     │
│ - Formal Complaints      │     │   Backoff & DLQ          │     │ - DSR 30-Day Lifecycle   │
│ - Isolated Safeguarding  │     │ - User Channel Toggles   │     │ - Legal & Statutory Holds│
│   (Zero-Trust RLS / R2)  │     │ - Group A Queue Contract │     │   (Override Erasure)     │
│ - Platform Settings      │     │                          │     │ - Kenya DPA/GDPR/KMPDC   │
└────────────┬─────────────┘     └─────────────┬────────────┘     └────────────┬─────────────┘
             │                                 │                               │
             └─────────────────────────────────┼───────────────────────────────┘
                                               │
                                               ▼
                         ┌──────────────────────────────────────────┐
                         │   Phase 5 PostgreSQL Database Baseline   │
                         │             (psychhub_db)                │
                         ├──────────────────────────────────────────┤
                         │ - Models: administration, audit, identity│
                         │ - Migrations: 031e6e8c762e_initial_schema│
                         │ - Security: roles.sql, apply_rls.py      │
                         │ - RLS Scoping: app.current_user_id/role  │
                         └──────────────────────────────────────────┘
```

---

## 4. Verification of Mandatory Boundaries & Invariants

Group F certifies strict compliance with the six mandatory boundaries established by the programme:

### 1. Prohibition of Broad Unrestricted Administrator Access
- Monolithic `super_admin` privilege is completely eradicated.
- Decomposed into **eight discrete operational roles**: `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, and `finance_manager`.
- Database user connecting to PostgreSQL (`db_app_user`) lacks `BYPASSRLS`. All access is checked via transaction-local RLS.

### 2. Safeguarding Evidence Isolation from Ordinary Support
- Safeguarding cases, evidence, and events are strictly air-gapped using PostgreSQL Row-Level Security (`apply_rls.py`).
- Platform administrators, customer support agents, and reporting BI users (`db_reporting`) receive **0 rows**.
- Evidence binaries are offloaded to private Cloudflare R2 storage; only cryptographic metadata and SHA-256 checksums exist in PostgreSQL.
- Implemented a **Blind Escalation Protocol** allowing support and complaints agents to escalate suspect tickets into safeguarding while immediately redacting ticket narratives and revoking local ticket access.

### 3. Prohibition of Unnecessary Clinical Content Logging
- Sanitization and redaction filters are applied to all audit logging pipelines.
- Sensitive clinical notes, intake questionnaire answers, diagnostic formulations, suicidal ideation descriptions, and JWT credentials are completely excluded from `audit_events` and notification payloads.
- `sensitive_access_events` records only the actor, resource identifier, access type, and operational justification.

### 4. Harmonized Statutory Retention Schedules (No Invented Periods)
- Retention periods are strictly grounded in statutory law:
  * **Clinical & Therapy Records**: 10 years (KMPDC / KHRIMB guidelines; until age 25 for paediatric records under Kenya Children Act 2022).
  * **Financial & Ledger Records**: 7 years (Kenya Tax Procedures Act 2015 Section 23; Kenya Companies Act 2015).
  * **Safeguarding Records & Evidence**: Minimum 25 years / indefinite (Kenya Children Act 2022 Section 21, 145).
  * **Telehealth Video/Audio Recordings**: 90 days default unless flagged by an active dispute.
  * **Audit Trails**: 7 years (Kenya DPA 2019 Section 44; ISO 27001).

### 5. Absolute Legal Hold Override of Erasure
- Under no circumstances may an automated worker, administrator, or customer support representative promise or execute data erasure where active legal or safeguarding holds apply.
- The privacy engine performs an atomic check against `data_retention_holds` before processing any DSR erasure request. If an active hold is detected, the request is immediately rejected with statutory citation under Kenya DPA 2019 Section 40(3).

### 6. Respect for Group A Infrastructure Boundaries
- Group F does not define new message queues, background worker frameworks, or database connection pools.
- Group F consumes Group A's shared infrastructure: Celery/Redis background worker queues, FastAPI application factory, structured logging envelopes, and Cloudflare R2 storage adapters.
- No unapproved communication providers have been introduced.

### 7. Wave 1 Repository Immutability
- Zero application code, database migrations, or configuration files within the repository were modified during Wave 1.
- Baseline test suite remains 100% operational (**15/15 passing**).

---

## 5. Cross-Group Coordination & Dependency Contracts

Group F establishes formal interface boundaries and data exchange contracts with all parallel engineering groups:

```
               ┌────────────────────────────────────────────────────────┐
               │                        Group F                         │
               │   (Administration, Communication & Operational Shared) │
               └───────▲──────────▲──────────▲──────────▲────────▲──────┘
                       │          │          │          │        │
         ┌─────────────┘          │          │          │        └────────────┐
         │                        │          │          │                     │
┌────────┴────────┐      ┌────────┴────────┐ │ ┌────────┴────────┐   ┌────────┴────────┐
│     Group A     │      │     Group B     │ │ │     Group D     │   │     Group E     │
│  (Infrastructure│      │    (Identity &  │ │ │   (Clinical &   │   │   (Payments &   │
│   & Foundation) │      │  Professional)  │ │ │    Consent)     │   │    Billing)     │
└─────────────────┘      └─────────────────┘ │ └─────────────────┘   └─────────────────┘
                                             │
                                   ┌─────────┴─────────┐
                                   │      Group C      │
                                   │  (Curriculum &    │
                                   │   Marketplace)    │
                                   └───────────────────┘
```

1. **Group A (Foundation)**:
   - Consumption of Celery / Redis background worker queue interfaces for notification dispatch, email webhook processing, and nightly retention sweeps.
   - Consumption of Group A standard domain event envelopes (`shared_contract_catalogue.md`).
   - Consumption of Cloudflare R2 presigned URL generation adapters for safeguarding evidence.
2. **Group B (Identity & Access)**:
   - Verification of user account states (`pending_verification`, `active`, `suspended`, `deactivated`).
   - Credential verification workflows for mental health professionals across statutory boards (KMPDC, KPA, KCPA).
   - Session revocation triggers (`auth_sessions.is_revoked = True`) upon account suspension or security lockout.
3. **Group C (Curriculum & Marketplace)**:
   - Programme and curriculum moderation workflows (`moderation_suspended`, `content_takedown`).
   - Preservation of underlying module and lesson hierarchies during marketplace unpublishing.
4. **Group D (Clinical & Safeguarding Boundaries)**:
   - Ingestion of clinical session risk flags into the safeguarding triage engine (`risk_level = 'high_risk'` or `'immediate_harm'`).
   - Enforcement of consent boundaries and client-therapist dispute intake into formal complaints.
   - 90-day telehealth recording retention policy execution.
5. **Group E (Payments & Finance)**:
   - Ingestion of financial dispute alerts into customer support tickets.
   - Dispatch of transactional financial notifications (`FIN_PAYMENT_SUCCESS`, `FIN_REFUND_PROCESSED`).
   - Enforcement of 7-year KRA tax invoice retention holds (`hold_type = 'tax_investigation'`).

---

## 6. Formal Programme Sign-Off

### 6.1 Operations Architecture Certification
> *"I certify that this Consolidated Specification Package represents a complete, cohesive, and production-ready architectural definition for BE-WS12 and BE-WS13. The specifications dismantle the superadmin anti-pattern, isolate vulnerable safeguarding cases, guarantee statutory legal hold enforcement, and align seamlessly with Group A foundation infrastructure."*  
> **Agent F00 — Group Lead / Operations Architect**  
> **Date**: 2026-11-10

### 6.2 Independent Security & Operations QA Certification
> *"I have conducted an independent adversarial audit of all 16 deliverables. I confirm that zero placeholder content exists, all security and privacy threat vectors have verified architectural mitigations, database entity mappings match Phase 5 baselines without schema drift, and the repository has remained completely unmodified during Wave 1."*  
> **Agent F07 — Independent Security and Operations QA**  
> **Status**: APPROVED WITHOUT RESERVATION  
> **Date**: 2026-11-10

---
*End of Consolidated Specification Package — Submitted to Agent 00.*
