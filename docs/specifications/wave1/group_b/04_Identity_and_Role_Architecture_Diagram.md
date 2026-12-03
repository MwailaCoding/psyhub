# PsychHub Backend Engineering Specification — Deliverable 4: Identity & Role Architecture Diagram

**Document Version:** 1.0.0  
**Status:** Implementation-Ready Engineering Architecture  
**Workstream:** BE-WS02 (Identity, Authentication & Authorization)  
**Agent Ownership:** Agent B01 (Registration, Authentication & Sessions) & Agent B02 (Roles, Permissions & Authorization)  
**Target File Path:** `docs/specifications/wave1/group_b/04_Identity_and_Role_Architecture_Diagram.md`  
**Governing Documents:**  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b\PROJECT.md`  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md`  
- Group A Shared Contract Catalogue (`contracts.auth.principal.v1`, `contracts.database.session.v1`)  
- Phase 5 Database Engineering Baseline (`psychhub_db.models.identity`, `roles.sql`, `setup_roles.py`)  

---

## 1. Executive Architecture Overview

The **Identity and Role Architecture** forms the central pillar of trust and authorization for the PsychHub digital mental health platform. It enforces a strict **Single Central Identity with Multi-Role Possession** model. A physical individual is represented by exactly one `User` entity and one associated `UserProfile` entity across their entire relationship with the platform.

### Core Architectural Invariants
1. **Central Identity Anchor:** There are no parallel "practitioner", "client", or "admin" account tables. A single `User` record anchors all authentication credentials, security lockout states, session tokens, and status transitions.
2. **Multi-Role Central Identity Model:** Capabilities are modeled through N:M dynamic associations between `User` and `Role` via the `UserRole` junction. A user may simultaneously possess `client`, `professional`, and `moderator` roles without creating separate identities or credentials.
3. **Zero Inherent Privilege upon Creation:** Account registration creates a baseline identity in `pending_verification` status. Account registration conveys zero professional practice rights, administrative permissions, or clinical relationships.
4. **Code-Defined RBAC-to-Permission Mapping (Group A Contract 2):** Phase 5 database models define `Role` and `UserRole`, but intentionally omit dynamic `RolePermission` tables. Granular permission resolution is executed in-memory via a code-defined, immutable mapping dictionary, satisfying Group A Contract 2 (`AuthenticatedPrincipal.permissions: Set[str]`) without database modifications.
5. **Transaction-Local PostgreSQL Row-Level Security (RLS) Context:** The FastAPI application layer injects caller identity and active roles into PostgreSQL transaction-local configuration parameters (`app.current_user_id`, `app.current_role`) using `set_config(..., true)`. Connections checked back into the connection pool execute `RESET ALL` to eliminate context bleed.
6. **Safeguarding Access Isolation:** Row-Level Security explicitly denies access to `safeguarding_cases` and `safeguarding_evidence` for platform administrators and support agents. Only designated safeguarding officers can view safeguarding records.
7. **Age-Aware Eligibility Boundaries:** Registrations of individuals under 13 are strictly prohibited at validation boundaries. Guardian accounts, guardian dashboards, and parent-child linking models are strictly barred from the architecture.

---

## 2. Diagram 1: Domain 1 Physical Entity Relationship Model (ERD)

The diagram below documents the physical schema and foreign-key topology for Domain 1 (Identity & Access) adhering to the Phase 5 baseline (`psychhub_db.models.identity`).

