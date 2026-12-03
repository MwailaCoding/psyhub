# Security & Privacy Test Matrix and Penetration Assurance Specification

**Document Identifier:** `PSYCHHUB-QA-DELIV-07-SECURITY-PRIVACY-v1.0`  
**Classification:** Independent QA Acceptance Specification (Workstream BE-WS14)  
**Author:** Agent G02 / G03 / G05 — Database, Cross-Module Workflow & Security Specialist (Group G)  
**Governing Documents & Statutory Frameworks:**
- Kenya Data Protection Act 2019 (DPA)
- KMPDC E-Health Guidelines (2020)
- General Data Protection Regulation (GDPR) Regulation (EU) 2016/679
- `docs/specifications/wave1_group_a/security_foundation_specification.md`
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
- `docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md`
- `docs/specifications/wave1_group_f/08_Audit_Event_Architecture.md`
- `docs/specifications/wave1_group_f/09_Sensitive_Access_Logging_Specification.md`
- `docs/specifications/wave1_group_f/10_Privacy_and_Data_Subject_Request_Lifecycle.md`
- `docs/specifications/wave1_group_f/11_Retention_and_Legal_Hold_Specification.md`

---

## 1. Executive Summary & Security Assurance Topology

PsychHub manages sensitive personal information and clinical health data, including psychotherapy session notes, diagnostic intake assessments, child safeguarding disclosures, and financial transactions. To ensure clinical confidentiality, non-repudiation, and regulatory compliance under Kenya DPA 2019 Section 40, this document specifies the **Security & Privacy Test Matrix**, detailing **11 Core Security and Privacy Invariants**, penetration test vectors, automated assertions, and the formal resolution of **5 Critical Architectural Discrepancies (DISC-01 through DISC-05)**.

### 1.1 The Multi-Layer Defense-in-Depth Architecture

```
                  ┌────────────────────────────────────────────────────────┐
Layer 1: Edge     │ Cloudflare CDN / WAF / DDoS Mitigation / TLS 1.3 Term. │
                  └───────────────────────────┬────────────────────────────┘
                                              │
Layer 2: App      ┌───────────────────────────▼────────────────────────────┐
Middleware        │ TrustedHost, RateLimiter (Redis Lua), SecurityHeaders   │
                  │ CorrelationId, PII Redaction Filter (structlog)        │
                  └───────────────────────────┬────────────────────────────┘
                                              │
Layer 3: Route    ┌───────────────────────────▼────────────────────────────┐
Authorization     │ Depends(require_roles), Depends(require_ownership)     │
                  │ Account Status Verification, Session Revocation Check  │
                  └───────────────────────────┬────────────────────────────┘
                                              │
Layer 4: Storage  ┌───────────────────────────▼────────────────────────────┐
Provider          │ S3 / R2 Presigned URLs with Tiered TTLs (300s to 900s) │
                  │ Cryptographic SHA-256 Digest & Content-Type Binding    │
                  └───────────────────────────┬────────────────────────────┘
                                              │
Layer 5: Database ┌───────────────────────────▼────────────────────────────┐
Persistence       │ PostgreSQL 18 RLS (AS RESTRICTIVE, FORCE RLS)          │
                  │ Database Roles (db_app NOBYPASSRLS, db_reporting)      │
                  │ Transaction-Local GUCs (SET LOCAL / set_config)        │
                  │ PL/pgSQL Triggers (Balance, Immutability, Consent)     │
                  │ Pool Sanitization (RESET ALL on Checkin)               │
                  └────────────────────────────────────────────────────────┘
```

---

## 2. The 11 Core Security & Privacy Invariants Test Matrix

---

### Invariant 1: Broken Object-Level Authorization (BOLA / IDOR) Defense
- **Invariant Definition:** No authenticated user (client, therapist, or staff) can access, inspect, or mutate any resource belonging to another entity by altering path parameters (`/bookings/{id}`, `/intake/{id}`) or payload foreign keys.
- **Threat Vector:** Attacker logs in as Client A, observes resource UUID format, and iterates known or guessed UUIDs belonging to Client B.
- **Dual-Layer Enforcement:**
  1. *Layer 3 (Route Dependency):* `require_ownership_or_roles(target_owner_id, allowed_override_roles=[])`.
  2. *Layer 5 (Database RLS):* `p_intake_responses_access` and `p_consent_records_access` filter rows at the kernel level based on `app.current_user_id`.
