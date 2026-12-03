# BE-WS13: Data Retention and Legal Hold Engineering Specification

**Document Reference**: `docs/specifications/wave1_group_f/11_Retention_and_Legal_Hold_Specification.md`  
**Workstream**: BE-WS13 (Communication, Security & Operational Shared Services — Governance Domain)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Platform Administration, Moderation, Support & Safeguarding)  
**Author**: Specialist Privacy, Retention & Governance Architect (Agent F06 / Agent F_WORKER_M3)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:45:00Z  
**Governing Baselines**: Kenya Data Protection Act (DPA) 2019 (Sections 39, 40), General Data Protection Regulation (GDPR Articles 17, 23), Kenya Medical Practitioners and Dentists Council (KMPDC) Rules, Kenya Health Records and Information Managers Board (KHRIMB), Kenya Tax Procedures Act 2015, Kenya Companies Act 2015, Kenya Children Act 2022, Phase 5 Database Engineering Baseline (`psychhub_db.models.audit`), Alembic Migration `031e6e8c762e_initial_schema.py` (lines 800–825).

---

## 1. Executive Summary & Statutory Principles

### 1.1 Executive Summary
Operating as a regulated digital mental health platform and professional clinical marketplace in Kenya and East Africa, PsychHub is subject to intersecting, multi-jurisdictional retention requirements. While the Kenya Data Protection Act (DPA) 2019 and GDPR establish the principle of storage limitation (prohibiting the indefinite retention of personal data), clinical governance, tax compliance, child safeguarding, and regulatory oversight mandate strict minimum retention periods.

This specification establishes the **Authoritative Data Retention and Legal Hold Engine**. It provides:
1. **Harmonized Statutory Retention Schedule**: Definitive retention periods across all platform data domains, resolving conflicts between data minimization mandates and statutory retention rules.
2. **Immutable Legal Hold Architecture (`data_retention_holds`)**: A zero-trust legal hold subsystem capable of instantly freezing automated retention purges and blocking data subject erasure requests.
3. **The Absolute Erasure Invariant**: A mandatory architectural and operational rule: **An active legal or safeguarding hold strictly overrides any data subject erasure request**. Under no circumstances may an automated worker, administrator, or customer service representative promise or execute deletion where statutory retention or active holds apply.
4. **Automated Lifecycle Processing**: Scheduled batch evaluation jobs running under Group A background worker infrastructure that safely purge or anonymize expired records while respecting hold locks.

---

## 2. Authoritative Statutory Retention Schedule Matrix

### 2.1 Statutory Mapping Across Jurisdictions
The table below specifies the mandatory retention schedules enforced across all PsychHub entities. These periods are derived from statutory law and cannot be shortened by user request or platform preference.