```mermaid
erDiagram
    User ||--|| UserProfile : "owns biographical profile (1:1)"
    User ||--o{ UserRole : "holds active roles (1:N)"
    Role ||--o{ UserRole : "assigned to users (1:N)"
    User ||--o{ AuthSession : "issues server sessions (1:N)"
    User ||--o{ EmailVerification : "requests verification tokens (1:N)"
    User ||--o{ AccountStatusHistory : "tracks state transitions (1:N)"
    User ||--o{ SecurityEvent : "generates auth telemetry (1:N)"

    User {
        UUID id PK "default uuid_generate_v4()"
        VARCHAR email UK "lower(email) unique index"
        VARCHAR password_hash "Argon2id format ($argon2id$v=19$...)"
        VARCHAR account_status "ck_user_status: pending_verification, active, suspended, deactivated"
        BOOLEAN email_verified "default false"
        VARCHAR phone_number "Nullable Kenyan MSISDN E.164"
        BOOLEAN phone_verified "default false"
        INTEGER failed_login_attempts "default 0, lockout trigger at 5"
        TIMESTAMPTZ locked_until "Nullable timestamp until unlock"
        TIMESTAMPTZ created_at "default clock_timestamp()"
        TIMESTAMPTZ updated_at "default clock_timestamp()"
    }

    UserProfile {
        UUID id PK "default uuid_generate_v4()"
        UUID user_id FK,UK "references users.id ON DELETE CASCADE"
        VARCHAR first_name "Mandatory given name"
        VARCHAR last_name "Mandatory family name"
        VARCHAR display_name "Nullable public pseudonym"
        DATE date_of_birth "Nullable, validated >= 13 years"
        VARCHAR age_bracket "Nullable: 13-17, 18-24, 25-64, 65+"
        VARCHAR timezone "default 'Africa/Nairobi'"
        VARCHAR locale "default 'en'"
        TEXT bio "Nullable biography"
        TIMESTAMPTZ created_at "default clock_timestamp()"
        TIMESTAMPTZ updated_at "default clock_timestamp()"
    }

    Role {
        UUID id PK "default uuid_generate_v4()"
        VARCHAR name UK "System role enum name"
        TEXT description "Human-readable role scope"
        BOOLEAN is_system_role "default true, immutable"
        TIMESTAMPTZ created_at "default clock_timestamp()"
    }

    UserRole {
        UUID id PK "default uuid_generate_v4()"
        UUID user_id FK "references users.id ON DELETE CASCADE"
        UUID role_id FK "references roles.id ON DELETE CASCADE"
        TIMESTAMPTZ assigned_at "default clock_timestamp()"
        UUID assigned_by_user_id FK "references users.id Nullable"
    }

    AuthSession {
        UUID id PK "default uuid_generate_v4()"
        UUID user_id FK "references users.id ON DELETE CASCADE"
        VARCHAR session_token_hash UK "Hex SHA-256 of raw cookie token"
        VARCHAR ip_address "Client IPv4 / IPv6"
        TEXT user_agent "Client browser User-Agent"
        TIMESTAMPTZ expires_at "Dual expiration: idle sliding vs absolute"
        BOOLEAN is_revoked "default false"
        TIMESTAMPTZ revoked_at "Nullable revocation timestamp"
        VARCHAR revocation_reason "Nullable reason code"
        TIMESTAMPTZ created_at "default clock_timestamp()"
    }

    EmailVerification {
        UUID id PK "default uuid_generate_v4()"
        UUID user_id FK "references users.id ON DELETE CASCADE"
        VARCHAR email "Target verification email"
        VARCHAR token_hash UK "Hex SHA-256 of 32-byte CSPRNG token"
        TIMESTAMPTZ expires_at "Standard 24h TTL"
        BOOLEAN is_used "default false"
        TIMESTAMPTZ used_at "Nullable consumption timestamp"
        TIMESTAMPTZ created_at "default clock_timestamp()"
    }

    AccountStatusHistory {
        UUID id PK "default uuid_generate_v4()"
        UUID user_id FK "references users.id ON DELETE CASCADE"
        VARCHAR old_status "Previous account_status"
        VARCHAR new_status "Transitioned account_status"
        TEXT reason "Audit rationale for status change"
        UUID changed_by_user_id FK "Actor executing transition Nullable"
        TIMESTAMPTZ changed_at "default clock_timestamp()"
    }

    SecurityEvent {
        UUID id PK "default uuid_generate_v4()"
        UUID user_id FK "references users.id ON DELETE SET NULL"
        VARCHAR event_type "login_success, login_failed, lockout, etc."
        VARCHAR ip_address "Client IP address"
        TEXT user_agent "Client browser string"
        TEXT details "Sanitized operational metadata"
        TIMESTAMPTZ occurred_at "default clock_timestamp()"
    }
```

