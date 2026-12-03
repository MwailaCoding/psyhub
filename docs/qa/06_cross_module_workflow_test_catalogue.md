# Cross-Module Workflow Test Catalogue

**Document Identifier:** `PSYCHHUB-QA-DELIV-06-WORKFLOW-CATALOGUE-v1.0`  
**Classification:** Independent QA Acceptance Specification (Workstream BE-WS14)  
**Author:** Agent G02 / G03 / G05 — Database, Cross-Module Workflow & Security Specialist (Group G)  
**Governing Documents:**
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
- `docs/specifications/phase6/group_e/be_ws10_detailed_engineering_specification.md`
- `docs/specifications/phase6/group_e/be_ws11_detailed_engineering_specification.md`
- `docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md`
- `docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md`
- `database/alembic/versions/031e6e8c762e_initial_schema.py`

---

## 1. Overview & Execution Architecture

This document specifies the end-to-end integration and acceptance test scenarios for all **15 Core Cross-Module Business Workflows** in PsychHub. These workflows cross functional boundaries between **Group A** (Foundation, R2 Storage, Outbox), **Group B** (Identity, Authentication, Professional Onboarding), **Group C** (Marketplace & Learning), **Group D** (Engagements, Scheduling & Video Telehealth), **Group E** (Payments, Invoicing, Commission, Ledger & Payouts), and **Group F** (Administration, Support, Moderation, Safeguarding & Governance).

Every workflow scenario defines:
1. **Workflow Identifier & Name**
2. **Involved Architectural Groups & Modules**
3. **Strict Preconditions**
4. **Trigger Event**
5. **Concrete Test Steps** (Endpoints, HTTP Methods, Headers, Request Envelopes)
6. **Expected State Transitions & Database Assertions** (Table, Columns, Constraints, Verification SQL)
7. **Outbox & Domain Event Verifications** (Payloads, Correlation IDs, Transactional Guarantees)
8. **Negative & Failure Modes** (Validation failures, state violations, network exceptions)
9. **Edge Cases** (Clock skews, concurrency races, boundary values)

---

## 2. Test Scenarios for the 15 Core Business Workflows

---

### Workflow 01: Registration and Verification (WF-01)
- **Workflow ID:** `WF-01-REG-VERIF`
- **Name:** User Registration, Email Verification and Account Activation
- **Involved Groups & Modules:**
  - Group B: Identity & Access Management (`psychhub_db.models.identity`)
  - Group A: Foundation Middleware (`TrustedHostMiddleware`, `SlidingWindowRateLimiter`, `SecurityHeadersMiddleware`)
  - Group F: Notifications (`notification_deliveries`) & Cryptographic Audit (`audit_events`)
- **Preconditions:**
  - Email `jane.doe@example.com` does not exist in `users` table.
  - Rate limiter tier `auth_sensitive` quota is available.
- **Trigger:**
  - User submits registration form via client web application.
- **Test Steps:**
  1. **Step 1: Account Creation**
     - **Endpoint:** `POST /api/v1/auth/register`
     - **Headers:** `Content-Type: application/json`, `X-Request-ID: e1a1b1c1-1111-4000-8000-000000000001`
     - **Request Body:**
       ```json
       {
         "email": "Jane.Doe@example.com",
         "password": "SecurePassword123!#",
         "first_name": "Jane",
         "last_name": "Doe",
         "date_of_birth": "1994-05-15",
         "phone_number": "+254712345678",
         "timezone": "Africa/Nairobi",
         "locale": "en"
       }
       ```
     - **Expected HTTP Status:** `201 Created`
     - **Expected Response:** `StandardResponse[UserRegistrationData]` with `account_status: "pending_verification"`, `email_verified: false`.
  2. **Step 2: Token Retrieval & Verification Dispatch**
     - Background worker extracts verification token from `email_verifications`.
  3. **Step 3: Email Verification Submission**
     - **Endpoint:** `POST /api/v1/auth/verify-email`
     - **Request Body:**
       ```json
       {
         "token": "raw_secret_verification_token_extracted_from_worker"
       }
       ```
     - **Expected HTTP Status:** `200 OK`
     - **Expected Response:** `StandardResponse[VerificationData]` with `account_status: "active"`, `email_verified: true`.
- **Expected State Transitions & Database Assertions:**
  - `users`: Row created with normalized `email = 'jane.doe@example.com'`; `account_status = 'active'`; `email_verified = TRUE`; `password_hash` starts with `$argon2id$`; plain password absent.
  - `user_profiles`: Row created with `user_id = users.id`, `first_name = 'Jane'`, `last_name = 'Doe'`, `age_bracket = 'adult'`.
  - `roles` & `user_roles`: Verified entry linking `users.id` to role `'client'`.
  - `email_verifications`: Row updated to `is_used = TRUE`, `used_at IS NOT NULL`.
  - `account_status_history`: Row logged with `old_status = 'pending_verification'`, `new_status = 'active'`, `reason = 'Email verification completed'`.
- **Outbox & Domain Event Verifications:**
  - `outbox_events`: Event `identity.user.registered` published with `user_id`, `email`, and `correlation_id`.
  - `outbox_events`: Event `identity.user.verified` published with `user_id`, `timestamp`.
- **Negative & Failure Modes:**
  - *Duplicate Email:* Re-registering with `JANE.DOE@example.com` fails with HTTP `409 Conflict` (`EMAIL_ALREADY_REGISTERED`) due to `ix_users_lower_email`.
  - *Weak Password:* Submitting `password="12345"` fails with HTTP `422 Unprocessable Entity` (`PASSWORD_COMPLEXITY_FAILED`).
  - *Expired Token:* Submitting token after `expires_at` fails with HTTP `400 Bad Request` (`VERIFICATION_TOKEN_EXPIRED`).
- **Edge Cases:**
  - Case variations: `jAnE.dOe@example.com` maps identically to `jane.doe@example.com`.
  - Under-13 DOB (`date_of_birth` resulting in age < 13) fails validation with HTTP `400 Bad Request` (`AGE_ELIGIBILITY_VIOLATION`).

---

