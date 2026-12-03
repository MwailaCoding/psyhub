# BE-WS11: Professional Subscription Lifecycle Diagram & State Architecture

**Document Identifier:** `PSYCHHUB-P6-WS11-DIAG-SUB-01`  
**Workstream:** BE-WS11 (Subscriptions, Commissions & Payouts)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/subscription_lifecycle_diagram.md`  
**Phase 5 Model Reference:** `psychhub_db.models.payments.ProfessionalSubscription` (`professional_subscriptions` table)  
**Constraint Reference:** `ck_professional_subscriptions_ck_subscription_status`, `ck_professional_subscriptions_ck_subscription_period_order`  
**Wave 1 Compliance:** Specification Only — Finite State Machine & Dunning Workflow  

---

## 1. Domain Overview & State Machine Constraints

Professional subscriptions govern access to PsychHub's clinical marketplace, patient booking calendar, video telehealth infrastructure, and educational programme publishing tools.

### Database Constraints (Phase 5):
- `ck_subscription_status`: `status IN ('active', 'past_due', 'cancelled', 'expired')`
- `ck_subscription_period_order`: `current_period_end > current_period_start`

---

## 2. Subscription State Transition Diagram

```mermaid
stateDiagram-v2
    [*] --> active: Initial Plan Purchase Settled (POST /subscriptions/subscribe)
    
    active --> active: Scheduled Renewal Settled (period_end += 1 interval)
    active --> active: Plan Tier Upgrade / Downgrade (Prorated Adjustment)
    active --> past_due: Renewal Payment Attempt Failed (Dunning Day 0)
    active --> cancelled: User Opts Out of Renewal (cancel_at_period_end = True)
    
    past_due --> active: Payment Retry Succeeded within Grace Period (7 Days)
    past_due --> expired: Grace Period Elapsed without Settlement (Dunning Day 7)
    
    cancelled --> active: User Rescinds Cancellation before period_end
    cancelled --> expired: Current Period End Reached without Renewal
    
    expired --> active: Re-activation / Resubscription Settled
    
    expired --> [*]
