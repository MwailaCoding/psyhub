# Group E: Unresolved Commercial & Policy Decision Register

**Document Identifier:** `PSYCHHUB-P6-WS10-WS11-DEC-REG-01`  
**Workstream:** BE-WS10 & BE-WS11 (Commercial Governance & Policy Decisions)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/unresolved_decision_register.md`  
**Sign-off Authorities:** Product Owner (PO), Chief Financial Officer (CFO), Lead Financial Architect (Agent 00)  
**Wave 1 Compliance:** Actionable Governance Package — No Disputed Values Encoded as Hardcoded Logic  

---

## 1. Executive Summary & Governance Mandate

In accordance with Wave 1 restrictions, Group E is strictly prohibited from finalizing tariffs, commissions, processing-fee allocations, refund policies, or payout schedules without formal executive approval. 

This register synthesizes the commercial discrepancies identified between Phase 3 working proposals and Phase 5 database seeds into **six actionable decision packages (DEC-COMM-01 through DEC-COMM-06)**. Each decision details the commercial context, analyzed options, trade-offs, and Group E's architectural recommendations.

---

## 2. Decision Register Summary

| Decision ID | Policy Area | Current Status | Recommended Resolution | Authority Required |
|:---:|:---|:---:|:---|:---:|
| **DEC-COMM-01** | Professional Subscription Pricing & Tiers | **PENDING APPROVAL** | Retain 3-tier model (`basic_pro` KES 2,500, `standard_pro` KES 5,000, `premium_pro` KES 9,000); introduce 30-day free trial. | Product Owner & CFO |
| **DEC-COMM-02** | Annual Subscription Plans & Discounting | **PENDING APPROVAL** | Seed 3 annual plans offering 2 months free (10x monthly price: KES 25,000 / 50,000 / 90,000). | Product Owner & Finance |
| **DEC-COMM-03** | Gateway Processing Fee Treatment | **PENDING APPROVAL** | **Platform Absorbs Fees**; professional receives full Gross - Commission; actual M-Pesa fees booked to Account 5000. | CFO & Finance Lead |
| **DEC-COMM-04** | Programme Commission Tariff | **PENDING APPROVAL** | Ratify 15.00% programme commission; introduce 10.00% programme rate for `premium_pro` subscribers. | Product Owner & Commercial Lead |
| **DEC-COMM-05** | Professional Payout Disbursement Frequency | **PENDING APPROVAL** | Implement **Weekly Automated Batching** (every Tuesday at 10:00 EAT) with KES 1,000 minimum floor. | Operations Lead & CFO |
| **DEC-COMM-06** | Multi-Currency & International Payments | **PENDING APPROVAL** | Maintain KES-only operations for Wave 1 launch; introduce USD/Stripe gateway in Wave 3. | Chief Architect & CFO |

---

## 3. Detailed Decision Packages

### 3.1 DEC-COMM-01: Professional Subscription Pricing and Tiering Strategy
- **Context:** Phase 3 proposed a single flat tier of KES 1,000/month. Phase 5 seeded three tiers: Basic (KES 2,500), Standard (KES 5,000), and Premium (KES 9,000).
- **Options Considered:**
  - *Option 1 (Phase 3 Flat):* Revert to KES 1,000 flat monthly fee. Minimizes onboarding resistance but lowers software gross margins.
  - *Option 2 (Phase 5 Tiered - Recommended):* Adopt the 3-tier structure (KES 2,500 / 5,000 / 9,000). Reflects market value for video telehealth and practice management.
  - *Option 3 (Hybrid Launch Promotion):* Retain the 3 tiers, but offer an introductory promotional price of KES 1,000/month for the first 3 months on `basic_pro`.
- **Architectural Impact:** Zero code changes required. Managed purely via database records in `subscription_plans`.
- **Group E Recommendation:** **Option 2 with a 30-day free trial on `basic_pro`**.

---

### 3.2 DEC-COMM-02: Annual Professional Subscription Plans
- **Context:** Phase 3 proposed a KES 10,000 annual plan. The Phase 5 database migration supports `'annual'` intervals in check constraint `ck_plan_billing_interval`, but `run_seeds.py` seeded zero annual plans.
- **Options Considered:**
  - *Option 1:* Omit annual plans entirely; bill exclusively monthly.
  - *Option 2 (Recommended):* Seed annual counterparts for all 3 tiers using a standard "10 months for 12 months" incentive (16.7% discount):
    - `basic_pro_annual`: KES 25,000.00 / year
    - `standard_pro_annual`: KES 50,000.00 / year
    - `premium_pro_annual`: KES 90,000.00 / year
- **Financial Benefit:** Secures upfront liquidity and reduces annual payment gateway processing fees by ~90% per subscriber.
- **Group E Recommendation:** **Approve Option 2 and authorize seed addition**.

---

### 3.3 DEC-COMM-03: Gateway Processing Fee Allocation (Platform vs Professional)
- **Context:** Check constraint `ck_professional_earnings_ck_earning_net_calculation` mathematically subtracts `processing_fee` from the professional's net payout ($\text{net} = G - C - \text{fee}$). Simultaneously, Chart of Accounts Account `5000` is seeded as a platform expense account.
- **Options Considered:**
  - *Option 1 (Professional Absorbs):* Safaricom M-Pesa C2B transaction fee is deducted from the therapist's earnings. Results in odd payout figures (e.g. KES 2,677.00 instead of KES 2,700.00), triggering support complaints.
  - *Option 2 (Platform Absorbs - Recommended):* PsychHub absorbs payment processing fees as a cost of doing business. In `professional_earnings`, `processing_fee` is recorded as `0.00`. Actual fees from Safaricom statements are booked to Account `5000 Payment Gateway Fees`.
  - *Option 3 (Payer Surcharge):* Customer pays the session fee plus M-Pesa convenience fee at checkout. (Requires customer-facing UI changes).
- **Group E Recommendation:** **Approve Option 2 (Platform Absorbs Fees)**.

---

### 3.4 DEC-COMM-04: Educational Programme Commission Tariff
- **Context:** Phase 3 proposed 10% commission across all products. Phase 5 seeded 15% on educational programmes (`standard_programme_commission`) and 7% on sessions for premium subscribers (`premium_session_commission`). It omitted a discounted programme rate for premium subscribers.
- **Options Considered:**
  - *Option 1:* Revert programme commission to flat 10.00%.
  - *Option 2 (Recommended):* Maintain 15.00% standard programme commission, but seed an additional rule `premium_programme_commission` at 10.00% to reward `premium_pro` subscribers who create course content.
- **Group E Recommendation:** **Approve Option 2**.

---

### 3.5 DEC-COMM-05: Professional Payout Disbursement Frequency
- **Context:** Phase 3 proposed monthly disbursements. The database schema enforces KES 1,000 minimum threshold (`ck_payout_minimum_amount`) but leaves execution frequency to application scheduling.
- **Options Considered:**
  - *Option 1 (Monthly):* Disburse on the 1st of every month for previous month's earnings. High working capital retention for platform, but poor cash flow for therapists.
  - *Option 2 (Weekly - Recommended):* Automated batch compiled every Monday night; Maker-Checker approval Tuesday 09:00 EAT; disbursement Tuesday 10:00 EAT.
  - *Option 3 (Daily Instant):* Automated daily batching for balances $\ge \text{KES } 1,000$. Increases M-Pesa B2C transaction fees.
- **Group E Recommendation:** **Approve Option 2 (Weekly Batching)**.

---

### 3.6 DEC-COMM-06: Multi-Currency Strategy and FX Clearing Accounts
- **Context:** Phase 5 seeds and accounts are 100% hardcoded to `KES`.
- **Options Considered:**
  - *Option 1 (Recommended for Wave 1/2):* Enforce KES-only operations for platform launch in Kenya. Defer international card gateways and foreign currency clearing to Wave 3.
  - *Option 2:* Introduce USD currency plans and international card processing immediately.
- **Group E Recommendation:** **Approve Option 1 (KES-only baseline for Wave 1)**.