---

## 3. Diagram 2: Multi-Role Central Identity Model

The following diagram illustrates how a single central identity (anchored by `User.id = 'usr_01J8K...'`) holds multiple simultaneous roles. An individual practitioner who also engages in personal therapy as a client, acts as a community forum moderator, and performs credential verifications as a compliance officer operates under one login and one biographical profile.

```mermaid
flowchart TD
    subgraph CentralIdentity[Central Identity Anchor]
        U["User Record\nid: usr_01J8K9A2\nemail: dr.mwangi@example.com\naccount_status: active\nemail_verified: true"]
        UP["UserProfile Record\nid: prof_01J8K9B3\nfirst_name: Geoffrey\nlast_name: Mwangi\ntimezone: Africa/Nairobi"]
        U --- UP
    end

    subgraph Junction[Identity-to-Role Junctions: user_roles]
        UR1["UserRole\nrole: client\nassigned_at: 2026-01-10"]
        UR2["UserRole\nrole: professional\nassigned_at: 2026-02-15"]
        UR3["UserRole\nrole: moderator\nassigned_at: 2026-03-01"]
        UR4["UserRole\nrole: compliance_officer\nassigned_at: 2026-04-12"]
    end

    U --> UR1
    U --> UR2
    U --> UR3
    U --> UR4

    subgraph RoleCatalog[Authoritative Roles Catalog]
        R_CLI["Role: client\nid: rol_01 (System Role)"]
        R_PRO["Role: professional\nid: rol_02 (System Role)"]
        R_MOD["Role: moderator\nid: rol_04 (System Role)"]
        R_COM["Role: compliance_officer\nid: rol_07 (System Role)"]
    end

    UR1 --> R_CLI
    UR2 --> R_PRO
    UR3 --> R_MOD
    UR4 --> R_COM

    subgraph DownstreamCapabilities[Decoupled Domain Capabilities]
        C_CLI["Client Services\n- Book Consultations\n- View Own Health Records\n- Enrol in Programmes"]
        C_PRO["Professional Services (BE-WS03/04)\n- Publish Directory Profile\n- Offer Clinical Consultations\n- Access Case Notes for Assigned Clients"]
        C_MOD["Community Moderation\n- Moderate Forum Threads\n- Review Reported Content"]
        C_COM["Compliance Moderation (BE-WS03)\n- Review Practitioner Credentials\n- Issue Verification Approvals"]
    end

    R_CLI -.-> C_CLI
    R_PRO -.-> C_PRO
    R_MOD -.-> C_MOD
    R_COM -.-> C_COM

    style CentralIdentity fill:#e1f5fe,stroke:#0288d1,stroke-width:2px
    style Junction fill:#ede7f6,stroke:#512da8,stroke-width:1px
    style RoleCatalog fill:#fff3e0,stroke:#f57c00,stroke-width:1px
    style DownstreamCapabilities fill:#e8f5e9,stroke:#388e3c,stroke-width:1px
```

### Key Architectural Invariants of Multi-Role Central Identity
- **Single Password & Session:** The user authenticates once. The browser session cookie (`psychhub_session`) resolves to an `AuthenticatedPrincipal` bearing `roles = ['client', 'professional', 'moderator', 'compliance_officer']`.
- **Decoupled Professional Authorization:** Possession of the `professional` role requires completed verification (BE-WS03). If a professional's clinical authorization is suspended (`ProfessionalAuthorization.status = 'suspended'`), their central `User.account_status` remains `'active'`, allowing them to continue accessing their personal therapy records and client services without interruption.
- **Role Switching & Context Scoping:** When invoking role-sensitive endpoints, the caller specifies the target active role via the `X-Active-Role` header (defaulting to the primary or highest-privilege role if omitted). This selected role is validated against `principal.roles` and injected into the database transaction context via `set_config('app.current_role', :role, true)`.

