# BE-WS04: Professional Profiles, Discovery & Services — Comprehensive Specification Survey Report

**Document Reference:** `PSYCHHUB-SURVEY-BE-WS04-PROFILES-SERVICES-01`  
**Author:** Specification Miner B (Agent B05 / B06 Domain Survey Representative)  
**Parent Orchestrator:** `orchestrator_group_b` (`045cecde-0ec8-4044-8388-997141a4977e`)  
**Target Workstream:** BE-WS04 (Professional Profiles & Services)  
**Integrity Mode:** Development (Authoritative Specification Survey Baseline)  
**Date / Timestamp:** 2026-11-10T16:15:00Z  
**Governing Documents:**
- `ORIGINAL_REQUEST.md` (Group B Approved Task Prompt & Multi-Agent Parallel Execution Strategy)
- Phase 5 Database Engine Baseline (`psychhub_db.models.professionals`, `identity`, `engagements`, `bookings`, `finance`, `payments`, `audit`, `administration`)
- Alembic Migration Baseline `031e6e8c762e_initial_schema.py`
- Group A Shared Contracts Baseline (`docs/specifications/wave1_group_a/shared_contract_catalogue.md`)
- Group E Financial Architecture Specifications (`docs/specifications/phase6/group_e/commission_calculation_specification.md`, `professional_earnings_and_payout_lifecycle.md`, `api_and_event_contract_catalogue.md`)
- Group F Administration & Moderation Baseline (`docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`)
- Group D Engagement & Booking Baseline (`docs/specifications/wave1_group_d/be_ws07_therapist_client_engagement_spec.md`, `be_ws08_availability_booking_scheduling_spec.md`)

---

## 1. Executive Summary & Survey Scope

Workstream **BE-WS04 (Professional Profiles, Discovery & Services)** constitutes the commercial and clinical storefront of the PsychHub platform. It bridges the verified practitioner identity established in BE-WS02 and BE-WS03 with the scheduling, consultation, and engagement workflows governed by Group D, and the monetization and payout mechanisms governed by Group E.

The objective of this specification survey is to conduct a forensic, multi-source investigation across the local repository codebase, database schemas, test suites, and upstream group contracts to map every functional requirement, database relationship, API interface, and boundary condition governing professional profiles, directory discovery, and service catalogues.

### Core Survey Findings Summary
1. **Authoritative Database Models**: The physical data layer in `psychhub_db.models.professionals` provides `ProfessionalProfile`, `ProfessionalCategory`, and `ProfessionalService`, tightly coupled with `ProfessionalAuthorization`, `ProfessionalCredential`, `CredentialDocument`, `CredentialVerification`, `ProfessionalApplication`, and `ApplicationReview`.
2. **Schema Gaps & Wave 1 Zero-Migration Strategy**: Phase 5 schema intentionally omits `professional_specialties`, `availability_rules`, and a dedicated `slug` column on `ProfessionalProfile`. Per Wave 1 mandatory rules (zero repository code changes, zero database migrations), these attributes must be modeled at the application service tier, DTO layer, and query index level without mutating the database schema.
3. **The 3-Factor Visibility Conjunction**: A professional profile is **ONLY** publicly visible and discoverable when:
   $$\text{Visible} \iff (\text{authorization\_status} = \text{'authorized'} \land \text{expires\_at} > \text{NOW}()) \land (\text{is\_published} = \text{True}) \land (\text{COUNT}(\text{active\_services}) \ge 1)$$
   Failure of any single predicate unconditionally excludes the practitioner from the public directory.
4. **Decoupled Suspension Invariant**: Suspension, expiration, or revocation of professional authorization automatically unpublishes the profile (`is_published = False`) and stops new bookings, but strictly preserves `users.account_status = 'active'`, allowing the individual to continue using the platform as a student or therapy client.
5. **Mandatory Clinical Boundaries**: Profile viewing and educational programme purchases **never** create a `ClientProfessionalRelationship`. Professional privileges cannot be exercised without active, verified statutory authorization.

---

## 2. Authoritative Database Schema & Entity-Relationship Topology

### 2.1 Database Models in `psychhub_db.models.professionals`

The Phase 5 database package (`database/src/psychhub_db/models/professionals/__init__.py`) defines nine interrelated entities:

```mermaid
erDiagram
    users ||--o| professional_profiles : "1:1 user_id"
    professional_categories ||--o{ professional_applications : "1:N category_id"
    professional_profiles ||--o{ professional_services : "1:N professional_profile_id"
    professional_profiles ||--o{ professional_credentials : "1:N professional_profile_id"
    professional_profiles ||--o| professional_authorizations : "1:1 professional_profile_id"
    professional_credentials ||--o{ credential_documents : "1:N credential_id"
    professional_credentials ||--o{ credential_verifications : "1:N credential_id"
    professional_applications ||--o{ application_reviews : "1:N application_id"
    users ||--o{ professional_applications : "1:N user_id"
```

#### Detailed Entity Specifications:

| Entity Name | Table Name | Key Attributes & Types | Constraints & Invariants | Domain Role |
|:---|:---|:---|:---|:---|
| `ProfessionalCategory` | `professional_categories` | `id` (UUID, PK)<br>`code` (String 64, Unique)<br>`name` (String 128)<br>`description` (Text)<br>`requires_licensing` (Boolean, default True)<br>`regulatory_body` (String 255, Nullable)<br>`is_active` (Boolean, default True)<br>`created_at` (DateTime TZ) | Unique `code`. Non-null fields. | Statutory category classification (e.g. `counselling_psychologist`, `clinical_psychologist`, `psychiatrist`). Links to Kenyan regulatory boards (KMPDC, KCPA, KPA). |
| `ProfessionalProfile` | `professional_profiles` | `id` (UUID, PK)<br>`user_id` (UUID, FK `users.id`, Unique)<br>`professional_title` (String 128)<br>`headline` (String 255, Nullable)<br>`bio` (Text)<br>`consultation_duration_minutes` (Integer, default 60)<br>`default_hourly_rate` (Numeric 12,2)<br>`currency` (String 3, default "KES")<br>`is_published` (Boolean, default False)<br>`created_at` (DateTime TZ)<br>`updated_at` (DateTime TZ) | Unique `user_id` (1:1 with `User`).<br>`is_published` defaults to `False`. | Public-facing practitioner bio, baseline hourly pricing, currency, and directory publication flag. |
| `ProfessionalService` | `professional_services` | `id` (UUID, PK)<br>`professional_profile_id` (UUID, FK `professional_profiles.id`)<br>`title` (String 255)<br>`description` (Text)<br>`service_type` (String 32)<br>`duration_minutes` (Integer)<br>`price` (Numeric 12,2)<br>`currency` (String 3, default "KES")<br>`is_active` (Boolean, default True)<br>`created_at` (DateTime TZ)<br>`updated_at` (DateTime TZ) | `ck_pro_service_duration`: `duration_minutes > 0`.<br>`ck_pro_service_price`: `price >= 0`.<br>Cascade delete from profile. | Discrete bookable clinical consultation or session offering (e.g., Individual Therapy 50 min, Couples Consultation 90 min). |
| `ProfessionalAuthorization`| `professional_authorizations`| `id` (UUID, PK)<br>`professional_profile_id` (UUID, FK `professional_profiles.id`, Unique)<br>`authorization_status` (String 32, default "pending")<br>`authorized_by_user_id` (UUID, FK `users.id`)<br>`authorized_at` (DateTime TZ)<br>`expires_at` (DateTime TZ)<br>`restrictions` (Text, Nullable)<br>`created_at` (DateTime TZ)<br>`updated_at` (DateTime TZ) | Unique `professional_profile_id`.<br>Statuses: `pending`, `authorized`, `suspended`, `expired`, `revoked`. | Legal authority to practice on PsychHub. Governs visibility and booking eligibility. |
| `ProfessionalCredential` | `professional_credentials` | `id` (UUID, PK)<br>`professional_profile_id` (UUID, FK `professional_profiles.id`)<br>`credential_type` (String 64)<br>`issuing_authority` (String 255)<br>`credential_number` (String 128)<br>`issue_date` (Date)<br>`expiry_date` (Date)<br>`verification_status` (String 32, default "unverified")<br>`created_at` (DateTime TZ)<br>`updated_at` (DateTime TZ) | Statuses: `unverified`, `verified`, `rejected`, `expired`. | Statutory practicing license, university degree, or board certificate attached to practitioner. |
| `CredentialDocument` | `credential_documents` | `id` (UUID, PK)<br>`credential_id` (UUID, FK `professional_credentials.id`)<br>`storage_ref` (String 512)<br>`file_name` (String 255)<br>`file_size_bytes` (Integer)<br>`mime_type` (String 100)<br>`sha256_checksum` (String 64)<br>`uploaded_at` (DateTime TZ) | Storage reference (`r2://...`). SHA-256 integrity hash. Zero binary in DB. | Pointer to encrypted binary stored in Cloudflare R2 private bucket. |
| `CredentialVerification` | `credential_verifications` | `id` (UUID, PK)<br>`credential_id` (UUID, FK `professional_credentials.id`)<br>`verified_by_user_id` (UUID, FK `users.id`)<br>`verification_method` (String 64)<br>`verification_status` (String 32)<br>`notes` (Text)<br>`verified_at` (DateTime TZ)<br>`recheck_required_at` (Date, Nullable) | Immutable review log per credential. | Forensic audit trail of verification actions taken against statutory registry. |
| `ProfessionalApplication` | `professional_applications` | `id` (UUID, PK)<br>`user_id` (UUID, FK `users.id`)<br>`category_id` (UUID, FK `professional_categories.id`)<br>`status` (String 32, default "draft")<br>`personal_statement` (Text, Nullable)<br>`years_of_experience` (Integer, default 0)<br>`submitted_at` (DateTime TZ, Nullable)<br>`created_at` (DateTime TZ)<br>`updated_at` (DateTime TZ) | Statuses: `draft`, `submitted`, `under_review`, `resubmission_requested`, `approved`, `rejected`. | Practitioner onboarding submission package. |
| `ApplicationReview` | `application_reviews` | `id` (UUID, PK)<br>`application_id` (UUID, FK `professional_applications.id`)<br>`reviewer_user_id` (UUID, FK `users.id`)<br>`review_status` (String 32)<br>`notes` (Text)<br>`decision_reason` (Text, Nullable)<br>`reviewed_at` (DateTime TZ) | Links review action to application and compliance officer. | Formal vetting decision record. |

---

### 2.2 Cross-Domain Database Relationships

BE-WS04 forms pivotal connections with other domains across the modular monolith:

```mermaid
graph LR
    subgraph Group B: Profiles & Services
        PP[professional_profiles]
        PS[professional_services]
        PA[professional_authorizations]
    end

    subgraph Group D: Engagements & Bookings
        CPR[client_professional_relationships]
        SR[slot_reservations]
        BK[bookings]
    end

    subgraph Group E: Finance & Payments
        CR[commission_rules]
        PE[professional_earnings]
        PO[payouts]
    end

    subgraph Group C: Marketplace
        PRG[programmes]
    end

    PP -->|1:N professional_profile_id| CPR
    PP -->|1:N professional_profile_id| SR
    PP -->|1:N professional_profile_id| BK
    PS -->|1:N service_id| SR
    PS -->|1:N service_id| BK

    PP -->|1:N professional_profile_id| PE
    PP -->|1:N professional_profile_id| PO
    PP -->|1:N creator_profile_id| PRG
    
    CR -.->|applied during earning calc| PE
```

#### Inter-Domain Integration Mechanics:
1. **Engagements (`ClientProfessionalRelationship`)**:
   - Schema: `client_professional_relationships.professional_profile_id` references `professional_profiles.id`.
   - Invariant: A relationship record is **NOT** created upon viewing a profile or searching services. It is established only when an explicit clinical onboarding trigger fires in Group D (`IRelationshipTriggerStrategy`).
2. **Bookings (`SlotReservation`, `Booking`)**:
   - Schema: `slot_reservations` and `bookings` reference both `professional_profile_id` and `service_id` (`professional_services.id`).
   - Price Snapshotting: When a booking is created, `bookings.price_snapshot` and `bookings.currency_snapshot` freeze the price of the referenced `ProfessionalService` at that exact point in time. Subsequent price changes by the practitioner on `ProfessionalService` do **not** retroactively mutate historical or confirmed bookings.
3. **Finance (`CommissionRule`, `ProfessionalEarning`, `Payout`)**:
   - Schema: `professional_earnings.professional_profile_id` and `payouts.professional_profile_id` link directly to `professional_profiles.id`.
   - Commission Deduction: Platform commission is calculated from `bookings.price_snapshot` using active `commission_rules` (10% standard, 7% premium subscriber).
   - Earning Check Constraint: `ck_earning_net_calculation` enforces:
     $$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$
   - Payout Threshold: `ck_payout_minimum_amount` on `payouts` requires $\text{total\_amount} \ge 1,000.00\text{ KES}$ before a payout batch can be scheduled.
4. **Marketplace (`Programme`)**:
   - Schema: `programmes.creator_profile_id` references `professional_profiles.id`.
   - Boundary Invariant: Purchasing a programme creates `enrolments` and a financial allocation, but **never** creates a `ClientProfessionalRelationship` or grants clinical consultation rights.

---

### 2.3 Phase 5 Schema Gap Analysis & Zero-Migration Adaptation Strategy

In strict compliance with Wave 1 rules, no migrations (`alembic/versions`) or ORM model files may be created or edited. Below is the mapping strategy bridging functional requirements to Phase 5 models:

| Functional Requirement | Phase 5 Database Reality | Adaptation Strategy (Application Tier / DTO / Metadata) |
|:---|:---|:---|
| **Professional Specialties** | No `professional_specialties` table exists. | Managed as standardized enum/tag list in the application service layer (`app.modules.profiles.constants.SpecialtyEnum`) and serialized within profile DTOs and discovery query filters. |
| **Languages Spoken** | No dedicated language column on `ProfessionalProfile`. | Sourced from `UserProfile.locale` as default, and expanded via application-level profile metadata or structured bio JSON prefix. |
| **Practitioner Avatar / Photo** | No `avatar_url` or `photo_ref` column on `ProfessionalProfile`. | Uploaded via Group A Storage Abstraction (`contracts.storage.provider.v1`, `classification=public_resource`). The canonical `storage_ref` (`r2://psychhub-public/avatars/{user_id}.jpg`) is resolved dynamically to a CDN URL in API response DTOs. |
| **Shareable Vanity Slug** | `ProfessionalProfile` lacks a `slug` column. | Generated dynamically by application routing: `/p/{slug_text}-{profile_id_prefix}` (e.g. `/p/dr-jane-doe-counsellor-a1b2c3d4`). The application router parses the trailing UUID prefix to query `professional_profiles.id`. |
| **Availability Rules** | No `availability_rules` table in Phase 5 DB. | Per Group D specification (`be_ws08_availability_booking_scheduling_spec.md`), weekly recurring availability templates are computed at the application tier and dynamically evaluated against `slot_reservations` without database schema changes. |
| **Practice Modalities** | No explicit modality enum column on `ProfessionalProfile`. | Inferred from offered `ProfessionalService.service_type` (e.g. `individual_therapy`, `couples_therapy`) and service metadata tags (online telehealth vs in-person). |

---

## 3. Upstream Cross-Group Architecture & Contract Alignment

### 3.1 Group A: Shared Infrastructure Contracts (`wave1_group_a`)

| Contract ID | Contract Name | Integration Point with BE-WS04 | Implementation Requirement |
|:---|:---|:---|:---|
| **Contract 1** | Database Session & RLS (`contracts.database.session.v1`) | Read and write access to `professional_profiles` and `professional_services`. | Use `get_rls_db` dependency. Profiles endpoints set `app.current_user_id` and `app.current_role` for practitioner self-service edits. Public discovery endpoints execute in read-only mode (`read_only=True`). |
| **Contract 2** | Principal Dependency Injection (`contracts.auth.principal.v1`) | Authentication & RBAC gating for profile and service mutations. | Injects `AuthenticatedPrincipal`. Enforces that only the profile owner (`principal.user_id == profile.user_id`) or an authorized compliance officer can update profile details or manage services. |
| **Contract 3** | API Response Envelopes & RFC 7807 (`contracts.api.response.v1`) | All HTTP responses and error conditions. | Standard success wrapped in `StandardResponse[T]`. Discovery lists wrapped in `PaginatedResponse[T]` with `PaginationParams(page, page_size)`. Errors formatted as RFC 7807 `ErrorResponse`. |
| **Contract 4** | Cloudflare R2 Storage Provider (`contracts.storage.provider.v1`) | Practitioner photo / avatar uploads and credential attachments. | Uploads utilize client-side direct presigned PUT URLs with SHA-256 checksum binding (`classification=public_resource` for photos, `credential_document` for certificates). PostgreSQL retains only `storage_ref`. |
| **Contract 5** | System Audit & Sensitive Access (`contracts.audit.logger.v1`) | Logging profile publishing, price modifications, and moderation takedowns. | Profile publication, unpublishing, service deletion, and price changes emit `AuditEvent`. |

---

### 3.2 Group E: Financial Architecture & Pricing Alignment (`phase6/group_e`)

1. **Commission Calculation Integration**:
   - `CommissionRule`: Default session tariff is **10.00%** (`standard_session_commission`). Professionals holding an active `premium_pro` subscription receive the discounted tariff of **7.00%** (`premium_session_commission`).
   - `ProfessionalEarning` constraint: $\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee} \ge 0$.
   - Any pricing configured by professionals in `ProfessionalService.price` must respect platform commission feasibility.
2. **Free Introductory Consultation Policy**:
   - Practitioners may offer introductory or pro-bono sessions with `price = Decimal("0.00")` (compliant with check constraint `ck_pro_service_price: price >= 0`).
   - Group E's commission calculation engine explicitly specifies: When session price is KES 0.00, commission calculation is bypassed ($G=0, C=0, \text{Net}=0$), and no earning record is generated.
   - Guard: Platform enforces rate-limiting to prevent client abuse of free consultation slots (max 1 free consultation per client-therapist pair).
3. **Payout Minimum & Thresholds**:
   - Hard database constraint: `ck_payout_minimum_amount` on `payouts` requires $\ge 1,000.00\text{ KES}$ before accrued funds can be disbursed.
   - The Professional Dashboard must clearly display both **Accrued Earnings** (escrowed pending session completion) and **Available Earnings** (eligible for payout batching).

---

### 3.3 Group F: Administration, Vetting & Moderation Alignment (`wave1_group_f`)

1. **Authorization Lifecycle & Synchronization**:
   - Practitioners apply through `ProfessionalApplication`.
   - Credentials verified by `credential_verifier` via statutory boards (KMPDC, KCPA, KPA) and logged in `credential_verifications`.
   - `ProfessionalAuthorization` is issued with an explicit expiration window (`expires_at <= MIN(credential.expiry_date)`).
2. **Decoupled Credential Suspension Protocol**:
   - If authorization is suspended or revoked due to an ethics complaint (`SafeguardingCase`, `Complaint`) or annual license lapse:
     - `professional_authorizations.authorization_status` becomes `'suspended'` or `'expired'`.
     - `professional_profiles.is_published` is immediately set to `False`.
     - The practitioner is instantly evicted from public search results and directory discovery.
     - New bookings are blocked in Group D.
     - **`users.account_status` remains strictly `'active'`**, safeguarding the individual's right to access enrolled courses or personal therapy appointments.

---

### 3.4 Group D: Engagements, Availability & Bookings Alignment (`wave1_group_d`)

1. **Directory Discovery to Booking Flow**:
   - A client discovers a therapist via `GET /api/v1/professionals/search`.
   - Client views service offerings via `GET /api/v1/professionals/{id}/services`.
   - Client queries live candidate slots via Group D (`GET /api/v1/scheduling/availability/{profile_id}`).
   - Client places a 15-minute hold on a slot via `POST /api/v1/scheduling/reservations` (backed by `SlotReservation` and GiST exclusion constraint `ex_slot_reservations_no_overlap`).
   - Booking confirmed via `POST /api/v1/bookings`, creating `Booking` with immutable `price_snapshot`.
2. **Therapist-Client Boundary**:
   - Viewing the profile or querying services does **not** create a `ClientProfessionalRelationship`.
   - The relationship is created only when Group D's clinical trigger strategy executes (upon booking confirmation or post-payment fulfillment).

---

## 4. Comprehensive BE-WS04 Capability Mapping