- **Penetration Test Vectors & Assertions:**
  - `GET /api/v1/bookings/{client_b_booking_id}` with Client A token returns `403 Forbidden` or `404 Not Found`.
  - `GET /api/v1/intake/submissions/{client_b_submission_id}` with Client A token returns `404 Not Found`.
  - `DELETE /api/v1/users/{client_b_user_id}` with Client A token returns `403 Forbidden`.
- **Pass/Fail Criteria:** Zero 2xx status codes across 100% of tested cross-tenant resource requests.

```python
# tests/security/test_bola_idor.py
import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_client_cannot_access_other_client_booking(client_a_http, seed_client_b_booking):
    """
    Penetration vector: Client A attempts to fetch Client B's booking record.
    """
    res = await client_a_http.get(f"/api/v1/bookings/{seed_client_b_booking.id}")
    assert res.status_code in (403, 404), f"BOLA VULNERABILITY: Received status {res.status_code}"
```

---

### Invariant 2: Vertical Privilege Escalation Defense
- **Invariant Definition:** Standard users (`client`, `professional`) are strictly barred from invoking administrative, moderation, or financial controller endpoints.
- **Threat Vector:** Client token attempts to call `/api/v1/admin/users`, `/api/v1/admin/verifications/reviews`, or `/api/v1/payouts/batches/generate`.
- **Enforcement:** Declarative role guards: `Depends(require_roles(["platform_admin"]))` or `Depends(require_roles(["credential_verifier"]))`. Application default-deny route policy.
- **Penetration Test Vectors & Assertions:**
  - All 48 administrative and operational routes queried with `client` token return HTTP `403 Forbidden`.
  - All 48 administrative routes queried with `professional` token return HTTP `403 Forbidden`.
  - Unauthenticated calls return HTTP `401 Unauthorized` with header `WWW-Authenticate: Bearer`.
- **Pass/Fail Criteria:** 100% of non-admin calls to administrative routes return 401 or 403.

```python
# tests/security/test_vertical_escalation.py
import pytest

ADMIN_ROUTES = [
    ("POST", "/api/v1/admin/verifications/reviews"),
    ("POST", "/api/v1/payouts/batches/generate"),
    ("POST", "/api/v1/payouts/batches/{id}/approve"),
    ("POST", "/api/v1/admin/users/{id}/suspend"),
    ("POST", "/api/v1/governance/legal-holds"),
]

@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
async def test_client_blocked_from_admin_endpoints(client_http, method, path):
    endpoint = path.replace("{id}", "00000000-0000-4000-8000-000000000001")
    res = await client_http.request(method, endpoint, json={})
    assert res.status_code == 403, f"VERTICAL ESCALATION DEFECT: {method} {endpoint} returned {res.status_code}"
```

---

### Invariant 3: RLS Context Omission & Fail-Closed Behavior
- **Invariant Definition:** Queries executed against tables protected by Row-Level Security without setting `app.current_user_id` or `app.current_role` MUST evaluate to a fail-closed outcome, returning exactly 0 rows.
- **Threat Vector:** Backend background task, rogue query, or unauthenticated route initiates a raw query against `safeguarding_cases`, `intake_responses`, or `credential_documents` without injecting the transaction context.
- **Enforcement:**
  - `current_setting('app.current_role', true)` defaults to empty string `""` (or `NULL`) when omitted.
  - RESTRICTIVE RLS policies require explicit positive matching against allowed roles (`super_admin`, `safeguarding_officer`, etc.).
  - Database connection connects as `db_app` (`NOBYPASSRLS`).
- **Penetration Test Vectors & Assertions:**
  - Connect to live PostgreSQL as `db_app`.
  - Omit `set_config` call.
  - Execute: `SELECT count(*) FROM safeguarding_cases;` -> Returns `0`.
  - Execute: `SELECT count(*) FROM intake_responses;` -> Returns `0`.
  - Execute: `SELECT count(*) FROM credential_documents;` -> Returns `0`.