| Data Category / Entity | Mandatory Retention Period | Statutory / Regulatory Authority | Justification & Legal Basis | Post-Retention Action |
|---|---|---|---|---|
| **Adult Clinical & Therapy Records**<br>(Intake forms, clinical session notes, diagnosis, treatment plans) | **10 Years** from date of last active consultation | KMPDC Telemedicine Guidelines; Kenya Health Records & Information Managers Board (KHRIMB) Code of Practice | Mandatory clinical defense period; limitation period for medical malpractice claims. | Cryptographic archival or irreversible pseudonymization. |
| **Paediatric & Minor Clinical Records**<br>(Therapy notes for individuals under 18 years) | **Until individual reaches age 25** (or 10 years after last consultation, whichever is longer) | Kenya Children Act 2022; Kenya Limitation of Actions Act (Cap 22) | Minors retain right to initiate clinical negligence claims after attaining majority (age 18). | Secure deletion with cryptographic destruction certificate. |
| **Safeguarding Records & Evidence**<br>(Case files, incident notes, photos, audio, statutory disclosures) | **Indefinite** (Severe Harm / SGBV); Minimum **25 Years** | Kenya Children Act 2022 (Section 21, 145); National Police Service SGBV Protocols | Investigation of historical institutional abuse and child protection oversight. | Long-term cold archival (immutable Cloudflare R2 bucket with object lock). |
| **Financial & Ledger Records**<br>(Invoices, payment transactions, refund records, tax invoices, ledger entries) | **7 Years** from end of relevant financial year | Kenya Tax Procedures Act 2015 (Section 23); Kenya Companies Act 2015 | Mandatory statutory accounting and tax audit inspection window for Kenya Revenue Authority (KRA). | Purge transaction records; retain aggregated anonymized balance totals. |
| **User Identity & Account Credentials**<br>(Name, email, hashed password, phone, KYC verification) | **Duration of active relationship + 2 Years** post-account closure | Kenya DPA 2019 Section 39; Prevention of Terrorism Act / Anti-Money Laundering Regulations | Identity verification, abuse prevention, and fraud prevention. | Full physical erasure / tombstoning if no legal hold or clinical link exists. |
| **Telehealth Audio / Video Recordings**<br>(Live video session recordings, if recorded) | **90 Days** (Default temporary window) unless clinical dispute flagged | PsychHub Clinical Governance Baseline; KMPDC Telemedicine Standards | Dispute verification window; storage minimization under DPA 2019. | Automated secure erasure at Day 90 unless legal hold attached. |
| **Audit Logs & Sensitive Access Events**<br>(`audit_events`, `sensitive_access_events`, `administrative_actions`) | **7 Years** | Kenya DPA 2019 Section 44; ISO/IEC 27001:2022 Clause 8.15; KMPDC Security Directives | Demonstration of regulatory compliance, incident reconstruction, and forensic auditability. | Compress, archive to cold immutable storage, hash-chain verification. |
| **Support Tickets & Complaints**<br>(Customer support threads, disputes, SLA metrics) | **3 Years** post-ticket closure | Consumer Protection Act Kenya 2012; General Limitation Period | Dispute resolution, SLA quality auditing, and contract enforcement. | Purge customer communications; retain de-identified analytics metrics. |

---

## 3. Legal Hold Data Model & Schema Invariants

### 3.1 Entity Mapping: `data_retention_holds`
Under Phase 5 schema (`psychhub_db.models.audit`, Alembic migration `031e6e8c762e_initial_schema.py` lines 800–825):

```sql
CREATE TABLE data_retention_holds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT clause,
    hold_type VARCHAR(50) NOT NULL,
    reason TEXT NOT NULL,
    applied_by UUID NOT NULL REFERENCES users(id),
    released_by UUID REFERENCES users(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    released_at TIMESTAMPTZ,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT ck_hold_type CHECK (
        hold_type IN (
            'legal_dispute',
            'safeguarding_hold',
            'regulatory_audit',
            'tax_investigation',
            'clinical_complaint',
            'law_enforcement_subpoena'
        )
    ),
    CONSTRAINT ck_hold_release_consistency CHECK (
        (is_active = TRUE AND released_at IS NULL AND released_by IS NULL)
        OR
        (is_active = FALSE AND released_at IS NOT NULL AND released_by IS NOT NULL)
    )
);

CREATE INDEX idx_retention_holds_user_active ON data_retention_holds(user_id, is_active);
CREATE INDEX idx_retention_holds_type ON data_retention_holds(hold_type);
```

### 3.2 Hold Types & Trigger Scenarios
1. `safeguarding_hold`: Triggered automatically upon ingestion of a safeguarding case with `risk_level IN ('immediate_harm', 'high_risk')`. Blocks all account and session purges.
2. `legal_dispute`: Triggered by Legal Counsel / Compliance Officer when civil litigation or formal arbitration is filed.
3. `regulatory_audit`: Imposed when KMPDC, KPA, or the Office of the Data Protection Commissioner (ODPC) issues a formal inquiry or inspection notice.
4. `tax_investigation`: Triggered by Kenya Revenue Authority (KRA) audit requests covering billing transactions.
5. `clinical_complaint`: Triggered by a formal complaint against a therapist alleging malpractice or boundary violations.
6. `law_enforcement_subpoena`: Triggered upon receipt of a court order or warrant from the Directorate of Criminal Investigations (DCI) or National Police Service.

---

## 4. Legal Hold Lifecycle & State Transitions

### 4.1 State Machine
```mermaid
stateDiagram-v2
    [*] --> Active_Hold: Apply Hold (Automated or Compliance Officer)
    
    state Active_Hold {
        [*] --> Enforcing_Hold
        Enforcing_Hold --> Target_Record_Locked: Block Data Purges
        Target_Record_Locked --> DSR_Erasure_Rejected: Override DSR Erasure Requests
    }
    
    Active_Hold --> Release_Pending: Formal Discharge / Litigation Concluded
    Release_Pending --> Released: Compliance Officer Release with Justification
    Released --> [*]: Resume Normal Retention Schedule
```

