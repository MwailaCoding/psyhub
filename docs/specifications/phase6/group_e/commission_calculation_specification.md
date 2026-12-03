# BE-WS11: Platform Commission Calculation & Net Earning Specification

**Document Identifier:** `PSYCHHUB-P6-WS11-SPEC-COMM-01`  
**Workstream:** BE-WS11 (Subscriptions, Commissions & Payouts)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/commission_calculation_specification.md`  
**Phase 5 Model Reference:** `psychhub_db.models.payments.CommissionRule`, `psychhub_db.models.payments.ProfessionalEarning`  
**Constraint Reference:** `ck_commission_rules_ck_comm_rate_range`, `ck_commission_rules_ck_comm_fixed_fee_non_negative`, `ck_professional_earnings_ck_earning_net_calculation`  
**Wave 1 Compliance:** Specification Only — Configurable Rules Engine, PO/Finance Parameterization  

---

## 1. Executive Summary & Purpose

The Platform Commission Engine is responsible for calculating PsychHub's remuneration for providing marketplace discovery, practice management software, payment clearing, and telehealth infrastructure.

This specification details:
1. The mathematical formulas governing platform commissions and professional net earnings.
2. The dynamic rule evaluation engine consuming `commission_rules` and professional subscription tiers.
3. The precision and rounding standards required for financial correctness.
4. Treatment of payment gateway processing fees and negative earning prevention.
5. Parameterization mechanisms to allow Product Owner / Finance approval without code alterations.

---

## 2. Commission Rules Inventory (Phase 5 Baseline)

PsychHub stores commission parameters in `commission_rules` (`ck_comm_target_type IN ('session', 'programme')`):

| Rule Identifier | Target Type | Percentage Rate | Fixed Fee | Currency | Context & Subscription Applicability |
|:---|:---:|:---:|:---:|:---:|:---|
| `standard_session_commission` | `session` | **10.00%** | KES 0.00 | KES | Default rule applied to 1-on-1 consultations for professionals on `basic_pro` or `standard_pro`. |
| `standard_programme_commission`| `programme` | **15.00%** | KES 0.00 | KES | Default rule applied to educational psychoeducation courses and programmes. |
| `premium_session_commission` | `session` | **7.00%** | KES 0.00 | KES | Preferential discounted rate awarded to subscribers holding an active `premium_pro` plan. |

*Commercial Discrepancy Note:* Phase 3 proposed a flat 10.00% rate across all sessions and programmes. Phase 5 introduced the 15% programme rate and 7% premium discount. This specification treats all tariffs as **configurable database parameters**, ensuring either commercial policy can be operated without altering application logic.

---

## 3. Mathematical Formulae & Net Earning Architecture

### 3.1 The Net Earning Check Constraint
Every professional earning record inserted into `professional_earnings` is subject to database-level check constraint `ck_professional_earnings_ck_earning_net_calculation`:

$$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$

Where:
- $\text{gross\_amount} > 0$ (`ck_earning_positive_gross`)
- $\text{platform\_commission} \ge 0$ (`ck_earning_commission_non_negative`)
- $\text{processing\_fee} \ge 0$ (`ck_earning_fee_non_negative`)
- $\text{net\_earning} \ge 0$ (Implicit constraint: net earning cannot be negative)

### 3.2 Platform Commission Formula
Given transaction gross amount $G$, active percentage rate $P$, and fixed fee $F$:

$$\text{platform\_commission} = \text{Quantize}_{0.01}\left( G \times \frac{P}{100} \right) + F$$

### 3.3 Rounding & Precision Standards
- **Floating-point types (`float`, `double`) are strictly prohibited** in Python services and SQL queries.
- All calculations must use Python's `decimal.Decimal` with context `ROUND_HALF_UP` (standard commercial financial rounding to 2 decimal places: `0.005` rounds up to `0.01`).

```python
from decimal import Decimal, ROUND_HALF_UP

def calculate_commission(
    gross_amount: Decimal, 
    percentage_rate: Decimal, 
    fixed_fee: Decimal = Decimal("0.00")
) -> Decimal:
    raw_commission = (gross_amount * (percentage_rate / Decimal("100.00"))) + fixed_fee
    return raw_commission.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