### Workflow 02: Professional Application and Approval (WF-02)
- **Workflow ID:** `WF-02-PRO-ONBOARD`
- **Name:** Professional Application, Credential Upload, Verification Review & Authorization
- **Involved Groups & Modules:**
  - Group B: Professional Verification (`psychhub_db.models.professionals`)
  - Group A: Cloudflare R2 Storage Provider (`contracts.storage.provider.v1`)
  - Group F: Administrative Verification Review & Audit (`audit_events`)
- **Preconditions:**
  - User is registered, email-verified, and holds `client` role.
  - Professional category `clinical_psychologist` exists in `professional_categories` with `requires_licensing = TRUE`.
- **Trigger:**
  - User submits professional application via `/api/v1/professionals/apply`.
- **Test Steps:**
  1. **Step 1: Application Draft Submission**
     - **Endpoint:** `POST /api/v1/professionals/apply`
     - **Request Body:**
       ```json
       {
         "category_code": "clinical_psychologist",
         "personal_statement": "Board certified psychologist with 8 years of clinical practice.",
         "years_of_experience": 8
       }
       ```
     - **Expected HTTP Status:** `201 Created` (`status: "draft"`).
  2. **Step 2: Negotiate Presigned Upload URL for Credential**
     - **Endpoint:** `POST /api/v1/storage/upload-url`
     - **Request Body:**
       ```json
       {
         "classification": "credential_document",
         "file_name": "kmpdc_license_2026.pdf",
         "mime_type": "application/pdf",
         "file_size_bytes": 1048576,
         "sha256_checksum": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
       }
       ```
     - **Expected HTTP Status:** `200 OK` (Returns presigned PUT URL and canonical `storage_ref = "r2://psychhub-credentials/..."`).
  3. **Step 3: Document Upload Confirmation & Credential Linkage**
     - **Endpoint:** `POST /api/v1/professionals/applications/{id}/credentials`
     - **Request Body:**
       ```json
       {
         "credential_type": "board_license",
         "issuing_authority": "KMPDC",
         "credential_number": "KMPDC-PSY-2026-9918",
         "issue_date": "2024-01-01",
         "expiry_date": "2027-12-31",
         "document": {
           "storage_ref": "r2://psychhub-credentials/kmpdc_license_2026.pdf",
           "file_name": "kmpdc_license_2026.pdf",
           "file_size_bytes": 1048576,
           "mime_type": "application/pdf",
           "sha256_checksum": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
         }
       }
       ```
     - **Expected HTTP Status:** `201 Created`.
  4. **Step 4: Final Application Submission**
     - **Endpoint:** `POST /api/v1/professionals/applications/{id}/submit`
     - **Expected HTTP Status:** `200 OK` (`status: "submitted"`).
  5. **Step 5: Verifier Review & Approval**
     - **Caller:** Authenticated user with role `credential_verifier`.
     - **Endpoint:** `POST /api/v1/admin/verifications/reviews`
     - **Request Body:**
       ```json
       {
         "application_id": "{application_id}",
         "review_status": "approved",
         "decision_reason": "Verified against KMPDC 2026 online register.",
         "credential_verifications": [
           {
             "credential_id": "{credential_id}",
             "verification_method": "statutory_registry_api",
             "verification_status": "verified",
             "notes": "Registry record active and clean."
           }
         ]
       }
       ```
     - **Expected HTTP Status:** `200 OK`.
- **Expected State Transitions & Database Assertions:**
  - `professional_applications.status`: Transitions `draft` -> `submitted` -> `under_review` -> `approved`.
  - `professional_credentials.verification_status`: Updated to `'verified'`.
  - `credential_documents`: Row persisted with RLS active; zero binary stored in DB.
  - `professional_authorizations`: Row inserted with `authorization_status = 'active'`, `expires_at = '2027-12-31'`.
  - `user_roles`: Role `'professional'` added to `user_roles` for the applicant.
- **Outbox & Domain Event Verifications:**
  - Event `professional.application.approved` emitted with `professional_profile_id`, `category_code`.
  - Notification `pro_application_approved` queued in `notification_deliveries`.
- **Negative & Failure Modes:**
  - *Non-Staff Verifier:* Client user attempting to post to `/admin/verifications/reviews` receives HTTP `403 Forbidden`.
  - *Corrupt Storage Ref:* Submitting an upload reference not present in R2 returns HTTP `422 Unprocessable Entity` (`STORAGE_OBJECT_NOT_FOUND`).
- **Edge Cases:**
  - Verification review with `review_status = "resubmission_requested"` leaves user account active but returns application to `draft`, permitting credential re-upload without duplicate application rows.

---

### Workflow 03: Professional Profile Publication (WF-03)
- **Workflow ID:** `WF-03-PRO-PUBLISH`
- **Name:** Professional Profile Creation, Service Configuration & Directory Publication
- **Involved Groups & Modules:**
  - Group B: Professional Directory (`psychhub_db.models.professionals`)
  - Group F: Administrative Moderation & Auditing
- **Preconditions:**
  - Practitioner holds an active `ProfessionalAuthorization` (`authorization_status = 'active'`, `expires_at > now()`).
- **Trigger:**
  - Professional invokes `/api/v1/professionals/profile/publish`.
- **Test Steps:**
  1. **Step 1: Setup Profile Details & Services**
     - **Endpoint:** `PUT /api/v1/professionals/profile`
     - **Request Body:**
       ```json
       {
         "professional_title": "Senior Clinical Psychologist",
         "headline": "Specialist in Adult Trauma & CBT",
         "bio": "Over 8 years supporting clients through evidence-based cognitive behavioral therapy.",
         "consultation_duration_minutes": 60,
         "default_hourly_rate": 4500.00,
         "currency": "KES"
       }
       ```
     - **Expected HTTP Status:** `200 OK`.
  2. **Step 2: Add Consultation Service**
     - **Endpoint:** `POST /api/v1/professionals/profile/services`
     - **Request Body:**
       ```json
       {
         "title": "Individual CBT Consultation",
         "description": "60-minute confidential 1-on-1 virtual therapy session.",
         "service_type": "standard_consultation",
         "duration_minutes": 60,
         "price": 4500.00,
         "currency": "KES"
       }
       ```
     - **Expected HTTP Status:** `201 Created`.
  3. **Step 3: Publish Profile**
     - **Endpoint:** `POST /api/v1/professionals/profile/publish`
     - **Expected HTTP Status:** `200 OK` (`is_published: true`).
