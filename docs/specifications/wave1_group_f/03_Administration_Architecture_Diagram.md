# Administration Architecture Diagram & Operational System Topology

**Document Reference**: `docs/specifications/wave1_group_f/03_Administration_Architecture_Diagram.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M1)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T15:45:00Z  
**Governing Baselines**: Phase 4 Technical Architecture, Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, PostgreSQL Security Hardening `roles.sql`, Row-Level Security Engine `apply_rls.py`, Session Scoping `core/session.py`.

---

## 1. Global System Topology & Deployment Architecture

PsychHub follows a modular monolith architecture deployed within a secured virtual private cloud (VPC). The administrative sub-system integrates directly with the shared FastAPI runtime, PostgreSQL database cluster, Redis caching layer, and Cloudflare R2 object storage.

### 1.1 ASCII System Topology

```
====================================================================================================
                                      PSYCHHUB INGRESS & VPC
====================================================================================================
                                         [ HTTPS Requests ]
                                                 │
                                                 ▼
               ┌──────────────────────────────────────────────────────────────────┐
               │         Edge Proxy & Web Application Firewall (WAF)              │
               │   - Cloudflare DDoS Mitigation & WAF                             │
               │   - IP Geofencing (East Africa / Global Access)                  │
               │   - TLS 1.3 Termination & Security Headers (HSTS, CSP)           │
               └─────────────────────────────────┬────────────────────────────────┘
                                                 │
                                                 ▼
               ┌──────────────────────────────────────────────────────────────────┐
               │                   Application Load Balancer                      │
               │   - Path-based routing: /api/v1/admin/*, /api/v1/safeguarding/*  │
               │   - Internal VPC ingress only for sensitive administrative APIs  │
               └─────────────────────────────────┬────────────────────────────────┘
                                                 │
    ┌────────────────────────────────────────────┴────────────────────────────────────────────┐
    │                                                                                         │
    ▼                                                                                         ▼
┌───────────────────────────────────────────┐             ┌───────────────────────────────────────────┐
│       FastAPI Application Monolith        │             │        FastAPI Application Monolith       │
│               [Node 1]                    │             │               [Node 2]                    │
│                                           │             │                                           │
│  - FastAPI Application Factory            │             │  - FastAPI Application Factory            │
│  - Administrative Ingress Middleware      │             │  - Administrative Ingress Middleware      │
│  - RBAC Policy Enforcers (8 Roles)        │             │  - RBAC Policy Enforcers (8 Roles)        │
│  - BE-WS12 Operational Domain Services    │             │  - BE-WS12 Operational Domain Services    │
│  - SQLAlchemy 2.x Async Engine Pool       │             │  - SQLAlchemy 2.x Async Engine Pool       │
└─────────────────────┬─────────────────────┘             └─────────────────────┬─────────────────────┘
                      │                                                         │
                      └────────────────────────────┬────────────────────────────┘
                                                   │
    ┌──────────────────────────────────────────────┼──────────────────────────────────────────────┐
    │                                              │                                              │
    ▼                                              ▼                                              ▼
┌──────────────────────────┐     ┌──────────────────────────────────┐     ┌──────────────────────────┐
│   Redis 7.x In-Memory    │     │   PostgreSQL 16 High-Availability│     │   Cloudflare R2 Storage  │
│      Cluster             │     │              Cluster             │     │      (S3-Compatible)     │
├──────────────────────────┤     ├──────────────────────────────────┤     ├──────────────────────────┤
│ - Auth Token Blacklist   │     │ - Primary: psychhub_db (Read/Wr) │     │ - Private Evidence Bucket│
│ - Rate Limiting Windows  │     │ - Read Replicas (BI / Reporting) │     │   (Safeguarding docs)    │
│ - Idempotency Keys (120s)│     │ - Transaction-Local RLS Engine   │     │ - Credential Vault Bucket│
│ - Cached Platform Settings│    │ - Force RLS on Sensitive Tables  │     │   (Licenses, Diplomas)   │
└──────────────────────────┘     └──────────────────────────────────┘     └──────────────────────────┘
====================================================================================================
```

### 1.2 Mermaid System Topology

```mermaid
graph TB
    subgraph Client_Tier ["Client & Ingress Tier"]
        AdminUser["Staff / Admin Client (Web Console)"]
        PublicClient["Public User / Mobile Client"]
        CF_WAF["Cloudflare Edge WAF & DDoS Shield"]
        ALB["Application Load Balancer (ALB)"]
    end

    subgraph App_Monolith ["FastAPI Application Monolith (VPC)"]
        AuthMid["Auth & Session Middleware"]
        RBACGuard["RBAC Guard (8 Operational Roles)"]
        
        subgraph Domain_Services ["BE-WS12 Operational Services"]
            AdminUserService["Admin User Service"]
            ProVettingService["Professional Vetting Service"]
            ModService["Content Moderation Service"]
            SupportService["Support & SLA Service"]
            ComplaintsService["Complaints Service"]
            SafeguardingService["Safeguarding Service (Zero-Trust)"]
            SettingsService["Platform Settings Service"]
        end
        
        SessionManager["SQLAlchemy Session Manager (core/session.py)"]
    end

    subgraph Data_Tier ["Persistence & Storage Infrastructure"]
        RedisCluster[("Redis 7.x Cluster\nSessions, Rate Limits, Settings Cache")]
        
        subgraph PG_Cluster ["PostgreSQL 16 Database Cluster"]
            PG_Primary[("Primary DB (psychhub_db)\nTransaction-Local RLS Enforced")]
            PG_Replica[("Read Replica (db_reporting)\nSensitive Tables REVOKED")]
        end
        
        subgraph R2_Buckets ["Cloudflare R2 Object Storage"]
            R2_Evidence["Private Bucket: safeguarding-evidence/\nSHA-256 Checksums, Private Access"]
            R2_Credentials["Private Bucket: professional-credentials/\nPresigned Uploads & Inspection"]
        end
    end

    AdminUser --> CF_WAF
    PublicClient --> CF_WAF
    CF_WAF --> ALB
    ALB --> AuthMid
    AuthMid --> RBACGuard
    
    RBACGuard --> AdminUserService
    RBACGuard --> ProVettingService
    RBACGuard --> ModService
    RBACGuard --> SupportService
    RBACGuard --> ComplaintsService
    RBACGuard --> SafeguardingService
    RBACGuard --> SettingsService
    
    AdminUserService --> SessionManager
    ProVettingService --> SessionManager
    ModService --> SessionManager
    SupportService --> SessionManager
    ComplaintsService --> SessionManager
    SafeguardingService --> SessionManager
    SettingsService --> SessionManager
    
    AuthMid -.-> RedisCluster
    SettingsService -.-> RedisCluster
    
    SessionManager --> PG_Primary
    PG_Primary -.-> PG_Replica
    
    SafeguardingService -.->|Presigned URLs / Metadata| R2_Evidence
    ProVettingService -.->|Presigned URLs / Metadata| R2_Credentials
```

---

## 2. Administrative API Gateway & Security Ingress Architecture

All requests targeting administrative or operational endpoints pass through a pipeline of security guards before reaching domain services.

```
Incoming Request
      │
      ▼
[ 1. TLS 1.3 & Security Headers Validation ]
      │ (Strict-Transport-Security, X-Content-Type-Options, X-Frame-Options: DENY)
      ▼
[ 2. Distributed Rate Limiter & Lockout Check ]
      │ (Redis Token Bucket; verifies IP reputation & lockout threshold)
      ▼
[ 3. JWT Bearer Token Extraction & Cryptographic Validation ]
      │ (Validates signature, issuer, audience, and exp timestamp)
      ▼
[ 4. Session Revocation & Lockout Check ]
      │ (Queries Redis session cache / auth_sessions.is_revoked; checks locked_until)
      ▼
[ 5. Principal & Operational Role Hydration ]
      │ (Extracts user_id, active roles from user_roles association)
      ▼
[ 6. Endpoint Capability Guard (RBAC Verification) ]
      │ (Ensures caller holds required role; e.g. require_role('platform_admin'))
      ▼
[ 7. Transaction-Local RLS Context Initialization ]
      │ (Executes set_config('app.current_user_id', ...) & set_config('app.current_role', ...))
      ▼
[ 8. Target Domain Service Execution ]
```

---

## 3. Operational Services Layer & Domain Separation

The BE-WS12 operational services layer enforces strict logical separation between administrative, customer support, and clinical safeguarding workflows.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   BE-WS12 OPERATIONAL SERVICES LAYER                                   │
├────────────────────────┬────────────────────────┬────────────────────────┬─────────────────────────────┤
│ Admin User Service     │ Pro Vetting Service    │ Moderation Service     │ Support & Complaints Service│
├────────────────────────┼────────────────────────┼────────────────────────┼─────────────────────────────┤
│ - Account status mut.  │ - Application intake   │ - Moderation cases     │ - Multi-channel tickets     │
│ - Session revocation   │ - KPA/KMPDC lookups    │ - Pre-pub curriculum   │ - SLA countdown timers      │
│ - Brute-force unlock   │ - Authorization windows│ - Marketplace takedown │ - Private staff notes       │
│ - Staff role grants    │ - Decoupled suspension │ - Hierarchy presrv.    │ - Formal ethics grievances  │
│ - Operational logging  │ - Registry recheck scan│ - Warning issuance     │ - Disciplinary reviews      │
├────────────────────────┴────────────────────────┴────────────────────────┴─────────────────────────────┤
│                                  CROSS-CUTTING GOVERNANCE & SETTINGS                                   │
├─────────────────────────────────────────────────┬──────────────────────────────────────────────────────┤
│ Platform Settings & Announcements Service       │ Operational Audit Service                            │
├─────────────────────────────────────────────────┼──────────────────────────────────────────────────────┤
│ - Dynamic typed configuration store             │ - Immutable logging in administrative_actions        │
│ - Type validation & casting engine              │ - Actor, action verb, target entity, state diffs     │
│ - Secret redaction & masking (is_sensitive)     │ - Append-only integrity; no UPDATE or DELETE grants  │
│ - Audience-targeted broadcast banner scheduling │ - Real-time audit stream emission to Group A         │
└─────────────────────────────────────────────────┴──────────────────────────────────────────────────────┘
```

---

## 4. PostgreSQL Transaction-Local RLS Context & Lifecycle

To ensure total isolation of sensitive safeguarding and clinical data, PostgreSQL Row-Level Security operates at the database engine level. Context variables are injected into PostgreSQL per transaction using `is_local = true`.

### 4.1 Transaction Lifecycle & State Transitions

```
[ Request Starts ]
       │
       ▼
[ Acquire Connection from SQLAlchemy Pool ]
       │
       ▼
[ BEGIN Transaction ]
       │
       ▼
[ Execute set_config('app.current_user_id', uid, true) ]
[ Execute set_config('app.current_role', role, true) ]
       │
       ▼
[ Execute Business Queries ] ───► [ PostgreSQL RLS Engine Evaluates Policies ]
       │                                  │
       │                                  ├── Authorized: Rows returned
       │                                  └── Unauthorized: 0 rows returned (Empty Set)
       ▼
[ COMMIT or ROLLBACK Transaction ]
       │
       ▼
[ PostgreSQL Automatically Clears Transaction-Local Settings ]
       │ (app.current_user_id and app.current_role revert to NULL/default)
       ▼
[ Return Connection to Pool (Clean State) ]
```

### 4.2 Sequence Diagram: Transaction-Local RLS Context Flow

```mermaid
sequenceDiagram
    autonumber
    actor Staff as Staff Member / API Client
    participant GW as API Gateway / Router
    participant Sec as Security Dependency
    participant Svc as Safeguarding Service
    participant Sess as SQLAlchemy Session
    participant PG as PostgreSQL 16 Engine

    Staff->>GW: GET /api/v1/safeguarding/cases/{id}
    GW->>Sec: Extract & Validate JWT
    Sec-->>GW: Authenticated Principal (ID: U1, Role: safeguarding_officer)
    GW->>Svc: get_case_detail(case_id, principal)
    
    Svc->>Sess: begin_transaction()
    Sess->>PG: BEGIN
    
    Note over Svc,PG: Step 1: Set Transaction-Local Context (is_local=true)
    Svc->>PG: SELECT set_config('app.current_user_id', 'U1', true);
    Svc->>PG: SELECT set_config('app.current_role', 'safeguarding_officer', true);
    
    Note over Svc,PG: Step 2: Query Protected Entity
    Svc->>PG: SELECT * FROM safeguarding_cases WHERE id = :case_id;
    
    Note over PG: PostgreSQL Engine evaluates p_safeguarding_cases_access:<br/>1. Role == 'safeguarding_lead'? No.<br/>2. Role == 'safeguarding_officer' AND EXISTS active assignment for U1? Yes.
    PG-->>Svc: 1 Row Returned (Authorized Dossier)
    
    Svc->>PG: COMMIT
    Note over PG: On COMMIT, PostgreSQL discards transaction-local config.<br/>app.current_user_id reverts to empty.
    
    Svc-->>GW: CaseDetailResponse Schema
    GW-->>Staff: 200 OK (Confidential Case Data)
```

---

## 5. Zero-Trust Safeguarding Isolation Architecture

The safeguarding subsystem represents the highest classification of sensitive data within PsychHub. It is air-gapped from ordinary administrative, customer service, and commercial analytics operations.

### 5.1 Safeguarding vs. Standard Operations Boundary

```
+----------------------------------------------------------------------------------------------------+
|                                    PLATFORM BOUNDARY SEPARATION                                    |
+----------------------------------------------------------------------------------------------------+
| STANDARD OPERATIONS DOMAIN                                 | RESTRICTED SAFEGUARDING DOMAIN        |
| (General Admin, Support, Moderation)                       | (Life Safety, Self-Harm, Child Prot.) |
|                                                            |                                       |
|  Roles:                                                    |  Roles:                               |
|  - platform_admin                                          |  - safeguarding_lead                  |
|  - support_agent                                           |  - safeguarding_officer               |
|  - content_moderator                                       |                                       |
|  - complaints_officer                                      |  Accessible Tables (Under RLS):       |
|                                                            |  - safeguarding_cases                 |
|  Accessible Tables:                                        |  - safeguarding_assignments           |
|  - support_tickets                                         |  - safeguarding_evidence              |
|  - ticket_messages (public & internal)                     |  - safeguarding_events                |
|  - complaints & complaint_reviews                          |                                       |
|  - moderation_cases & actions                              |  Storage Bucket:                      |
|  - platform_settings & announcements                       |  - Cloudflare R2: safeguarding-priv/  |
|                                                            |    (Strict private ACL, SHA-256)      |
|  RLS Visibility on Safeguarding:                           |                                       |
|  * SELECT FROM safeguarding_cases -> 0 ROWS RETURNED       |  RLS Visibility on Safeguarding:      |
|  * SELECT FROM safeguarding_evidence -> 0 ROWS RETURNED    |  * Full visibility for lead           |
|                                                            |  * Assigned-only for officers         |
+------------------------------------------------------------+---------------------------------------+
                                              │
                      Blind Escalation Handoff Protocol
                 (POST /support/tickets/{id}/escalate-safeguarding)
                                              │
                                              ▼
                        - Support Ticket marked 'resolved'
                        - Note: "Transferred to specialized clinical operations"
                        - NO Safeguarding Case ID returned to support agent
                        - Agent immediately locked out from transferred case
```

### 5.2 Blind Escalation Protocol Architecture

```mermaid
sequenceDiagram
    autonumber
    actor Agent as Support Agent / Complaints Officer
    participant API as Support API Router
    participant Svc as Support Escalation Service
    participant SGSvc as Safeguarding Intake Service
    participant DB as PostgreSQL Database
    participant Hold as Data Retention Hold Manager

    Agent->>API: POST /api/v1/support/tickets/{id}/escalate-safeguarding<br/>{risk_level: "immediate_harm", summary: "...", category: "self_harm"}
    API->>Svc: execute_blind_escalation(ticket_id, payload, agent_user_id)
    
    Note over Svc,SGSvc: Service switches execution context to Safeguarding Intake
    Svc->>SGSvc: create_confidential_case(affected_user_id, risk_level, summary)
    
    SGSvc->>DB: INSERT INTO safeguarding_cases (...) RETURNING id, case_reference
    DB-->>SGSvc: Case Created (ID: SG-999)
    
    SGSvc->>DB: INSERT INTO safeguarding_events (case_id, event_type, details, actor_user_id)<br/>VALUES (SG-999, 'case_opened_via_support_escalation', ...)
    
    critical Severe Incident Hold Trigger
        SGSvc->>Hold: trigger_safeguarding_retention_hold(affected_user_id, 'SG-999')
        Hold->>DB: INSERT INTO data_retention_holds (hold_reference, hold_type, ...)<br/>VALUES ('HOLD-SG-999', 'safeguarding_hold', ...)
    end
    
    Note over Svc: Update originating support ticket non-destructively
    Svc->>DB: UPDATE support_tickets<br/>SET status = 'resolved', resolution_notes = 'Transferred to specialized clinical operations'<br/>WHERE id = :ticket_id
    
    Svc->>DB: INSERT INTO ticket_messages (ticket_id, is_internal_note, message_body)<br/>VALUES (:ticket_id, TRUE, 'Ticket transferred to confidential clinical operations. Access severed.')
    
    Svc-->>API: Blind Escalation Acknowledged
    Note over API,Agent: CRITICAL: No Case ID, Reference, or Clinical Details Returned
    API-->>Agent: 200 OK {status: "escalated", message: "Case successfully transferred to clinical operations"}
```

---

## 6. Cloudflare R2 Storage Abstraction & Chain of Custody

All binary artifacts (photographic evidence, contemporaneous clinical notes, audio crisis recordings, diplomas, statutory practicing certificates) are stored in Cloudflare R2 object storage. PostgreSQL stores **metadata only**, preserving cryptographic chain-of-custody integrity.

### 6.1 Storage Interaction & Checksum Architecture

```
┌─────────────────┐       1. Request Upload URL        ┌─────────────────────────┐
│ Safeguarding /  ├───────────────────────────────────►│ FastAPI Application Mon.│
│ Vetting Officer │                                    │ (Storage Abstraction)   │
└────────┬────────┘                                    └────────────┬────────────┘
         │                                                          │
         │ 2. Return Presigned PUT URL                              │
         │    + Storage Reference Key                               │
         │◄─────────────────────────────────────────────────────────┘
         │
         │ 3. Direct Binary Upload (PUT)
         ▼
┌──────────────────────────────────┐
│   Cloudflare R2 Object Bucket    │
│  - Storage Ref: /sg-evidence/... │
│  - Direct S3-Compatible Upload   │
└────────┬─────────────────────────┘
         │
         │ 4. HTTP 200 OK (ETag returned)
         ▼
┌─────────────────┐       5. Register Evidence Metadata       ┌─────────────────────────┐
│ Safeguarding /  ├──────────────────────────────────────────►│ FastAPI Application Mon.│
│ Vetting Officer │  - storage_ref                            │ (Saves to PostgreSQL)   │
└─────────────────┘  - sha256_checksum                        └────────────┬────────────┘
                     - file_size_bytes                                     │
                     - mime_type                                           │
                                                                           ▼
                                                              ┌─────────────────────────┐
                                                              │  PostgreSQL 16 Database │
                                                              │  - safeguarding_evidence│
                                                              │  - credential_documents │
                                                              └─────────────────────────┘
```

### 6.2 Cloudflare R2 Storage Buckets & Policies

| Bucket Identifier | Classification | Access Model | Encryption | Metadata Stored in PostgreSQL |
|---|---|---|---|---|
| `psychhub-safeguarding-evidence` | Restricted / Critical | Zero Public Access; Presigned GET URLs (60-second TTL) issued strictly to assigned officers | AES-256 (Server-Side) | `id`, `case_id`, `storage_ref`, `mime_type`, `file_size_bytes`, `sha256_checksum`, `uploaded_by_user_id` |
| `psychhub-professional-credentials` | Confidential | Restricted Access; Presigned GET URLs (300-second TTL) issued to `credential_verifier` | AES-256 (Server-Side) | `id`, `credential_id`, `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum` |
| `psychhub-marketplace-resources` | Public / Enrolled | Public CDN distribution via Cloudflare Workers for enrolled students | Standard R2 Encryption | `id`, `lesson_id`, `storage_ref`, `file_name`, `file_size_bytes` |

---

## 7. Reporting User & Read Replica Security Hardening

To support platform analytics without compromising security or GDPR/DPA compliance:
- PostgreSQL enforces dedicated database roles defined in `database/src/psychhub_db/security/roles.sql`.
- The reporting user `db_reporting` is granted read privileges on operational metrics (e.g., ticket resolution counts, course sales, aggregated user statistics).
- In accordance with lines 151–175 of `roles.sql`, `db_reporting` is explicitly **REVOKED** from all sensitive tables:

```sql
-- Explicit Revocation of Sensitive Tables from Reporting Role
REVOKE ALL ON TABLE safeguarding_cases FROM db_reporting;
REVOKE ALL ON TABLE safeguarding_evidence FROM db_reporting;
REVOKE ALL ON TABLE safeguarding_events FROM db_reporting;
REVOKE ALL ON TABLE credential_documents FROM db_reporting;
REVOKE ALL ON TABLE intake_responses FROM db_reporting;

-- Enforcement of Non-Bypass on Both Roles
ALTER ROLE db_app WITH NOBYPASSRLS NOSUPERUSER;
ALTER ROLE db_reporting WITH NOBYPASSRLS NOSUPERUSER;
```

Any attempt by business intelligence tools, analytics scripts, or background aggregation queries connecting under `db_reporting` to select from `safeguarding_cases` fails immediately at the database engine level with PostgreSQL error code `42501 (insufficient_privilege)`.
