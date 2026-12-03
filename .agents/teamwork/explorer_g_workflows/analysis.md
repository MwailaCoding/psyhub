# Comprehensive Analysis: 15 Core Workflows, Security & Privacy Invariants

**Document Identifier:** `PSYCHHUB-QA-EXP-G-WORKFLOWS-v1.0`  
**Classification:** Independent QA Assurance & Engineering Survey  
**Author:** Agent G03/G05 — Workflow, Security & Privacy Explorer (Workstream BE-WS14)  
**Target Recipient:** Agent G00 (Independent QA Lead) & Agent 00 (Chief Architect)  
**Date:** 2026-11-10  
**Integrity Mode:** Read-Only Investigation (Wave 1 Compliance)  
**Governing Workspace Artifacts:**
- `docs/specifications/wave1_group_a/` (Foundation, Security, Storage, Lifecycle)
- `docs/specifications/phase6/group_e/` (Payments, Subscriptions, Ledger, Payouts)
- `docs/specifications/wave1_group_f/` (Administration, Moderation, Safeguarding, DSR, Legal Hold)
- `database/src/psychhub_db/models/` (Phase 5 Domain Models 1–7)
- `database/src/psychhub_db/security/` (`apply_rls.py`, `roles.sql`)
- `database/alembic/versions/031e6e8c762e_initial_schema.py`
- `database/tests/` (E2E workflows, RLS isolation, concurrency, ledger balancing)

---

## 1. Executive Summary

This report delivers a rigorous, forensic technical investigation across the PsychHub codebase and engineering specifications for Workstream BE-WS14 (Independent QA and Acceptance). It examines:
1. **The 15 Core Cross-Module Workflows** spanning Groups A through F, mapping entry points, state machine lifecycles, database constraints, PostgreSQL triggers, exclusion constraints, and failure recovery protocols.
2. **The 11 Foundational Security and Privacy Invariants** required to ensure healthcare compliance (Kenya Data Protection Act 2019, KMPDC E-Health Guidelines, GDPR, and medical ethics), covering broken object-level authorization (BOLA), vertical escalation, Row-Level Security (RLS) enforcement, safeguarding air-gapping, signed storage URL lifespans, session revocation, and immutable audit trails.
3. **An Architectural Discrepancy and Vulnerability Register** cataloguing concrete misalignments identified between Phase 5 database migration constraints, security scripts, and Phase 6 engineering specifications.

---

## 2. System Architecture & Cross-Group Boundaries

The PsychHub backend is structured as a modular monolith in FastAPI utilizing SQLAlchemy 2.0 and PostgreSQL 18.x, backed by Redis (caching, sliding-window rate limiting, job queuing via ARQ) and Cloudflare R2 (S3-compatible object storage).

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              FASTAPI MODULAR MONOLITH                                  │
├─────────────────┬─────────────────┬─────────────────┬─────────────────┬────────────────┤
│     GROUP A     │     GROUP B     │     GROUP C     │     GROUP D     │    GROUP E/F   │
│   Foundation    │  Identity/Auth  │   Marketplace   │  Engagements &  │   Finance &    │
│  Storage, RLS,  │  Professional   │   & Learning    │  Bookings, Jitsi│ Administration,│
│  Rate Limiting  │  Verification   │   (WS05, WS06)  │  (WS07,08,09)   │ Safeguarding   │
└────────┬────────┴────────┬────────┴────────┬────────┴────────┬────────┴────────┬───────┘
         │                 │                 │                 │                 │
         └─────────────────┴─────────────────┼─────────────────┴─────────────────┘
                                             ▼
 ┌───────────────────────────────────────────────────────────────────────────────────────┐
 │                     POSTGRESQL 18 BASELINE (psychhub_db)                              │
 │  - 85 Tables Across 7 Core Domains                                                    │
 │  - Transaction-Local Context: SET LOCAL app.current_user_id / app.current_role        │
 │  - Row-Level Security (RLS) on Safeguarding, Intake, Consent, Credentials             │
 │  - Exclusion Constraints (btree_gist): ex_slot_reservations_no_overlap                 │
 │  - Plpgsql Triggers: Ledger Zero-Sum, Ledger Immutability, Recording Consent Check    │
 └───────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Detailed Investigation of the 15 Core Workflows

### Workflow 1: Registration and Verification
- **Entry Points:** `POST /api/v1/auth/register`, `POST /api/v1/auth/verify-email`
- **Participating Modules:** Group B (Identity & Access), Group A (Rate Limiter, Security Headers), Group F (Audit Events)
- **Database Entities:** `users`, `user_profiles`, `roles`, `user_roles`, `email_verifications`, `auth_sessions`, `account_status_history`, `security_events`
- **Execution Flow & State Machine:**
  1. Client submits registration payload (email, password, basic profile info).
  2. Rate limiter evaluates tier `AUTH_SENSITIVE` (10 req/min per IP/email hash).
  3. `User` created with `account_status = 'pending_verification'`, `email_verified = False`. Check constraint `ck_user_status` validates status in `('pending_verification', 'active', 'suspended', 'deactivated')`.
  4. Argon2id / bcrypt password hashing produces `password_hash`. Email normalized via lower-case index `ix_users_lower_email`.
  5. `UserProfile` created with default timezone `'Africa/Nairobi'` and locale `'en'`.
  6. Cryptographically secure random token generated, hashed, and stored in `email_verifications` (`token_hash` unique, `expires_at = now() + 24 hours`).
  7. Async notification dispatched via Group F / ARQ queue.
  8. Client submits verification token via `/verify-email`. Verification record matched; `is_used` updated to `True`; `email_verified` flipped to `True`; `account_status` transitions to `'active'`.
  9. `UserRole` record inserted linking user to default `'client'` role (`uq_user_roles_user_role`).
  10. `AccountStatusHistory` row logged recording old/new status.
  11. `AuthSession` instantiated with hashed session token; cookie/Bearer returned.