---

## 4. Diagram 3: Code-Defined RBAC-to-Permission Mapping Hierarchy

To satisfy Group A Contract 2 (`AuthenticatedPrincipal.permissions: Set[str]`) without executing schema migrations on Phase 5 models, permissions are defined in an immutable, code-based dictionary hierarchy.

```mermaid
flowchart LR
    subgraph Roles[Database Roles Catalog]
        Client["client"]
        Professional["professional"]
        Support["support_agent"]
        Moderator["moderator"]
        Compliance["compliance_officer"]
        ClinicalDir["clinical_director"]
        SafeguardingOff["safeguarding_officer"]
        SafeguardingLead["safeguarding_lead"]
        FinController["financial_controller"]
        PlatformAdmin["platform_admin"]
        SuperAdmin["super_admin"]
    end

    subgraph PermissionSets[Code-Defined Permission Sets (In-Memory Set[str])]
        P_Base["Base Permissions\n- profile:read:self\n- profile:write:self\n- session:terminate:self"]
        P_Client["Client Permissions\n- intake:submit\n- booking:create\n- programme:enrol"]
        P_Pro["Professional Permissions\n- pro_profile:write\n- service:manage\n- consultation:host\n- clinical_note:write:assigned"]
        P_Mod["Moderation Permissions\n- forum:moderate\n- review:moderate"]
        P_Comp["Compliance Permissions\n- credential:read\n- credential:verify\n- pro_application:review"]
        P_ClinDir["Clinical Director Permissions\n- pro_auth:grant\n- pro_auth:revoke\n- clinical_audit:read"]
        P_SafeOff["Safeguarding Officer Permissions\n- safeguarding:read:assigned\n- safeguarding:write:assigned"]
        P_SafeLead["Safeguarding Lead Permissions\n- safeguarding:read:all\n- safeguarding:assign\n- safeguarding:escalate"]
        P_Admin["Platform Admin Permissions\n- user:read:all\n- user:suspend\n- role:assign\n(EXCLUDES SAFEGUARDING)"]
        P_Wildcard["Super Admin Wildcard\n- * (admin:all)"]
    end

    Client --> P_Base
    Client --> P_Client
    Professional --> P_Base
    Professional --> P_Pro
    Moderator --> P_Base
    Moderator --> P_Mod
    Compliance --> P_Base
    Compliance --> P_Comp
    ClinicalDir --> P_Base
    ClinicalDir --> P_Comp
    ClinicalDir --> P_ClinDir
    SafeguardingOff --> P_Base
    SafeguardingOff --> P_SafeOff
    SafeguardingLead --> P_Base
    SafeguardingLead --> P_SafeOff
    SafeguardingLead --> P_SafeLead
    PlatformAdmin --> P_Base
    PlatformAdmin --> P_Admin
    SuperAdmin --> P_Wildcard

    subgraph PrincipalResolution[FastAPI Principal Dependency Injection]
        AP["AuthenticatedPrincipal\n- id: UUID\n- roles: List[str]\n- permissions: Set[str]\n(Union of permission sets across active roles)"]
    end

    P_Base -.-> AP
    P_Client -.-> AP
    P_Pro -.-> AP
    P_Mod -.-> AP
    P_Comp -.-> AP
    P_ClinDir -.-> AP
    P_SafeOff -.-> AP
    P_SafeLead -.-> AP
    P_Admin -.-> AP
    P_Wildcard -.-> AP

    style Roles fill:#e3f2fd,stroke:#1565c0,stroke-width:1px
    style PermissionSets fill:#f3e5f5,stroke:#7b1fa2,stroke-width:1px
    style PrincipalResolution fill:#fffde7,stroke:#fbc02d,stroke-width:2px
```

### Hierarchy Evaluation Rules
1. **Set Union Aggregation:** A user with multiple roles receives the mathematical **union** of permissions granted by all assigned roles:
   $$\text{Permissions}(U) = \bigcup_{r \in \text{UserRoles}(U)} \text{ROLE\_PERMISSIONS}[r]$$
