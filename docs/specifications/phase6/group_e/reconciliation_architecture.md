# BE-WS11: Financial Reconciliation & Variance Resolution Architecture

**Document Identifier:** `PSYCHHUB-P6-WS11-ARCH-RECON-01`  
**Workstream:** BE-WS11 (Subscriptions, Commissions & Payouts)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/reconciliation_architecture.md`  
**Phase 5 Model Reference:** `psychhub_db.models.finance.ReconciliationRecord` (`reconciliation_records` table)  
**Constraint Reference:** `ck_reconciliation_records_ck_recon_period_order`, `ck_reconciliation_records_ck_recon_status`  
**Wave 1 Compliance:** Specification Only — Automated Three-Way Matching Architecture  

---

## 1. Domain Objective & Audit Standards

Financial reconciliation ensures that PsychHub's internal digital records perfectly align with real-world liquid bank balances and mobile money clearing accounts. 

### Core Reconciliation Goals:
1. **Zero Unexplained Drift**: Ensure that every shilling moving through Safaricom M-Pesa is fully accounted for in internal transactions and general ledger accounts.
2. **Automated Daily Clearing**: Execute scheduled automated reconciliation jobs every night at 01:00 EAT covering the previous 24-hour cycle.
3. **Audit Readiness**: Provide auditable evidence for external auditors and the Central Bank of Kenya (CBK) demonstrating balanced settlement and fraud prevention.

---

## 2. Three-Way Reconciliation Methodology

Reconciliation executes across three distinct data sources:
1. **Source A (Provider Gateway Statement)**: The external statement obtained via Safaricom Daraja Financial Transaction Query API or daily automated SFTP statement extract.
2. **Source B (PsychHub Operational Store)**: Completed transactions recorded in `payments` and `payouts`.
3. **Source C (PsychHub General Ledger)**: Posted debits and credits on General Ledger Account `1000 Cash & Payment Clearing`.

```mermaid
flowchart TD
    subgraph Data Sources
        SrcA[Source A: Safaricom External Statement\nDaily Settlement Dump]
        SrcB[Source B: Internal Operational Store\npayments & payouts tables]
        SrcC[Source C: General Ledger\nAccount 1000 Cash Clearing]
    end

    subgraph Match 1: Ingress Reconciliation
        SrcA <-->|Compare Receipt & Amount| SrcB
    end

    subgraph Match 2: Operational to Ledger
        SrcB <-->|Verify Posted Journal Entry| SrcC
    end

    subgraph Match 3: Total Float Proof
        SrcA <-->|Verify Total Liquid Balance| SrcC
    end

    Match 1 --> ReconEngine[Three-Way Matching Engine]
    Match 2 --> ReconEngine
    Match 3 --> ReconEngine

    ReconEngine --> CheckVariance{Discrepancy == 0?}
    CheckVariance -- Yes --> Balanced[Record Status: 'balanced']
    CheckVariance -- No --> FlagDiscrepancy[Record Status: 'discrepancy_found'\nOpen Audit Case]
```

---

## 3. Reconciliation Record Lifecycle

Stored in `reconciliation_records` under check constraint `ck_recon_status`:

```mermaid
stateDiagram-v2
    [*] --> pending_review: Reconciliation Run Executed
    
    pending_review --> balanced: Expected Total == Actual Total (Discrepancy = 0)
    pending_review --> discrepancy_found: Discrepancy != 0 (Threshold Exceeded)
    
    discrepancy_found --> resolved: Finance Team Investigates & Corrective Journal Posted
    
    balanced --> [*]
    resolved --> [*]