### 4.1 Professional Profile Creation & Editing

Practitioners authorized to create and manage professional profiles must configure:

1. **Biographical Information**:
   - `professional_title`: Formal clinical title (e.g., "Consultant Clinical Psychologist", "Licensed Marriage & Family Therapist"). Max 128 chars.
   - `headline`: Concise tagline summarizing practice focus (e.g., "Specializing in Trauma Recovery, CBT & Executive Stress"). Max 255 chars.
   - `bio`: In-depth narrative detailing background, clinical approach, philosophy of care, and practice history.
2. **Languages Spoken**:
   - Primary: English (`en`), Swahili (`sw`).
   - Additional regional and international languages supported via ISO 639-1 language codes.
3. **Experience & Credentials Presentation**:
   - `years_of_experience`: Verified from `ProfessionalApplication.years_of_experience`.
   - Educational degrees and certifications: Displayed from verified `ProfessionalCredential` records (`credential_type IN ('degree', 'board_certification', 'license')` where `verification_status = 'verified'`).
4. **Practice Modalities & Clinical Frameworks**:
   - Modalities: Individual, Couples, Family, Group.
   - Delivery: Telehealth Virtual Video, In-Person Consultation, Hybrid.
   - Clinical orientations: Cognitive Behavioral Therapy (CBT), Psychodynamic Therapy, Mindfulness-Based Therapy, Dialectical Behavior Therapy (DBT), Trauma-Focused CBT.
5. **Practitioner Avatar / Photo Management**:
   - Storage Abstraction: Handled via `contracts.storage.provider.v1` (`public_resource`).
   - Permitted MIME types: `image/jpeg`, `image/png`, `image/webp`.
   - Maximum file size: 5 MB (`5_242_880 bytes`).
   - Client requests presigned upload URL $\to$ uploads directly to R2 $\to$ confirms upload to profile service $\to$ CDN URL published on profile.

---

### 4.2 Public Profile Visibility Rules

A practitioner profile is subject to a strict 3-factor conjunction rule before it can appear in public search results, directory listings, or be accessed via direct shareable links:

```mermaid
flowchart TD
    Req([Client Requests Public Profile / Discovery]) --> C1{1. Authorization Active & Valid?\nstatus == 'authorized' & expires_at > NOW}
    
    C1 -- No --> Deny([HTTP 404 / Excluded from Directory])
    C1 -- Yes --> C2{2. Profile Explicitly Published?\nis_published == True}
    
    C2 -- No --> Deny
    C2 -- Yes --> C3{3. At Least One Active Service?\nCOUNT active services >= 1}
    
    C3 -- No --> Deny
    C3 -- Yes --> Permit([Public Profile Rendered / Listed in Directory])
```

#### Visibility Invariants:
1. **Factor 1: Active Statutory Authorization**:
   - `ProfessionalAuthorization` must exist for `professional_profile_id`.
   - `authorization_status` must equal `'authorized'`.
   - `expires_at` must be strictly greater than `datetime.now(timezone.utc)`.
2. **Factor 2: Explicit Publication Setting**:
   - `ProfessionalProfile.is_published` must equal `True`.
   - Practitioner must have deliberately toggled publication on (or system published upon authorization approval).
3. **Factor 3: Active Bookable Service Threshold**:
   - There must exist at least one associated `ProfessionalService` record with `is_active = True`.
   - A profile with zero active services cannot accept client appointments and is therefore suppressed from directory discovery.

#### Automatic Unpublishing Triggers:
The system automatically executes `profile.is_published = False` upon any of the following events:
- **Authorization Expiration**: System cron or background worker detects `now() >= expires_at`.
- **Authorization Suspension**: Regulatory board notice or platform disciplinary action triggers `suspend_authorization`.
- **Authorization Revocation**: Permanent strike-off order triggers `revoke_authorization`.
- **Service Deactivation**: The practitioner deactivates or deletes their last remaining active service.

---

### 4.3 Specialties and Professional Categories Mapping

#### 1. Professional Categories (Statutory Board Alignment)
Defined in `professional_categories`, matching Kenyan mental health legislation:

| Category Code | Display Name | Statutory Regulatory Body | Governing Act / Authority |
|:---|:---|:---|:---|
| `counsellor` | Licensed Counsellor | Kenya Counsellors and Psychologists Association (KCPA) | Counsellors and Psychologists Act (No. 14 of 2014) |
| `counselling_psychologist`| Counselling Psychologist | KCPA / Kenya Psychological Association (KPA) | Counsellors and Psychologists Act (No. 14 of 2014) |
| `clinical_psychologist` | Clinical Psychologist | Kenya Psychological Association (KPA) / KMPDC | KPA Accreditation Framework / Cap 253 |
| `psychiatrist` | Consultant Psychiatrist | Kenya Medical Practitioners and Dentists Council (KMPDC)| Medical Practitioners and Dentists Act (Cap 253) |

#### 2. Clinical Specialties & Focus Areas Taxonomy
Since Phase 5 DB contains no `professional_specialties` table, the platform establishes a standardized application-tier taxonomy for directory filtering and profile tags:

- **Mood & Affective Disorders**: Depression, Bipolar Disorder, Mood Dysregulation.
- **Anxiety & Trauma**: Generalized Anxiety, Panic Disorder, PTSD, Complex Trauma, Phobias.
- **Relational & Marital**: Couples Therapy, Premarital Counselling, Family Systems, Divorce Adjustment.
- **Developmental & Youth**: Adolescent Mental Health, School Transitions, Emerging Adulthood (Ages 18–25).
- **Addiction & Behavioral Health**: Substance Use Disorders, Alcohol Recovery, Gambling, Digital Behavioral Addiction.
- **Grief, Loss & Life Transitions**: Bereavement, Chronic Illness Coping, Career Transitions, Burnout & Executive Stress.

---

### 4.4 Discovery and Search Requirements

The Discovery Engine powers client matching through multi-attribute filtering, keyword searching, and sorting:

#### Multi-Attribute Search Filter Parameters:
- `category`: Filter by `professional_categories.code` (e.g. `clinical_psychologist`).
- `specialty`: Filter by clinical focus tags (e.g. `trauma_ptsd`, `couples_therapy`).
- `language`: Filter by language code (e.g. `sw`, `en`).
- `min_price` & `max_price`: Filter by minimum and maximum session price across active services.
- `session_type`: Filter by service type (e.g. `individual_therapy`, `couples_therapy`).
- `session_format`: Filter by delivery format (`telehealth_online`, `in_person`, `hybrid`).
- `availability_window`: Filter by next available date (`today`, `this_week`, `next_week`) via Group D integration.
- `query`: Free-text search matching `headline`, `bio`, and `professional_title`.