2. **Wildcard Super-Admin Bypass:** If `super_admin` is present in `roles`, `has_permission(p)` resolves to `True` for any requested permission **except safeguarding resources**, where database RLS strictly restricts access.
3. **Immutability:** The mapping is declared in Python as `MappingProxyType` or frozen sets to prevent runtime tampering.

---

## 5. Diagram 4: Transaction-Local PostgreSQL RLS Context Injection Flow

PostgreSQL Row-Level Security (RLS) is enforced by injecting transaction-local Grand Unified Configuration (GUC) variables using `set_config('app.current_user_id', :id, true)`. The third parameter `is_local = true` binds the configuration strictly to the current database transaction.

```mermaid
sequenceDiagram
    autonumber
    actor Client as HTTP Client Browser
    participant Router as FastAPI Route Handler
    participant AuthMW as Principal Dependency (get_current_principal)
    participant RlsDB as RLS Database Dependency (get_rls_db)
    participant Pool as SQLAlchemy QueuePool
    participant PG as PostgreSQL Engine (RLS Policies)

    Client->>Router: GET /api/v1/client/intake-responses\nCookie: psychhub_session=raw_token_xyz
    Router->>AuthMW: Resolve AuthenticatedPrincipal
    AuthMW->>AuthMW: Hash token (SHA-256) & verify active session
    AuthMW-->>Router: AuthenticatedPrincipal(id=usr_01, roles=['client'])
    
    Router->>RlsDB: Request Transactional RLS Session
    RlsDB->>Pool: Checkout physical DB connection
    Pool-->>RlsDB: Raw Connection (conn_42)
    RlsDB->>PG: BEGIN TRANSACTION
    RlsDB->>PG: SELECT set_config('app.current_user_id', 'usr_01', true),<br/>set_config('app.current_role', 'client', true)
    PG-->>RlsDB: Context bound to transaction
    RlsDB-->>Router: Yield scoped SQLAlchemy Session
    
    Router->>PG: SELECT * FROM intake_responses
    Note over PG: PostgreSQL RLS Engine intercepts query:<br/>Applies policy: p_intake_responses_client<br/>Condition: user_id = current_setting('app.current_user_id')::uuid
    PG-->>Router: Returns only rows where user_id == usr_01
    
    alt Success Path
        Router-->>Client: HTTP 200 OK (Scoped records JSON)
        RlsDB->>PG: COMMIT
        Note over PG: Transaction ends; GUCs app.current_* automatically discarded
    else Exception Path
        Router-->>Client: HTTP 4xx / 5xx Error Response
        RlsDB->>PG: ROLLBACK
        Note over PG: Transaction aborted; GUCs automatically discarded
    end
    
    RlsDB->>Pool: Checkin Connection (conn_42)
    Note over Pool: Pool Checkin Listener executes:<br/>RESET ALL<br/>Ensures zero GUC leakage to next borrower
```

---

## 6. Diagram 5: Safeguarding & Sensitive Resource Access Isolation

The PsychHub security architecture enforces strict **Safeguarding Access Isolation**. Even platform administrators holding `super_admin` or `platform_admin` credentials cannot query safeguarding cases or clinical intake notes.