- **Technical Invariants & Constraints:**
  - Case-insensitive unique email: `Index("ix_users_lower_email", func.lower(email), unique=True)`
  - Password hashing: Plaintext password never stored or logged (`SensitiveDataRedactor` blocklist).
  - Unverified accounts cannot book sessions or purchase programmes.

---

### Workflow 2: Professional Application and Approval
- **Entry Points:** `POST /api/v1/professionals/apply`, `POST /api/v1/admin/verifications/reviews`
- **Participating Modules:** Group B (Professional Verification), Group A (Storage R2 presigned PUT), Group F (Admin Vetting & Auditing)
- **Database Entities:** `professional_applications`, `application_reviews`, `professional_credentials`, `credential_documents`, `credential_verifications`, `professional_authorizations`, `roles`, `user_roles`
- **Execution Flow & State Machine:**
  1. Authenticated user (with `client` role) submits application targeting a `ProfessionalCategory`.
  2. `ProfessionalApplication` created in `draft` status, transitioning to `submitted` upon document submission.
  3. Professional uploads license/diploma: Requests presigned PUT URL from `/api/v1/storage/upload-url` with `classification='credential_document'`. R2 returns time-bounded signed URL (TTL 900s) bound to SHA-256 and MIME (`application/pdf`, `image/jpeg`, `image/png`).
  4. Direct binary upload to R2; client confirms upload; `credential_documents` persists `storage_ref` (`r2://...`), `sha256_checksum`, and byte size. Zero binary in PostgreSQL.
  5. Verification officer claims application: `ProfessionalApplication.status` transitions from `submitted` -> `under_review`.
  6. Verifier conducts statutory registry check (KMPDC / KPA / KCPA).
  7. Verifier submits review via `/admin/verifications/reviews`:
     - If rejected: `ApplicationReview` logs statutory rationale; application transitions to `rejected` or `resubmission_requested`.
     - If approved: `ApplicationReview` records `review_status = 'approved'`. `ProfessionalCredential.verification_status` updated to `'verified'`.
  8. `ProfessionalAuthorization` created with `authorization_status = 'active'`, `expires_at = MIN(credential.expiry_date)`, and assigned `professional` role in `user_roles`.
- **Technical Invariants & Constraints:**
  - `ck_pro_app_status`: Status must be valid enum.
  - RLS Protection on `credential_documents`: Row-level security restricts document queries to document owner, `compliance_officer`, or `super_admin`.
  - Zero-Binary Storage: Database holds only metadata references.

---

### Workflow 3: Professional Profile Publication
- **Entry Points:** `POST /api/v1/professionals/profile/publish`, `POST /api/v1/professionals/profile/unpublish`
- **Participating Modules:** Group B (Professional Directory), Group F (Administrative Actions)
- **Database Entities:** `professional_profiles`, `professional_authorizations`, `professional_services`
- **Execution Flow & State Machine:**
  1. Professional populates profile: `professional_title`, `headline`, `bio`, `consultation_duration_minutes`, `default_hourly_rate` (Numeric(12,2)), and defines at least one `ProfessionalService`.
  2. Professional invokes `/publish`.
  3. Service verifies practice authorization invariant:
     - Queries `professional_authorizations` where `professional_profile_id = profile.id` AND `authorization_status = 'active'` AND `expires_at > now()`.
     - If no active authorization exists, publication fails with `HTTP 409 Conflict` (`AUTHORIZATION_REQUIRED`).
  4. Upon successful validation, `professional_profiles.is_published` is set to `True`.
  5. Public directory queries only index profiles where `is_published = True`.
  6. Automated background job checks license expirations daily. When `now() >= expires_at`, authorization transitions to `'expired'`, and `is_published` is set to `False`.
- **Technical Invariants & Constraints:**
  - `ck_pro_service_duration`: Duration must be > 0.
  - `ck_pro_service_price`: Price must be >= 0.
  - License suspension or revocation immediately de-publishes the profile without deleting the underlying user account (`users.account_status` remains `active` so the user can still access personal therapy and learning).

---

### Workflow 4: Programme Publication and Enrolment
- **Entry Points:** `POST /api/v1/programmes`, `POST /api/v1/programmes/{id}/publish`, `POST /api/v1/programmes/{id}/enroll`
- **Participating Modules:** Group C (Marketplace & Learning), Group F (Content Moderation), Group A (Storage R2)
- **Database Entities:** `programmes`, `modules`, `lessons`, `resources`, `resource_attachments`, `price_history`, `publication_history`, `enrolments`, `moderation_cases`
- **Execution Flow & State Machine:**
  1. Verified professional authors programme: 4-tier hierarchy (`Programme` -> `Module` -> `Lesson` -> `ResourceAttachment` -> `Resource`).
  2. Enforces contiguous unique ordering: `uq_module_programme_order`, `uq_lesson_module_order`.
  3. Pricing configured: `pricing_type IN ('free', 'paid')`, positive amount check `ck_programme_price_positive`. Price modifications log to immutable `price_history`.
  4. Direct publishing model: Author sets `publication_status = 'published'`, creating an entry in `publication_history`.
  5. Content moderation integration: Group F automated scanners or community flags create `moderation_cases` targeting `target_entity_type = 'programme'`.
  6. Free Enrolment: If `pricing_type == 'free'`, client enrolment executes immediately: `enrolments` row created with `enrolment_type = 'free'`, `payment_allocation_id = NULL`, and `status = 'active'`.
  7. Curriculum Takedown Invariant: If moderation unpublishes an offending programme (`publication_status = 'suspended'`), the curriculum hierarchy (modules, lessons, resources) is preserved; existing enrolled learners retain access to completed lessons.
- **Technical Invariants & Constraints:**
  - Display ordering unique constraints prevent corrupted curriculum ordering.
  - Preview lesson access (`is_preview = True`) accessible without active enrolment.

---

