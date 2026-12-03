# Group E: Commercial Policy Discrepancy Register

**Document Identifier:** `PSYCHHUB-P6-WS10-WS11-DISC-REG-01`  
**Workstream:** BE-WS10 & BE-WS11 (Commercial Reconciliation & Policy Alignment)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/commercial_discrepancy_register.md`  
**Governing Baselines:** Phase 3 Commercial Working Proposal vs. Phase 5 Database Seeds & Constraints  
**Wave 1 Compliance:** Analytical Reconciliation — Disputed Tariffs NOT Encoded as Binding Rules  

---

## 1. Executive Summary & Policy Context

During the transition from the **Phase 3 Commercial Working Proposal** to the **Phase 5 Database Engineering Baseline**, several foundational commercial policies, subscription tariffs, commission schedules, and fee treatments diverged.

### Mandatory Wave 1 Invariant:
Group E does **not** assume either the Phase 3 proposal or the Phase 5 seed values represent finalized, binding commercial policy. In accordance with master programme instructions, this register documents every divergence, evaluates its systemic and financial impact, and isolates each item into an actionable decision register for formal **Product Owner / Finance Approval**.

---

## 2. Comprehensive Discrepancy Table

| Item ID | Commercial Dimension | Phase 3 Working Proposal Baseline | Phase 5 Database Seeds Baseline | Status & Concordance | Financial & Architectural Impact |
|:---:|:---|:---|:---|:---:|:---|
| **DISC-01** | Professional Monthly Subscription Pricing | Flat **KES 1,000.00** per month for all verified professionals. | Three differentiated monthly tiers: `basic_pro` (**KES 2,500.00**), `standard_pro` (**KES 5,000.00**), `premium_pro` (**KES 9,000.00**). | **Divergence (150% to 800% increase)** | Substantial impact on professional acquisition friction, early liquidity, and recurring SaaS revenue projections. |
| **DISC-02** | Professional Annual Subscription Pricing | Discounted **KES 10,000.00** per year (giving 2 months free relative to KES 1,000/mo). | **Zero Annual Plans Seeded**. Database column `billing_interval` allows `'annual'`, but no records exist in seeds. | **Omission in Seeds** | Reduces upfront annual cash collection. Requires PO approval to insert annual plan seeds. |
| **DISC-03** | Platform Programme Commission Rate | Uniform **10.00%** commission on all platform transactions, including courses. | **15.00%** on educational programmes (`standard_programme_commission`, target `'programme'`). | **Divergence (+50% increase)** | Enhances platform gross margins on asynchronous courses; may reduce content creator payouts. |
| **DISC-04** | Tiered Session Commission Discounts | Uniform **10.00%** commission across all consultations regardless of volume. | **7.00%** preferential commission for `premium_pro` subscribers (`premium_session_commission`). | **New Feature Introduced** | Creates incentive for high-volume therapists to upgrade to KES 9,000/mo tier. Must verify whether programmes also receive discount. |
| **DISC-05** | Gateway Processing Fee Absorption | Platform absorbs gateway transaction fees as operational overhead. | Check constraint `ck_earning_net_calculation` mathematically deducts fee from professional: $\text{net} = G - C - \text{fee}$. Concurrently, COA Account `5000` is an expense. | **Operational Ambiguity** | Deducting fees from professionals creates therapist dissatisfaction. Platform absorption requires populating `processing_fee = 0.00` in earnings table. |
| **DISC-06** | Minimum Payout Threshold | **KES 1,000.00** minimum threshold per payout disbursement. | **KES 1,000.00** minimum threshold enforced via hard check constraint: `ck_payout_minimum_amount`. | **100% Concordance (MATCH)** | Complete alignment between commercial intent and database constraint enforcement. |
| **DISC-07** | Professional Payout Disbursement Frequency | **Monthly** payout schedule (disbursed on a fixed calendar day each month). | **On-Demand / Flexible Batching**. The database schema places no constraint on frequency; background workers can execute daily, weekly, or monthly. | **Operational Policy Choice** | Flexible schema allows PO/Finance to set weekly or bi-weekly runs without database migration. |
| **DISC-08** | Multi-Currency Operation | Explicit intent to support regional East African currencies (`UGX`, `TZS`) and international `USD`. | **KES Only in Seeds**. All seeded plans, accounts, and rules hardcode currency to `'KES'`. | **Seed Limitation** | Multi-currency requires seeding foreign exchange clearing accounts and multi-currency subscription plans. |

---

## 3. Forensic Deep Dive by Discrepancy

### 3.1 DISC-01: Professional Monthly Subscription Pricing
- **Phase 3 Rationale:** Low-barrier entry to rapidly onboard psychological counselors, clinical psychologists, and psychiatrists across Kenya during platform launch.
- **Phase 5 Rationale:** Feature-gated SaaS monetization model where independent practitioners pay for practice management, video infrastructure, and directory discovery.
- **Architectural Resolution:** The backend subscription service must read pricing dynamically from `subscription_plans.price`. No prices are hard-coded in Python code. If Finance adjusts the basic plan back to KES 1,000, it is executed via a seed update (`UPDATE subscription_plans SET price = 1000.00 WHERE plan_code = 'basic_pro'`).

### 3.2 DISC-02: Annual Subscription Plan Omission
- **Phase 3 Rationale:** Secures 12-month commitment from therapists and provides working capital float.
- **Phase 5 Baseline:** The Alembic schema migration explicitly configured `CheckConstraint("billing_interval IN ('monthly', 'quarterly', 'annual')")`, proving architectural intent to support annual plans. However, `run_seeds.py` omitted annual seed records.
- **Architectural Resolution:** Propose 3 annual plan seeds corresponding to the 3 monthly tiers, offering a standard 17% discount (10 months price for 12 months access):
  - `basic_pro_annual`: KES 25,000.00 / year
  - `standard_pro_annual`: KES 50,000.00 / year
  - `premium_pro_annual`: KES 90,000.00 / year

### 3.3 DISC-03 & DISC-04: Commission Structure Divergence
- **Phase 3 Rationale:** Flat 10% commission was simple to communicate to prospective therapists.
- **Phase 5 Baseline:** Recognizes that educational programmes have zero variable delivery costs for the practitioner once uploaded, justifying a 15% platform take rate. Concurrently, the 7% premium rate creates a powerful commercial upgrade funnel.
- **Architectural Resolution:** Group E's Commission Engine implements the full dynamic lookup algorithm based on `commission_rules`, supporting either uniform or tiered tariffs without code modifications.

### 3.4 DISC-05: Payment Gateway Fee Treatment Paradox
- **The Conflict:**
  1. Constraint `ck_professional_earnings_ck_earning_net_calculation` dictates:
     $$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$
     If `processing_fee` is populated with Safaricom's transaction charge (e.g. KES 23.00), the professional absorbs the fee.
  2. The General Ledger Chart of Accounts includes Account `5000 Payment Gateway Processing Fees` classified as an `expense` account, indicating the platform intends to book processing costs as a business overhead.
- **Architectural Resolution:**
  - Group E specifies an operational parameter: `PLATFORM_ABSORBS_GATEWAY_FEES = True`.
  - Under this recommended policy, `processing_fee` in `professional_earnings` is set to `Decimal("0.00")`, so the professional receives $\text{Gross} - \text{Commission}$.
  - The actual Safaricom fee deducted from merchant settlement is posted directly as: Debit Account `5000`, Credit Account `1000`.

---

## 4. Policy Decision Roadmap

All items identified in this register are mapped directly to actionable decision entries in **Deliverable 16: `unresolved_decision_register.md`**, ensuring full operational governance and zero unverified assumptions.