```mermaid
flowchart TD
    subgraph RequestContexts[Inbound Request Contexts]
        REQ_CLIENT["Client Context\napp.current_user_id = client_uuid\napp.current_role = 'client'"]
        REQ_PRO["Professional Context\napp.current_user_id = pro_uuid\napp.current_role = 'professional'"]
        REQ_ADMIN["Platform Admin Context\napp.current_user_id = admin_uuid\napp.current_role = 'platform_admin'"]
        REQ_SAFE["Safeguarding Officer Context\napp.current_user_id = safe_uuid\napp.current_role = 'safeguarding_officer'"]
    end

    subgraph PostgresRLSLayer[PostgreSQL RESTRICTIVE RLS Evaluation]
        RLS_SAFE["Policy: p_safeguarding_cases_access\n(current_setting('app.current_role') IN ('safeguarding_officer', 'safeguarding_lead')\nAND assigned_officer_id = current_setting('app.current_user_id')::uuid)"]
        RLS_PRO["Policy: p_credential_documents_access\n(current_setting('app.current_role') = 'compliance_officer'\nOR professional_id = current_setting('app.current_user_id')::uuid)"]
        RLS_INTAKE["Policy: p_intake_responses_access\n(client_id = current_setting('app.current_user_id')::uuid\nOR assigned_pro_id = current_setting('app.current_user_id')::uuid)"]
    end

    subgraph IsolatedTables[Isolated High-Risk Tables]
        T_SAFE[("safeguarding_cases\nsafeguarding_evidence")]
        T_CRED[("credential_documents")]
        T_INTAKE[("intake_responses\nconsultation_notes")]
    end

    REQ_ADMIN -- "SELECT * FROM safeguarding_cases" --> RLS_SAFE
    RLS_SAFE -- "Evaluates FALSE\n(platform_admin explicitly barred)" --> DENY1["DENIED: 0 Rows Returned"]

    REQ_SAFE -- "SELECT * FROM safeguarding_cases" --> RLS_SAFE
    RLS_SAFE -- "Evaluates TRUE (Assigned case)" --> T_SAFE

    REQ_CLIENT -- "SELECT * FROM credential_documents" --> RLS_PRO
    RLS_PRO -- "Evaluates FALSE" --> DENY2["DENIED: 0 Rows Returned"]

    REQ_PRO -- "SELECT * FROM credential_documents" --> RLS_PRO
    RLS_PRO -- "Evaluates TRUE (Own credentials)" --> T_CRED

    REQ_ADMIN -- "SELECT * FROM intake_responses" --> RLS_INTAKE
    RLS_INTAKE -- "Evaluates FALSE (Admin barred from clinical notes)" --> DENY3["DENIED: 0 Rows Returned"]

    REQ_CLIENT -- "SELECT * FROM intake_responses" --> RLS_INTAKE
    RLS_INTAKE -- "Evaluates TRUE (Own intake)" --> T_INTAKE

    style RequestContexts fill:#fbe9e7,stroke:#d84315,stroke-width:1px
    style PostgresRLSLayer fill:#fff8e1,stroke:#f57f17,stroke-width:2px
    style IsolatedTables fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style DENY1 fill:#ffebee,stroke:#c62828,stroke-width:1px
    style DENY2 fill:#ffebee,stroke:#c62828,stroke-width:1px
    style DENY3 fill:#ffebee,stroke:#c62828,stroke-width:1px
```

---

## 7. Interface Invariants & Architectural Assertions

1. **Non-Clinical Interaction Boundary:** Registering an account or viewing a public professional profile creates **zero rows** in `client_professional_relationships`. A clinical relationship is instantiated strictly upon completed booking and mutual clinical intake consent (Group D).
2. **Zero Superuser Bypass on Safeguarding:** Tables `safeguarding_cases`, `safeguarding_evidence`, and `safeguarding_notes` are configured with PostgreSQL `ALTER TABLE ... FORCE ROW LEVEL SECURITY`. Even database connection roles with superuser privileges cannot bypass the restrictive RLS policies in production application pools.
3. **Session Checkin Sanitization:** Every connection returning to the SQLAlchemy connection pool fires the checkin event listener:
   ```python
   @event.listens_for(engine, "checkin")
   def receive_checkin(dbapi_connection, connection_record):
       cursor = dbapi_connection.cursor()
       cursor.execute("RESET ALL;")
       cursor.close()
   ```
   This guarantees that subsequent HTTP requests executed on the reused connection will never read leftover GUC parameters (`app.current_user_id` or `app.current_role`).
4. **Zero Binaries in Database:** As documented in the ERD, `UserProfile`, `CredentialDocument`, and `AuthSession` store zero image or document binary data. All file assets reside in private Cloudflare R2 object storage referenced via immutable SHA-256 digests and signed URLs.