### Workflow 5: Paid Programme Fulfilment
- **Entry Points:** `POST /api/v1/marketplace/programmes/{id}/checkout`, Internal Event: `payment.fulfilled`
- **Participating Modules:** Group C (Enrolments), Group E (Payments & Financial Obligations), Group A (Event Bus)
- **Database Entities:** `programmes`, `financial_obligations`, `payments`, `payment_allocations`, `enrolments`, `programme_progress`
- **Execution Flow & State Machine:**
  1. Client initiates checkout for a paid programme.
  2. Repeat-Purchase Idempotency Check: Group C queries `enrolments` for `(user_id, programme_id)`. If an active enrolment already exists, returns HTTP 200 with active entitlement and aborts financial obligation creation.
  3. If un-enrolled, Group C requests Group E to create a `FinancialObligation` with `obligation_type = 'programme_purchase'`, `target_type = 'programme'`, `amount_due = programme.price`.
  4. Client completes M-Pesa STK push payment via Group E (Workflow 9).
  5. Upon settlement, Group E creates `PaymentAllocation` linking payment to obligation and emits `payment.fulfilled` event.
  6. Group C consumes event, creates `Enrolment` with `enrolment_type = 'paid'`, `payment_allocation_id = allocation.id`, `status = 'active'`.
  7. `ProgrammeProgress` initialized with `completion_percentage = 0.00`.
  8. Refund / Revocation: If payment is refunded, Group E emits `payment.refunded`; Group C marks enrolment `status = 'revoked'`.
- **Technical Invariants & Constraints:**
  - Gated Access: Pending, failed, or disputed payments grant ZERO access to non-preview lessons.
  - Payment Allocation Link: Paid enrolments must possess a non-null `payment_allocation_id`.

---

### Workflow 6: Client Relationship and Intake
- **Entry Points:** `POST /api/v1/intake/submit`, `POST /api/v1/consent/sign`
- **Participating Modules:** Group D (Relationships & Intake), Group A (RLS Context, PII Redaction)
- **Database Entities:** `client_professional_relationships`, `intake_forms`, `intake_questions`, `intake_submissions`, `intake_responses`, `consent_types`, `consent_versions`, `consent_records`
- **Execution Flow & State Machine:**
  1. Client signs mandatory `service_participation` consent version: `ConsentRecord` logged with IP and granted timestamp.
  2. Client selects professional and completes structured `IntakeForm`.
  3. `IntakeSubmission` created (`submission_status = 'submitted'`).
  4. Individual answers stored in `intake_responses` with unique constraint `uq_intake_resp_sub_q` preventing duplicate answers per question.
  5. `ClientProfessionalRelationship` established (`status = 'active'`, `established_at = now()`).
  6. Submission linked to relationship (`intake_submissions.relationship_id = relationship.id`).
  7. Assigned professional reviews responses and sets `reviewed_at = now()`.
- **Technical Invariants & Constraints:**
  - RLS Enforcement: `apply_rls.py` applies `p_intake_responses_access` allowing SELECT/UPDATE strictly to the submitting client, the assigned professional in an active relationship, or `super_admin`.
  - Confidentiality: Clinical intake answers cannot be viewed by general platform administrators or billing staff.

---

### Workflow 7: Direct Booking
- **Entry Points:** `POST /api/v1/bookings/reserve`, `POST /api/v1/bookings/confirm`
- **Participating Modules:** Group D (Availability & Scheduling), Group E (Obligation/Payment), Group A (PostgreSQL GiST)
- **Database Entities:** `professional_services`, `slot_reservations`, `bookings`
- **Execution Flow & State Machine:**
  1. Client selects available slot for an active `ProfessionalService`.
  2. Slot Reservation Hold: Client calls `/reserve`. Creates `SlotReservation` with `status = 'reserved'`, `expires_at = now() + 15 minutes`.
  3. Concurrency Protection: PostgreSQL GiST exclusion constraint `ex_slot_reservations_no_overlap` on `(professional_profile_id WITH =, tstzrange(start_time, end_time) WITH &&) WHERE (status IN ('reserved', 'confirmed'))`.
     - Concurrent attempt to hold an overlapping slot fails immediately with PostgreSQL error `23P01 (exclusion_violation)`.
  4. Booking Confirmation: Client settles payment obligation. `Booking` record created with immutable `price_snapshot = service.price` and `currency_snapshot`.
  5. `SlotReservation.status` transitions from `'reserved'` to `'confirmed'`.
  6. Slot Expiration: Background cleaner sweeps reservations where `expires_at < now()` and `status = 'reserved'`, setting `status = 'expired'`, instantly freeing the GiST exclusion window for other clients.
- **Technical Invariants & Constraints:**
  - PostgreSQL exclusion constraint prevents double-booking at the database engine level regardless of application thread concurrency.
  - Price immutability: Subsequent changes to `ProfessionalService.price` do not alter the `price_snapshot` of existing bookings.

---

### Workflow 8: Booking Requests
- **Entry Points:** `POST /api/v1/booking-requests`, `POST /api/v1/booking-requests/{id}/accept`, `POST /api/v1/booking-requests/{id}/decline`
- **Participating Modules:** Group D (Unified Booking Architecture), Group F (Notifications)
- **Database Entities:** `bookings`, `slot_reservations`, `notifications`
- **Execution Flow & State Machine:**
  1. Client submits custom booking request for a time window outside pre-published standard availability (`booking_type = 'booking_request'`, `status = 'requested'`).
  2. No hard slot reservation is held initially (or a soft hold with `status = 'requested'` is applied).
  3. Notification dispatched to professional.
  4. Professional reviews request:
     - Decline: Status transitions to `'declined'`; optional alternative time proposed.
     - Accept: Status transitions to `'accepted'`. Creates or transitions `SlotReservation` to `'reserved'` (subject to GiST overlap check).
  5. Client is granted a 24-hour settlement window to confirm and pay.
  6. If client completes payment, booking transitions to `'confirmed'`. If settlement window expires, status transitions to `'expired'`.