- **Expected State Transitions & Database Assertions:**
  - `professional_profiles.is_published`: Transitions `FALSE` -> `TRUE`.
  - `professional_services`: Row inserted with `duration_minutes = 60`, `price = 4500.00`, `is_active = TRUE`.
  - Public directory query `SELECT * FROM professional_profiles WHERE is_published = TRUE` returns the profile.
- **Outbox & Domain Event Verifications:**
  - Event `professional.profile.published` emitted with `profile_id`, `user_id`.
- **Negative & Failure Modes:**
  - *Unauthorized Profile Publication:* Attempting to publish when `professional_authorizations` is missing, expired, or suspended raises HTTP `409 Conflict` (`AUTHORIZATION_REQUIRED`).
  - *Zero Services:* Attempting to publish without defining at least one active `ProfessionalService` raises HTTP `422 Unprocessable Entity` (`SERVICES_REQUIRED_FOR_PUBLICATION`).
- **Edge Cases:**
  - License Expiration Sweep: When background job detects `now() >= expires_at`, `professional_authorizations.authorization_status` transitions to `'expired'`, and `professional_profiles.is_published` is immediately flipped to `FALSE`.

---

### Workflow 04: Programme Publication and Enrolment (WF-04)
- **Workflow ID:** `WF-04-PRG-ENROL`
- **Name:** Course Authoring, Curriculum Publishing & Free Programme Enrolment
- **Involved Groups & Modules:**
  - Group C: Marketplace & Learning (`psychhub_db.models.marketplace`, `psychhub_db.models.learning`)
  - Group F: Content Moderation (`moderation_cases`)
- **Preconditions:**
  - Verified professional profile exists.
  - Client user is active.
- **Trigger:**
  - Professional creates course hierarchy and publishes; client enrols in free course.
- **Test Steps:**
  1. **Step 1: Create Programme & Modules**
     - **Endpoint:** `POST /api/v1/programmes`
     - **Request Body:**
       ```json
       {
         "slug": "mindfulness-fundamentals-2026",
         "title": "Mindfulness Fundamentals",
         "summary": "An introductory guide to daily mindfulness.",
         "pricing_type": "free",
         "price": 0.00,
         "currency": "KES",
         "difficulty_level": "beginner"
       }
       ```
     - **Expected HTTP Status:** `201 Created` (`publication_status: "draft"`).
  2. **Step 2: Add Module and Lessons**
     - **Endpoint:** `POST /api/v1/programmes/{id}/modules`
     - Module created (`display_order = 1`).
     - **Endpoint:** `POST /api/v1/modules/{module_id}/lessons`
     - Lesson created (`display_order = 1`, `duration_seconds = 600`, `is_preview = true`).
  3. **Step 3: Publish Programme**
     - **Endpoint:** `POST /api/v1/programmes/{id}/publish`
     - **Expected HTTP Status:** `200 OK` (`publication_status: "published"`).
  4. **Step 4: Client Free Enrolment**
     - **Caller:** Authenticated Client.
     - **Endpoint:** `POST /api/v1/programmes/{id}/enroll`
     - **Expected HTTP Status:** `200 OK`.
- **Expected State Transitions & Database Assertions:**
  - `programmes.publication_status`: Transitions `draft` -> `published`.
  - `publication_history`: Entry inserted logging old/new status.
  - `enrolments`: Row inserted with `user_id = client_id`, `programme_id = prog_id`, `enrolment_type = 'free'`, `status = 'active'`, `payment_allocation_id = NULL`.
  - `programme_progress`: Row initialized with `progress_percentage = 0.00`, `is_completed = FALSE`.
- **Outbox & Domain Event Verifications:**
  - Event `programme.published` emitted.
  - Event `programme.enrolled` emitted with `enrolment_id`, `user_id`, `programme_id`.
- **Negative & Failure Modes:**
  - *Duplicate Enrolment:* Second call to `/enroll` by same user returns HTTP `200 OK` (idempotent repeat enrolment) without inserting duplicate rows (governed by `uq_enrolments_user_programme`).
  - *Unpublished Enrolment:* Enrolling in a course with `publication_status = 'draft'` returns HTTP `400 Bad Request` (`PROGRAMME_NOT_PUBLISHED`).
- **Edge Cases:**
  - Preserved Curriculum on Moderation Takedown: When moderation sets `publication_status = 'suspended'`, existing enrolled users can still access lessons they have already completed.

---

### Workflow 05: Paid Programme Fulfilment (WF-05)
- **Workflow ID:** `WF-05-PAID-FULFIL`
- **Name:** Paid Programme Checkout, M-Pesa Settlement & Entitlement Unlock
- **Involved Groups & Modules:**
  - Group C: Marketplace & Learning (`enrolments`)
  - Group E: Payments & Obligations (`financial_obligations`, `payments`, `payment_allocations`)
  - Group A: Transactional Outbox Relay
- **Preconditions:**
  - Published paid programme exists (`price = 2500.00 KES`).
  - Client has not yet enrolled.
- **Trigger:**
  - Client initiates checkout on paid course.