#### Pagination and Sorting Constraints:
- Adheres strictly to Group A Contract 3: `PaginationParams(page=1, page_size=20)`. Maximum `page_size` capped at **100**.
- Supported Sort Keys (`sort_by`):
  - `relevance`: Text-match ranking (default for text searches).
  - `price_asc`: Lowest session price first.
  - `price_desc`: Highest session price first.
  - `experience_desc`: Highest `years_of_experience` first.
  - `created_at_desc`: Newest practitioners first.

---

### 4.5 Professional Service Catalogue

The service catalogue enables practitioners to define granular consultation packages:

#### Service Attributes & Validation Rules:
- `title`: Descriptive service name (e.g., "Initial Clinical Assessment", "Couples Therapy Consultation"). Max 255 chars.
- `description`: Scope of service, prerequisites, and session expectations.
- `service_type`: Standardized session discriminator:
  - `individual_therapy`: 1-on-1 virtual or in-person therapy.
  - `couples_therapy`: Multi-participant relationship session.
  - `consultation`: Initial clinical intake or second opinion.
  - `psychiatric_evaluation`: Medical psychiatric diagnostic consultation.
  - `group_session`: Multi-client therapeutic support session.
- `duration_minutes`: Enforced by check constraint `ck_pro_service_duration: duration_minutes > 0`. Permitted standard increments: **30, 50, 60, 90 minutes**.
- `price`: Enforced by check constraint `ck_pro_service_price: price >= 0`. Non-negative decimal.
- `currency`: Default `'KES'`, secondary `'USD'`.
- `is_active`: Boolean flag allowing temporary pausing of service without deletion.

---

### 4.6 Professional-Defined Pricing within Platform Policy

#### Commercial Parameters & Policy Boundaries:
1. **Pricing Freedom**: Professionals set their own rates per service and default hourly rate (`default_hourly_rate`), reflecting clinical expertise and specialization.
2. **Platform Boundaries**:
   - **Floor Price**:
     - Standard paid sessions: Recommended minimum floor of **KES 500.00** or **KES 1,000.00** to ensure commercial viability post-commission.
     - Pro-bono sessions: Explicitly allowed at **KES 0.00** (`ck_pro_service_price >= 0`).
   - **Ceiling Price**: Recommended platform cap of **KES 50,000.00** per session to mitigate accidental fat-finger errors or fraudulent pricing.
3. **Currency Invariant**: Session price and profile currency are currently anchored to `KES` (Kenyan Shillings) with provisions for `USD` for diaspora clients. Cross-currency bookings require explicit exchange rate settlement at payment initiation.
4. **Platform Commission Deduction Model (Group E Alignment)**:
   - For a session booked at price $P$:
     - If Therapist holds `basic_pro` / `standard_pro`: Commission = $P \times 10.00\%$.
     - If Therapist holds `premium_pro`: Commission = $P \times 7.00\%$.
     - Gateway fees: Absorbed by platform (recorded as `processing_fee = 0.00` on earning record).
     - Net Earning: $\text{Net} = P - \text{Commission}$.
   - For a pro-bono session ($P = 0.00$):
     - Commission = KES 0.00.
     - Net Earning = KES 0.00 (no `professional_earnings` record created).

---

### 4.7 Profile Publication Lifecycle & Visibility Controls

A professional profile traverses a 4-state publication lifecycle:

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Practitioner Registers & Creates Profile
    
    DRAFT --> PUBLISHED: Verification Approved & Published\n(Auth=Active, is_published=True, ActiveServices>=1)
    
    PUBLISHED --> HIDDEN: Practitioner Vacation / Pause\nor Last Service Deactivated
    HIDDEN --> PUBLISHED: Practitioner Resumes / Adds Active Service
    
    PUBLISHED --> DRAFT: Authorization Expired / Suspended\n(Auto-Unpublished)
    HIDDEN --> DRAFT: Authorization Expired / Suspended
    
    PUBLISHED --> ARCHIVED: Practitioner Account Deactivated / Revoked
    HIDDEN --> ARCHIVED: Practitioner Account Deactivated / Revoked
    DRAFT --> ARCHIVED: Practitioner Account Deactivated / Revoked
    
    ARCHIVED --> [*]
```

#### State Definitions & Transition Triggers:
1. **`DRAFT`** (`is_published = False`): Initial setup phase. Profile is editable by practitioner. Ineligible for public discovery.
2. **`PUBLISHED`** (`is_published = True`, `authorization_status = 'authorized'`, `active_services >= 1`): Live in public directory. Accepts bookings.
3. **`HIDDEN`** (`is_published = False`): Practitioner temporarily pauses new client acquisition (vacation, sabbatical) or has zero active services. Existing clients can view confirmed appointments.
4. **`ARCHIVED`** (`is_published = False`, account deactivated or authorization revoked): Permanent terminal offboarding state.

---

### 4.8 Shareable Professional Profile Links, Vanity Slugs & SEO

To enable direct marketing, social media sharing, and organic client acquisition:

1. **Deterministic Vanity URLs & Slugs**:
   - URL Pattern: `https://psychhub.ke/p/{slug}`
   - Slug Format: `{title}-{name}-{specialty}-{uuid_prefix}` (e.g. `dr-jane-doe-clinical-psychologist-4a1b2c`)
   - Fallback Direct Routing: `https://psychhub.ke/professionals/{profile_id}`
2. **SEO & Structured Metadata**:
   - Schema.org JSON-LD: `@type: "MedicalBusiness"` / `"Physician"` with `name`, `description`, `medicalSpecialty`, `currenciesAccepted: "KES"`.
   - OpenGraph Tags:
     - `og:title`: `Dr. Jane Doe | Licensed Clinical Psychologist on PsychHub`
     - `og:description`: Bio excerpt and core clinical specialties.
     - `og:image`: CDN URL of practitioner's verified avatar photo.
     - `og:url`: Canonical vanity profile URL.
3. **Deep Linking Protocol**:
   - Universal Web Links: `https://app.psychhub.ke/book/{profile_id}/{service_id}`
   - Mobile URI Scheme: `psychhub://professionals/{profile_id}`

---

### 4.9 Professional Dashboard Requirements

The dashboard acts as the operational mission control for practitioners:

1. **Verification Status Banner**:
   - Prominently displays current authorization status: `Pending Review`, `Authorized (Valid until YYYY-MM-DD)`, `Renewal Due (30 Days)`, `Suspended`, or `Expired`.
   - Actionable renewal prompt when `recheck_required_at <= NOW() + 30 days`.
2. **Onboarding Checklist**:
   - [x] Complete Bio & Biographical Profile
   - [x] Upload Practicing License & Credentials
   - [ ] Verification Review Approved (Awaiting Compliance Officer)
   - [ ] Create at least one Bookable Consultation Service
   - [ ] Publish Profile to Public Directory
3. **Key Operational Metrics**:
   - **Profile Views (30 Days)**: Aggregate client view count.
   - **Active Services**: Count of currently bookable service packages.
   - **Upcoming Sessions**: Next scheduled consultation time and client name (via Group D).
   - **Accrued Earnings**: Gross/net balance held in escrow (via Group E).
   - **Available for Payout**: Cleared earnings ($\ge 1,000.00\text{ KES}$ threshold indicator).