- **Technical Invariants & Constraints:**
  - Booking request acceptance is strictly gated by the GiST exclusion constraint before transitioning to reserved/confirmed.
  - Separation of lifecycles: Booking request creation does NOT automatically generate a live meeting room or confirmed session.

---

### Workflow 9: Payment Verification (M-Pesa STK Push)
- **Entry Points:** `POST /api/v1/payments/mpesa/stk-push`, `POST /api/v1/payments/callbacks/mpesa/stk`
- **Participating Modules:** Group E (Payments & Settlements), Group A (Rate Limiter, Idempotency)
- **Database Entities:** `payment_providers`, `payments`, `provider_events`, `financial_obligations`, `payment_allocations`
- **Execution Flow & State Machine:**
  1. System initiates STK Push via Safaricom Daraja API. Records `payments` row in `status = 'initiated'` with unique `payment_reference`.
  2. Safaricom invokes callback URL `/api/v1/payments/callbacks/mpesa/stk`.
  3. Stage 1 Ingress (< 50ms):
     - Validates source IP against Safaricom trusted CIDRs (`196.201.214.0/24`).
     - Derives idempotency key: `SHA256(MerchantRequestID + CheckoutRequestID + ResultCode)`.
     - Inserts raw payload into `provider_events` (`uq_provider_events_idempotency_key`, `processing_status = 'received'`).
     - Returns HTTP 200 within Safaricom's strict 3,000ms SLA.
  4. Stage 2 Settlement Worker:
     - Dequeues event; locks row via `SELECT ... FOR UPDATE`.
     - Matches payment via `CheckoutRequestID`.
     - If `ResultCode == 0`: Updates `payments.status = 'completed'`; creates `PaymentAllocation` against target obligation; triggers ledger posting (Workflow 13); emits fulfilment signal.
     - If `ResultCode != 0`: Updates `payments.status = 'failed'`, records `failure_reason`.
- **Technical Invariants & Constraints:**
  - `ck_payment_positive_amount`: Payment amount > 0.
  - Multi-tier idempotency prevents double-allocation on duplicate Safaricom webhooks.
  - Plaintext M-Pesa PINs and passkeys are never logged or stored.

---

### Workflow 10: Session Authorization
- **Entry Points:** `POST /api/v1/sessions/{id}/join-token`
- **Participating Modules:** Group D (Live Sessions & Jitsi), Group B (Identity), Group A (JWT Tokens)
- **Database Entities:** `bookings`, `sessions`, `video_meetings`, `meeting_participants`
- **Execution Flow & State Machine:**
  1. Confirmed booking triggers creation of `SessionModel` (`session_status = 'scheduled'`).
  2. Jitsi `VideoMeeting` record provisioned with unique `room_name` (`psychhub-room-<uuid>`).
  3. Participant attempts to join session: Requests join token.
  4. Verification checks:
     - User identity must match either `sessions.client_user_id` or `sessions.professional_user_id`.
     - Current time must fall within allowed join window: `[start_time - 10 minutes, end_time + 15 minutes]`.
     - Session status must be `'scheduled'` or `'started'`.
  5. Cryptographic Room Token Generation: Short-lived JSON Web Token signed with Jitsi application secret (`exp` bound to session duration + 15 mins, `room` claim bound to `room_name`, `context.user` containing role `moderator` for therapist, `participant` for client).
  6. `MeetingParticipant` row logged upon room entry (`joined_at = now()`).
  7. When meeting concludes, `MeetingParticipant.left_at` is updated; `VideoMeeting.meeting_status = 'ended'`; `SessionModel.session_status = 'completed'`.
- **Technical Invariants & Constraints:**
  - Strict Participant Validation: Unrelated clients or therapists are rejected with `HTTP 403 Forbidden`.
  - Expired tokens cannot be used to reconnect after meeting closure.

---

### Workflow 11: Recording Consent and Recording
- **Entry Points:** `POST /api/v1/sessions/{id}/recording-consent`, `POST /api/v1/recordings/jibri-complete`
- **Participating Modules:** Group D (Jitsi/Jibri), Group A (Cloudflare R2 Storage, Database Triggers)
- **Database Entities:** `sessions`, `recording_consents`, `consent_records`, `recordings`
- **Execution Flow & State Machine:**
  1. Recording is **disabled by default**.
  2. Prior to recording initiation, explicit recording consent must be collected from ALL session participants.
  3. Client and professional each submit consent: Creates `ConsentRecord` and `RecordingConsent` (`decision = 'granted'`).
  4. Unique constraint `uq_rec_consent_session_user` on `(session_id, user_id)` guarantees discrete consent per user.
  5. Dual-Party Consent Evaluation: Only when `COUNT(decision == 'granted') == 2` does the session orchestrator command Jibri to start recording.
  6. Jibri captures stream and uploads MP4 binary directly to private Cloudflare R2 bucket (`r2://psychhub-recordings/...`).
  7. Webhook notifies backend of recording completion: Backend computes SHA-256 checksum and inserts `RecordingMetadata` (`storage_ref`, `sha256_checksum`, `file_size_bytes`, `duration_seconds`).
  8. Database Trigger Enforcement: PostgreSQL trigger `trg_check_recording_consent` executes `BEFORE INSERT ON recordings`, asserting that the linked `recording_consent_id` has `decision = 'granted'`.
  9. Non-Fatal Recording Failure Invariant: If Jibri crashes or recording fails, the underlying therapy session (`SessionModel.session_status`) remains fully valid and completed.
- **Technical Invariants & Constraints:**
  - Zero Video Binaries in PostgreSQL: Relational store holds only metadata and cryptographic checksums.
  - Segregated Permissions: Consent to participate != Consent to record != Consent to download.

---

