# BE-WS13: Audit Event Architecture & Cryptographic Integrity Specification

**Document Reference**: `docs/specifications/wave1_group_f/08_Audit_Event_Architecture.md`  
**Workstream**: BE-WS13 (Communication & Operational Shared Services) / Governance Domain  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Governance, Audit & Security)  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M3)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T15:45:00Z  
**Governing Baselines**: Phase 4 Technical Architecture Specification, Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py:237-257`, PostgreSQL Security Hardening `roles.sql`, Kenya Data Protection Act 2019 (Sec. 29, 30, 40), ISO/IEC 27001:2022 Control A.8.15 (Logging).

---

## 1. Executive Summary & Core Objectives

### 1.1 Executive Summary
The PsychHub digital mental health platform operates in a highly regulated domain where data confidentiality, accountability, and clinical evidence integrity are paramount. The Audit Event Architecture specifies a centralized, immutable, and cryptographically verifiable audit logging pipeline across all modular monolith workstreams (Groups A through F).

This specification addresses the critical security challenge of audit trail immutability in standard relational database environments: preventing retrofitted modification, undetectable row tampering, or unauthorized administrative deletion. While physical database columns in Phase 5 baseline cannot be altered during Wave 1, this specification introduces a backward-compatible, mathematical **SHA-256 cryptographic hash-chaining protocol** encapsulated entirely within the existing `audit_events.metadata_json` column. Coupled with PostgreSQL least-privilege security configurations (`NOBYPASSRLS`, revoking `UPDATE`/`DELETE` grants from runtime roles), PsychHub achieves forensic-grade, tamper-evident audit logging conforming to the Kenya Data Protection Act 2019 and international medical information security standards.

### 1.2 Core Architectural Objectives
1. **Universal Event Ingestion Pipeline**: Deliver a standardized audit event envelope and FastAPI middleware interceptor capturing complete actor attribution, resource identification, operational verbs, correlation IDs, and execution outcomes across all platform mutations.
2. **Cryptographic SHA-256 Hash Chaining**: Formally define an append-only forward hash chain ($H_i = \text{SHA-256}(H_{i-1} \parallel \dots)$) stored within `metadata_json`, providing instant detection of row alteration, deletion, or out-of-band insertion.
3. **Database-Level Immutability Controls**: Enforce absolute immutability on `audit_events` via PostgreSQL permissions (`roles.sql`), preventing application-level or privileged modifications.
4. **Comprehensive Platform Taxonomy**: Establish a canonical catalog of event types covering Identity, Professional Vetting, Programme Moderation, Support, Complaints, Safeguarding, Privacy, Retention, and Financial Ledger operations.
5. **Independent Forensic Verification**: Provide deterministic verification algorithms and toolchains capable of traversing the chain, validating mathematical integrity, and outputting audit attestation certificates.
6. **Strict Clinical & Secret Redaction**: Enforce data minimization at the ingestion middleware layer, ensuring no client health narratives, psychiatric symptoms, passwords, payment PINs, or cloud storage presigned tokens are logged in metadata.

---

## 2. Ingestion Pipeline & Architecture

### 2.1 Monolithic Placement & Request Interception Topology

The audit event capture occurs synchronously within the database transaction boundary or asynchronously via a guaranteed durable queue interface, depending on the criticality of the event. All administrative mutations and sensitive governance transitions MUST be recorded within the same transaction that applies the mutation.

```
       ┌────────────────────────────────────────────────────────┐
       │                HTTP Request / Background Task          │
       │     (X-Correlation-ID, Bearer JWT, Client IP, UA)      │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             FastAPI Audit Context Middleware            │
       │ - Extracts Actor Context (user_id, active_role)        │
       │ - Captures Request Context (ip_address, user_agent)    │
       │ - Establishes / Propagates Correlation ID (UUID v4)    │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │           Domain Service Business Logic Execution       │
       │     (e.g., User Status Change, Hold Placement)         │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │               Audit Trail Service Hook                 │
       │ - Generates Event UUID                                 │
       │ - Applies Clinical & Secret Redaction Filters          │
       │ - Retrieves Tail Hash (H_{i-1}) with Row Lock           │
       │ - Computes H_i = SHA-256(H_{i-1} || Normalized Payload)│
       │ - Packages {"chain_seq", "prev_hash", "hash"}          │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             PostgreSQL Session (psychhub_db)           │
       │ - INSERT INTO audit_events                             │
       │ - COMMIT Transaction (Atomic with Domain Mutation)     │
       └────────────────────────────────────────────────────────┘