- **Test Steps:**
  1. **Step 1: Initiate Checkout**
     - **Endpoint:** `POST /api/v1/marketplace/programmes/{id}/checkout`
     - **Request Body:**
       ```json
       {
         "phone_number": "0712345678"
       }
       ```
     - **Expected HTTP Status:** `200 OK` (Returns `obligation_id`, `payment_reference`, STK push initiated).
  2. **Step 2: Provider Callback Ingestion (Simulated Safaricom STK Push)**
     - **Endpoint:** `POST /api/v1/payments/callbacks/mpesa/stk`
     - **Headers:** `X-Forwarded-For: 196.201.214.20`
     - **Request Body:**
       ```json
       {
         "Body": {
           "stkCallback": {
             "MerchantRequestID": "29115-34620561-1",
             "CheckoutRequestID": "ws_CO_1011202615461529115",
             "ResultCode": 0,
             "ResultDesc": "The service request is processed successfully.",
             "CallbackMetadata": {
               "Item": [
                 { "Name": "Amount", "Value": 2500.00 },
                 { "Name": "MpesaReceiptNumber", "Value": "SKL9918201" },
                 { "Name": "TransactionDate", "Value": 20261110154620 },
                 { "Name": "PhoneNumber", "Value": 254712345678 }
               ]
             }
           }
         }
       }
       ```
     - **Expected HTTP Status:** `200 OK` (Ingested in < 500ms).
  3. **Step 3: Background Settlement Execution**
     - Settlement worker matches obligation, allocates payment, updates status, and dispatches domain event `payment.fulfilled`.
  4. **Step 4: Verify Enrolment Status**
     - **Endpoint:** `GET /api/v1/programmes/{id}/access`
     - **Expected HTTP Status:** `200 OK` (`has_access: true`, `enrolment_status: "active"`).
- **Expected State Transitions & Database Assertions:**
  - `financial_obligations`: `status` transitions `pending` -> `paid`, `amount_paid = 2500.00`.
  - `payments`: `status` transitions `initiated` -> `completed`.
  - `payment_allocations`: Row inserted with `allocated_amount = 2500.00`.
  - `enrolments`: Row inserted with `enrolment_type = 'paid'`, `payment_allocation_id = payment_allocations.id`, `status = 'active'`.
- **Outbox & Domain Event Verifications:**
  - Event `payment.fulfilled` emitted with `obligation_id`, `payment_id`, `target_id`.
  - Event `programme.enrolled` emitted with `enrolment_id`, `user_id`.
- **Negative & Failure Modes:**
  - *Failed M-Pesa ResultCode:* ResultCode `1032` (Cancelled by user) transitions payment to `failed`, leaves obligation `pending`, and creates ZERO enrolment.
  - *Browser Redirect Spoof:* Navigating to return URL `/programmes/success` without backend callback returns `has_access: false` (Zero-Browser-Redirect Rule).
- **Edge Cases:**
  - Duplicate STK Callback: Safaricom delivering callback twice is rejected at Tier 1 (`uq_provider_events_idempotency_key`), returning HTTP 200 without double-allocation.

---

### Workflow 06: Client Relationship and Intake (WF-06)
- **Workflow ID:** `WF-06-REL-INTAKE`
- **Name:** Therapeutic Consent, Intake Form Submission & Confidential Relationship Establishment
- **Involved Groups & Modules:**
  - Group D: Engagements & Relationships (`psychhub_db.models.engagements`)
  - Group A: Row-Level Security (`p_intake_responses_access`, `p_consent_records_access`)
  - Group F: Sensitive Access Logging (`sensitive_access_events`)
- **Preconditions:**
  - Client is active and authenticated.
  - Professional profile has published `IntakeForm` with active version.
- **Trigger:**
  - Client signs consent and submits intake form for chosen professional.
- **Test Steps:**
  1. **Step 1: Sign Mandatory Clinical Consent**
     - **Endpoint:** `POST /api/v1/consent/sign`
     - **Request Body:**
       ```json
       {
         "consent_type_code": "service_participation",
         "version_number": "v1.0"
       }
       ```
     - **Expected HTTP Status:** `200 OK`.
  2. **Step 2: Submit Intake Form Responses**
     - **Endpoint:** `POST /api/v1/intake/submit`
     - **Request Body:**
       ```json
       {
         "professional_profile_id": "{pro_profile_id}",
         "form_id": "{intake_form_id}",
         "responses": [
           {
             "question_id": "{q1_id}",
             "response_value": "Experiencing moderate generalized anxiety and sleep disruption."
           },
           {
             "question_id": "{q2_id}",
             "response_value": "No history of psychiatric medication."
           }
         ]
       }
       ```
     - **Expected HTTP Status:** `201 Created`.
  3. **Step 3: Practitioner Review**
     - **Caller:** Assigned Professional.
     - **Endpoint:** `GET /api/v1/intake/submissions/{id}`
     - **Headers:** `X-Access-Reason: Reviewing clinical history prior to consultation`
     - **Expected HTTP Status:** `200 OK`.
- **Expected State Transitions & Database Assertions:**
  - `consent_records`: Row inserted with `status = 'granted'`, client IP recorded.
  - `client_professional_relationships`: Row created with `status = 'active'`, `established_at = now()`.
  - `intake_submissions`: Row created with `submission_status = 'submitted'`, `relationship_id = relationships.id`.
  - `intake_responses`: Rows inserted with RLS active; responses visible ONLY to client and assigned professional.
  - `sensitive_access_events`: Synchronous log entry created recording professional review with reason.
- **Outbox & Domain Event Verifications:**
  - Event `clinical.intake.submitted` emitted.
  - Notification `intake_submitted_alert` queued for practitioner.
- **Negative & Failure Modes:**
  - *Unauthorized Intake Access:* Unassigned practitioner or platform admin querying the submission receives 0 rows or HTTP `404 Not Found`.
  - *Missing Access Reason:* Practitioner calling GET without `X-Access-Reason` (minimum 10 chars) receives HTTP `422 Unprocessable Entity`.
- **Edge Cases:**
  - Relationship Termination: Setting `client_professional_relationships.status = 'terminated'` immediately revokes practitioner's RLS read permission on `intake_responses`.

---

### Workflow 07: Direct Booking (WF-07)
- **Workflow ID:** `WF-07-DIRECT-BOOK`
- **Name:** Slot Reservation Hold, GiST Concurrency Collision & Booking Confirmation
- **Involved Groups & Modules:**
  - Group D: Scheduling & Slot Reservations (`slot_reservations`, `bookings`)
  - Group E: Obligations & Payments
  - Group A: PostgreSQL GiST Exclusion (`ex_slot_reservations_no_overlap`)
- **Preconditions:**
  - Active professional service exists (`duration: 60 mins`, `price: 4500.00 KES`).
  - Target slot is unreserved.