### Workflow 12: Subscription Billing
- **Entry Points:** Cron / Background Worker: `process_subscription_renewals`, `POST /api/v1/subscriptions/subscribe`
- **Participating Modules:** Group E (Subscriptions & Invoicing), Group A (ARQ Background Worker)
- **Database Entities:** `subscription_plans`, `professional_subscriptions`, `financial_obligations`, `payments`, `payment_allocations`
- **Execution Flow & State Machine:**
  1. Professional selects subscription plan (`basic_pro` KES 2,500, `standard_pro` KES 5,000, `premium_pro` KES 9,000/mo).
  2. Initial payment settled; `ProfessionalSubscription` enters `status = 'active'`, `current_period_end = now() + 30 days`.
  3. Recurring Renewal: 3 days prior to `current_period_end`, worker creates renewal `FinancialObligation`.
  4. On renewal date, automated M-Pesa STK push is dispatched.
  5. Dunning & Retry Schedule:
     - Day 0: If payment fails, status transitions to `'past_due'`. 7-day grace period initiated.
     - Day 2: Dunning Retry #1 (Automated STK push at 10:00 AM EAT).
     - Day 5: Dunning Retry #2 (Automated STK push at 02:00 PM EAT).
     - Day 7: Final grace period expiration. Status transitions to `'expired'`. Professional directory listing de-indexed; new booking creation blocked.
  6. Dynamic Invoicing Synthesis: Because the Phase 5 schema contains no `invoices` table, invoices are synthesized on-demand by joining `financial_obligations`, `payments`, and `payment_allocations`, outputting an official KRA-compliant PDF.
- **Technical Invariants & Constraints:**
  - `ck_subscription_status`: Status must be valid enum.
  - Zero Schema Alterations: Invoicing implemented as a deterministic view, preserving Phase 5 database models.

---

### Workflow 13: Commission and Ledger Posting
- **Entry Points:** Internal Event: `session.completed`, `programme.purchased`
- **Participating Modules:** Group E (Commission Rules, General Ledger)
- **Database Entities:** `commission_rules`, `professional_earnings`, `ledger_accounts`, `ledger_transactions`, `ledger_entries`
- **Execution Flow & State Machine:**
  1. Service completion or programme enrolment triggers commission engine.
  2. Rule Resolution:
     - Programme purchase: Evaluates `standard_programme_commission` (15.00%).
     - Consultation session: Queries professional subscription tier. If `premium_pro`, applies `premium_session_commission` (7.00%); otherwise applies `standard_session_commission` (10.00%).
  3. Math & Rounding: Uses `decimal.Decimal` with `ROUND_HALF_UP`:
     $$\text{commission} = \text{Quantize}_{0.01}\left( G \times \frac{P}{100} \right)$$
     $$\text{net\_earning} = \text{gross} - \text{commission} - \text{processing\_fee}$$
  4. Database Constraint Check: `ck_professional_earnings_ck_earning_net_calculation` asserts formula consistency.
  5. Double-Entry Journal Creation:
     - Creates `LedgerTransaction` with `is_posted = False`.
     - Appends balanced `LedgerEntry` rows (e.g. Dr 2100 Escrow, Cr 2000 AP Professionals, Cr 4000 Platform Commission).
  6. Posting Trigger Execution: Transaction updated to `is_posted = True`.
     - PostgreSQL trigger `trg_ledger_transaction_balance` executes `check_ledger_transaction_balance()`:
       - Checks entry count >= 2.
       - Checks $\sum \text{Debits} == \sum \text{Credits}$.
     - Once posted, trigger `trg_ledger_entry_immutable` renders all entry line items strictly read-only; updates and deletes raise an SQL exception.
- **Technical Invariants & Constraints:**
  - Zero-sum ledger balancing enforced at database engine level.
  - Mathematical immutability of posted financial transactions.

---

### Workflow 14: Payout Processing
- **Entry Points:** `POST /api/v1/payouts/batches/generate`, `POST /api/v1/payouts/batches/{id}/approve`
- **Participating Modules:** Group E (Payouts & M-Pesa B2C), Group F (Administrative Actions)
- **Database Entities:** `professional_earnings`, `payouts`, `payout_items`, `ledger_transactions`, `ledger_entries`, `reconciliation_records`
- **Execution Flow & State Machine:**
  1. Finance Maker generates payout batch: System queries `professional_earnings` where `status = 'available'`.
  2. Aggregates available earnings per professional.
  3. Minimum Payout Invariant: Check constraint `ck_payout_minimum_amount` enforces:
     $$\text{payouts.total\_amount} \ge 1000.00$$
  4. Inserts `Payout` (`status = 'scheduled'`) and links earnings via `payout_items`.
  5. Single Payout Inclusion Invariant: Unique constraint `uq_payout_items_earning_id` guarantees an earning record can belong to at most one payout batch.
  6. Linked earnings transition to `status = 'in_payout'`.
  7. Maker-Checker Segregation of Duties: A separate Finance Controller (Checker) with biometric / MFA step-up reviews the batch and invokes `/approve`. Maker cannot approve their own batch.
  8. Execution: System dispatches batch disbursement via Safaricom M-Pesa B2C API. `Payout.status` transitions to `'processing'`.
  9. M-Pesa B2C Callback:
     - Success: `Payout.status = 'completed'`; linked earnings transition to `'paid_out'`.
     - Ledger Posting: Balanced journal posted: Dr 2000 AP Professionals, Cr 1000 Cash & Clearing.
  10. Daily Reconciliation: Three-way automated matching engine validates Safaricom statement receipts against `payments` and `payouts`, recording outcomes in `reconciliation_records`.
- **Technical Invariants & Constraints:**
  - Segregation of Duties: Maker user ID != Checker user ID.
  - Concurrency Lock: Earnings locked during batch assembly to prevent double-payout.

---