```

### 2.2 Execution Guarantee Models

1. **Transactional Synchronous Mode (Mandatory for Governance & Administration)**:
   - Applied to: User suspension, role changes, credential verification, complaints sanctions, safeguarding actions, retention holds, and DSR state mutations.
   - Mechanism: The audit row is created within the identical `AsyncSession` transaction. If the audit log insertion fails (e.g., hash sequence conflict or disk constraint), the entire domain transaction rolls back. No administrative action may persist without an audit record.
2. **Asynchronous Batched Mode (High-Volume Non-Privileged Telemetry)**:
   - Applied to: Read operations, search queries, notification delivery acknowledgements.
   - Mechanism: Dispatched through the background worker interface (`BE-WS13` queue contract) to avoid adding database latency to consumer-facing read endpoints.

---

## 3. Database Schema Mapping & Storage Specification

### 3.1 Authoritative Model: `audit_events`
The table is physically defined in Phase 5 baseline model `psychhub_db.models.audit.AuditEvent` and created in Alembic migration `031e6e8c762e_initial_schema.py` (lines 237–257).

| Column Name | Physical SQL Type | Nullable | Default | Constraints & Indexes | Description & Governance Purpose |
|---|---|---|---|---|---|
| `id` | `UUID` | No | `uuid.uuid4` | `pk_audit_events` | Globally unique event identifier (UUID v4). |
| `event_type` | `VARCHAR(64)` | No | — | — | Canonical dot-delimited taxonomy code (e.g. `retention.hold_placed`). |
| `actor_user_id` | `UUID` | Yes | — | FK -> `users.id` (ON DELETE SET NULL), Index (`ix_audit_events_actor`) | UUID of acting principal; NULL for anonymous or system daemon actions. |
| `actor_role` | `VARCHAR(64)` | No | — | — | Active RBAC role assumed during action (e.g. `compliance_officer`). |
| `action` | `VARCHAR(64)` | No | — | — | Operational verb performed (`create`, `update`, `suspend`, `release`). |
| `resource_type` | `VARCHAR(64)` | No | — | Index (`ix_audit_events_resource` col 1) | Target entity category (e.g. `data_retention_hold`, `user`). |
| `resource_id` | `VARCHAR(128)` | No | — | Index (`ix_audit_events_resource` col 2) | Primary key or reference of target entity as string. |
| `outcome` | `VARCHAR(16)` | No | `'success'` | Check: `outcome IN ('success', 'failure', 'denied', 'error')` | Operational result of the attempted action. |
| `correlation_id` | `UUID` | No | `uuid.uuid4` | Index (`ix_audit_events_correlation`) | Distributed tracing ID linking frontend, API, and background logs. |
| `ip_address` | `VARCHAR(45)` | No | — | — | Originating client IPv4 or IPv6 address. |
| `user_agent` | `TEXT` | Yes | — | — | HTTP client user-agent string (sanitized, max 512 chars). |
| `metadata_json` | `TEXT` | Yes | — | — | Valid JSON storing contextual diffs, redacted payload, and cryptographic chain. |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | Index (`ix_audit_events_actor` col 2) | Exact UTC timestamp of event generation. |

### 3.2 Immutability Guarantees at the Database Engine Level
To satisfy ISO/IEC 27001 Control A.8.15 and Kenya DPA 2019 evidentiary requirements, the `audit_events` table is protected by three layers of database-level hardening:

1. **Role Grant Restrictions (`database/src/psychhub_db/security/roles.sql`)**:
   - The runtime application user `db_app` is granted `SELECT, INSERT` on `audit_events`.
   - `UPDATE` and `DELETE` privileges are strictly withheld.
   - The reporting role `db_reporting` has `SELECT` only.
2. **PostgreSQL Row-Level Security (`NOBYPASSRLS`)**:
   - `db_app` is explicitly created with `NOBYPASSRLS`. Application connections cannot bypass table security policies.
3. **Database Mutation Rejection Trigger**:
   An immutable trigger rejects any update or delete statement at the database engine level, even if an elevated role attempts modification:
   ```sql
   CREATE OR REPLACE FUNCTION trg_fn_prevent_audit_tampering()
   RETURNS TRIGGER AS $$
   BEGIN
       RAISE EXCEPTION 'SECURITY VIOLATION: audit_events table is append-only. UPDATE and DELETE statements are strictly prohibited.'
           USING ERRCODE = '28000';
   END;
   $$ LANGUAGE plpgsql;

   CREATE TRIGGER trg_audit_events_immutability
   BEFORE UPDATE OR DELETE ON audit_events
   FOR EACH ROW
   EXECUTE FUNCTION trg_fn_prevent_audit_tampering();
   ```

---

## 4. Cryptographic Hash-Chaining Protocol

### 4.1 Theoretical Foundation & Chaining Model
A common vulnerability in relational audit logs is "silent row alteration" or "deletion by database administrators." Cryptographic hash chaining solves this by establishing a blockchain-style, forward-linked cryptographic proof of sequence.

Each audit event row $E_i$ incorporates the SHA-256 hash $H_{i-1}$ of the immediately preceding row. Any modification, insertion, or deletion of a historical row invalidates the hash $H_k$ for all subsequent rows $k \ge i$, producing an instantly detectable integrity break.

### 4.2 Storage Format within `metadata_json`
Because the Phase 5 schema defines `metadata_json` as a `TEXT` field, we store the hash chaining metadata within a reserved top-level `_integrity` object inside the JSON payload. This maintains 100% schema backward-compatibility.

```json
{
  "_integrity": {
    "version": "1.0",
    "chain_seq": 10452,
    "prev_hash": "b4c8a2e5f10967399a0e668bc56e792da0e28f3c7b39f6c770c6a512df8e4720",
    "hash": "8f9a2e347510b1d03c004a52efc150bb6d3f253722a2789c6767cbdf95574c85"
  },
  "context": {
    "reason": "Administrative suspension due to regulatory inquiry",
    "prior_status": "active",
    "new_status": "suspended"
  }
}
```

### 4.3 Mathematical Formulation & Canonical Serialization

#### 4.3.1 The Genesis Block ($E_0$)
The genesis record for the PsychHub platform audit chain is initialized with a standardized constant:
$$\text{Genesis Hash } H_0 = \text{"0000000000000000000000000000000000000000000000000000000000000000"}$$
$$\text{Genesis Sequence } S_0 = 0$$

#### 4.3.2 Canonical Input String Construction
For event $E_i$ where $i \ge 1$:
The integrity digest $H_i$ is computed over a strictly ordered, UTF-8 encoded canonical string containing the essential immutable attributes of the event:

$$\text{DigestInput}_i = H_{i-1} \parallel \text{chain\_seq} \parallel \text{id} \parallel \text{event\_type} \parallel \text{actor\_user\_id} \parallel \text{actor\_role} \parallel \text{action} \parallel \text{resource\_type} \parallel \text{resource\_id} \parallel \text{outcome} \parallel \text{correlation\_id} \parallel \text{created\_at\_iso} \parallel \text{context\_hash}$$

Where:
- $\parallel$ represents the pipe separator delimiter (`|`).
- `prev_hash`: $H_{i-1}$ formatted as 64 lowercase hexadecimal characters.
- `chain_seq`: Positive integer representing the strictly increasing event sequence number ($S_i = S_{i-1} + 1$).
- `actor_user_id`: Lowercase UUID string, or `"NULL"` if `None`.
- `created_at_iso`: UTC ISO 8601 string formatted with microsecond precision: `YYYY-MM-DDTHH:MM:SS.ffffffZ`.
- `context_hash`: $\text{SHA-256}(\text{CanonicalContextJSON})$, where context JSON is serialized with sorted keys, zero whitespace separators (`separators=(',', ':')`), and excluding the `_integrity` object.

#### 4.3.3 Hash Computation
$$H_i = \text{SHA-256}(\text{DigestInput}_i)$$

### 4.4 Concurrency Control & Sequence Allocation
To ensure strict sequence ordering without bottle-necking transaction throughput, the application uses an atomic PostgreSQL sequence:

```sql
CREATE SEQUENCE IF NOT EXISTS seq_audit_chain_seq START WITH 1 INCREMENT BY 1;
```

When an audit transaction begins:
1. `chain_seq` is obtained via `SELECT nextval('seq_audit_chain_seq')`.
2. The latest committed row's hash is obtained using a lightweight advisory lock or dedicated tail pointer record:
   ```sql
   SELECT metadata_json FROM audit_events ORDER BY created_at DESC, id DESC LIMIT 1 FOR UPDATE;
   ```
3. The new hash $H_i$ is calculated and written with the audit event.

---

## 5. Event Taxonomy Matrix

The audit event taxonomy uses a standardized dot-delimited format: `<domain>.<entity>.<action>`.

| Domain | Event Type Code | Action Verb | Resource Type | Monitored Scope & Trigger |
|---|---|---|---|---|
| **Identity & Auth** | `auth.session.created` | `login` | `auth_sessions` | User login (password, MFA). Captures IP and user agent. |
| | `auth.session.failed` | `authenticate` | `users` | Failed login attempt. Increments failed attempt counter. |
| | `auth.session.revoked` | `revoke` | `auth_sessions` | Manual or administrative session invalidation. |
| | `auth.lockout.applied` | `lock` | `users` | Account locked after 5 consecutive failed attempts. |
| | `auth.lockout.cleared` | `unlock` | `users` | Administrative unlocking of locked account. |
| **User & Staff RBAC** | `user.account.status_changed` | `change_status` | `users` | Account status mutation (`active`, `suspended`, `deactivated`). |
| | `user.role.assigned` | `assign_role` | `user_roles` | Elevation of user privilege; staff role grant. |
| | `user.role.revoked` | `revoke_role` | `user_roles` | Revocation of operational administrative role. |
| **Professional Review** | `professional.application.reviewed` | `review` | `professional_applications` | Staff vetting decision (`approved`, `rejected`). |
| | `professional.credential.verified` | `verify` | `credential_verifications` | Board lookup outcome (KPA, KMPDC, KCPA). |
| | `professional.authorization.issued` | `authorize` | `professional_authorizations` | Practice license authorization window granted. |
| | `professional.authorization.suspended` | `suspend` | `professional_authorizations` | Disciplinary practice suspension (decoupled from User). |
| **Content Moderation**| `moderation.case.opened` | `open` | `moderation_cases` | Flagging of programme, lesson, or resource. |
| | `moderation.action.taken` | `unpublish` / `warn` | `moderation_actions` | Marketplace takedown preserving curriculum structure. |
| **Support Operations**| `support.ticket.assigned` | `assign` | `ticket_assignments` | Delegation of ticket to support agent. |
| | `support.ticket.resolved` | `resolve` | `support_tickets` | Formal closing of client support inquiry. |
| | `support.ticket.escalated_sg` | `escalate_sg` | `support_tickets` | Blind escalation from support to safeguarding. |
| **Formal Complaints** | `complaints.complaint.reviewed` | `review` | `complaint_reviews` | Formal finding and sanction against practitioner. |
| | `complaints.sanction.imposed` | `impose_sanction` | `complaints` | Refund order, warning, or board referral. |
| **Safeguarding** | `safeguarding.case.opened` | `create` | `safeguarding_cases` | High-risk incident logged; triggers auto-hold. |
| | `safeguarding.officer.assigned` | `assign` | `safeguarding_assignments` | Designated officer assignment. |
| | `safeguarding.case.escalated` | `escalate` | `safeguarding_cases` | External statutory referral (Police, Child Protection). |
| | `safeguarding.case.closed` | `close` | `safeguarding_cases` | Final resolution; hold release eligibility. |
| **Privacy & DSR** | `privacy.notice.activated` | `activate` | `privacy_notice_versions` | Release of new statutory privacy policy version. |
| | `privacy.notice.acknowledged` | `acknowledge` | `privacy_acknowledgements` | Client explicit acceptance of privacy notice. |
| | `privacy.dsr.received` | `receive` | `data_subject_requests` | Formal DSR lodged; sets 30-day statutory countdown. |
| | `privacy.dsr.identity_verified` | `verify_id` | `data_subject_requests` | Step-up OTP verification completed. |
| | `privacy.dsr.completed` | `fulfill` | `data_subject_requests` | Lawful fulfillment (access pack, anonymization). |
| | `privacy.dsr.rejected` | `reject` | `data_subject_requests` | Rejection due to active hold or statutory retention. |
| **Retention & Holds** | `retention.hold.placed` | `place_hold` | `data_retention_holds` | Legal, safeguarding, or regulatory hold active. |
| | `retention.hold.released` | `release_hold` | `data_retention_holds` | Authorized hold release by Compliance Lead. |
| | `retention.lifecycle.purged` | `purge` | `data_lifecycle_events` | Statutory expiration purge of telemetry or R2 assets. |
| **Platform Config** | `platform.setting.updated` | `update` | `platform_settings` | Modification of platform configuration value. |
| | `platform.announcement.broadcast` | `broadcast` | `announcements` | Publishing system-wide operational banner. |

---

## 6. Clinical Redaction & Data Sanitization Rules

In compliance with Section 29 of the Kenya Data Protection Act 2019 (Principles of data protection) and international medical privacy regulations, the audit pipeline must strictly enforce data minimization.

### 6.1 Permitted vs. Prohibited Metadata Attributes

| Metadata Content Category | Inclusion Status | Strict Rule & Rationale |
|---|---|---|
| **Actor Attribution** (user_id, active_role, IP, user-agent) | **MANDATORY** | Required for legal accountability and chain of custody. |
| **Resource Attribution** (entity_type, entity_id) | **MANDATORY** | Required to identify target entity without exposing its contents. |
| **Operational Reason / Rationale** | **PERMITTED** | Must state administrative purpose (e.g. "Suspected fraud", "License expired"). |
| **Entity State Diffs** (e.g. `status: "open" -> "suspended"`) | **PERMITTED** | Permitted ONLY for non-sensitive operational fields. |
| **Client Clinical Intake Answers** | **STRICTLY PROHIBITED** | Under NO circumstances may symptoms, trauma history, or health responses enter logs. |
| **Therapist Clinical Session Notes** | **STRICTLY PROHIBITED** | Protected health data; confidential doctor-patient privilege. |
| **Safeguarding Case Detailed Narrative** | **STRICTLY PROHIBITED** | Specific allegations, abuse details, or minor names must never enter `audit_events`. |
| **Passwords, Hashes & Auth Tokens** | **STRICTLY PROHIBITED** | Zero credentials policy. Passwords, JWTs, and refresh tokens must be completely scrubbed. |
| **M-Pesa PINs & Mobile Money Secrets** | **STRICTLY PROHIBITED** | PCI-DSS / CBK financial security mandate. |
| **Cloudflare R2 Presigned URLs** | **STRICTLY PROHIBITED** | Presigned query parameters contain temporary access keys; only bare object keys are permitted. |

### 6.2 Application-Layer Sanitization Filter Implementation
Every event payload passed to the audit logging service passes through a recursive sanitization filter before serialization:

```python
import re
from typing import Any, Dict