### 4.2 Application of a Legal Hold
A hold may be applied programmatically (e.g., via safeguarding escalation) or administratively via `POST /api/v1/compliance/holds`:
```json
{
  "user_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "hold_type": "clinical_complaint",
  "reason": "Formal malpractice complaint COMPL-20261110-001 filed before KMPDC Ethics Committee.",
  "metadata_json": {
    "complaint_reference": "COMPL-20261110-001",
    "case_officer": "compliance@psychhub.co.ke",
    "external_case_id": "KMPDC/ETH/2026/884"
  }
}
```
**System Actions**:
1. Verifies caller holds `compliance_officer` or `safeguarding_lead` role.
2. Inserts row into `data_retention_holds` with `is_active = TRUE`.
3. Appends an immutable audit event to `audit_events` with `action = 'retention_hold.applied'`.
4. Emits domain event `compliance.retention_hold.applied` to invalidate any in-flight erasure workflows.

### 4.3 Hold Release Protocol
A legal hold can **never** be released automatically or by an unauthenticated background job. It requires dual-authorization or an authorized `compliance_officer`:
1. Call to `POST /api/v1/compliance/holds/{id}/release`:
   ```json
   {
     "release_reason": "KMPDC Ethics Committee inquiry dismissed with no adverse findings. Litigation period expired.",
     "discharging_legal_ref": "KMPDC/DISMISSED/2026/884"
   }
   ```
2. Database update:
   - Sets `is_active = FALSE`
   - Sets `released_at = NOW()`
   - Sets `released_by = current_setting('app.current_user_id')`
   - Updates `metadata_json` with discharge reference.
3. Logs `sensitive_access_event` and `audit_event` with `action = 'retention_hold.released'`.

---

## 5. Mandatory Boundary: Legal Hold Override of Erasure

### 5.1 The Erasure Invariant
> [!IMPORTANT]
> **Mandatory Architectural Boundary**: An active legal hold or an unexpired statutory retention obligation strictly overrides any Data Subject Erasure Request (Right to be Forgotten) submitted under Section 40 of Kenya DPA 2019 or Article 17 of GDPR.

### 5.2 Algorithmic Verification during DSR Erasure Execution
When the privacy worker processes a data subject request where `request_type = 'erasure'`:

```python
async def execute_erasure_request(db: AsyncSession, dsr_id: UUID, user_id: UUID) -> None:
    # 1. Step 1: Check for active legal retention holds
    active_holds_query = select(DataRetentionHold).where(
        DataRetentionHold.user_id == user_id,
        DataRetentionHold.is_active == True
    )
    active_holds = (await db.execute(active_holds_query)).scalars().all()
    
    if active_holds:
        hold_types = [h.hold_type for h in active_holds]
        # REJECT ERASURE IMMEDIATELY
        await reject_dsr(
            db, 
            dsr_id=dsr_id,
            rejection_code="LEGAL_HOLD_ACTIVE",
            statutory_citation="Kenya Data Protection Act 2019 Section 40(3) - Retention necessary for establishment, exercise or defense of legal claims.",
            details={"active_holds": hold_types}
        )
        await log_audit_event(
            db,
            action="dsr.erasure.blocked_by_hold",
            resource_type="data_subject_request",
            resource_id=str(dsr_id),
            outcome="denied",
            metadata={"user_id": str(user_id), "holds": hold_types}
        )
        return

    # 2. Step 2: Check for active statutory retention windows
    statutory_obligations = await evaluate_statutory_retention(db, user_id)
    if statutory_obligations.has_unexpired_clinical_or_tax_records:
        # EXECUTE PARTIAL ANONYMIZATION / SELECTIVE ERASURE
        await execute_selective_erasure(db, dsr_id, user_id, statutory_obligations)
        return

    # 3. Step 3: If zero holds and zero unexpired statutory records, execute full erasure
    await execute_full_account_erasure(db, dsr_id, user_id)
```