### Workflow 15: Administrative Moderation and Privacy / DSR Requests
- **Entry Points:** `POST /api/v1/support/tickets`, `POST /api/v1/governance/dsr`, `POST /api/v1/governance/legal-holds`
- **Participating Modules:** Group F (Administration, Moderation, Support, Privacy & Governance)
- **Database Entities:** `support_tickets`, `ticket_messages`, `moderation_cases`, `moderation_actions`, `data_subject_requests`, `data_subject_request_events`, `data_retention_holds`, `privacy_notice_versions`, `privacy_acknowledgements`
- **Execution Flow & State Machine:**
  1. Support & Complaints Triage: Tickets created, categorized, and assigned. Front-line staff can execute blind escalation to safeguarding without retaining read access to resulting case notes.
  2. Privacy Notice Cut-over Gate: When a new `PrivacyNoticeVersion` is activated (`is_active = True`), an API middleware gate intercepts authenticated traffic; users without a corresponding `privacy_acknowledgements` row receive `HTTP 403 Forbidden` (`PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED`) until acknowledged.
  3. Data Subject Request (DSR) Submission: Data subject submits access or erasure request (`request_type IN ('access', 'erasure', 'rectification', 'restriction', 'portability')`). Automated deadline established: `deadline_date = today + 30 days` (Kenya DPA 2019 / GDPR Article 12).
  4. Two-Factor Identity Challenge: Step-up OTP verification required before DSR processing begins.
  5. The Absolute Legal Hold Override Invariant:
     - When processing an erasure request, the system queries `data_retention_holds` for active holds on the user (`target_entity_id = user_id`, `is_active = True`).
     - If ANY active hold exists (`hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`), **erasure is immediately rejected**.
     - Status set to `'rejected'`; `rejection_reason = 'Erasure blocked by active legal/safeguarding retention hold.'`.
  6. Lawful Pseudonymization: If no active holds exist, statutory retention rules are evaluated (adult clinical records 10 years, tax records 7 years). Account and profile fields are pseudonymized, while immutable clinical and financial ledgers are retained under statutory mandates.
- **Technical Invariants & Constraints:**
  - DSR 30-day statutory countdown deadline.
  - Active retention holds strictly override right-to-be-forgotten erasure requests.

---

## 4. Comprehensive Analysis of Security and Privacy Invariants

### Invariant 1: Horizontal Privilege Escalation (BOLA / IDOR)
- **Vulnerability Definition:** Client A substitutes Client B's UUID in path parameters or request payloads to access or mutate Client B's bookings, clinical intake submissions, or session summaries.
- **Enforcement Architecture:**
  - Dual-layer defense: Application-level ownership guards (`require_resource_ownership`) combined with PostgreSQL Row-Level Security.
  - Routes accessing client resources resolve principal ID from authenticated JWT session:
    ```python
    @router.get("/bookings/{booking_id}")
    async def get_booking(booking_id: UUID, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: AsyncSession = Depends(get_rls_db)):
        # Evaluated against both RLS context and explicit ownership
    ```
  - In `intake_responses`, RLS policy `p_intake_responses_access` evaluates whether `sub.client_user_id == current_setting('app.current_user_id')::UUID`. Any query for another client's intake evaluates to 0 rows.
- **QA Verification Requirement:** Test matrix must issue requests where User A requests User B's resource IDs across all GET, PUT, PATCH, DELETE routes, asserting `403 Forbidden` or `404 Not Found` (never 200).

---

### Invariant 2: Vertical Privilege Escalation
- **Vulnerability Definition:** Regular clients or verified professionals invoking platform administration, financial controller, or compliance endpoints.
- **Enforcement Architecture:**
  - Declarative dependency guards on route handlers: `Depends(require_roles(["platform_admin"]))` or `Depends(require_permissions(["payout:approve"]))`.
  - Application Default-Deny: CI route scanner analyzes the FastAPI AST to ensure 100% of endpoints require authentication and role dependencies unless explicitly tagged with `@public_route`.
  - Database Role Isolation: Application connects using `db_app`, which possesses NOBYPASSRLS and runtime DML privileges only (no DDL, no TRUNCATE).
- **QA Verification Requirement:** Execute administrative suite using `client` and `professional` tokens; assert 100% of calls return `403 Forbidden`.

---

### Invariant 3: RLS Context Omission
- **Vulnerability Definition:** Backend database queries executed without setting transaction-local GUC variables (`app.current_user_id`, `app.current_role`), leading to either silent data leaks or complete query denial.
- **Enforcement Architecture:**
  - FastAPI transactional dependency `get_rls_db` issues:
    ```sql
    SET LOCAL app.current_user_id = '<user_uuid>';
    SET LOCAL app.current_role = '<active_role>';
    ```
  - Using `SET LOCAL` ensures GUCs are automatically discarded upon `COMMIT` or `ROLLBACK`.
  - Connection Pool Sanitization: SQLAlchemy `checkin` pool listener issues `RESET ALL` when physical connections return to the pool, preventing context leakage between requests.
- **QA Verification Requirement:** Check out connection, execute query with context, commit, return to pool; check out same connection without setting context and assert `current_setting('app.current_user_id')` returns empty string. Test queries executed without context against sensitive tables return 0 rows.

---

### Invariant 4: Sensitive Record Exposure (Clinical Notes & Diagnoses)
- **Vulnerability Definition:** Psychotherapy private clinical notes, DSM-5 diagnoses, or distress assessments visible to billing staff, general support, or third-party loggers.
- **Enforcement Architecture:**
  - Database schema separation: Diagnostic and intake notes are isolated within `intake_responses` and clinical session summaries.
  - Zero-Trust Safeguarding & Clinical Isolation: General administrators and reporting users (`db_reporting`) are revoked all permissions on sensitive tables in PostgreSQL (`roles.sql`).
  - Invoice & Payment Redaction: Billed line items use generalized commercial descriptions (`"Psychological Consultation"`) rather than clinical diagnosis codes.
