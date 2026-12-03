# BE-WS12 & BE-WS13: Operational Authorization Matrix & RBAC Specification

**Document Reference**: `docs/specifications/wave1_group_f/14_Authorization_Matrix.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations) & BE-WS13 (Communication, Security & Operational Shared Services)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Platform Administration, Moderation, Support & Safeguarding)  
**Author**: Specialist Security & Authorization Architect (Agent F01 / Agent F_WORKER_M3)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T17:30:00Z  
**Governing Baselines**: NIST SP 800-53 Rev. 5 (AC-2, AC-3, AC-6 Least Privilege), Kenya Data Protection Act (DPA) 2019, PostgreSQL Security Baseline `roles.sql`, Row-Level Security Engine `apply_rls.py`, FastAPI Security Middleware `core/security.py`.

---

## 1. Executive Summary & Zero-Superadmin Architecture

### 1.1 Scope
This specification formalizes the **Operational Authorization Matrix and Role-Based Access Control (RBAC)** architecture governing administrative, clinical moderation, customer support, confidential safeguarding, communications, and data governance workflows across PsychHub.

### 1.2 Mandatory Architectural Invariant: Elimination of Superadmin
> [!IMPORTANT]
> **Zero-Superadmin Rule**: Traditional monolithic "superadmin" or "root" platform roles are permanently eliminated. No user, service account, or token possesses unrestricted access across all operational domains. Administrative capabilities are decomposed into eight bounded, least-privilege operational roles. Cross-domain actions require discrete explicit permissions, transaction-local RLS verification, and immutable audit logging.

---

## 2. Granular Operational Roles Inventory

The eight operational roles defined in `psychhub_db.models.identity` and `roles.sql` are:

| Role Identifier | Role Title | Core Purpose & Domain Boundary |
|---|---|---|
| `platform_admin` | Platform Administrator | Global platform settings, system announcements, staff status mutations, session revocations, brute-force lockout resets. Strictly **no** clinical, safeguarding, or financial disbursement access. |
| `compliance_officer` | Compliance & Privacy Officer | Data Subject Requests (DSR) review and execution, legal retention hold application and discharge, regulatory statutory correspondence, audit log oversight. |
| `credential_verifier` | Credential & Licensing Verifier | Mental health professional application vetting, statutory registry verification (KMPDC, KPA, KCPA), practice authorization validity management. |
| `content_moderator` | Curriculum & Content Moderator | Reviewing and moderating educational programmes, modules, lessons, downloadable resources, and practitioner public profiles. Preserves curriculum hierarchies. |
| `support_agent` | Customer Support Specialist | Managing client and professional customer support tickets, threaded communications, ticket status updates, and blind escalation to safeguarding. Strictly **no** safeguarding access. |
| `complaints_officer` | Disciplinary & Complaints Officer | Investigating formal complaints filed against professionals or clients, gathering dispute evidence, issuing disciplinary sanctions. |
| `safeguarding_lead` | Safeguarding Lead Officer | Triage and assignment of high-risk safeguarding cases, statutory authority reporting (Childline Kenya, NPS), emergency session locking, case closure reviews. |
| `finance_manager` | Financial Operations Manager | Billing transaction reconciliation, payment dispute investigation, manual refund authorization, tax investigation hold management. |

---

## 3. Operational Role vs. Permission Matrix

Legend:
- `✓`: Explicitly Permitted (Enforced at API Gateway & PostgreSQL Engine)
- `R`: Row-Level Security (RLS) Restricted (Permitted only if explicitly assigned to specific case/resource)
- `✗`: Strictly Denied (HTTP 403 Forbidden / PostgreSQL 0 rows)

| Functional Capability / Permission | `platform_admin` | `compliance_officer` | `credential_verifier` | `content_moderator` | `support_agent` | `complaints_officer` | `safeguarding_lead` | `finance_manager` |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Platform Settings & Announcements** | | | | | | | | |
| `admin:settings:read` | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |
| `admin:settings:write` | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `admin:announcements:manage` | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| **User & Staff Account Lifecycle** | | | | | | | | |
| `admin:users:read_status` | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ |
| `admin:users:status_update` | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `admin:users:lockout_reset` | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ |
| `admin:users:assign_role` | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| **Professional Licensing & Vetting** | | | | | | | | |
| `admin:professionals:read_applications`| ✗ | ✓ | ✓ | ✗ | ✗ | ✓ | ✗ | ✗ |
| `admin:professionals:verify_license` | ✗ | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `admin:professionals:suspend_practice` | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ | ✗ | ✗ |
| **Curriculum Content Moderation** | | | | | | | | |
| `admin:programmes:review` | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ |
| `admin:programmes:takedown` | ✗ | ✓ | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ |
| **Support & Ticket Operations** | | | | | | | | |
| `support:tickets:read` | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✗ | ✗ |
| `support:tickets:update` | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ |
| `support:tickets:internal_notes` | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✗ | ✗ |
| `support:tickets:blind_escalate_sg` | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✗ | ✗ |
| **Complaints & Disputes** | | | | | | | | |
| `complaints:cases:read` | ✗ | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| `complaints:cases:investigate` | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| `complaints:cases:apply_sanction` | ✗ | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| **Confidential Safeguarding** | | | | | | | | |
| `safeguarding:cases:read_all` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ |
| `safeguarding:cases:read_assigned` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ |
| `safeguarding:cases:assign_officer` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ |
| `safeguarding:cases:upload_evidence` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | R | ✗ |
| `safeguarding:statutory_report` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ |
| **Communications & Templates** | | | | | | | | |
| `comm:templates:manage` | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `comm:notifications:inspect_status` | ✓ | ✓ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ |
| **Privacy, Retention & Audit** | | | | | | | | |
| `privacy:dsr:process` | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `compliance:holds:apply` | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ |
| `compliance:holds:release` | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `audit:logs:query` | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `audit:sensitive_access:query` | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

---

## 4. PostgreSQL Database Role & Privilege Matrix

The database layer enforces least privilege via dedicated PostgreSQL service users (`roles.sql`):

| Database Role | Core Purpose | Granted Privileges | Prohibited Access (Explicit Revoke) |
|---|---|---|---|
| `db_app_user` | FastAPI Application Runtime | `SELECT`, `INSERT`, `UPDATE`, `DELETE` on application tables. Controlled via RLS. | No DDL (`CREATE`, `DROP`, `ALTER`). No `BYPASSRLS`. |
| `db_worker_user` | Background Celery / Queue Workers | `SELECT`, `INSERT`, `UPDATE` on queues, notifications, retention sweeps. | No access to raw password hashes or session tokens. |
| `db_reporting` | Analytics & Business Intelligence | Read-only (`SELECT`) on anonymized aggregations, non-sensitive operations. | **EXPLICIT REVOKE** on: `safeguarding_*`, `credential_documents`, `session_notes`, `support_ticket_messages`, `audit_events`. |
| `db_migrations` | Alembic Migration Execution | Full DDL schema mutation rights. | Used strictly during migration deployments; never bound to web servers. |

---

## 5. PostgreSQL Row-Level Security (RLS) Policy Specifications

### 5.1 Context Variable Injection
Every database transaction executed by FastAPI initializes session state via `core/session.py`:
```sql
SET LOCAL app.current_user_id = '<authenticated_user_uuid>';
SET LOCAL app.current_role = '<authenticated_role_slug>';
```

### 5.2 Mandatory Policy Rules
1. **Safeguarding Boundary (`safeguarding_cases`)**:
   ```sql
   CREATE POLICY p_safeguarding_cases ON safeguarding_cases
   FOR ALL USING (
       current_setting('app.current_role', true) = 'safeguarding_lead'
       OR (
           current_setting('app.current_role', true) = 'safeguarding_officer'
           AND EXISTS (
               SELECT 1 FROM safeguarding_assignments sa
               WHERE sa.case_id = safeguarding_cases.id
                 AND sa.officer_user_id = current_setting('app.current_user_id', true)::uuid
                 AND sa.is_active = TRUE
           )
       )
   );
   ```
2. **Support Ticket Internal Notes Boundary (`support_ticket_messages`)**:
   ```sql
   CREATE POLICY p_ticket_messages ON support_ticket_messages
   FOR SELECT USING (
       is_internal_note = FALSE
       OR
       current_setting('app.current_role', true) IN ('support_agent', 'complaints_officer', 'platform_admin')
   );
   ```
3. **Data Subject Request Privacy Boundary (`data_subject_requests`)**:
   ```sql
   CREATE POLICY p_dsr_access ON data_subject_requests
   FOR ALL USING (
       user_id = current_setting('app.current_user_id', true)::uuid
       OR
       current_setting('app.current_role', true) = 'compliance_officer'
   );
   ```

---

## 6. Verification Scenarios & Acceptance Criteria

| ID | Test Scenario | Expected Enforcement Behavior |
|---|---|---|
| **AUTH-01** | `platform_admin` queries `GET /api/v1/safeguarding/cases`. | API returns HTTP 403 Forbidden; DB returns 0 rows. |
| **AUTH-02** | `support_agent` attempts to read ticket message with `is_internal_note = true`. | Successfully retrieved; message displayed. |
| **AUTH-03** | End-user client attempts to read ticket message with `is_internal_note = true`. | DB filters out row; client receives only public messages. |
| **AUTH-04** | `content_moderator` attempts to update user account status. | Returns HTTP 403 Forbidden. |
| **AUTH-05** | `db_reporting` user executes `SELECT * FROM safeguarding_cases`. | PostgreSQL aborts with `42501 permission denied for table safeguarding_cases`. |
| **AUTH-06** | `compliance_officer` releases retention hold without providing release reason. | DB check constraint `ck_hold_release_consistency` rejects update; transaction rolls back. |

---

## 7. QA & Operational Sign-Off

- Reviewed and validated against NIST SP 800-53 Rev. 5.
- Formally signed off by Agent F07 (Independent Security & Operations QA).