4. **Navigation Quick Links**:
   - Calendar & Schedule Management $\to$ Group D (`/dashboard/schedule`)
   - Client Engagements & Intake Review $\to$ Group D (`/dashboard/clients`)
   - Services & Pricing Editor $\to$ BE-WS04 (`/dashboard/services`)
   - Financial Ledger & Payout History $\to$ Group E (`/dashboard/earnings`)

---

## 5. Mandatory Boundaries & Anti-Scope Enforcement

In strict compliance with the Phase 6 Master Plan, the following boundaries are non-negotiable:

| # | Mandatory Boundary Rule | Technical & Operational Enforcement Mechanism | Invariant Check / Assertion |
|:---|:---|:---|:---|
| **B1** | **Profile viewing does NOT create a therapist-client relationship.** | Public profile view endpoints (`GET /api/v1/professionals/{id}`) perform read-only queries against `professional_profiles` and `professional_services`. No record is created in `client_professional_relationships`. | `SELECT COUNT(*) FROM client_professional_relationships` remains unchanged after profile viewing. |
| **B2** | **Programme purchase does NOT create a therapist-client relationship.** | Enrolment in psychoeducational courses inserts rows into `enrolments` and generates payment allocations in Group E. It never inserts into `client_professional_relationships`. Educational content delivery is strictly decoupled from individual clinical care. | `test_workflow_04_05_purchase_enrolment_progress.py` confirms zero relationship creation during course purchase. |
| **B3** | **Professional privileges cannot be exercised without active verified authorization.** | Endpoints for publishing profiles, creating bookable services, and receiving payouts are gated by dependency `RequireAuthorizedProfessional`. Asserts `professional_authorizations.authorization_status == 'authorized'` and `expires_at > now()`. | HTTP 403 Forbidden returned with `ERR_UNAUTHORIZED_PROFESSIONAL` if authorization is missing, pending, expired, or suspended. |
| **B4** | **Decoupled User Identity vs Practice Authorization.** | Revoking or suspending professional practice authorization toggles `profile.is_published = False` and updates `authorization_status = 'suspended'`. `users.account_status` remains strictly `'active'`. | `assert user.account_status == "active"` passes even when authorization is expired/suspended (`test_workflow_02_professional_verification.py:215`). |
| **B5** | **Zero duplicate Phase 5 database models.** | BE-WS04 directly imports models from `psychhub_db.models.professionals`. No parallel tables or duplicate ORMs are introduced. | Alembic migration check: Zero new migration revisions during Wave 1. |
| **B6** | **Zero repository code modifications during Wave 1.** | Wave 1 is strictly restricted to authoring implementation-ready specifications in Markdown. | Repository files in `backend/app/` and `database/` remain completely untouched. |
| **B7** | **No guardian accounts or guardian dashboards.** | Zero guardian-management modules or sub-accounts exist in identity or profile domains. | Identity model retains single central `User` entity. |
| **B8** | **No invented regulatory approvals.** | Verification references statutory Kenyan boards exclusively: KMPDC, KCPA, KPA. | Regulatory codes in `professional_categories` match statutory acts. |

---

## 6. Formal Specification Tables

### 6.1 Features Discovered Table

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Profile Management | Create Professional Profile | Practitioner initializes professional profile record linking to central user account. | `user_id`, `professional_title`, `headline`, `bio`, `default_hourly_rate`, `currency` | Created `ProfessionalProfile` (ID, status, timestamps) | `400 Bad Request` if duplicate profile exists for user (`uq_user_id`); `422 Validation Error` if rate negative. | `psychhub_db.models.professionals.ProfessionalProfile` |
| 2 | Profile Management | Update Profile Details | Practitioner modifies title, headline, bio, consultation duration, and default rates. | `professional_title`, `headline`, `bio`, `consultation_duration_minutes`, `default_hourly_rate` | Updated `ProfessionalProfileDTO` | `403 Forbidden` if requester is not profile owner; `404 Not Found` if profile does not exist. | `psychhub_db.models.professionals.ProfessionalProfile` |
| 3 | Profile Media | Presigned Avatar Upload Negotiation | Obtains presigned PUT URL for practitioner photo upload directly to Cloudflare R2. | `file_name`, `content_type`, `file_size_bytes`, `sha256_checksum` | `storage_ref`, `upload_url`, `required_headers`, `expires_at` | `422` if MIME not in (`image/jpeg`, `image/png`, `image/webp`) or size > 5 MB. | `contracts.storage.provider.v1` (Group A Contract 4) |
| 4 | Profile Visibility | Public Visibility Enforcement | Enforces that profile is returned in public queries only when 3-factor conjunction holds. | `profile_id` | Public profile payload or 404 | Returns `404 Not Found` if authorization != 'authorized', `is_published` == False, or active services == 0. | `docs/specifications/wave1_group_f/04_...Workflows.md` & Phase 5 schema |
| 5 | Profile Publishing | Publish Profile Toggle | Practitioner transitions profile from DRAFT to PUBLISHED directory status. | `profile_id`, `publish_action=True` | Profile updated (`is_published=True`) | `400 Bad Request` if authorization not active or active services count == 0. | `psychhub_db.models.professionals.ProfessionalProfile.is_published` |
| 6 | Profile Publishing | Hide / Unpublish Profile | Practitioner temporarily hides profile from directory search results. | `profile_id`, `publish_action=False` | Profile updated (`is_published=False`) | `403 Forbidden` if requester is not profile owner. Existing confirmed bookings remain valid. | `psychhub_db.models.professionals.ProfessionalProfile.is_published` |
| 7 | Profile Publishing | Automatic Credential Suspension Unpublish | System automatically unpublishes profile upon license expiry, suspension, or revocation. | Domain Event `professional.authorization.suspended` or `expired` | `is_published=False`, booking intake disabled | Profile unpublished; user account status untouched (`active`). | `test_workflow_02_professional_verification.py:208-215` |
| 8 | Service Catalogue | Create Professional Service | Practitioner creates a discrete bookable service package. | `title`, `description`, `service_type`, `duration_minutes`, `price`, `currency` | Created `ProfessionalService` entity | `400` if `duration_minutes <= 0` (`ck_pro_service_duration`) or `price < 0` (`ck_pro_service_price`). | `psychhub_db.models.professionals.ProfessionalService` |
| 9 | Service Catalogue | Update Professional Service | Practitioner modifies price, description, duration, or active status of service. | `service_id`, `title`, `description`, `price`, `duration_minutes`, `is_active` | Updated `ProfessionalServiceDTO` | `403` if not owner; does not retroactively mutate existing booking price snapshots. | `psychhub_db.models.professionals.ProfessionalService` |
| 10 | Service Catalogue | Deactivate Service | Toggles service `is_active=False` to pause booking without deleting history. | `service_id`, `is_active=False` | Service updated | If last active service deactivated, profile automatically hides from public discovery. | `psychhub_db.models.professionals.ProfessionalService.is_active` |
| 11 | Pricing & Policy | Free Consultation Policy | Enables pro-bono or zero-cost initial consultations ($0.00). | `price=0.00`, `service_type='consultation'` | Created service with price 0.00 | Bypasses Group E commission calculation ($G=0, C=0, Net=0$). Max 1 free per client. | `docs/specifications/phase6/group_e/commission_calculation_specification.md §6.1` |
| 12 | Pricing & Policy | Price Snapshotting at Booking | Freezes service price and currency at time of booking creation. | `service_id`, `slot_reservation_id` | `Booking.price_snapshot`, `currency_snapshot` | Price changes to `ProfessionalService` do not alter existing booking records. | `psychhub_db.models.bookings.Booking` & `test_workflow_06_07...:168-175` |
| 13 | Discovery & Search | Multi-Filter Directory Search | Clients query authorized practitioners by category, specialty, language, price, and format. | `category`, `specialty`, `language`, `min_price`, `max_price`, `session_format`, `page`, `page_size` | `PaginatedResponse[ProfessionalDirectoryItemDTO]` | Returns empty list if no matches; capped at `page_size=100`. | RFC 7807 Group A Contract 3 & WS04 Requirements |
| 14 | Discovery & Search | Directory Sorting | Sorts discovery results by price, experience, relevance, or newest practitioners. | `sort_by` (`price_asc`, `price_desc`, `experience_desc`, `relevance`) | Sorted paginated list | `422 Unprocessable Entity` on invalid sort key. | `SortParams` Group A Contract 3 |
| 15 | Shareable Links | Vanity Slug Profile Route | Client accesses public profile via SEO-friendly slug. | `slug` (e.g. `dr-jane-doe-clinical-psychologist-4a1b2c`) | Public profile payload with SEO metadata | `404 Not Found` if slug does not resolve or profile fails visibility criteria. | BE-WS04 Requirement R3 |
| 16 | Shareable Links | Deep Link Resolver | Resolves native mobile or web deep links directly to booking flow. | `profile_id`, `service_id` | Resolved booking intake URI | `404 Not Found` if service or profile is inactive. | BE-WS04 Requirement R3 |
| 17 | Dashboard | Verification Status Banner | Renders real-time statutory credential status and renewal prompts to practitioner. | `profile_id` (authenticated) | Status payload (`authorized_status`, `expires_at`, `days_to_expiry`, `banner_level`) | `403 Forbidden` if accessed by non-owner. | BE-WS04 Dashboard Requirement |
| 18 | Dashboard | Overview Metrics & Checklist | Computes onboarding progress, profile view analytics, active service count, and earnings summary. | `profile_id` (authenticated) | Dashboard summary metrics DTO | Aggregates data from WS04, Group D (bookings), and Group E (earnings). | BE-WS04 Dashboard Requirement |