```

### Table Schema Mapping (Phase 5):
- `reconciliation_reference`: Unique identifier (e.g. `REC-20261110-DLY`).
- `reconciliation_type`: `daily_gateway`, `monthly_payout`, `quarterly_audit`.
- `period_start` / `period_end`: Time window evaluated (`period_end > period_start`).
- `expected_total`: Internal system sum.
- `actual_total`: External bank/gateway sum.
- `discrepancy`: Mathematical variance (`actual_total - expected_total`).
- `status`: `pending_review`, `balanced`, `discrepancy_found`, `resolved`.
- `performed_by_user_id`: FK to `users.id` (System worker bot or auditor UUID).

---

## 4. Discrepancy Taxonomy & Resolution Playbook

| Discrepancy Category | Root Cause Scenario | Automated Detection Metric | Resolution Protocol |
|:---|:---|:---|:---|
| **Category 1: Missing Callback (External Success, Internal Pending)** | Safaricom debited client, but webhook dropped due to transient network partition. | Safaricom statement has receipt `ABC123XYZ`; PsychHub `payments` row is still in `pending`. | **Auto-Healing**: Background worker pulls statement record, sets `payments.status = 'completed'`, triggers `PaymentAllocation`, and posts ledger entry. |
| **Category 2: Timing / Cutoff Boundary** | Transaction occurred at 23:59:58 EAT; settled in provider statement on Day 1, but recorded in PsychHub on Day 2. | Total daily sums mismatch, but transaction exists in adjacent period window. | **Re-indexing**: System shifts transaction boundary to matching clearing window; variance clears automatically. |
| **Category 3: Disputed Chargeback / Reversal** | Customer initiated a reversal directly through Safaricom customer support without platform notification. | Provider statement shows unexpected debit from Paybill float. | **Investigation & Clawback**: Case created in Group F review queue. Finance logs `adjustment` transaction; debt obligation issued to debtor. |
| **Category 4: Rounding Discrepancy** | Minor sub-cent difference arising from multi-item percentage commission splits. | Discrepancy $|\Delta| \le \text{KES } 0.05$. | **Auto-Adjustment**: Immaterial variances under KES 1.00 are automatically balanced to Account `5100 Refunds & Adjustments Expense`. |
| **Category 5: Fraud / Unknown Credit** | External party deposited money directly into Paybill with wrong account reference. | Cash present in M-Pesa float with no corresponding `Payment` record in PsychHub. | **Suspense Booking**: Funds parked in Account `2100 Customer Unearned Revenue` under a dedicated `Unidentified Clearing` sub-ledger awaiting customer inquiry. |

---

## 5. Automated Daily Reconciliation Job Specification

```python
# Specification for daily automated reconciliation task
async def run_daily_gateway_reconciliation(period_start: datetime, period_end: datetime) -> None:
    # 1. Fetch external provider statement total
    provider_statement = await mpesa_client.get_statement(period_start, period_end)
    actual_total = provider_statement.total_settled_credits
    
    # 2. Compute internal expected total from payments table
    expected_total = await db.query(func.sum(Payment.amount)).filter(
        Payment.status == PaymentStatus.COMPLETED,
        Payment.created_at >= period_start,
        Payment.created_at < period_end
    ).scalar() or Decimal("0.00")
    
    # 3. Calculate discrepancy
    discrepancy = actual_total - expected_total
    status = ReconciliationStatus.BALANCED if discrepancy == Decimal("0.00") else ReconciliationStatus.DISCREPANCY_FOUND
    
    # 4. Insert reconciliation record
    recon_rec = ReconciliationRecord(
        reconciliation_reference=f"REC-{period_start.strftime('%Y%m%d')}-MPESA",
        reconciliation_type="daily_gateway",
        period_start=period_start,
        period_end=period_end,
        currency="KES",
        expected_total=expected_total,
        actual_total=actual_total,
        discrepancy=discrepancy,
        status=status,
        performed_by_user_id=SYSTEM_RECON_BOT_USER_ID,
        notes=f"Automated run: {status.value}. Discrepancy: KES {discrepancy}"
    )
    await db.save(recon_rec)
    
    # 5. Alert if discrepancy found
    if status == ReconciliationStatus.DISCREPANCY_FOUND:
        await alert_finance_team(recon_rec)
```

---

## 6. Auditability & Regulatory Compliance

1. **Daily Sign-off**: Every completed reconciliation run requires formal review and electronic sign-off by the Finance Manager via `POST /api/v1/reconciliation/{id}/resolve`.
2. **Immutable Retention**: All reconciliation records, raw gateway statement files, and associated audit logs are retained for **7 years** to satisfy Kenya Companies Act and financial audit standards.
