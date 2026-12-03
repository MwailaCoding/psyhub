# Unresolved Decision Register & Architectural Governance Record

**Document Reference:** Deliverable 16 — Wave 1 Group D  
**Governing Modules:** BE-WS07 (Therapist–Client Engagement), BE-WS08 (Availability & Booking), BE-WS09 (Live Telehealth & Recording)  
**Governance Bodies:** Clinical Governance Board, Legal & Regulatory Compliance Committee, Chief Foundation Architect (Agent 00)  
**Status:** FORMAL ARCHITECTURE DECISION REGISTER (Wave 1 Deferrals & Policy Hooks)  

---

## 1. Governance Charter & Deferral Protocol

In clinical healthcare systems, specific domain boundaries intersect with legal licensure, clinical liability (malpractice/duty of care), statutory data protection (e.g., Kenya Data Protection Act 2019, Health Act 2017), and commercial financial policy. Engineering specifications must **never unilaterally invent business policies, statutory retention durations, or financial penalties** where regulatory or clinical governance sign-off is mandatory.

The **PsychHub Wave 1 Deferral Protocol** mandates:
1. **Explicit Identification**: Every unresolved policy or trigger is assigned a globally unique Decision Identifier (`DEC-D-XX`).
2. **Exhaustive Tradeoff Analysis**: Each alternative is rigorously evaluated across legal liability, clinical safety, user conversion friction, operational complexity, and technical architecture.
3. **Formal Deferral Statement**: A clear, binding declaration that the item is intentionally **DEFERRED** in Wave 1 pending formal board ratification.
4. **Parameterization & Extensibility**: The software architecture must provide configurable strategy patterns, database flags, and parameter hooks so that when governance issues a final ruling, the system activates the selected policy with **zero code modifications or schema migrations**.

---

## 2. Register Summary

| Decision ID | Title | Scope | Options Evaluated | Current Status | Governance Authority | Parameter Hook / Strategy Pattern |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DEC-D-01** | Relationship-Creation Trigger Strategy | BE-WS07 / BE-WS08 | Option A, B, C, D | **DEFERRED** | Clinical Governance Board & Legal Council | `IRelationshipTriggerStrategy` / `ENGAGEMENT_TRIGGER_STRATEGY` |
| **DEC-D-02** | Telehealth Recording Retention & Purge Policy | BE-WS09 / Group A | Indefinite vs 30d vs 1yr vs Clinical Arc | **DEFERRED** | Data Protection Officer (DPO) & KMPDC | `RECORDING_RETENTION_DAYS`, `AUTO_PURGE_ENABLED` |
| **DEC-D-03** | Cancellation Windows & No-Show Penalties | BE-WS08 / Group E | Tiered fee vs Flat fee vs Provider discretion | **DEFERRED** | Commercial Operations & Legal Council | `CANCELLATION_FREE_WINDOW_HOURS`, `LATE_CANCELLATION_FEE_PCT` |
| **DEC-D-04** | Live Session Emergency Safeguarding Escalation | BE-WS09 / BE-WS07 | Platform dispatch vs Clinician duty vs Hybrid | **DEFERRED** | Chief Medical Officer & Clinical Safeguarding Lead | `SAFEGUARDING_ESCALATION_MODE`, `EMERGENCY_HOTLINE_REGISTRY` |

---

## 3. Decision DEC-D-01: Relationship-Creation Trigger Strategy

### 3.1 Context & Regulatory Dilemma
A foundational question in telemedicine is: *At what precise moment is a formal therapeutic relationship established between a client and an independent licensed healthcare provider?*
- In Kenyan statutory law (Medical Practitioners and Dentists Act Cap 253, KMPDC Telemedicine Guidelines 2021) and international psychological standards (APA, BACP, KCPA), establishing a therapeutic relationship creates an immediate **legal duty of care**.
- If a relationship is created prematurely (e.g. simply because a client signs up or selects a therapist on a webpage), the therapist could be legally liable for patient abandonment or failure to triage acute suicidality before even reviewing the client's intake or clinical history.
- Conversely, if relationship creation is delayed too late, clients cannot view shared psychoeducational materials or execute collaborative goal-setting before their first live consultation.

### 3.2 Evaluation of the 4 Alternatives

