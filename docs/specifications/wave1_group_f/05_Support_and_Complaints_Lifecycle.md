# Support & Complaints Operational Lifecycle

**Document Reference**: `docs/specifications/wave1_group_f/05_Support_and_Complaints_Lifecycle.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M1)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:15:00Z  
**Governing Baselines**: Phase 2 Functional Specification, Phase 3 Business Logic & Operational Workflows, Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`.

---

## 1. Multi-Channel Support Ticket Ingestion & Assignment

### 1.1 Ingestion Channels & Reference Code Generation
Support tickets originate across three primary ingestion channels:
1. **Authenticated Web Portal**: Client and professional web dashboards submitting structured inquiry forms.
2. **Mobile In-App Help Center**: React Native / Flutter mobile clients dispatching authenticated API requests.
3. **Inbound Transactional Email**: Inbound support emails processed via webhook ingestion gateways, mapping the sender's verified email to an active `User` record.

#### Reference Code Format
Every ticket generates an immutable, collision-resistant reference code satisfying unique constraint `uq_support_tickets_ticket_reference`:
```
Format: TICK-YYYYMMDD-XXXX
Example: TICK-20261110-8F4A
```
The reference code is generated via cryptographically secure pseudo-random alphanumeric characters (excluding ambiguous glyphs: `0`, `O`, `I`, `1`) prefixed with the UTC date of ingestion.

---

### 1.2 Ticket Priority Tiers & SLA Invariants

The `support_tickets` table enforces a check constraint `ck_ticket_priority`: `IN ('low', 'medium', 'high', 'urgent')`. Each tier defines automated first-response and full-resolution Service Level Agreements (SLAs).

| Priority Tier | Operational Criteria | Target First Response SLA | Target Resolution SLA | Escalation Threshold | Automated Action on Breach |
|---|---|---|---|---|---|
| `urgent` | Active booking session failure; payment processed without session link; active platform security lockout. | **1 Hour** (Clock Time) | **4 Hours** (Clock Time) | 80% (48 min response / 3.2 hrs resolution) | Auto-assign to Senior Support Lead; broadcast High-Priority Slack/SMS alert. |
| `high` | Billing double-charge dispute; upcoming session rescheduling failure (< 24 hrs); profile publication glitch. | **4 Hours** (Clock Time) | **24 Hours** (Clock Time) | 80% (3.2 hrs response / 19.2 hrs resolution) | Escalate to Tier-2 Support Queue; notify Support Supervisor. |
| `medium` | Non-urgent billing questions; course navigation difficulty; general account settings updates. | **12 Hours** (Clock Time) | **48 Hours** (Clock Time) | 80% (9.6 hrs response / 38.4 hrs resolution) | Flag as overdue in triage dashboard; rebalance agent queue. |
| `low` | Feature requests; general platform feedback; non-blocking cosmetic questions. | **24 Hours** (Clock Time) | **96 Hours** (Clock Time) | 80% (19.2 hrs response / 76.8 hrs resolution) | Weekly queue backlog report. |

---

### 1.3 Ticket Assignment & Load Balancing
Ticket distribution is tracked via `ticket_assignments`:
- An assignment establishes an active link between a `ticket_id` and an `agent_user_id`.
- The `is_active` boolean ensures that reassignment deactivates the previous agent (`UPDATE ticket_assignments SET is_active = FALSE WHERE ticket_id = :id AND is_active = TRUE;`) before creating the new assignment record.
- **Round-Robin & Workload Routing**: Tickets are assigned based on:
  1. Priority weighting (`urgent` tickets preempt low-priority queues).
  2. Agent category specialization (`billing`, `technical`, `booking`).
  3. Active agent load (number of open tickets currently assigned).

---

## 2. Support Ticket State Machine & Lifecycles

### 2.1 State Transition Diagram

```
       [ Open ] ◄─────────────────────────────────────────────┐
          │                                                  │ customer_reopened
          │  assign_agent / first_staff_response             │ (New user message on
          ▼                                                  │  resolved ticket)
   [ In Progress ] ────────────────► [ Awaiting User ] ──────┘
          │        staff_requests          │
          │        more_info               │ user_replies
          │                                ▼
          │                         [ In Progress ]
          │                                │
          ▼ resolve_ticket                 │ resolve_ticket
   [ Resolved ] ───────────────────────────┴─────────────────► [ Closed ]
          │               auto_close_after_72h                 ▲
          │               (No user dispute)                    │
          └────────────────────────────────────────────────────┘
```