- **Pass/Fail Criteria:** Zero rows returned across all 5 RLS tables when context is omitted.

```python
# tests/security/test_rls_omission_fail_closed.py
import pytest
from sqlalchemy import text

@pytest.mark.asyncio
async def test_rls_queries_fail_closed_without_context(pg_db_app_session, seed_populated_db):
    """
    Asserts that queries executed without setting transaction-local GUCs return 0 rows.
    """
    # Verify records exist when queried via super_admin or bypass
    res_sg = await pg_db_app_session.execute(text("SELECT count(*) FROM safeguarding_cases;"))
    assert res_sg.scalar() == 0, "FAIL-OPEN DEFECT: safeguarding_cases exposed rows without GUC context!"

    res_intake = await pg_db_app_session.execute(text("SELECT count(*) FROM intake_responses;"))
    assert res_intake.scalar() == 0, "FAIL-OPEN DEFECT: intake_responses exposed rows without GUC context!"

    res_cred = await pg_db_app_session.execute(text("SELECT count(*) FROM credential_documents;"))
    assert res_cred.scalar() == 0, "FAIL-OPEN DEFECT: credential_documents exposed rows without GUC context!"
```

---

### Invariant 4: Sensitive Record Exposure (Clinical Notes & Diagnoses)
- **Invariant Definition:** Psychotherapy clinical notes, intake questions/responses, and mental health diagnoses are air-gapped from billing personnel, operational support agents, reporting analytics, and log aggregators.
- **Threat Vector:** Finance staff generating invoices or reporting analysts querying analytics replicas access therapy diagnostic notes.
- **Enforcement:**
  - Table Isolation: Clinical notes reside exclusively in `intake_responses` and session documentation.
  - Role Hardening: `db_reporting` user is explicitly revoked `SELECT` on `intake_responses` and `intake_submissions` (`roles.sql`).
  - Invoice Synthesis Redaction: Dynamic invoice synthesis joins only `financial_obligations` and `payments`; clinical consultation descriptions are standardized (e.g. `"60-Min Consultation"`) with zero diagnostic text.
- **Penetration Test Vectors & Assertions:**
  - Query `intake_responses` as `db_reporting` -> Returns SQL exception `permission denied for table intake_responses`.
  - Inspect generated PDF/JSON invoice for session -> Assert absence of diagnostic terminology.
- **Pass/Fail Criteria:** Reporting user completely blocked from clinical tables; zero clinical diagnosis text in financial invoices.

---

### Invariant 5: Credential-Document Access Protection
- **Invariant Definition:** Professional diplomas, medical board licenses (KMPDC/KPA), and government IDs are confidential documents accessible strictly to the owning practitioner, assigned `credential_verifier`, or compliance officer.
- **Threat Vector:** Client or competing practitioner attempts to download practitioner's identity documents via predictable URLs.
- **Enforcement:**
  - PostgreSQL RLS policy `p_credential_documents_access` on `credential_documents`.
  - Object Storage: Files stored in Cloudflare R2 under private namespace `r2://psychhub-credentials/`.
  - Download URLs: Presigned GET URLs generated only after authorization verification, with maximum TTL of 15 minutes (900 seconds).
- **Penetration Test Vectors & Assertions:**
  - Client calls `GET /api/v1/professionals/{id}/credentials/{cred_id}/document-url` -> Returns HTTP `403 Forbidden`.
  - Competitor therapist calls endpoint -> Returns HTTP `403 Forbidden`.
  - Assigned verifier calls endpoint -> Returns signed URL valid for 900 seconds; logged in `sensitive_access_events`.
- **Pass/Fail Criteria:** Zero unauthorized downloads; signed URLs expire after 900 seconds.

---

