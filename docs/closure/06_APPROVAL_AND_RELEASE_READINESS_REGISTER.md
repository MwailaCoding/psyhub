# PsychHub Phase 6 — Batch 1 Closure
# Deliverable F: Approval and Release Readiness Register

**Agent:** B1-CLOSE-00  
**Governing Blueprint:** `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf` §4  
**Date:** 2026-11-11  
**Status:** FORMAL GOVERNANCE AUDIT COMPLETED  

---

## 1. Governance Register Overview

The governing blueprint establishes five mandatory approval checkpoints (`APP-01` through `APP-05`). No feature guarded by these approvals may be activated in production without explicit, authentic signed documentation. A technically complete implementation must remain safely constrained or disabled where approval is pending.

---

## 2. Approval Status Register

| Code | Governance Item | Required Authority | Current Status | Batch 1 Treatment & Technical Guardrail |
|---|---|---|---|---|
| **APP-01** | Professional-Client Relationship Creation Trigger | Clinical Governance Committee (Signed Approval) | **BLOCKED** | **Safely Disabled.** Booking payment, session scheduling, and attendance lifecycles are decoupled from clinical relationship formation. Successful payment NEVER automatically triggers relationship establishment (`ClientProfessionalRelationship` count verified = 0 in automated tests). |
| **APP-02** | Commercial Tariffs, Commissions, and Payout Policies | Chief Commercial / Financial Officer | **INACTIVE / BASELINE DEFAULTS** | **Configuration Isolation.** Commission rates (10% sessions, 15% programmes) and KES 1,000 payout floor exist as configurable database seeds and validation floors. Live production commercial fee adjustments remain inactive pending formal sign-off. |
| **APP-03** | Adolescent Consent & Minor Safeguarding | Chief Medical Officer / Legal & Compliance | **RESTRICTED** | **Safely Enforced.** Under-13 user registration and independent booking remain blocked platform-wide. Adolescent workflows require dual-custody consent when enabled. No guardian accounts or unverified minor accounts exist. |
| **APP-04** | Video Recording, Storage & Clinical Retention Policy | Data Protection Officer (DPO) | **DEFERRED (OUTSIDE BATCH 1)** | **Technical Stub / Opt-Out Default.** Video recording is disabled by default. Participant recording consent is strictly mandatory per-session. Automated recording retention sweeps outside Batch 1 scope. |
| **APP-05** | Architecture & Repository Ratification | Lead Solution Architect & Technical Steering Committee | **RATIFIED & VERIFIED** | **Authoritative.** Modular monolith FastAPI structure, independent top-level `database/` package, linear Alembic migration tree, and Cloudflare R2 object storage are ratified and verified. |

---

## 3. Deployment & Release Readiness Verification

### 3.1 Security & Access Controls (Workstream 4 Audit)
- **Default-Deny RBAC:** Verified across all endpoints. Unauthenticated requests receive `401 Unauthorized`. Missing role/permission receives `403 Forbidden`.
- **Identity & Authentication:** Argon2id password hashing, constant-time verification, single-session token revocations verified.
- **Data Protection:** Database connection uses strict parameter binding; no raw unsanitized user inputs. Sensitive documents reside behind pre-signed URL tokens in private Cloudflare R2.
- **Internal Service Protection:** Internal event consumption endpoints (e.g. `/api/v1/internal/marketplace/events/payment-allocated`) are protected and isolated.

### 3.2 Pre-Activation Checklist for Staging / Production

| Item | Requirement | Readiness | Notes |
|---|---|---|---|
| 1 | Database Migrations | **READY** | Migration `e1a06b1e7c00` applied. `alembic heads` clean. |
| 2 | Outbox Worker | **READY** | Physical table created with `(status, scheduled_for)` index. |
| 3 | Payment Provider Config | **CONFIG REQUIRED** | Daraja Consumer Key/Secret and Passkey required in environment variables for non-mock live transactions. |
| 4 | Webhook Secret | **CONFIG REQUIRED** | `PSYCHHUB_MPESA_WEBHOOK_SECRET` must be set in production to enforce HMAC validation. |
| 5 | Ledger Integrity | **READY** | Trigger and programmatic double-entry checks active. |
| 6 | Governance Blockers | **ENFORCED** | APP-01, APP-02, and APP-03 guardrails remain in effect. |

---

## 4. Formal Recommendation

Batch 1 code and database migrations are fully verified and safe for promotion to pre-production staging. Production activation of clinical relationship workflows (APP-01) and commercial tariff modifications (APP-02) must remain gated behind signed governance authorization.