#### Option A: Explicit Intake Submission & Clinical Review Approval
- **Mechanism**: Client registers, selects a therapist, and completes a dynamic clinical intake questionnaire. The relationship is initially created in `pending_review`. The therapist reviews the intake responses and explicitly clicks "Approve & Establish Care", transitioning the relationship to `active`.
- **Legal & Clinical Liability**: **OPTIMAL**. The therapist actively verifies that the client's clinical presentation falls within their scope of competence (e.g. non-psychotic, adult depression) before assuming legal duty of care. Protects practitioner from unexpected high-risk caseloads.
- **User Experience & Friction**: **HIGH FRICTION**. The client cannot immediately book or schedule an appointment; they must wait asynchronously for clinician review (lag of 2 to 24 hours).
- **Billing Dependencies**: Intake occurs prior to financial commitment; therapist performs administrative review without guaranteed session fee.

#### Option B: Initial Booking Request Approval (Therapist Accepts First Consultation)
- **Mechanism**: Relationship is tied directly to the first appointment booking. When a client submits a booking request or reserves a slot for an initial consultation, the relationship is created in `pending`. When the therapist accepts the booking request (or when an instant booking is confirmed), the relationship transitions to `active`.
- **Legal & Clinical Liability**: **MODERATE / CONTROLLED**. The intent to establish care is grounded in a scheduled consultation. If the therapist rejects the booking request, the relationship is voided (`rejected`), terminating any prospective duty of care before consultation begins.
- **User Experience & Friction**: **LOW FRICTION**. Matches standard e-commerce and telemedicine consumer expectations. The client books a time and establishes care in a single continuous checkout flow.
- **Billing Dependencies**: Tightly coupled with Group E slot hold and payment authorization. If payment fails or reservation expires, the pending relationship is automatically purged or released.

#### Option C: First Completed Clinical Session
- **Mechanism**: The relationship remains in `prospective` / `unestablished` throughout intake, booking, payment, and pre-session waiting room. It only transitions to `active` (`status = 'active'`) when the therapist marks the first live clinical consultation as `completed`.
- **Legal & Clinical Liability**: **VERY LOW RISK**. Strict adherence to the doctrine that an evaluation consultation is purely an assessment to determine therapeutic fit. If either party declines further therapy, no ongoing clinical relationship ever existed.
- **User Experience & Friction**: **MINIMAL FRICTION**. Zero barriers to booking or attending initial consultation.
- **Billing Dependencies**: Post-session relationship activation creates complex edge cases: client cannot co-view goals or administrative summaries until after consultation completion. If the first session is cancelled or no-showed, no relationship is ever formed.

#### Option D: Formal Bilateral Service Agreement (Dual Digital Signatures)
- **Mechanism**: Before any appointment can occur or relationship activate, both client and therapist must execute a versioned, legally binding digital service contract (Therapeutic Agreement & Informed Consent Document) using cryptographic digital timestamps and IP capture.
- **Legal & Clinical Liability**: **GOLD STANDARD LEGAL DEFENSE**. Zero ambiguity regarding terms, emergency disclaimers, cancellation policies, and malpractice jurisdiction. Complete documentation for regulatory audits.
- **User Experience & Friction**: **VERY HIGH FRICTION**. Mandates reading and signing multi-page legal documents prior to scheduling. Significantly impairs conversion rates for acute clients seeking immediate support.
- **Billing Dependencies**: Document signing can be decoupled from payment, but must precede live session provisioning.