- **Trigger:**
  - Client initiates reservation hold on slot.
- **Test Steps:**
  1. **Step 1: Reserve Slot Hold**
     - **Endpoint:** `POST /api/v1/bookings/reserve`
     - **Request Body:**
       ```json
       {
         "professional_profile_id": "{pro_profile_id}",
         "service_id": "{service_id}",
         "start_time": "2026-12-05T10:00:00+03:00",
         "end_time": "2026-12-05T11:00:00+03:00"
       }
       ```
     - **Expected HTTP Status:** `201 Created` (`status: "reserved"`, `expires_at: now() + 15m`).
  2. **Step 2: Concurrent Reservation Attempt (Race Condition Test)**
     - Client 2 simultaneously calls `/bookings/reserve` for overlapping interval `10:30-11:30`.
     - **Expected HTTP Status:** `409 Conflict` (`SLOT_ALREADY_RESERVED`), aborted by PostgreSQL GiST error `23P01`.
  3. **Step 3: Confirm Booking via Payment**
     - Client 1 settles 4,500 KES obligation.
     - **Endpoint:** `POST /api/v1/bookings/confirm`
     - **Request Body:**
       ```json
       {
         "slot_reservation_id": "{reservation_id}"
       }
       ```
     - **Expected HTTP Status:** `200 OK`.
- **Expected State Transitions & Database Assertions:**
  - `slot_reservations.status`: Transitions `reserved` -> `confirmed`.
  - `bookings`: Row created with unique `booking_reference`, `status = 'confirmed'`, `price_snapshot = 4500.00`, `currency_snapshot = 'KES'`.
  - `sessions`: Row initialized with `session_status = 'scheduled'`.
- **Outbox & Domain Event Verifications:**
  - Event `booking.confirmed` emitted with `booking_id`, `start_time`, `end_time`.
  - Notification `booking_confirmed` dispatched to both client and practitioner.
- **Negative & Failure Modes:**
  - *Expired Reservation Confirmation:* Attempting to confirm after 15-minute TTL elapses fails with HTTP `400 Bad Request` (`RESERVATION_EXPIRED`).
- **Edge Cases:**
  - Adjacent Slot Tolerance: Back-to-back reservation `[11:00, 12:00)` commits cleanly because half-open intervals $[)$ share boundary timestamp without overlapping.

---

### Workflow 08: Booking Requests (WF-08)
- **Workflow ID:** `WF-08-BOOK-REQ`
- **Name:** Custom Booking Request, Practitioner Negotiation & Acceptance
- **Involved Groups & Modules:**
  - Group D: Unified Booking Architecture (`bookings`, `slot_reservations`)
  - Group F: Notifications (`notifications`)
- **Preconditions:**
  - Client desires consultation outside published standard availability.
- **Trigger:**
  - Client submits custom booking request.
- **Test Steps:**
  1. **Step 1: Submit Booking Request**
     - **Endpoint:** `POST /api/v1/booking-requests`
     - **Request Body:**
       ```json
       {
         "professional_profile_id": "{pro_profile_id}",
         "service_id": "{service_id}",
         "requested_start_time": "2026-12-08T18:00:00+03:00",
         "duration_minutes": 60,
         "client_note": "Requesting an evening slot due to work commitments."
       }
       ```
     - **Expected HTTP Status:** `201 Created` (`booking_type: "booking_request"`, `status: "requested"`).
  2. **Step 2: Practitioner Review & Acceptance**
     - **Caller:** Professional.
     - **Endpoint:** `POST /api/v1/booking-requests/{id}/accept`
     - **Expected HTTP Status:** `200 OK` (`status: "accepted"`, 24-hour settlement window granted).
  3. **Step 3: Client Payment & Final Confirmation**
     - Client settles obligation within 24 hours.
     - `Booking.status` transitions to `'confirmed'`.
- **Expected State Transitions & Database Assertions:**
  - `bookings.status`: Transitions `requested` -> `accepted` -> `confirmed`.
  - `slot_reservations`: Row instantiated upon acceptance, subject to GiST collision check.
- **Outbox & Domain Event Verifications:**
  - Event `booking_request.accepted` emitted.
- **Negative & Failure Modes:**
  - *Conflicting Acceptance:* If practitioner attempts to accept a request that overlaps an existing confirmed slot, the operation is blocked by the GiST exclusion constraint, returning HTTP `409 Conflict`.
- **Edge Cases:**
  - Settlement Expiration: If client fails to pay within 24 hours, background sweep transitions booking to `'expired'`, freeing any held reservation.

---

### Workflow 09: Payment Verification (M-Pesa STK Push & Callbacks) (WF-09)
- **Workflow ID:** `WF-09-PAY-VERIF`
- **Name:** M-Pesa STK Push Initiation, Ingress Whitelist, Idempotency & Settlement
- **Involved Groups & Modules:**
  - Group E: Payments & Settlements (`payments`, `provider_events`, `payment_allocations`)
  - Group A: Rate Limiter & Security Headers
- **Preconditions:**
  - Valid `FinancialObligation` exists in `pending` status.
- **Trigger:**
  - System or user initiates Lipa Na M-Pesa STK Push.
- **Test Steps:**
  1. **Step 1: Initiate STK Push**
     - **Endpoint:** `POST /api/v1/payments/mpesa/stk-push`
     - **Request Body:**
       ```json
       {
         "obligation_id": "{obligation_id}",
         "phone_number": "+254712345678"
       }
       ```
     - **Expected HTTP Status:** `200 OK` (`payment_status: "initiated"`, `checkout_request_id: "ws_CO_..."`).
  2. **Step 2: Safaricom Webhook Ingress (< 500ms Fast Path)**
     - **Endpoint:** `POST /api/v1/payments/callbacks/mpesa/stk`
     - **Headers:** `X-Forwarded-For: 196.201.214.10`
     - **Request Body:** Valid Daraja STK callback envelope (`ResultCode: 0`, `MpesaReceiptNumber: "SKL9918202"`).
     - **Expected HTTP Status:** `200 OK` (`{"ResultCode": 0, "ResultDesc": "Callback received successfully"}`).
  3. **Step 3: Settlement Worker Processing**
     - Worker locks payment row via `SELECT ... FOR UPDATE`, completes payment, allocates funds, and triggers double-entry ledger posting.