SENSITIVE_FIELD_PATTERNS = re.compile(
    r"(password|token|secret|pin|authorization|bearer|cookie|ssn|national_id|intake_response|clinical_note)",
    re.IGNORECASE
)

def sanitize_audit_metadata(data: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively scrub sensitive keys and credential patterns from metadata JSON."""
    sanitized = {}
    for key, value in data.items():
        if SENSITIVE_FIELD_PATTERNS.search(key):
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_audit_metadata(value)
        elif isinstance(value, str) and ("http" in value and "X-Amz-Signature" in value):
            # Strip Cloudflare R2 / AWS S3 presigned URL tokens
            sanitized[key] = value.split("?")[0]
        else:
            sanitized[key] = value
    return sanitized
```

---

## 7. Verification & Integrity Audit Algorithm

### 7.1 Chain Validation Procedure
The compliance team or independent auditor runs the mathematical verification routine to validate the entire sequence or a specific range of audit logs.

```python
import hashlib
import json
from typing import List, Tuple
from uuid import UUID

def verify_audit_chain(records: List[dict]) -> Tuple[bool, int, str]:
    """
    Validates cryptographic hash chain across an ordered sequence of audit_events.
    Returns: (is_valid: bool, broken_sequence_id: int, error_description: str)
    """
    GENESIS_HASH = "0000000000000000000000000000000000000000000000000000000000000000"
    expected_prev_hash = GENESIS_HASH
    expected_seq = 1

    for row in records:
        meta = json.loads(row["metadata_json"] or "{}")
        integrity = meta.get("_integrity")
        
        if not integrity:
            return False, row["id"], "Missing _integrity block in metadata_json"
            
        current_seq = integrity.get("chain_seq")
        prev_hash = integrity.get("prev_hash")
        stored_hash = integrity.get("hash")
        
        # 1. Verify Sequence Continuity
        if current_seq != expected_seq:
            return False, current_seq, f"Sequence gap: expected {expected_seq}, found {current_seq}"
            
        # 2. Verify Forward Hash Linkage
        if prev_hash != expected_prev_hash:
            return False, current_seq, f"Hash link broken at seq {current_seq}: expected prev_hash {expected_prev_hash}, found {prev_hash}"
            
        # 3. Recompute Context Hash
        context_payload = {k: v for k, v in meta.items() if k != "_integrity"}
        context_json = json.dumps(context_payload, sort_keys=True, separators=(',', ':'))
        context_hash = hashlib.sha256(context_json.encode('utf-8')).hexdigest()
        
        # 4. Reconstruct Canonical String
        actor_id_str = str(row["actor_user_id"]) if row["actor_user_id"] else "NULL"
        created_at_iso = row["created_at"].strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        
        canonical_input = (
            f"{prev_hash}|{current_seq}|{row['id']}|{row['event_type']}|"
            f"{actor_id_str}|{row['actor_role']}|{row['action']}|"
            f"{row['resource_type']}|{row['resource_id']}|{row['outcome']}|"
            f"{row['correlation_id']}|{created_at_iso}|{context_hash}"
        )
        
        # 5. Verify Cryptographic Digest
        computed_hash = hashlib.sha256(canonical_input.encode('utf-8')).hexdigest()
        if computed_hash != stored_hash:
            return False, current_seq, f"Tamper detected at seq {current_seq}: computed {computed_hash} != stored {stored_hash}"
            
        # Advance state
        expected_prev_hash = stored_hash
        expected_seq += 1

    return True, 0, "Audit trail integrity verified successfully"
```

### 7.2 Failure Invalidation & Anomaly Response
If the verification routine detects a mismatch:
1. **Immediate Security Escalation**: An alert is dispatched to the Chief Technology Officer, Lead Security Architect, and Data Protection Officer.
2. **Read-Only Containment**: If the breach indicates an unauthorized database modification, the application may enter an emergency read-only containment state.
3. **Forensic Snapshot**: A database WAL (Write-Ahead Log) snapshot is captured immediately to identify the precise database transaction and timestamp of the unauthorized change.

---

## 8. Shared Contracts & API Interfaces

### 8.1 Pydantic v2 Contract: `AuditEventEnvelope`
Consumable across Groups A through F:

```python
from datetime import datetime
from typing import Any, Dict, Literal, Optional
from uuid import UUID, uuid4
from pydantic import BaseModel, Field, IPvAnyAddress

class AuditIntegrityBlock(BaseModel):
    version: str = Field("1.0", description="Integrity protocol version")
    chain_seq: int = Field(..., description="Monotonically increasing sequence number")
    prev_hash: str = Field(..., min_length=64, max_length=64, description="Previous row SHA-256")
    hash: str = Field(..., min_length=64, max_length=64, description="Current row SHA-256")

class AuditEventEnvelope(BaseModel):
    """Universal consumable contract for audit event logging across PsychHub backend."""
    id: UUID = Field(default_factory=uuid4, description="Unique event identifier")
    event_type: str = Field(..., max_length=64, pattern=r"^[a-z0-9_]+\.[a-z0-9_]+\.[a-z0-9_]+$")
    actor_user_id: Optional[UUID] = Field(None, description="User who initiated action; None for system")
    actor_role: str = Field(..., max_length=64, description="Active role of the actor")
    action: str = Field(..., max_length=64, description="Operational verb performed")
    resource_type: str = Field(..., max_length=64, description="Target entity model or domain")
    resource_id: str = Field(..., max_length=128, description="Target entity ID or business reference")
    outcome: Literal["success", "failure", "denied", "error"] = Field("success")
    correlation_id: UUID = Field(default_factory=uuid4, description="Distributed correlation ID")
    ip_address: str = Field(..., max_length=45, description="Client IPv4 or IPv6 address")
    user_agent: Optional[str] = Field(None, description="HTTP user agent")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Redacted operational context")
    created_at: datetime = Field(..., description="UTC timestamp of occurrence")

    model_config = {"frozen": True}
```

### 8.2 Operational Query API Endpoints

FastAPI Router Prefix: `/api/v1/governance/audit-events`  
Access Control: Restricted exclusively to `compliance_officer` or `platform_admin`.

1. **`GET /api/v1/governance/audit-events`**:
   - Query Parameters: `event_type`, `actor_user_id`, `resource_type`, `resource_id`, `correlation_id`, `outcome`, `from_date`, `to_date`, `page`, `page_size`.
   - Response: Paginated list of audit events with integrity status indicators.
2. **`GET /api/v1/governance/audit-events/{id}`**:
   - Fetches individual audit event, including complete parsed metadata JSON and integrity block.
3. **`POST /api/v1/governance/audit-events/verify-chain`**:
   - Triggers on-demand cryptographic chain verification across a sequence range.
   - Response:
     ```json
     {
       "status": "verified",
       "verified_count": 54200,
       "first_seq": 1,
       "last_seq": 54200,
       "latest_hash": "8f9a2e347510b1d03c004a52efc150bb6d3f253722a2789c6767cbdf95574c85",
       "tamper_detected": false
     }
     ```

---

## 9. Testing Scenarios & Verification Methods

1. **Test Scenario 1: Hash Chain Continuity**:
   - Insert 10 consecutive audit events. Execute `verify_audit_chain()`. Confirm return `(True, 0, ...)`.
2. **Test Scenario 2: Tamper Detection on Row Attribute Alteration**:
   - Manually modify `action` on row 5 via SQL. Re-run verification. Confirm detection: `Tamper detected at seq 5`.
3. **Test Scenario 3: Tamper Detection on Row Deletion**:
   - Delete row 4 via test connection. Re-run verification. Confirm detection: `Sequence gap: expected 4, found 5`.
4. **Test Scenario 4: Secret Sanitization Verification**:
   - Emit audit event with metadata containing `{"password": "Secret123!", "auth_token": "ey..."}`.
   - Query database: assert metadata contains `{"password": "[REDACTED]", "auth_token": "[REDACTED]"}`.
5. **Test Scenario 5: Database Immutability Trigger Enforcement**:
   - Execute `UPDATE audit_events SET outcome = 'failure' WHERE id = :id`.
   - Assert database error code `28000` is raised with rejection message.