### 3.3 Comparative Tradeoff Matrix

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                    DEC-D-01: RELATIONSHIP-CREATION TRIGGER COMPARATIVE TRADEOFF MATRIX                                │
├────────────────────────┬──────────────────────────┬──────────────────────────┬──────────────────────────┬──────────────────────────────┤
│ Evaluation Dimension   │ Option A: Intake Review  │ Option B: Booking Accept │ Option C: First Session  │ Option D: Bilateral Contract │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Legal Duty of Care     │ Established upon clinician│ Established upon booking │ Established only after   │ Established upon bilateral   │
│ Inception Point        │ triage approval          │ confirmation / hold      │ consultation completion  │ signature execution          │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Malpractice / Abandon- │ Very Low: Clinician vets │ Low: Clinician accepts or│ Minimal: Consultation is │ Zero: Complete contractual   │
│ ment Liability Risk    │ competence prior to care │ rejects booking request  │ purely diagnostic/triage │ liability boundary           │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Clinical Governance    │ Optimal: Guarantees      │ Good: Clinician reviews  │ Fair: Fit evaluated      │ Optimal: Formally compliant  │
│ Rating (KMPDC / KCPA)  │ pre-encounter triage     │ appointment notes        │ during live encounter    │ with statutory consent acts  │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Client Onboarding      │ High (Async review delay │ Low (Direct scheduling   │ Very Low (Instant access │ Extreme (Requires legal read │
│ Friction & Drop-Off    │ of 2 to 24 hours)        │ during checkout)         │ to booking calendar)     │ & dual e-signature gate)     │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Commercial Impact      │ Reduced immediate GMV;   │ High conversion; fits    │ Maximizes initial booking│ Reduces spontaneous checkout;│
│                        │ higher client retention  │ direct-to-consumer model │ volume                   │ best for enterprise/B2B      │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Technical Complexity   │ Moderate (Intake queue & │ Moderate (Coordinates    │ High (State machine lags │ High (Digital signature      │
│                        │ clinician review UI)     │ with WS08 reservation)   │ until session completion)│ engine & document rendering) │
├────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────┼──────────────────────────────┤
│ Wave 1 Recommendation  │ Recommended for Private  │ Recommended for General  │ Secondary Fallback       │ Recommended for Enterprise / │
│                        │ Specialized Psychotherapy│ E-Consultations          │                          │ Minors (if ever approved)    │
└────────────────────────┴──────────────────────────┴──────────────────────────┴──────────────────────────┴──────────────────────────────┘
```

### 3.4 Governance Deferral Declaration
> **BINDING ARCHITECTURAL STATEMENT ON DEC-D-01:**  
> The final authoritative selection between Option A, Option B, Option C, and Option D is **EXPLICITLY DEFERRED** in Wave 1.  
> Neither this specification nor the engineering implementation shall hardcode or prematurely enforce a single trigger moment. The determination requires formal joint review and written sign-off from the **Clinical Governance Board**, the **Legal & Regulatory Compliance Committee**, and the **Chief Foundation Architect (Agent 00)**.

### 3.5 Technical Extensibility Architecture (Strategy Pattern)
To ensure the backend codebase remains 100% production-ready and agnostic to the eventual governance ruling, BE-WS07 specifies an abstract Strategy Pattern (`IRelationshipTriggerStrategy`). The active strategy is selected via application environment variable `ENGAGEMENT_TRIGGER_STRATEGY`:

```python
# app/services/relationship_trigger_strategy.py
from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session
from app.models.engagements import ClientProfessionalRelationship