---

### 2.2 State Transition Matrix: Support Tickets

| Current State | Event Trigger | Next State | Authorized Actor | Guard Conditions / Invariants | Side Effects |
|---|---|---|---|---|---|
| `open` | `assign_agent` | `in_progress` | Support Supervisor / Auto-Router | Agent must hold `support_agent` role. | `ticket_assignments` row inserted (`is_active = True`). |
| `open` / `in_progress` | `post_staff_reply` | `awaiting_user` | Assigned `support_agent` | Message must have `is_internal_note = False`. | First response SLA timer stopped; user notified via email/push. |
| `awaiting_user` | `post_client_reply`| `in_progress` | Ticket Reporter | Caller must be `reporter_user_id`. | Agent notified of user response; ticket returns to active queue. |
| `in_progress` | `resolve_ticket` | `resolved` | Assigned `support_agent` | Non-empty `resolution_notes` required. | `resolved_at = now()`; resolution SLA timer stopped; user satisfaction survey sent. |
| `resolved` | `reopen_ticket` | `open` | Ticket Reporter | Permitted within 72 hours of `resolved_at`. | Resolution status cleared; assigned agent alerted. |
| `resolved` | `close_ticket` | `closed` | System Auto-Worker / Agent | Elapsed time > 72 hours post-resolution. | Ticket finalized; conversation thread permanently locked against new messages. |

---

## 3. Threaded Communications & Internal Staff Notes Isolation

### 3.1 Privacy Isolation Model for `ticket_messages`
The `ticket_messages` table contains all conversation replies and internal annotations:
```sql
CREATE TABLE ticket_messages (
    id UUID PRIMARY KEY,
    ticket_id UUID NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    sender_user_id UUID NOT NULL REFERENCES users(id),
    message_body TEXT NOT NULL,
    is_internal_note BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

#### Absolute Isolation Guard
```
If caller is NOT a staff member (Role != 'support_agent', 'platform_admin', etc.):
  WHERE ticket_messages.is_internal_note = FALSE
```

1. **Internal Staff Notes (`is_internal_note = True`)**:
   - Used exclusively by support agents, leads, and engineers to document system diagnostic traces, payment transaction IDs, customer risk indicators, and supervisor advice.
   - **Strictly filtered out** of API responses returned to clients, learners, or non-staff professionals.
   - Attempt by a non-staff user to pass `is_internal_note = True` during message creation is rejected with HTTP 403 Forbidden.
2. **Public Conversation Messages (`is_internal_note = False`)**:
   - Visible to both the reporting user and assigned staff.
   - Triggers customer notifications across email and in-app feeds.

---

## 4. Formal Complaints & Disciplinary Investigation Lifecycle

### 4.1 Complaints Ingestion & Ethical Jurisdiction
Unlike general customer service inquiries, formal complaints involve legal, financial, or ethical grievances filed between two platform participants:
- **`complainant_user_id`**: The party lodging the grievance (e.g., client alleging therapist unprofessionalism, or therapist alleging client abuse).
- **`respondent_user_id`**: The party accused of misconduct.
- **Reference Code**: Unique identifier formatted as `CMP-YYYYMMDD-XXXX`.

#### Statutory Complaint Categories
- `ethics_violation`: Clinical boundary breach, dual relationships, breach of patient confidentiality.
- `unprofessional_conduct`: Chronic unpunctuality, unattended sessions, derogatory language.
- `financial_dispute`: Refusal of agreed refund, unauthorized card billing, service fee discrepancy.
- `harassment`: Inappropriate messaging, threats, intimidation.

---

### 4.2 Formal Complaints State Machine

```
                   [ Submitted ]
                         │
                         │ triage_complaint
                         │ Trigger: Complaints officer assigned
                         ▼
                  [ Under Review ] ◄─────────────────────────┐
                         │                                   │ request_rejoinder
                         │                                   │ (Respondent submits defense)
       ┌─────────────────┼─────────────────┐                 │
       │                 │                 │                 │
       ▼ dismiss_case    ▼ escalate_case   ▼ resolve_case    │
 [ Dismissed ]     [ Escalated ]    [ Resolved ]             │
 (Vexatious,      (Referred to      (Disciplinary            │
  unsubstantiated, Executive Panel   Sanction Issued          │
  no violation)    or KMPDC/KCPA)    or Settlement)          │
                         │                 │                 │
                         └─────────────────┴─────────────────┘