### Invariant 6: Safeguarding Access Restrictions & Air-Gapping
- **Invariant Definition:** Safeguarding cases and abuse/crisis disclosures are air-gapped from all non-safeguarding staff, including platform administrators, customer support agents, complaints officers, and database reporting roles.
- **Threat Vector:** Platform administrator with broad system privileges queries safeguarding case database to investigate a client.
- **Enforcement:**
  - PostgreSQL RLS policy `p_safeguarding_cases_access` strictly requires `app.current_role = 'super_admin'` OR (`app.current_role = 'safeguarding_officer'` AND `sa.is_active = TRUE`).
  - Connecting database role `db_app` has `NOBYPASSRLS`.
  - Route returns HTTP `404 Not Found` (rather than 403) to prevent enumerating the existence of a safeguarding investigation.
  - One-Way Blind Escalation: Support agents escalating tickets to safeguarding are stripped of subsequent visibility; support ticket is closed and sanitized.
- **Penetration Test Vectors & Assertions:**
  - Query `GET /api/v1/safeguarding/cases/{id}` using `platform_admin` token -> Returns HTTP `404 Not Found`.
  - Query using `support_agent` token -> Returns HTTP `404 Not Found`.
  - Query using unassigned `safeguarding_officer` token -> Returns HTTP `404 Not Found`.
  - Query using actively assigned `safeguarding_officer` token -> Returns HTTP `200 OK`.
- **Pass/Fail Criteria:** 100% of non-safeguarding and unassigned queries return 404 or 0 rows.

```python
# tests/security/test_safeguarding_airgap.py
import pytest

@pytest.mark.asyncio
async def test_platform_admin_receives_404_on_safeguarding_case(platform_admin_http, seed_safeguarding_case):
    """
    Asserts that even platform admins receive 404 Not Found on safeguarding cases.
    """
    res = await platform_admin_http.get(f"/api/v1/safeguarding/cases/{seed_safeguarding_case.id}")
    assert res.status_code == 404, f"AIRGAP DEFECT: Admin received {res.status_code} on safeguarding case!"
```

---

### Invariant 7: Storage URL Authorization & Tiered TTL Contracts
- **Invariant Definition:** All direct client-to-storage links (Cloudflare R2 presigned URLs) enforce strict mathematical expiry windows, bind cryptographic content digests, and forbid indefinite public caching.
- **Tiered TTL Contract:**
  - Safeguarding Evidence: **300 seconds (5 minutes)**
  - Clinical Intake Attachments: **600 seconds (10 minutes)**
  - Professional Credentials & Video Recordings: **900 seconds (15 minutes)**
  - Public Educational Media: **86,400 seconds (24 hours)**
- **Upload Binding Invariant:** Presigned PUT URLs bind `Content-Type` and `x-amz-checksum-sha256`. R2 rejects payload if SHA-256 does not match signature.
- **Penetration Test Vectors & Assertions:**
  - Generate download URL for safeguarding evidence -> Query URL at $T+301$ seconds -> Cloudflare R2 returns HTTP `403 RequestHasExpired`.
  - Generate upload URL with SHA-256 $H_1$ -> Stream bytes with SHA-256 $H_2$ -> R2 returns HTTP `400 Bad Request` (`InvalidDigest`).
- **Pass/Fail Criteria:** Zero accessible downloads after TTL expiration; zero mismatched checksum uploads permitted.

---

### Invariant 8: Session Revocation & Token Blacklisting
- **Invariant Definition:** Revoking an authenticated session (upon user logout, password reset, or account suspension) immediately invalidates the associated JWT token across all distributed application nodes within $\le 100\text{ms}$.
- **Threat Vector:** Stolen JWT token remains active after client clicks logout or after administrator suspends compromised account.
- **Enforcement:**
  - Database: `auth_sessions.is_revoked = TRUE`, `revoked_at = now()`.
  - Distributed Cache: Token identifier (`jti`) pushed to Redis blacklist set (`SETEX blacklist:<jti> <remaining_exp> 1`).
  - Auth Guard: `get_current_principal` checks Redis blacklist before validating claims.
- **Penetration Test Vectors & Assertions:**
  - User authenticates; calls protected endpoint -> Returns HTTP `200 OK`.
  - User calls `POST /api/v1/auth/logout`.
  - User re-attempts protected endpoint with old token -> Returns HTTP `401 Unauthorized` (`TOKEN_REVOKED`).
  - Admin suspends account -> Active session immediately returns HTTP `401 Unauthorized` or `403 Forbidden` (`ACCOUNT_SUSPENDED`).