- **Expected State Transitions & Database Assertions:**
  - `provider_events`: Row created with `idempotency_key = 'mpesa_stk_ws_CO_..._0'`; `processing_status = 'processed'`.
  - `payments.status`: Transitions `initiated` -> `completed`.
  - `payment_allocations`: Row created linking payment to obligation.
- **Outbox & Domain Event Verifications:**
  - Event `payment.completed` emitted.
  - Event `payment.fulfilled` emitted.
- **Negative & Failure Modes:**
  - *Non-Whitelisted Ingress IP:* Callback submitted from untrusted IP `197.232.1.5` returns HTTP `403 Forbidden`.
  - *Duplicate Ingress:* Second callback with identical `CheckoutRequestID` hits Tier 1 unique constraint `uq_provider_events_idempotency_key`, rolling back and returning HTTP 200 without duplicate processing.
- **Edge Cases:**
  - Dropped Callback Polling: If Safaricom drops the webhook, polling daemon queries `/mpesa/stkpushquery/v1/query` at $T+90$s, resolving the transaction safely.

---

### Workflow 10: Session Authorization (WF-10)
- **Workflow ID:** `WF-10-SESS-AUTH`
- **Name:** Jitsi Meet Room Provisioning, Cryptographic Token Generation & Join Verification
- **Involved Groups & Modules:**
  - Group D: Live Telehealth Sessions (`sessions`, `video_meetings`, `meeting_participants`)
  - Group B: Identity Verification
  - Group A: Cryptographic Token Signing
- **Preconditions:**
  - Booking is in `confirmed` status.
  - Current time is within the allowed join window `[start_time - 10m, end_time + 15m]`.
- **Trigger:**
  - Participant attempts to enter live therapy room.
- **Test Steps:**
  1. **Step 1: Request Jitsi Join Token**
     - **Endpoint:** `POST /api/v1/sessions/{id}/join-token`
     - **Caller:** Authenticated Client or Assigned Professional.
     - **Expected HTTP Status:** `200 OK` (Returns short-lived Jitsi JWT bound to room, user, and role).
  2. **Step 2: Room Entry Tracking**
     - Client connects to Jitsi; webhook signals room entry.
     - **Endpoint:** `POST /api/v1/sessions/{id}/events/participant-joined`
     - **Expected HTTP Status:** `200 OK`.
  3. **Step 3: Session Completion**
     - Call ends; webhook signals room teardown.
     - **Endpoint:** `POST /api/v1/sessions/{id}/events/session-ended`
     - **Expected HTTP Status:** `200 OK`.
- **Expected State Transitions & Database Assertions:**
  - `sessions.session_status`: Transitions `scheduled` -> `started` -> `completed`.
  - `video_meetings.meeting_status`: Transitions `pending` -> `active` -> `ended`.
  - `meeting_participants`: Row created with `joined_at = now()`, `left_at` populated on exit.
- **Outbox & Domain Event Verifications:**
  - Event `session.completed` emitted, triggering Workflow 13 (Commission & Ledger).
- **Negative & Failure Modes:**
  - *Unrelated Participant:* Third-party user requesting join token receives HTTP `403 Forbidden` (`NOT_SESSION_PARTICIPANT`).
  - *Early Join Attempt:* Attempting to join 25 minutes before scheduled start returns HTTP `400 Bad Request` (`JOIN_WINDOW_NOT_OPEN`).
- **Edge Cases:**
  - Mid-session Disconnect: Participant reconnecting within the active session window receives a refreshed token without altering initial `joined_at` timestamp.

---

### Workflow 11: Recording Consent and Recording (WF-11)
- **Workflow ID:** `WF-11-REC-CONSENT`
- **Name:** Dual-Party Recording Consent, Jibri Stream Capture & Trigger Invariant Enforcement
- **Involved Groups & Modules:**
  - Group D: Telehealth Sessions & Jibri (`recording_consents`, `recordings`)
  - Group A: Cloudflare R2 Storage & PostgreSQL Triggers (`trg_check_recording_consent`)
- **Preconditions:**
  - Session is actively running (`session_status = 'started'`).
- **Trigger:**
  - Therapist initiates request to record session.
- **Test Steps:**
  1. **Step 1: Capture Dual-Party Recording Consent**
     - Client calls: `POST /api/v1/sessions/{id}/recording-consent` with `decision: "granted"`.
     - Professional calls: `POST /api/v1/sessions/{id}/recording-consent` with `decision: "granted"`.
     - **Expected HTTP Status:** `200 OK` for both.
  2. **Step 2: Trigger Jibri Recording**
     - Backend verifies `COUNT(decision == 'granted') == 2` (Dual-Party Rule DISC-03) and signals Jibri recorder.
  3. **Step 3: Jibri Upload & Webhook Ingestion**
     - Jibri uploads video directly to Cloudflare R2 (`r2://psychhub-recordings/...`).
     - **Endpoint:** `POST /api/v1/recordings/jibri-complete`
     - **Request Body:**
       ```json
       {
         "session_id": "{session_id}",
         "recording_consent_id": "{consent_id}",
         "storage_ref": "r2://psychhub-recordings/sess_99182.mp4",
         "file_size_bytes": 104857600,
         "duration_seconds": 3600,
         "mime_type": "video/mp4",
         "sha256_checksum": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
       }
       ```
     - **Expected HTTP Status:** `201 Created`.
- **Expected State Transitions & Database Assertions:**
  - `recording_consents`: Two discrete rows present (`decision = 'granted'`).
  - `recordings`: Row inserted; database trigger `trg_check_recording_consent` asserts consent decision was granted.
- **Outbox & Domain Event Verifications:**
  - Event `session.recording.stored` emitted.
- **Negative & Failure Modes:**
  - *Single Consent Rejection:* If client denies consent (`decision = 'denied'`), backend blocks Jibri dispatch with HTTP `400 Bad Request` (`DUAL_PARTY_CONSENT_REQUIRED`).
  - *Trigger Violation:* Direct database INSERT into `recordings` referencing a denied consent is aborted by trigger `trg_check_recording_consent`.