```

---

## 3. Detailed State Transition Matrix

| Current State | Target State | Trigger / Event | Preconditions | Postconditions & Operational Actions |
|:---|:---|:---|:---|:---|
| `[*] (None)` | `active` | Initial Subscription Checkout | Valid `professional_profile_id`, active `plan_id`, successful M-Pesa settlement | `ProfessionalSubscription` record inserted; `current_period_start = NOW()`, `current_period_end = NOW() + 1 month`. Directory listing activated. |
| `active` | `active` | Monthly Renewal Settlement | Active subscription, successful renewal STK push payment | `current_period_start = current_period_end`, `current_period_end += 1 month`. `Subscription Revenue` (Account 4100) credited. |
| `active` | `active` | Plan Tier Upgrade (e.g. Basic $\rightarrow$ Premium) | Immediate prorated obligation paid | `plan_id` updated; new commission rate applied immediately; invoice receipt dispatched. |
| `active` | `past_due` | Renewal Payment Failed | Renewal payment rejected, timed out, or insufficient funds on Day 0 | `status = 'past_due'`; 7-day grace period clock begins; Dunning alert #1 sent via Email and SMS. Entitlements retained. |
| `active` | `cancelled` | User Cancels Auto-Renewal | Professional requests cancellation in dashboard | `cancel_at_period_end = True`, `cancelled_at = NOW()`. `status = 'cancelled'`. Access retained until `current_period_end`. |
| `past_due` | `active` | Dunning Retry Settlement | Payment received via Dunning Retry #1 or #2 or manual invoice settlement | `status = 'active'`; `current_period_end` extended; grace period cleared; confirmation receipt sent. |
| `past_due` | `expired` | Grace Period Expiry (Day 7) | 7 days elapsed with zero successful settlement | `status = 'expired'`; public directory listing hidden; booking calendar disabled; domain event `subscription.expired` emitted. |
| `cancelled` | `active` | Reactivate Auto-Renewal | Cancellation rescinded before `current_period_end` | `cancel_at_period_end = False`, `cancelled_at = NULL`. Status reverted to `active`. |
| `cancelled` | `expired` | Term End Reached | `NOW() >= current_period_end` | `status = 'expired'`; marketplace entitlements revoked. |
| `expired` | `active` | Resubscription Checkout | Professional settles new subscription obligation | `status = 'active'`; new `current_period_start` and `current_period_end` established; listing restored. |

---

## 4. End-to-End Dunning & Renewal Lifecycle Sequence

The following sequence illustrates the automated 7-day dunning workflow executing across background workers:

```mermaid
sequenceDiagram
    autonumber
    participant Worker as Subscription Renewal Worker
    participant DB as PostgreSQL (payments domain)
    participant Mpesa as Safaricom Daraja API
    participant Notif as Group F (Notifications Engine)
    participant Entitle as Group B (Professional Identity)

    Note over Worker: T-3 Days: Obligation Pre-Generation
    Worker->>DB: SELECT * FROM professional_subscriptions WHERE status='active' AND current_period_end <= NOW() + INTERVAL '3 days'
    Worker->>DB: INSERT INTO financial_obligations (obligation_type='subscription_payment', amount_due=price, due_date=current_period_end)
    
    Note over Worker: Day 0: Scheduled Renewal Execution
    Worker->>Mpesa: POST /mpesa/stkpush/v1/processrequest (Initiate Renewal STK Push)
    alt Payment Successful
        Mpesa-->>Worker: Callback: ResultCode 0 (Settled)
        Worker->>DB: UPDATE professional_subscriptions SET current_period_end = current_period_end + INTERVAL '1 month'
        Worker->>Notif: Dispatch Renewal Receipt (Email/SMS)
    else Payment Fails (Insufficient Funds / Timeout)
        Mpesa-->>Worker: Callback: ResultCode 1 / 1037 (Failed)
        Worker->>DB: UPDATE professional_subscriptions SET status='past_due'
        Worker->>Notif: Send Dunning Alert #1: "Renewal failed. 7-day grace period started."
    end

    Note over Worker: Day 2: Dunning Retry #1
    Worker->>Mpesa: Trigger Retry STK Push
    alt Settled
        Mpesa-->>Worker: ResultCode 0 -> Revert status to 'active'
    else Still Failed
        Worker->>Notif: Send Dunning Alert #2: "Second payment attempt failed. 5 days remaining in grace period."
    end

    Note over Worker: Day 5: Dunning Retry #2
    Worker->>Mpesa: Trigger Final Automated STK Push
    alt Settled
        Mpesa-->>Worker: ResultCode 0 -> Revert status to 'active'
    else Still Failed
        Worker->>Notif: Send Urgent Final Alert: "48 hours until platform suspension."
    end

    Note over Worker: Day 7 (23:59 EAT): Grace Period Expiry
    Worker->>DB: UPDATE professional_subscriptions SET status='expired' WHERE status='past_due' AND current_period_end + INTERVAL '7 days' <= NOW()
    Worker->>Entitle: De-index Professional Directory Listing & Suspend Calendars
    Worker->>Notif: Send Account Suspension Notice
```

---

## 5. Proration & Tier Change Specifications

### 5.1 Mid-Cycle Plan Upgrades (e.g. Basic to Premium)
When a professional upgrades from `basic_pro` (KES 2,500) to `premium_pro` (KES 9,000) mid-billing cycle:
1. **Unused Credit Calculation**:
   $$\text{Unused Credit} = \text{Current Plan Price} \times \frac{\text{Days Remaining in Cycle}}{\text{Total Days in Cycle}}$$
2. **New Tier Obligation**:
   $$\text{Prorated Charge} = \left(\text{New Plan Price} \times \frac{\text{Days Remaining}}{\text{Total Days}}\right) - \text{Unused Credit}$$
3. **Settlement**: An immediate STK Push obligation is issued for the difference. Upon settlement, `plan_id` is updated, and the lower commission rate (7%) applies to all subsequent bookings immediately.

### 5.2 Mid-Cycle Plan Downgrades
- Downgrades (e.g. Premium to Standard) take effect at the end of the current billing cycle (`current_period_end`).
- The professional retains premium features and discounted commissions until the period expires.
- The next scheduled renewal obligation is generated at the lower tier price.