---

### 6.2 Edge Cases & Observed Behavior Table

| # | Feature | Input / Scenario | Observed / Specified Behavior |
|---|---------|------------------|-------------------------------|
| 1 | Profile Visibility | Profile has `is_published=True` and active services, but `ProfessionalAuthorization.expires_at` is yesterday. | **Hidden**: Profile is automatically excluded from public discovery queries; direct vanity URL returns HTTP 404. Status marked as `expired`. |
| 2 | Profile Visibility | Profile has active authorization and `is_published=True`, but all attached services have `is_active=False`. | **Hidden**: Profile fails Factor 3 of visibility conjunction. Directory search excludes practitioner to prevent booking dead-ends. |
| 3 | Profile Visibility | Client requests `GET /api/v1/professionals/{id}` for an unpublished practitioner (`is_published=False`). | **HTTP 404 Not Found**: System returns canonical RFC 7807 error without revealing that the profile exists in draft mode. |
| 4 | Service Pricing | Practitioner attempts to set `price = -500.00` on a service. | **Rejected**: PostgreSQL check constraint `ck_pro_service_price: price >= 0` rejects transaction with `IntegrityError`. Pydantic validator returns HTTP 422. |
| 5 | Service Duration | Practitioner attempts to configure `duration_minutes = 0` or negative. | **Rejected**: Check constraint `ck_pro_service_duration: duration_minutes > 0` fails. Validated to standard increments (30, 50, 60, 90). |
| 6 | Free Consultations | Client attempts to book multiple free KES 0.00 consultations with the same therapist. | **Rate-Limited / Blocked**: Anti-abuse policy allows only 1 introductory free session per client-practitioner pair. Subsequent attempts require paid service. |
| 7 | Booking Price Mutation | Practitioner increases `Individual Therapy` price from KES 4,500 to KES 6,000 while client holds confirmed booking. | **Immutable Snapshot**: `Booking.price_snapshot` retains KES 4,500.00. Client is charged original rate; therapist earnings calculated from 4,500.00. |
| 8 | Credential Suspension | Practitioner authorization suspended due to a safeguarding case review. | **Decoupled Suspension**: Profile unpublished immediately; booking blocked. User account retains `account_status = 'active'` for enrolled learning courses. |
| 9 | Direct Profile Viewing | Client browses 50 practitioner profiles in the directory without booking. | **Zero Clinical Relationships**: `client_professional_relationships` table remains completely untouched. No therapist-client bond is created. |
| 10 | Course Purchase | Client purchases a psychoeducational course authored by a therapist on marketplace. | **Zero Clinical Relationships**: Course purchase creates `enrolments` and payment allocation; zero entries inserted into `client_professional_relationships`. |
| 11 | Direct Slug Routing | User accesses a vanity URL with a misspelled slug but valid UUID suffix. | **Canonical Redirect**: Application extracts UUID suffix, loads profile, and issues HTTP 301 permanent redirect to correct canonical vanity URL. |
| 12 | Search Pagination | Client requests `GET /api/v1/professionals/search?page=1&page_size=500`. | **Capped**: Group A Contract 3 clamps `page_size` to maximum `100` (`ge=1, le=100`) to prevent memory exhaustion and DoS attacks. |

---

## 7. REST API & Data Transfer Object (DTO) Catalogue

All endpoints strictly follow RESTful standards, OpenAPI 3.1, and Group A Contract 3 response envelopes (`StandardResponse[T]`, `PaginatedResponse[T]`, `ErrorResponse`).

### 7.1 Public Discovery Endpoints (Read-Only)

#### 1. `GET /api/v1/professionals/search`
- **Description**: Search and filter public directory of verified practitioners.
- **Security**: Public / Optional Bearer JWT.
- **Query Parameters**:
  - `category` (Optional[str]): e.g. `counsellor`, `clinical_psychologist`
  - `specialty` (Optional[str]): e.g. `trauma_ptsd`, `couples_therapy`
  - `language` (Optional[str]): e.g. `sw`, `en`
  - `min_price` (Optional[Decimal]): Minimum session price
  - `max_price` (Optional[Decimal]): Maximum session price
  - `session_type` (Optional[str]): `individual_therapy`, `couples_therapy`, etc.
  - `session_format` (Optional[str]): `telehealth_online`, `in_person`, `hybrid`
  - `query` (Optional[str]): Text search against bio/headline
  - `sort_by` (str, default "relevance"): `relevance`, `price_asc`, `price_desc`, `experience_desc`
  - `page` (int, default 1), `page_size` (int, default 20, max 100)