### 5.3 Communication Guardrails
Customer service personnel, support agents, and system automated emails are strictly forbidden from promising: *"We will erase all your data immediately."* 
Standard platform communication must state:
> *"PsychHub processes erasure requests in accordance with the Kenya Data Protection Act 2019. Where clinical records, safeguarding interventions, or financial transactions are subject to statutory retention obligations under the Kenya Medical Practitioners and Dentists Act or Tax Procedures Act, these records will be retained in restricted archival until statutory expiration, while all eligible marketing and non-statutory data will be deleted."*

---

## 6. Scheduled Retention & Automated Purge Pipeline

### 6.1 Architectural Boundary with Group A
Group A owns the Celery / Redis background execution worker infrastructure. Group F specifies the domain logic, SQL selection criteria, and hold locks for the retention job.

```
       Group A Celery Beat (Schedule: 02:00 UTC Daily)
                            │
                            ▼
       Group F: RetentionPurgeWorker.run_retention_sweep()
                            │
         ┌──────────────────┴──────────────────┐
         ▼                                     ▼
1. Query Expired Telehealth           2. Query Closed Accounts
   Recordings (> 90 Days)                (Closed > 2 Years)
   WHERE hold_id IS NULL                 WHERE hold_id IS NULL
         │                                     │
         ▼                                     ▼
Verify No Active Holds                 Verify No Active Holds
         │                                     │
         ▼                                     ▼
Dispatch R2 DeleteObject               Tombstone Identity Row
Log Sensitive Access Event             Log Audit Event
```

### 6.2 Telehealth Recording Retention Sweep
```sql
-- Query candidates for Day-90 automated purge
SELECT r.id, r.storage_ref, r.booking_id, r.created_at
FROM session_recordings r
JOIN bookings b ON r.booking_id = b.id
WHERE r.created_at < NOW() - INTERVAL '90 days'
  AND r.is_purged = FALSE
  AND NOT EXISTS (
      SELECT 1 FROM data_retention_holds drh
      WHERE drh.user_id IN (b.client_user_id, b.professional_user_id)
        AND drh.is_active = TRUE
  );
```
**Execution**:
1. Background job receives eligible recording IDs.
2. Emits `storage.delete_object` task to Cloudflare R2 via Group A storage client.
3. Updates `session_recordings`: `is_purged = TRUE`, `purged_at = NOW()`, `storage_ref = NULL`.
4. Inserts `audit_events` row: `action = 'recording.retention_purge'`.

---

## 7. Verification Scenarios & Acceptance Criteria

### 7.1 Test Scenarios
| Scenario ID | Test Condition | Expected Architectural Result |
|---|---|---|
| **RET-TEST-01** | User with active `safeguarding_hold` submits DSR erasure request. | DSR status becomes `rejected`; rejection code `LEGAL_HOLD_ACTIVE`; no user data deleted. |
| **RET-TEST-02** | User with active `tax_investigation` hold attempts account deletion via mobile app. | Account status mutation to `deactivated` succeeds, but financial and ledger data remain locked; purge worker skips record. |
| **RET-TEST-03** | Compliance officer releases hold with valid justification; subsequent erasure request submitted. | Erasure request evaluates hold check (0 active holds); executes selective anonymization. |
| **RET-TEST-04** | Telehealth recording older than 90 days with NO hold processed by nightly retention sweep. | Recording binary deleted from R2; metadata tombstoned (`is_purged = TRUE`); audit log created. |
| **RET-TEST-05** | Telehealth recording older than 90 days associated with active `clinical_complaint` hold processed by sweep. | Recording binary preserved in R2; purge worker logs `HOLD_BYPASS_PREVENTED`. |
| **RET-TEST-06** | Unauthorized user (`support_agent` or client) attempts `POST /api/v1/compliance/holds`. | Returns HTTP 403 Forbidden; attempt logged in `audit_events` as `outcome = 'denied'`. |

---

## 8. Cross-Group Dependencies & Sign-Offs

- **Group A (Foundation)**: Executes periodic Celery tasks (`retention_sweep_job`) and Cloudflare R2 object lifecycle policies.
- **Group B (Identity)**: Consumes user account deactivation timestamps and KYC retention rules.
- **Group E (Payments)**: Coordinates 7-year KRA tax invoice retention and financial transaction ledger holds.
- **Group F (Operations QA)**: Formally signed off by Agent F07 (Independent Security & Operations QA).