- **Edge Cases:**
  - Non-Fatal Recording Failure: If Jibri crashes or R2 upload fails, the underlying therapy session remains valid and transitions to `completed`.

---

### Workflow 12: Subscription Billing (WF-12)
- **Workflow ID:** `WF-12-SUB-BILLING`
- **Name:** Professional Subscription Lifecycle, Automated Dunning & On-Demand Invoicing
- **Involved Groups & Modules:**
  - Group E: Subscriptions & Invoicing (`professional_subscriptions`, `subscription_plans`)
  - Group A: ARQ Background Job Daemon
- **Preconditions:**
  - Verified professional profile exists.
- **Trigger:**
  - Professional subscribes to `standard_pro` plan (5,000 KES/month).
- **Test Steps:**
  1. **Step 1: Subscribe & Settle Initial Month**
     - **Endpoint:** `POST /api/v1/subscriptions/subscribe`
     - **Request Body:** `{"plan_code": "standard_pro"}`
     - **Expected HTTP Status:** `200 OK` (`status: "active"`, `current_period_end: now() + 30d`).
  2. **Step 2: Simulate Failed Renewal & Dunning Day 0**
     - Background daemon triggers renewal; M-Pesa STK returns insufficient funds (`ResultCode: 1`).
     - `ProfessionalSubscription.status` transitions to `'past_due'`; 7-day grace period initiated.
  3. **Step 3: Successful Dunning Retry Day 2**
     - Automated retry STK succeeds; status restores to `'active'`; period extended +30 days.
  4. **Step 4: Generate Synthesized Tax Invoice (DISC-04)**
     - **Endpoint:** `GET /api/v1/subscriptions/{id}/invoices/current`
     - **Expected HTTP Status:** `200 OK` (Dynamically synthesized PDF invoice joining obligations, payments, and allocations).
- **Expected State Transitions & Database Assertions:**
  - `professional_subscriptions.status`: Transitions `active` -> `past_due` -> `active`.
  - Zero schema alterations: No physical `invoices` table created (preserving Phase 5 baseline).
- **Outbox & Domain Event Verifications:**
  - Event `subscription.renewed` emitted.
  - Notification `subscription_renewed` dispatched.
- **Negative & Failure Modes:**
  - *Grace Period Expiration:* If all retries fail through Day 7, status transitions to `'expired'`, directory listing is de-indexed (`is_published = FALSE`), and booking availability is locked.
- **Edge Cases:**
  - Mid-period Plan Upgrade: Upgrading from `basic_pro` to `premium_pro` prorates unused days and updates commission discount rate immediately.

---

### Workflow 13: Commission and Ledger Posting (WF-13)
- **Workflow ID:** `WF-13-COMM-LEDGER`
- **Name:** Platform Fee Deduction, Net Earning Calculation & Balanced Double-Entry Journal Posting
- **Involved Groups & Modules:**
  - Group E: Commissions & General Ledger (`commission_rules`, `professional_earnings`, `ledger_transactions`, `ledger_entries`)
  - Group A: Engine Triggers (`trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`)
- **Preconditions:**
  - Consultation session completes (`session.completed`) with 4,500.00 KES gross payment.
  - Practitioner holds `standard_pro` subscription (10% standard session commission).
- **Trigger:**
  - Domain event `session.completed` consumed by commission engine.
- **Test Steps:**
  1. **Step 1: Calculate Net Earnings**
     - Gross: 4,500.00 KES
     - Commission (10%): 450.00 KES
     - Processing fee (1.5%): 67.50 KES
     - Net Earning: $4500.00 - 450.00 - 67.50 = 3982.50\text{ KES}$.
  2. **Step 2: Persist Professional Earning**
     - Earning row inserted; check constraint `ck_earning_net_calculation` asserts mathematical consistency.
  3. **Step 3: Post Balanced Double-Entry Journal Transaction**
     - Inserts `LedgerTransaction` (`is_posted = FALSE`).
     - Appends balanced entries:
       - Debit `2100 Customer Escrow`: 4,500.00 KES
       - Credit `2000 AP Professionals`: 3,982.50 KES
       - Credit `4000 Platform Commission`: 450.00 KES
       - Credit `5000 Processing Fees`: 67.50 KES
     - Total Debits = 4,500.00 KES; Total Credits = 4,500.00 KES.
  4. **Step 4: Commit & Post Transaction**
     - Updates `LedgerTransaction.is_posted = TRUE`.
     - Trigger `trg_ledger_transaction_balance` validates zero-sum balance and sets `posted_at = clock_timestamp()`.
- **Expected State Transitions & Database Assertions:**
  - `professional_earnings`: Row created with `status = 'available'`, `net_earning = 3982.50`.
  - `ledger_transactions.is_posted`: Becomes `TRUE`.
  - `ledger_entries`: Line items permanently immutable; subsequent SQL `UPDATE` fails via `trg_ledger_entry_immutable`.
- **Outbox & Domain Event Verifications:**
  - Event `ledger.transaction.posted` emitted.
- **Negative & Failure Modes:**
  - *Unbalanced Journal Post:* If line items differ by even 0.01 KES, trigger `trg_ledger_transaction_balance` throws an SQL exception, aborting the transaction.
- **Edge Cases:**
  - Premium Subscriber Discount: Practitioners with `premium_pro` are billed at 7.00% commission (315.00 KES), yielding net earning 4,117.50 KES.

---

### Workflow 14: Payout Processing (WF-14)
- **Workflow ID:** `WF-14-PAYOUT-DISBURSE`
- **Name:** Payout Batch Generation, Maker-Checker Segregation & M-Pesa B2C Disbursement
- **Involved Groups & Modules:**
  - Group E: Payouts & B2C Integration (`payouts`, `payout_items`, `professional_earnings`)
  - Group F: Administrative Review & Maker-Checker Controls
- **Preconditions:**
  - Practitioner has accumulated $\ge 1000.00\text{ KES}$ in available earnings (`ck_payout_minimum_amount`).