```

---

### 4.3 State Transition Matrix: Formal Complaints

| Current State | Event Trigger | Next State | Authorized Actor | Invariants & Operational Requirements | Disciplinary Actions Available |
|---|---|---|---|---|---|
| `submitted` | `triage_complaint` | `under_review` | `complaints_officer` | Reviewer must have no personal connection to complainant or respondent. | Claim complaint; notify respondent of formal grievance. |
| `under_review` | `dismiss_case` | `dismissed` | `complaints_officer` | Formal written dismissal findings recorded in `complaint_reviews`. | No sanction; complaint archived as unsubstantiated. |
| `under_review` | `escalate_case` | `escalated` | `complaints_officer` | Severe misconduct (statutory regulatory breach, fraud, gross negligence). | Referral to platform Clinical Ethics Board or statutory council (KMPDC/KCPA). |
| `under_review` | `resolve_case` | `resolved` | `complaints_officer` | Documented review in `complaint_reviews` with non-empty `action_taken`. | Warning issued; financial refund recommended; clinical supervision ordered; practice suspension. |

---

### 4.4 Disciplinary Sanctions & Cross-Domain Execution

When a complaint is resolved with findings against a respondent:
1. **Formal Practice Suspension**:
   - If the respondent is a practitioner and the review determines practice suspension is necessary:
   - The complaints officer invokes `POST /api/v1/admin/professionals/{id}/suspend`.
   - Practice authorization is suspended and the profile is unpublished, while the user account remains active.
2. **Financial Remedy / Refund Recommendation**:
   - If a financial settlement is ordered, BE-WS12 does NOT directly modify the ledger.
   - The complaints service emits a `RefundRecommendedSignal` containing `complaint_id`, `client_id`, `amount`, and `currency`.
   - Group E processes the refund and registers the ledger journal entry.
3. **Mandatory Supervisory Order**:
   - The practitioner is required to undergo 10 hours of documented clinical supervision before reinstatement.

---

## 5. Blind Escalation Protocol from Support & Complaints into Safeguarding

### 5.1 The Blind Handoff Principle
If a support ticket message, complaint narrative, or client reply indicates imminent self-harm, suicidal ideation, child sexual abuse, or elder violence:
- Support agents and complaints officers are NOT licensed crisis clinicians and must NOT attempt informal counseling.
- The agent must immediately trigger a **blind escalation handoff** into the isolated Safeguarding system.

### 5.2 Technical Execution Flow
1. **API Execution**:
   ```http
   POST /api/v1/support/tickets/{id}/escalate-safeguarding
   Content-Type: application/json

   {
     "risk_level": "immediate_harm",
     "incident_category": "self_harm_risk",
     "summary": "Client stated in ticket TICK-20261110-8F4A that they possess lethal means and intend to end their life tonight."
   }
   ```
2. **Atomic Ingestion**:
   - Inside an administrative service transaction, the safeguarding intake service creates a new `safeguarding_cases` row (`risk_level = 'immediate_harm'`, `status = 'opened'`).
   - An immutable event is logged in `safeguarding_events`.
   - An automated `data_retention_holds` record (`hold_type = 'safeguarding_hold'`) is attached to the affected user.
3. **Originating Ticket Closure**:
   - The support ticket status is updated to `'resolved'`.
   - `resolution_notes` is set to: `"Case transferred to specialized clinical operations"`.
   - A private internal message is posted: `"Ticket escalated to confidential safeguarding workflow. Access terminated for support tier."`
4. **Information Air-Gap**:
   - The API response to the support agent contains ONLY `{ "status": "escalated", "message": "Successfully transferred" }`.
   - **The newly created `case_reference` (e.g. `SG-20261110-994A`) or `case_id` is NEVER returned to the agent.**
   - The support agent is strictly blocked by PostgreSQL RLS from querying `safeguarding_cases`.

---

## 6. Operational API Schemas & Pydantic Contracts

```python
"""Pydantic v2 schemas for Support Tickets and Formal Complaints."""