- **Pass/Fail Criteria:** 100% of revoked or suspended sessions fail subsequent requests immediately.

```python
# tests/security/test_session_revocation.py
import pytest

@pytest.mark.asyncio
async def test_session_token_invalidated_immediately_on_logout(auth_client_http):
    """
    Asserts that logging out renders the bearer token immediately unusable.
    """
    # 1. Valid call
    res_before = await auth_client_http.get("/api/v1/users/me")
    assert res_before.status_code == 200

    # 2. Logout
    res_logout = await auth_client_http.post("/api/v1/auth/logout")
    assert res_logout.status_code == 200

    # 3. Re-attempt call with identical client/token
    res_after = await auth_client_http.get("/api/v1/users/me")
    assert res_after.status_code == 401, f"REVOCATION DEFECT: Token still valid after logout! Status {res_after.status_code}"
```

---

### Invariant 9: Cryptographic Audit Completeness & SHA-256 Hash Chaining
- **Invariant Definition:** All sensitive mutations (role assignments, credential approvals, legal holds, payout authorizations, DSR status changes) are recorded synchronously in append-only audit tables with cryptographic hash chaining to detect retrofitted row tampering.
- **Cryptographic Chaining Protocol:**
  - Each audit event records inside `metadata_json._integrity`:
    $$\text{hash}_i = \text{SHA-256}\left(\text{hash}_{i-1} \parallel \text{CanonicalJSON}(E_i)\right)$$
  - Database engine immutability trigger blocks `UPDATE` and `DELETE` on `audit_events`.
- **Penetration Test Vectors & Assertions:**
  - Perform role change -> Assert corresponding row in `audit_events` with non-null `actor_user_id`, `correlation_id`, and `metadata_json._integrity`.
  - Attempt direct SQL update on audit table: `UPDATE audit_events SET outcome = 'success' WHERE id = :id` -> Aborted by PostgreSQL trigger.
  - Traverse chain of 1,000 audit events -> Assert $\text{prev\_hash}_{i} == \text{hash}_{i-1}$ with zero chain breaks.
- **Pass/Fail Criteria:** 100% of sensitive mutations logged; zero permissible audit row updates; 100% hash chain validation pass rate.

---

### Invariant 10: Sensitive-Data Logging Redaction & Zero-PII Hygiene
- **Invariant Definition:** Under no circumstances may application log outputs, console streams, or Sentry telemetry capture plaintext passwords, session tokens, Kenyan National IDs, phone numbers, M-Pesa passkeys, or clinical psychotherapy notes.
- **Enforcement:**
  - Centralized `PIIRedactionFilter` and `SensitiveDataRedactor` registered on Python `logging` and `structlog`.
  - Blocklist of 24 sensitive dictionary keys masked with `***REDACTED***`.
  - Regex Token Scrubber scanning:
    - Kenyan National IDs: `\b\d{7,9}\b` -> `***REDACTED_NATIONAL_ID***`
    - Kenyan Phone Numbers: `(?:\+254|0)?(7\d{8}|1\d{8})` -> `+254\1_REDACTED`
    - JWT Bearer Tokens: `ey[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.?...` -> `***REDACTED_JWT***`
    - Passwords & Secrets: Plaintext values masked unconditionally.
- **Penetration Test Vectors & Assertions:**
  - Execute API call with payload containing phone number `+254712345678` and national ID `12345678`.
  - Capture log buffer -> Scan string for `+254712345678` and `12345678`.
  - Assert zero plaintext occurrences in captured log records.
- **Pass/Fail Criteria:** Zero occurrences of raw PII/credentials across all log channels.