- **Response (200 OK)**:
```json
{
  "meta": {
    "status_code": 200,
    "timestamp": "2026-11-10T16:15:00Z",
    "correlation_id": "4a1b2c3d-e5f6-7a8b-9c0d-1e2f3a4b5c6d"
  },
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 42,
    "total_pages": 3,
    "has_next": true,
    "has_prev": false
  },
  "items": [
    {
      "id": "e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51",
      "user_id": "a1b2c3d4-2222-4a2e-9c76-5d7d965e3b52",
      "slug": "dr-jane-doe-clinical-psychologist-e4b2a1c0",
      "professional_title": "Consultant Clinical Psychologist",
      "headline": "Specialist in Adult Trauma, CBT & Executive Stress",
      "avatar_url": "https://cdn.psychhub.ke/avatars/a1b2c3d4-2222-4a2e-9c76-5d7d965e3b52.jpg",
      "years_of_experience": 10,
      "category": {
        "code": "clinical_psychologist",
        "name": "Clinical Psychologist",
        "regulatory_body": "Kenya Psychological Association (KPA)"
      },
      "specialties": ["trauma_ptsd", "depression", "burnout_stress"],
      "languages": ["en", "sw"],
      "default_hourly_rate": 4500.00,
      "currency": "KES",
      "min_service_price": 4000.00,
      "next_available_slot": "2026-11-11T10:00:00Z"
    }
  ]
}
```

---

#### 2. `GET /api/v1/professionals/{id}`
- **Description**: Fetch detailed public practitioner profile by UUID or vanity slug.
- **Security**: Public.
- **Response (200 OK)**: Returns full profile DTO including bio, verified credentials, and active services list.
- **Error (404 Not Found)**: Returned if practitioner does not exist, is unpublished, or authorization is invalid.

---

#### 3. `GET /api/v1/professionals/{id}/services`
- **Description**: List all active services offered by a practitioner.
- **Security**: Public.
- **Response (200 OK)**:
```json
{
  "meta": { "status_code": 200, "timestamp": "2026-11-10T16:15:00Z", "correlation_id": "..." },
  "data": [
    {
      "id": "f5c3b2a1-3333-4a2e-9c76-5d7d965e3b53",
      "title": "Individual Psychotherapy Session",
      "description": "50-minute virtual cognitive behavioral therapy consultation.",
      "service_type": "individual_therapy",
      "duration_minutes": 50,
      "price": 4500.00,
      "currency": "KES",
      "is_active": true
    },
    {
      "id": "f5c3b2a1-4444-4a2e-9c76-5d7d965e3b54",
      "title": "Initial Clinical Consultation (Pro-Bono / Intro)",
      "description": "20-minute introductory chemistry call and clinical triage.",
      "service_type": "consultation",
      "duration_minutes": 30,
      "price": 0.00,
      "currency": "KES",
      "is_active": true
    }
  ]
}
```

---

### 7.2 Practitioner Self-Service Endpoints (Authenticated)

- **`POST /api/v1/professionals/profile`**: Create initial professional profile (`AuthenticatedPrincipal` required).
- **`PUT /api/v1/professionals/profile`**: Update biographical narrative, title, headline, and default rates.
- **`POST /api/v1/professionals/profile/avatar/presigned-upload`**: Negotiate R2 presigned upload URL for photo.
- **`POST /api/v1/professionals/profile/publish`**: Publish profile to directory (validates 3-factor conjunction).
- **`POST /api/v1/professionals/profile/unpublish`**: Hide profile from directory.
- **`POST /api/v1/professionals/services`**: Create a new service package.
- **`PUT /api/v1/professionals/services/{service_id}`**: Modify existing service package.
- **`DELETE /api/v1/professionals/services/{service_id}`**: Soft-delete / deactivate service.
- **`GET /api/v1/professionals/dashboard`**: Fetch overview metrics, verification banner, and onboarding checklist.

---

## 8. Domain Event Catalogue (Transactional Outbox)

In accordance with Phase 4 architecture and Group A Contract 6, state changes emit events via `outbox_events` following the **CloudEvents v1.0** specification:

| Event Type | Topic | Trigger Condition | Consuming Domains & Actions |
|:---|:---|:---|:---|
| `professional.profile.created` | `events.professionals.profile` | Practitioner initializes profile record. | Group F (Compliance tracking). |
| `professional.profile.published` | `events.professionals.directory` | Profile successfully published to public directory. | Search Indexer Worker (updates search cache), Group F. |
| `professional.profile.unpublished` | `events.professionals.directory` | Practitioner hides profile or system auto-unpublishes. | Search Indexer Worker (evicts from index), Group D. |
| `professional.service.created` | `events.professionals.services` | New service offering added to catalogue. | Search Indexer Worker, Group D (Scheduling catalogue). |
| `professional.service.updated` | `events.professionals.services` | Service pricing, duration, or active status modified. | Search Indexer Worker, Group D (Availability engine). |
| `professional.authorization.changed`| `events.professionals.authorization` | Credential verified, suspended, expired, or revoked. | BE-WS04 (Triggers auto-unpublish), Group D (Booking lock). |

---

## 9. Architectural Decisions & Recommendations for Group B Orchestrator

1. **Adopt Application-Tier Vanity Slugs**:
   - Because `ProfessionalProfile` lacks a `slug` column in Phase 5 DB, adopt the composite routing standard `/p/{slug-text}-{short_uuid}` where the router matches the UUID prefix directly to `professional_profiles.id`. This provides high-quality SEO and vanity branding without requiring schema migrations.
2. **Standardize the 3-Factor Visibility Conjunction as a Reusable Service Layer Guard**:
   - Implement `ProfileVisibilityService.assert_publicly_visible(profile, session)` as a centralized utility. This prevents security leaks where private draft profiles might accidentally be returned by direct ID endpoints.
3. **Decouple Storage References via Group A Contract 4**:
   - Enforce that photos and credential attachments are stored exclusively in Cloudflare R2, maintaining the invariant that zero binary data enters PostgreSQL.
4. **Enforce Pricing Floor & Commission Feasibility in Pydantic Validators**:
   - Provide clear client-side and API validation that prices cannot be negative, and paid services should meet platform minimum thresholds.

---

## 10. Document Sign-Off & Verification

This specification survey report provides an exhaustive, multi-layered architectural mapping of **BE-WS04 (Professional Profiles, Discovery & Services)**. All findings are derived directly from authoritative repository baselines and upstream group specifications, strictly respecting all Phase 6 Master Plan constraints.