- **QA Verification Requirement:** Assert that `db_reporting` user cannot execute `SELECT` on clinical tables; assert financial invoice PDFs contain no clinical text.

---

### Invariant 5: Credential-Document Access Protection
- **Vulnerability Definition:** Professional identity documents (Kenyan National ID, medical council licenses, academic transcripts) exposed to unauthorized users or indexed by search engines.
- **Enforcement Architecture:**
  - PostgreSQL RLS policy `p_credential_documents_access` limits visibility to the owning professional, `compliance_officer`, and `super_admin`.
  - Physical files stored in private Cloudflare R2 bucket with `r2://` URI format. Public CDN bucket caching is strictly disabled for credential namespaces.
  - Downloads require short-lived signed GET URLs (TTL 900s) generated only after verifying principal permissions.
- **QA Verification Requirement:** Attempt to fetch credential document metadata as an unrelated professional; assert RLS returns 0 rows. Attempt to fetch download URL without authorization; assert HTTP 403.

---

### Invariant 6: Safeguarding Access Restrictions & Air-Gapping
- **Vulnerability Definition:** Acutely sensitive safeguarding disclosures (suicide attempts, child sexual abuse, domestic violence) viewed by customer support agents or platform administrators out of curiosity.
- **Enforcement Architecture:**
  - Database Air-Gapping: `safeguarding_cases`, `safeguarding_assignments`, `safeguarding_evidence`, and `safeguarding_events` are protected by restrictive RLS (`apply_rls.py`).
  - RLS predicate requires `app.current_role IN ('safeguarding_lead', 'safeguarding_officer')` AND an active assignment record in `safeguarding_assignments`.
  - Elimination of Superadmin Bypass: The connecting application user (`db_app`) has `NOBYPASSRLS`. Platform administrators querying safeguarding tables receive 0 rows.
  - One-Way Blind Escalation: Support agents can escalate tickets into safeguarding via `/escalate-to-safeguarding`, which extracts the narrative into a private safeguarding case, closes the support ticket, and gives the support agent ZERO subsequent visibility.
- **QA Verification Requirement:** Query `safeguarding_cases` as `platform_admin` and `support_agent`; assert 0 rows returned. Query as unassigned safeguarding officer; assert 0 rows returned. Query as assigned officer; assert case is returned.

---

### Invariant 7: Storage URL Authorization & Tiered TTL Contracts
- **Vulnerability Definition:** Publicly accessible storage buckets or perpetual signed URLs allowing unauthorized long-term media access.
- **Enforcement Architecture:**
  - Direct Client-to-R2 Data Path: Application containers never buffer binary blobs; uploads and downloads flow directly between client and Cloudflare R2 using presigned URLs.
  - Cryptographic Upload Binding: S3 presigned PUT URLs strictly bind `Content-Type` and `x-amz-checksum-sha256`. R2 verifies the stream digest on ingestion and rejects mismatches with HTTP 400 (`InvalidDigest`).
  - Tiered Download Lifespan Matrix:
    - Safeguarding Evidence: **5 Minutes (300s)**
    - Clinical Intake Documents: **10 Minutes (600s)**
    - Professional Credentials & Session Recordings: **15 Minutes (900s)**
    - Public Educational Resources: **24 Hours (86,400s)**
- **QA Verification Requirement:** Test expiration of signed URLs after TTL elapses; assert R2 returns HTTP 403 `RequestHasExpired`. Verify uploaded object checksum matches database `sha256_checksum`.

---

### Invariant 8: Session Revocation & Token Blacklisting
- **Vulnerability Definition:** Compromised JWT bearer tokens remaining valid after explicit user logout, password reset, or account suspension.
- **Enforcement Architecture:**
  - `auth_sessions` tracks active user sessions with `session_token_hash`, `expires_at`, and `is_revoked`.
  - Upon user logout or administrative session termination: `AuthSession.is_revoked` set to `True`, `revoked_at = now()`.
  - Upon password reset or account suspension (`account_status IN ('suspended', 'deactivated')`): System invalidates all active sessions for that `user_id`.
  - Fast Verification Cache: Revoked session tokens are pushed to Redis blacklist (`SETEX blacklist:<jti> <remaining_ttl> 1`) for sub-millisecond lookup in `get_current_principal`.
- **QA Verification Requirement:** Issue token, verify successful API call; invoke `/logout`; re-attempt API call with old token; assert `401 Unauthorized` (`TOKEN_REVOKED`).

---