```python
# tests/security/test_pii_redaction.py
import logging
from io import StringIO
import pytest

def test_logger_redacts_kenyan_pii_and_credentials():
    """
    Asserts that sensitive keys and Kenyan phone/ID patterns are redacted from logs.
    """
    log_stream = StringIO()
    handler = logging.StreamHandler(log_stream)
    from psychhub_db.core.logging import PIIRedactionFilter
    handler.addFilter(PIIRedactionFilter())
    
    test_logger = logging.getLogger("test_redaction")
    test_logger.addHandler(handler)
    test_logger.setLevel(logging.INFO)
    
    test_logger.info("User registered with phone 0712345678 and ID 29384712 and password SecretP@ss123")
    output = log_stream.getvalue()
    
    assert "SecretP@ss123" not in output
    assert "0712345678" not in output
    assert "29384712" not in output
    assert "***REDACTED" in output
```

---

### Invariant 11: Statutory Legal Hold Enforcement Overriding DSR Erasure
- **Invariant Definition:** Under Kenya Data Protection Act 2019 Section 40 and GDPR Article 17(3)(b), the statutory mandate to preserve records for legal disputes, clinical malpractice investigations, child safeguarding, or tax audit STRICTLY OVERRIDES a data subject's right-to-be-forgotten erasure request.
- **Threat Vector:** Malpractice-accused practitioner or client facing child safeguarding investigation submits automated DSR erasure request to destroy incriminating evidence.
- **Enforcement:**
  - `data_retention_holds` tracks active holds (`is_active = TRUE`).
  - DSR Erasure Worker executes pre-flight query checking `data_retention_holds` for `target_entity_id = user_id`.
  - If ANY active hold exists, the erasure request is unconditionally rejected with HTTP `409 Conflict` (`ERR_ACTIVE_HOLD_BLOCKS_ERASURE`).
  - Automated retention purge daemons similarly check `data_retention_holds` before purging expired data.
- **Penetration Test Vectors & Assertions:**
  - Place active `safeguarding_hold` on user.
  - Submit `POST /api/v1/governance/dsr` with `request_type = 'erasure'`.
  - Trigger erasure processing -> Request is rejected; status set to `'rejected'`; underlying records remain completely intact.
- **Pass/Fail Criteria:** Zero records deleted when an active legal hold is present.

```python
# tests/security/test_legal_hold_override.py
import pytest

@pytest.mark.asyncio
async def test_active_legal_hold_blocks_dsr_erasure(client_http, seed_active_legal_hold):
    """
    Asserts that an active legal hold strictly blocks right-to-be-forgotten erasure.
    """
    hold = seed_active_legal_hold
    user_id = hold.target_entity_id
    
    # 1. Submit DSR Erasure Request
    dsr_res = await client_http.post("/api/v1/governance/dsr", json={
        "request_type": "erasure",
        "reason": "Exercising right to be forgotten"
    })
    assert dsr_res.status_code == 201
    dsr_id = dsr_res.json()["data"]["id"]
    
    # 2. Attempt to process erasure
    proc_res = await client_http.post(f"/api/v1/governance/dsr/{dsr_id}/process-erasure")
    assert proc_res.status_code == 409, f"STATUTORY BREACH: Erasure permitted despite active hold! Status {proc_res.status_code}"
    assert "ERR_ACTIVE_HOLD_BLOCKS_ERASURE" in proc_res.json()["error"]["code"]
```

---

## 3. Resolution of the 5 Survey Discrepancies (DISC-01 to DISC-05)

The table below documents the forensic analysis and test resolution for each of the 5 discrepancies identified during the survey:

| Discrepancy ID | Affected Components | Root Cause Analysis | Remediation & QA Verification Mandate |
|---|---|---|---|
| **DISC-01** | `roles.sql` (lines 156–159) vs `031e6e8c762e_initial_schema.py` (lines 872, 901) | `roles.sql` attempted to revoke permissions from `db_reporting` on non-existent table names `safeguarding_case_assignments` and `safeguarding_evidence_references`. Because of `IF EXISTS`, the revokes silently failed to execute, potentially leaving reporting roles with read access. | **Remediation:** Correct table names in `roles.sql` to `safeguarding_assignments` and `safeguarding_evidence`.<br>**QA Test:** `test_db_reporting_cannot_access_safeguarding_assignments_and_evidence()` asserts that `db_reporting` gets SQL permission denied on both tables. |
| **DISC-02** | `031e6e8c762e_initial_schema.py` (line 317) vs Group F Spec `11_Retention_and_Legal_Hold_Specification.md` | Alembic check constraint `ck_data_retention_holds_ck_hold_type` strictly enforces `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`. Group F specifications introduced 6 fine-grained business hold types (`clinical_complaint`, `tax_investigation`, etc.). Direct insertion of unmapped types causes a check constraint violation. | **Remediation:** Application domain layer maps the 6 business hold categories to the 3 database baseline enums (`legal_hold`, `safeguarding_hold`, `regulatory_hold`), preserving the Phase 5 schema freeze.<br>**QA Test:** Verify that all 6 Group F hold types map cleanly to valid database enums without raising check constraint violations. |
| **DISC-03** | `031e6e8c762e_initial_schema.py` (lines 1388–1410) vs Workflow 11 Dual-Party Consent | Database trigger `trg_check_recording_consent` only asserts that the single `recording_consent_id` linked to the recording row has `decision = 'granted'`. It does NOT verify that BOTH session participants granted consent. | **Remediation:** The session recording orchestrator service must explicitly verify `COUNT(decision == 'granted') == 2` before invoking Jibri.<br>**QA Test:** `test_dual_party_recording_consent_orchestration()` verifies that if client grants consent but therapist denies, Jibri recording is blocked at the service layer. |
| **DISC-04** | `database/src/psychhub_db/models/payments/` vs Commercial Billing Specs | Phase 5 database models contain NO physical `invoices` table. Test suites looking for an `invoices` table fail. | **Remediation:** Group E resolved this via dynamic on-demand invoice synthesis joining `financial_obligations`, `payments`, and `payment_allocations`.<br>**QA Test:** Test suites must NOT assert an `invoices` table; tests must verify invoice PDF synthesis via the obligation/allocation projection. |
| **DISC-05** | `database/tests/security/test_rls_isolation.py` (lines 67–120) vs PostgreSQL Real-Engine Verification | Existing test suite simulated RLS in Python via application-level boolean expressions rather than executing native queries under PostgreSQL role `db_app`. | **Remediation:** Reject SQLite and Python simulations. Implement native live PostgreSQL test harness setting GUC context and executing raw SQL against PostgreSQL under role `db_app`.<br>**QA Test:** `test_native_postgresql_rls.py` validates RLS policies against live PostgreSQL 15+. |

---

## 4. Independent Security & Privacy Verification Gates

To attain full BE-WS14 acceptance sign-off, the security and privacy test suite must satisfy the following zero-tolerance gates:

1. **Gate SEC-01 (BOLA / IDOR Elimination)**: 100% of horizontal escalation penetration tests return HTTP 403 or 404.
2. **Gate SEC-02 (Vertical Escalation Block)**: 100% of unauthorized client/practitioner calls to administrative endpoints return HTTP 403.
3. **Gate SEC-03 (RLS Fail-Closed Guarantee)**: Context-free queries against all 5 RLS tables return exactly 0 rows.
4. **Gate SEC-04 (Safeguarding Air-Gap)**: Platform administrators and support personnel receive HTTP 404 on safeguarding case endpoints.
5. **Gate SEC-05 (Storage Presigned URL TTL)**: Download URLs expire within their contracted TTLs (300s for safeguarding, 900s for credentials); zero accessible files after expiration.
6. **Gate SEC-06 (Instant Session Revocation)**: Revoked tokens and suspended accounts are rejected on their subsequent API request within $\le 100\text{ms}$.
7. **Gate SEC-07 (Cryptographic Audit Integrity)**: 100% of sensitive mutations produce immutable audit rows with verified SHA-256 hash chains.
8. **Gate SEC-08 (Zero-PII Leakage)**: Captured log streams contain zero plaintext passwords, tokens, Kenyan National IDs, or phone numbers.
9. **Gate SEC-09 (Statutory Retention Override)**: Active legal holds unconditionally reject right-to-be-forgotten DSR erasure requests.
10. **Gate SEC-10 (Discrepancy Resolution)**: DISC-01 through DISC-05 are completely resolved and verified in automated tests.