from __future__ import annotations
from datetime import datetime
from uuid import UUID
from typing import Optional, List, Literal
from pydantic import BaseModel, Field

# ============================================================================
# Support Ticket Schemas
# ============================================================================

class SupportTicketCreateRequest(BaseModel):
    category: str = Field(
        ..., min_length=3, max_length=64, description="Inquiry category (technical, billing, booking, account)."
    )
    priority: Literal["low", "medium", "high", "urgent"] = Field(
        "medium", description="Operational priority grading."
    )
    subject: str = Field(
        ..., min_length=5, max_length=256, description="Concise ticket summary."
    )
    description: str = Field(
        ..., min_length=10, max_length=5000, description="Full description of issue."
    )

class TicketMessageCreateRequest(BaseModel):
    message_body: str = Field(
        ..., min_length=1, max_length=10000, description="Response or note text."
    )
    is_internal_note: bool = Field(
        False, description="Set True for private staff annotations (Staff Only)."
    )

class TicketAssignmentRequest(BaseModel):
    agent_user_id: UUID = Field(
        ..., description="UUID of support staff member receiving ticket."
    )

class TicketStatusUpdateRequest(BaseModel):
    status: Literal["open", "in_progress", "awaiting_user", "resolved", "closed"] = Field(
        ..., description="Target lifecycle status."
    )
    resolution_notes: Optional[str] = Field(
        None, max_length=2000, description="Mandatory summary when transitioning to resolved."
    )

class SupportBlindEscalationRequest(BaseModel):
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"] = Field(
        ..., description="Clinical risk rating for safeguarding intake."
    )
    incident_category: str = Field(
        ..., min_length=3, max_length=64, description="Safeguarding category (self_harm, child_abuse, violence)."
    )
    summary: str = Field(
        ..., min_length=20, max_length=5000, description="Detailed factual narrative for Designated Safeguarding Lead."
    )

# ============================================================================
# Formal Complaints Schemas
# ============================================================================

class ComplaintCreateRequest(BaseModel):
    respondent_user_id: UUID = Field(
        ..., description="UUID of user or professional accused of misconduct."
    )
    complaint_category: str = Field(
        ..., min_length=3, max_length=64, description="Category (ethics_violation, financial_dispute, harassment)."
    )
    description: str = Field(
        ..., min_length=20, max_length=10000, description="Detailed narrative of grievance and dates."
    )

class ComplaintReviewCreateRequest(BaseModel):
    action_taken: str = Field(
        ..., min_length=3, max_length=64, description="Action verb (warning_issued, refund_ordered, practice_suspended)."
    )
    notes: str = Field(
        ..., min_length=10, max_length=5000, description="Investigative findings, respondent submissions, rationale."
    )

class ComplaintStatusUpdateRequest(BaseModel):
    status: Literal["submitted", "under_review", "escalated", "resolved", "dismissed"] = Field(
        ..., description="Complaint state machine status."
    )
    resolution_notes: Optional[str] = Field(
        None, max_length=2000, description="Formal closing statement."
    )
```

---

## 7. Verification & Invalidation Conditions

### 7.1 Verification Invariants
1. A non-staff client querying `GET /api/v1/support/tickets/{id}/messages` must receive zero messages where `is_internal_note == True`.
2. Resolving a support ticket without supplying non-empty `resolution_notes` must fail validation with HTTP 422 Unprocessable Entity.
3. Executing a blind safeguarding escalation from a support ticket must close the ticket, emit a generic transfer note, and withhold the safeguarding case ID from the client response.

### 7.2 Invalidation Conditions
- Returning internal notes to unauthenticated or non-staff users.
- Re-opening or editing a ticket in `'closed'` status.
- Allowing a customer support agent to query or view the safeguarding case created via escalation.