```

---

## 4. Rule Resolution & Tiered Evaluation Flowchart

```mermaid
flowchart TD
    Start([Fulfilment Signal Received]) --> CheckType{Target Type?}
    
    CheckType -- Programme --> FetchProgRule[Fetch Active Rule for target_type='programme']
    FetchProgRule --> ApplyProgComm[Apply standard_programme_commission: 15.00%]
    
    CheckType -- Session --> CheckSub[Query Professional's Active Subscription Tier]
    
    CheckSub --> IsPremium{Plan == 'premium_pro' & Status == 'active'?}
    
    IsPremium -- Yes --> ApplyPremSession[Apply premium_session_commission: 7.00%]
    IsPremium -- No --> ApplyStdSession[Apply standard_session_commission: 10.00%]
    
    ApplyProgComm --> CalcGross[Compute Commission Amount]
    ApplyPremSession --> CalcGross
    ApplyStdSession --> CalcGross
    
    CalcGross --> CheckGatewayPolicy{Platform Absorbs Gateway Fee?}
    
    CheckGatewayPolicy -- Yes (Recommended) --> ZeroFee[processing_fee = 0.00\nPlatform books fee to Account 5000]
    CheckGatewayPolicy -- No --> DeductFee[processing_fee = Safaricom Tariff]
    
    ZeroFee --> CalcNet[net_earning = gross_amount - commission - processing_fee]
    DeductFee --> CalcNet
    
    CalcNet --> AssertBalance{net_earning >= 0?}
    AssertBalance -- Yes --> SaveEarning[INSERT INTO professional_earnings\nstatus = 'accrued']
    AssertBalance -- No --> RaiseError[ABORT: Negative Net Earning Violation]
    SaveEarning --> End([Earning Accrued])
```

---

## 5. Worked Calculation Scenarios

### Scenario 1: Standard Therapy Session (Basic / Standard Therapist)
- **Consultation Price:** KES 2,500.00
- **Subscription Tier:** `standard_pro`
- **Rule Selected:** `standard_session_commission` ($P = 10.00\%$, $F = 0.00$)
- **Commission Calculation:** $2,500.00 \times 0.10 = \text{KES } 250.00$
- **Processing Fee Treatment:** Platform absorbs (recorded as KES 0.00 in earning)
- **Net Professional Earning:** $2,500.00 - 250.00 - 0.00 = \textbf{KES 2,250.00}$
- **Database Insertion:**
  - `gross_amount`: `2500.00`
  - `platform_commission`: `250.00`
  - `processing_fee`: `0.00`
  - `net_earning`: `2250.00`

### Scenario 2: Therapy Session conducted by Premium Tier Therapist
- **Consultation Price:** KES 4,000.00
- **Subscription Tier:** `premium_pro` (Discounted commission privilege)
- **Rule Selected:** `premium_session_commission` ($P = 7.00\%$, $F = 0.00$)
- **Commission Calculation:** $4,000.00 \times 0.07 = \text{KES } 280.00$
- **Processing Fee Treatment:** Platform absorbs
- **Net Professional Earning:** $4,000.00 - 280.00 - 0.00 = \textbf{KES 3,720.00}$
- **Therapist Advantage:** Therapist earns KES 120.00 more per session than standard tier.

### Scenario 3: Psychoeducation Course Enrolment
- **Course Price:** KES 12,000.00
- **Target Type:** `programme`
- **Rule Selected:** `standard_programme_commission` ($P = 15.00\%$, $F = 0.00$)
- **Commission Calculation:** $12,000.00 \times 0.15 = \text{KES } 1,800.00$
- **Processing Fee Treatment:** Platform absorbs
- **Net Professional Earning:** $12,000.00 - 1,800.00 - 0.00 = \textbf{KES 10,200.00}$

---

## 6. Edge Cases & Defensive Safeguards

### 6.1 Pro-Bono & Zero-Fee Services
- If a professional sets a session price to KES 0.00 (or if 100% subsidized by a clinical voucher):
- The obligation amount is KES 0.00 (waived).
- Commission calculation is bypassed ($G = 0, C = 0, \text{Net} = 0$). No earning record is generated.

### 6.2 Negative Balance Safeguard
- Under no circumstance may $\text{platform\_commission} + \text{processing\_fee} > \text{gross\_amount}$.
- An assertion error `ERR_COMMISSION_EXCEEDS_GROSS` aborts transaction posting if net earning evaluates to $< 0.00$.

### 6.3 Reversals & Refund Clawbacks
- When a consultation is cancelled and refunded prior to session execution:
- The associated `professional_earnings` record transitions from `accrued` to `reversed`.
- No payout is ever scheduled for a reversed earning.
- If a refund is granted *after* an earning has transitioned to `available` or `paid_out`, an offsetting adjustment is generated (see Section 6 of BE-WS11 Detailed Specification).