### Invariant 9: Audit Event Completeness & Actor Attribution
- **Vulnerability Definition:** State mutations executed anonymously or missing from the compliance audit trail.
- **Enforcement Architecture:**
  - Immutable append-only tables: `audit_events` and `sensitive_access_events`.
  - Every sensitive operation (role change, legal hold, payout approval, DSR lifecycle, credential verification) inserts an `AuditEvent` with: `event_type`, `actor_user_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `outcome`, `correlation_id`, and `ip_address`.
  - Every access to safeguarding, intake, or recording data inserts a `SensitiveAccessEvent` with `access_reason` and `accessor_user_id`.
  - PostgreSQL trigger or constraint prevents updating or deleting rows in audit tables.
- **QA Verification Requirement:** Assert that all sensitive workflow transitions insert corresponding audit rows with non-null `actor_user_id` and matching `correlation_id`.

---

### Invariant 10: Sensitive-Data Logging Redaction & PII Hygiene
- **Vulnerability Definition:** Passwords, JWT tokens, Kenyan National IDs, M-Pesa passkeys, or clinical therapy notes printed to application logs, Sentry traces, or console outputs.
- **Enforcement Architecture:**
  - Centralized `SensitiveDataRedactor` registered as a `structlog` and Python `logging` processor.
  - Key Blocklist: 24 sensitive dictionary keys (`password`, `access_token`, `mpesa_passkey`, `national_id`, `intake_response`, `clinical_notes`, etc.) unconditionally masked with `***REDACTED***`.
  - Regex Token Scrubber: Scans all string log messages for:
    - Kenyan National ID numbers: `\b\d{7,9}\b`
    - Kenyan phone numbers: `(?:\+254|0)?(7\d{8}|1\d{8})` -> `+254\1_REDACTED`
    - JWT Tokens: `ey[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.?...`
    - Credit card numbers: `\b(?:\d{4}[ -]?){3}\d{4}\b`
- **QA Verification Requirement:** Emit log messages containing real and synthetic PII; verify log output captures zero plaintext sensitive data.

---

### Invariant 11: Statutory Legal Hold Enforcement Overriding Erasure
- **Vulnerability Definition:** A user facing malpractice complaints or criminal investigation exercises the "Right to be Forgotten" (GDPR / Kenya DPA Section 40) to delete incriminating records.
- **Enforcement Architecture:**
  - `data_retention_holds` table tracks active legal, regulatory, and safeguarding holds (`is_active = True`).
  - Strict Operational Invariant: **An active legal hold strictly overrides any erasure request**.
  - DSR processing engine checks for active holds prior to executing erasure; if found, the erasure request is rejected immediately with statutory justification.
  - Automated retention purge workers check `data_retention_holds` before deleting expired records; any held record is locked against deletion.
- **QA Verification Requirement:** Place active hold on user; submit DSR erasure request; assert request is rejected and records remain completely intact.

---

## 5. Vulnerability & Discrepancy Register

During this forensic workspace investigation, five critical discrepancies were identified between specifications, migrations, and database scripts:

| ID | Component / Files Affected | Discrepancy Description | Severity | QA & Remediation Impact |
|---|---|---|---|---|
| **DISC-01** | `database/src/psychhub_db/security/roles.sql` (lines 156–159) vs `031e6e8c762e_initial_schema.py` (lines 872, 901) | `roles.sql` attempts to revoke `db_reporting` access on `'safeguarding_case_assignments'` and `'safeguarding_evidence_references'`. However, Alembic and models name these tables `safeguarding_assignments` and `safeguarding_evidence`. Because of the `IF EXISTS` check, the revocation silently fails to execute! | **HIGH (Security)** | `db_reporting` might retain SELECT privileges on safeguarding assignments and evidence if granted default table permissions. QA must verify `roles.sql` uses exact table names. |
| **DISC-02** | `database/alembic/versions/031e6e8c762e_initial_schema.py` (line 317) vs Group F Spec `11_Retention_and_Legal_Hold_Specification.md` (lines 62–70) | Alembic migration check constraint `ck_data_retention_holds_ck_hold_type` strictly enforces `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`. Group F specification lists 6 types (`legal_dispute`, `safeguarding_hold`, `regulatory_audit`, `tax_investigation`, `clinical_complaint`, `law_enforcement_subpoena`). | **HIGH (Data Integrity)** | Inserting unlisted hold types (e.g. `'legal_dispute'`) will trigger an immediate check constraint violation in PostgreSQL. Group F services must map their hold taxonomy to the 3 database baseline types. |
| **DISC-03** | `031e6e8c762e_initial_schema.py` (lines 1388–1410) vs Workflow 11 Dual-Party Consent | PostgreSQL trigger `trg_check_recording_consent` only asserts that the single `recording_consent_id` on the `recordings` row is `'granted'`. It does NOT verify that BOTH session participants granted consent. | **MEDIUM (Privacy)** | The database trigger alone is insufficient to enforce dual-party consent. Dual-party verification must be strictly asserted at the application/domain service layer. |
| **DISC-04** | `database/src/psychhub_db/models/payments/` vs Commercial Billing Requirements | Phase 5 database contains NO `invoices` table. Group E resolved this via dynamic on-demand invoice synthesis joining `financial_obligations`, `payments`, and `payment_allocations`. | **LOW (Resolved Architecture)** | QA test suites must not assert the existence of an `invoices` table; tests must verify invoice PDF synthesis via the obligation/allocation projection. |
| **DISC-05** | `database/tests/security/test_rls_isolation.py` (lines 67–120) vs PostgreSQL Real-Engine Verification | Existing test suite simulated RLS in Python via application-level queries rather than setting `SET LOCAL app.current_user_id` and testing native PostgreSQL RLS policy execution under `db_app`. | **HIGH (QA Mandate)** | Violates BE-WS14 acceptance criteria ("PostgreSQL-specific functionality must be tested against PostgreSQL; SQLite tests cannot be accepted as proof"). Group G test catalogue must mandate native PostgreSQL RLS policy testing. |

---

## 6. Recommendations for BE-WS14 QA Assurance Deliverables

Based on these findings, the following concrete standards must be incorporated into the 15 Group G QA deliverables (`docs/qa/`):

1. **Deliverable 5 (PostgreSQL Verification Matrix):**
   - Mandate native execution of PostgreSQL RLS policies for `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents` connecting via `db_app` (NOBYPASSRLS).
   - Reject any test claiming RLS verification via Python-level application filtering.
   - Include test cases validating GiST exclusion constraint `ex_slot_reservations_no_overlap` under concurrent threads.
   - Verify triggers `trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`, and `trg_check_recording_consent`.

2. **Deliverable 6 (Cross-Module Workflow Test Catalogue):**
   - Provide explicit, end-to-end integration test scenarios for all 15 business workflows documented in Section 3 of this report.
   - Validate repeat-purchase idempotency, slot reservation hold expiration, maker-checker payout approvals, and non-fatal recording failure resilience.

3. **Deliverable 7 (Security and Privacy Test Matrix):**
   - Standardize BOLA/IDOR test suites across all 15 workflows.
   - Test signed URL TTL expirations against the tiered lifespan matrix.
   - Validate that active `DataRetentionHold` records strictly block DSR erasure requests.
   - Verify that PII redaction filters catch Kenyan phone numbers, National IDs, and credentials.