- **Trigger:**
  - Finance Maker generates payout batch.
- **Test Steps:**
  1. **Step 1: Payout Batch Assembly (Maker)**
     - **Caller:** Finance Maker (`finance_staff`).
     - **Endpoint:** `POST /api/v1/payouts/batches/generate`
     - **Expected HTTP Status:** `201 Created` (`status: "scheduled"`).
     - Linked earnings locked with `status = 'in_payout'`.
  2. **Step 2: Payout Batch Approval (Checker)**
     - **Caller:** Finance Controller (`finance_controller`, distinct from Maker).
     - **Endpoint:** `POST /api/v1/payouts/batches/{id}/approve`
     - **Headers:** `X-Step-Up-Auth: mfa_totp_code_valid`
     - **Expected HTTP Status:** `200 OK` (`status: "processing"`).
  3. **Step 3: M-Pesa B2C Execution & Callback**
     - Safaricom dispatches funds to therapist's phone; callback signals success.
     - **Endpoint:** `POST /api/v1/payouts/callbacks/mpesa/b2c`
     - **Expected HTTP Status:** `200 OK`.
- **Expected State Transitions & Database Assertions:**
  - `payouts.status`: Transitions `scheduled` -> `processing` -> `completed`.
  - `professional_earnings.status`: Transitions `available` -> `in_payout` -> `paid_out`.
  - `payout_items`: Unique constraint `uq_payout_items_earning_id` guarantees zero double-payout.
  - Balanced disbursement journal posted:
    - Debit `2000 AP Professionals`: $Amount$
    - Credit `1000 Cash & Clearing`: $Amount$
- **Outbox & Domain Event Verifications:**
  - Event `payout.completed` emitted.
  - Notification `payout_completed` dispatched to professional.
- **Negative & Failure Modes:**
  - *Maker-Checker Self-Approval Violation:* If the same user attempts to create and approve the batch, the operation fails with HTTP `403 Forbidden` (`MAKER_CHECKER_SEGREGATION_VIOLATION`).
  - *Sub-Threshold Payout:* Attempting to generate a payout for 999.00 KES fails via check constraint `ck_payout_minimum_amount`.
- **Edge Cases:**
  - Safaricom B2C Failure: If therapist phone is unregistered or suspended, callback signals failure; `payouts.status` transitions to `'failed'`, and linked earnings safely revert to `'available'`.

---

### Workflow 15: Administrative Moderation, Support & DSR Requests (WF-15)
- **Workflow ID:** `WF-15-ADMIN-GOV`
- **Name:** Support Triage, Blind Safeguarding Escalation, Statutory DSR & Legal Hold Override
- **Involved Groups & Modules:**
  - Group F: Administration, Support, Moderation & Governance (`support_tickets`, `safeguarding_cases`, `data_subject_requests`, `data_retention_holds`)
  - Group A: Row-Level Security
- **Preconditions:**
  - User submits support ticket and subsequent DSR right-to-be-forgotten request.
- **Trigger:**
  - Staff triage support ticket and manage privacy requests.
- **Test Steps:**
  1. **Step 1: Blind Safeguarding Escalation**
     - Customer support agent inspects ticket mentioning crisis ideation.
     - **Endpoint:** `POST /api/v1/support/tickets/{id}/escalate-to-safeguarding`
     - **Expected HTTP Status:** `200 OK` (Support agent receives confirmation acknowledgment with ZERO subsequent visibility or case ID access).
  2. **Step 2: Automatic Statutory Hold Placement**
     - Severe safeguarding incident automatically inserts `safeguarding_hold` in `data_retention_holds`.
  3. **Step 3: Data Subject Erasure Request (Right to be Forgotten)**
     - Subject submits erasure request: `POST /api/v1/governance/dsr` (`request_type: "erasure"`).
     - **Expected HTTP Status:** `201 Created` (`status: "received"`, 30-day statutory SLA).
  4. **Step 4: Legal Hold Override Evaluation (The Absolute Invariant)**
     - DSR engine inspects `data_retention_holds` for active holds on the user.
     - **Result:** Active `safeguarding_hold` detected!
     - **Endpoint:** `POST /api/v1/governance/dsr/{id}/process-erasure`
     - **Expected HTTP Status:** `409 Conflict` (`ERR_ACTIVE_HOLD_BLOCKS_ERASURE`).
     - Erasure is unconditionally rejected; clinical and identity records remain fully preserved.
- **Expected State Transitions & Database Assertions:**
  - `support_tickets.status`: Transitions to `'closed'`.
  - `safeguarding_cases`: Air-gapped row created; accessible ONLY to `safeguarding_lead` and assigned officer via RLS.
  - `data_retention_holds`: Active hold persisted (`is_active = TRUE`).
  - `data_subject_requests.status`: Transitions `received` -> `rejected` (`rejection_reason = "Erasure blocked by active legal/safeguarding hold"`).
- **Outbox & Domain Event Verifications:**
  - Event `dsr.request.rejected` emitted.
  - Notification `dsr_request_completed` dispatched explaining statutory retention requirement.
- **Negative & Failure Modes:**
  - *Front-line Staff Probing Safeguarding:* Support agent querying `/api/v1/safeguarding/cases` receives HTTP `404 Not Found` (concealing case existence).
- **Edge Cases:**
  - Hold Release: Only after the legal/safeguarding hold is formally released (`data_retention_holds.is_active = FALSE`, `released_by_user_id` logged) can an erasure request proceed to lawful pseudonymization.

---

## 3. Summary of Workflow Verification Gates

To pass BE-WS14 acceptance, test suites covering all 15 workflows must satisfy:

1. **Gate WF-01 (End-to-End Traceability)**: 100% of the 15 workflows possess fully automated integration tests executing against live PostgreSQL 15+.
2. **Gate WF-02 (Transactional Outbox Atomicity)**: Domain events are persisted within the same database transaction as business mutations; zero phantom events.
3. **Gate WF-03 (Maker-Checker Enforcement)**: Administrative and financial approvals strictly enforce user segregation.
4. **Gate WF-04 (Statutory Override)**: Legal and safeguarding retention holds unconditionally reject data erasure requests.