class IRelationshipTriggerStrategy(ABC):
    """Abstract interface governing relationship creation trigger strategies."""

    @abstractmethod
    def on_intake_reviewed(
        self, session: Session, intake_submission_id: UUID, reviewer_user_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Option A: Triggered when clinician explicitly approves intake submission."""
        pass

    @abstractmethod
    def on_booking_confirmed(
        self, session: Session, booking_id: UUID, client_user_id: UUID, professional_profile_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Option B: Triggered when booking request is approved or direct booking confirmed."""
        pass

    @abstractmethod
    def on_first_session_completed(
        self, session: Session, session_id: UUID, client_user_id: UUID, professional_profile_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Option C: Triggered when initial consultation transitions to completed."""
        pass

    @abstractmethod
    def on_agreement_signed(
        self, session: Session, agreement_id: UUID, client_user_id: UUID, professional_profile_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Option D: Triggered when bilateral service agreement is digitally executed."""
        pass
```

---

## 4. Decision DEC-D-02: Recording Retention and Automated Purge Policy

### 4.1 Context & Regulatory Dilemma
Live video recordings of psychotherapy sessions contain the most sensitive category of personal data imaginable: intimate disclosures of trauma, mental health diagnoses, relationship conflicts, and medical history.
- **Kenya Data Protection Act 2019 (Section 39)**: Data controllers must not retain personal data for a period longer than is necessary to achieve the purpose for which it was collected.
- **Kenya Medical Practitioners and Dentists Council (KMPDC) / Health Act 2017**: Clinical medical records must be retained for minimum statutory periods (e.g. 7 to 10 years). However, *does an audiovisual raw video recording constitute a statutory medical record, or is it an ephemeral diagnostic aid where the written administrative summary serves as the permanent record?*
- **Storage & Liability Costs**: Storing petabytes of high-definition video indefinitely on Cloudflare R2 introduces severe data breach liabilities and exponential infrastructure costs.

### 4.2 Evaluated Alternatives
1. **Alternative 1: Ephemeral 30-Day Auto-Purge**: Recordings are maintained on Cloudflare R2 for exactly 30 days following session completion to allow clinical review or supervision, after which a background worker permanently shreds the object from R2 and scrubs metadata.
2. **Alternative 2: 1-Year Clinical Arc Retention**: Recordings are preserved for 365 days to support long-term therapy review, then transitioned to cold archive storage.
3. **Alternative 3: Permanent Archive (Statutory 7-Year Retain)**: Recordings are treated as permanent medical charts and locked under immutable legal hold for 7 years.
4. **Alternative 4: Client-Controlled On-Demand Deletion**: The client holds the sovereign legal right under Section 40 of KDPA to request immediate deletion of their recording at any time via a self-service button in their privacy portal.

### 4.3 Governance Deferral & Parameterized Configuration Hooks
> **BINDING ARCHITECTURAL STATEMENT ON DEC-D-02:**  
> Group D strictly refuses to invent an arbitrary retention number (such as 30, 90, or 365 days) as final platform policy. Final retention durations require formal legal determination from the **Data Protection Officer (DPO)** and **Clinical Governance Board**.

The storage and recording lifecycle engine implements configurable parameter hooks in `app/core/config.py`:
- `RECORDING_RETENTION_DAYS: int = int(os.getenv("PSYCHHUB_RECORDING_RETENTION_DAYS", "30"))`
- `RECORDING_PURGE_GRACE_PERIOD_HOURS: int = int(os.getenv("PSYCHHUB_RECORDING_PURGE_GRACE_PERIOD_HOURS", "72"))`
- `RECORDING_AUTO_PURGE_ENABLED: bool = os.getenv("PSYCHHUB_RECORDING_AUTO_PURGE_ENABLED", "True").lower() == "true"`
- `RECORDING_STORAGE_TIER_TRANSITION_DAYS: Optional[int] = None`

When a final duration is ratified, operations updates the environment configuration without modifying backend code or database triggers.

---

## 5. Decision DEC-D-03: Cancellation Windows and No-Show Penalty Policy

### 5.1 Context & Commercial Boundary
In professional clinical scheduling, last-minute client cancellations and unattended sessions ("no-shows") inflict severe financial damage on therapists who cannot re-book the lost time window.
- In private practice, standard policies enforce a "24-hour notice" rule, charging 50% to 100% of the session fee for late cancellations.
- In mental health, clients frequently experience acute panic, depression-induced immobilization, or medical emergencies that make attending consultations impossible. Punitive financial penalties can cause severe distress and reputational harm.
- **Architectural Boundary**: Group D governs **clinical scheduling and attendance states**; Group E governs **financial ledgers, fee deductions, and refunds**. Group D must NEVER invent specific currency penalty amounts or percentages.

### 5.2 Evaluated Alternatives
1. **Alternative 1: Hard 24-Hour Cancellation Window with 100% Fee Forfeiture**: Free cancellation permitted up to 24 hours before start. Cancellations within 24 hours forfeit full fee to compensate provider.
2. **Alternative 2: Tiered Window**:
   - $> 24$ hours: 100% refund.
   - $12 - 24$ hours: 50% refund.
   - $< 12$ hours / No-Show: 0% refund.
3. **Alternative 3: Therapist Discretionary Fee Waiver**: When a client cancels late or no-shows, the fee is placed in an escrow hold; the therapist can click "Waive Late Penalty (Compassionate Grounds)" to grant a full refund.

### 5.3 Governance Deferral & Policy Hooks
> **BINDING ARCHITECTURAL STATEMENT ON DEC-D-03:**  
> The financial fee structures and penalty percentages for late cancellations and no-shows are **DEFERRED** to the Commercial Operations Directorate and Group E Financial Architecture.  
> Group D specifies only the **domain state transitions** (`cancelled_by_client_late`, `no_show`) and emits standardized CloudEvents (`psychhub.clinical.booking.cancelled_late`, `psychhub.clinical.session.no_show`), delegating calculation of fees to the Group E financial policy engine.

Configurable parameter hooks provided by BE-WS08:
- `CANCELLATION_FREE_WINDOW_HOURS: int = int(os.getenv("PSYCHHUB_CANCELLATION_FREE_WINDOW_HOURS", "24"))`
- `RESCHEDULE_WINDOW_HOURS: int = int(os.getenv("PSYCHHUB_RESCHEDULE_WINDOW_HOURS", "12"))`
- `NO_SHOW_ATTENDANCE_GRACE_MINUTES: int = int(os.getenv("PSYCHHUB_NO_SHOW_GRACE_MINUTES", "15"))`
- `THERAPIST_DISCRETIONARY_WAIVER_ENABLED: bool = True`

---

## 6. Decision DEC-D-04: Live Session Emergency Safeguarding Escalation Protocol

### 6.1 Context & Clinical Risk
During a live WebRTC psychotherapy consultation, a client may exhibit acute suicidal intent, self-harm, psychosis, or express imminent threats to third parties.
- Unlike in-person therapy where physical emergency services can be summoned to a clinic, telehealth encounters occur across distributed locations.
- **Legal Dilemma**: Is the platform a mere telecommunications intermediary, or does it share affirmative legal duty to dispatch emergency services?
- In Kenya, emergency infrastructure lacks a centralized 911 dispatch with automatic geolocation. Emergency response relies on local police stations, Kenya Red Cross (1199), and private ambulance dispatchers.

### 6.2 Evaluated Alternatives
1. **Alternative 1: Clinician Autonomous Duty (Platform Non-Intervention)**: The platform provides zero automated dispatching. The therapist retains sole independent clinical responsibility to execute their personal emergency safeguarding plan, contacting the client's nominated emergency contact or local authorities.
2. **Alternative 2: Platform-Assisted Emergency Escalation**: The therapist interface features a dedicated red "Emergency Safeguarding Trigger" button. When clicked:
   - Displays the client's verified physical address and emergency contact details on the therapist screen.
   - Automatically logs a high-priority `sensitive_access_event` (Emergency Disclosure).
   - Generates an automated SMS / phone alert to the on-call PsychHub Clinical Safeguarding Supervisor.
3. **Alternative 3: Direct Automated Emergency Services Dispatch**: The platform attempts programmatic integration with local ambulance/police APIs. (Rejected as technically infeasible in East African region).

### 6.3 Governance Deferral & Recommended Stance
> **BINDING ARCHITECTURAL STATEMENT ON DEC-D-04:**  
> The formal clinical safeguarding workflow is **DEFERRED** pending sign-off by the **Chief Medical Officer** and **Clinical Safeguarding Lead**.  
> The technical specification in BE-WS09 provisions the infrastructure for **Alternative 2** (Emergency Details Co-Viewing & Supervisor Alerting) as the recommended baseline, while preventing any automated law-enforcement dispatching that could violate patient confidentiality without clinician oversight.

Configurable parameters in BE-WS09:
- `SAFEGUARDING_SUPERVISOR_ALERT_ENABLED: bool = True`
- `EMERGENCY_CONTACT_MANDATORY_FOR_BOOKING: bool = False` (governance to decide if booking requires emergency contact on file)
- `HOTLINE_DIRECTORY_REGION: str = "KE"` (loads Kenya Red Cross 1199, Befrienders Kenya, Childline 116)

---

## 7. Change Management & Governance Approval Roadmap

```mermaid
timeline
    title PsychHub Governance Decision Roadmap
    Wave 1 (Current) : Architectural Specification Authoring
                     : Formulate Strategy Patterns & Parameter Hooks
                     : Formal Deferral of DEC-D-01, 02, 03, 04
    Wave 2 (Staging) : Clinical Governance Board Convenes
                     : Review DEC-D-01 (Intake vs Booking Trigger)
                     : DPO Issues Formal Retention Ruling on DEC-D-02
    Wave 3 (Pre-Prod) : Commercial Directorate Ratifies Cancellation Fees (DEC-D-03)
                     : Safeguarding Protocol Live Tabletop Simulation (DEC-D-04)
    Wave 4 (Prod)   : Configuration Flags Activated in Production
                     : Zero Code Modifications Required
```

### Governance Sign-Off Matrix
| Role | Name / Title | Decision Authority | Sign-Off Status |
| :--- | :--- | :--- | :--- |
| **Chief Foundation Architect** | Agent 00 | Overall Architecture & Package Acceptance | PENDING G1 REVIEW |
| **Clinical Governance Lead** | Agent D00 | Clinical Safety, DEC-D-01, DEC-D-04 | RATIFIED IN SPEC |
| **Independent Domain QA** | Agent D07 | Traceability & Integrity Sign-Off | AUDIT PENDING |
| **Data Protection Officer** | Legal Council | Statutory Retention (DEC-D-02) | FORMALLY DEFERRED |
| **Commercial Operations Lead** | Operations | Cancellation Penalties (DEC-D-03) | FORMALLY DEFERRED |
