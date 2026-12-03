# BE-WS04: Professional Profiles, Discovery & Services — Detailed Engineering Specification

**Document Reference:** `PSYCHHUB-SPEC-BE-WS04-PROFILES-SERVICES-V1`  
**Phase:** Phase 6 Backend Engineering Programme — Wave 1 Specification  
**Workstream:** BE-WS04 (Professional Profiles, Discovery & Services)  
**Authoring Agents:** Agent B05 (Professional Profiles & Discovery) & Agent B06 (Services, Pricing & Publishing)  
**Parent Orchestrator:** `orchestrator_group_b` (`045cecde-0ec8-4044-8388-997141a4977e`)  
**Status:** Implementation-Ready Engineering Specification  
**Classification:** Confidential — Core Engineering Specification  
**Date / Timestamp:** 2026-11-10T16:20:00Z  

---

## 1. Executive Summary & Architectural Scope

Workstream **BE-WS04 (Professional Profiles, Discovery & Services)** constitutes the clinical storefront, directory search engine, and commercial catalogue of the PsychHub platform. It bridges the verified practitioner identity established in BE-WS02 and BE-WS03 with the teleconsultation scheduling and engagement workflows governed by Group D, and the financial settlement and commission calculation engines governed by Group E.

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                    PSYCHHUB MODULAR MONOLITH                                     │
├────────────────────────────────┬─────────────────────────────────┬───────────────────────────────┤
│    GROUP B: UPSTREAM IDENTITY  │    BE-WS04: PROFILES & SERVICES │    DOWNSTREAM CONSUMERS       │
│  - BE-WS02: Central User & RBAC│  - ProfessionalProfile Store    │  - Group D: Slot Booking      │
│  - BE-WS03: Vetting & Licensing│  - 3-Factor Visibility Engine   │  - Group D: Clinical Intake   │
│  - ProfessionalAuthorization   │  - Directory Discovery & Search │  - Group E: Commission Calc   │
│                                │  - Service & Pricing Catalogue  │  - Group E: Earnings Ledger   │
│                                │  - Shareable Vanity Routing     │  - Group F: Audit & Moderation│
│                                │  - Practitioner Dashboard Hub   │                               │
└────────────────────────────────┴─────────────────────────────────┴───────────────────────────────┘
```

### Core Architectural Invariants
1. **The 3-Factor Visibility Conjunction:** A practitioner profile is **ONLY** publicly visible and discoverable when:
   $$\text{Visible} \iff (\text{authorization\_status} = \text{'authorized'} \land \text{expires\_at} > \text{NOW}()) \land (\text{is\_published} = \text{True}) \land (\text{COUNT}(\text{active\_services}) \ge 1)$$
   Failure of any single predicate unconditionally excludes the practitioner from the public directory, search results, and vanity URLs.
2. **Strict Clinical Boundary Isolation:** Browsing a professional profile, viewing services, or purchasing a marketplace psychoeducational course **NEVER** creates a `ClientProfessionalRelationship`. Clinical relationships are exclusively established through Group D upon formal booking confirmation and clinical intake consent.
3. **Decoupled Identity vs Practice Authorization:** Suspending, restricting, or expiring a professional's practice authorization immediately hides their profile and freezes booking calendars, but leaves `User.account_status = 'active'`, allowing the individual to continue using PsychHub as a learner or therapy client.
4. **Immutable Booking Price Snapshotting:** When a booking is created in Group D, the referenced `ProfessionalService.price` and `currency` are permanently frozen into `Booking.price_snapshot`. Subsequent price updates by the practitioner do not mutate historical or active bookings.
5. **Wave 1 Zero-Migration Compliance:** All application-tier capabilities—including clinical specialties, vanity URL routing (`/p/{slug}-{short_uuid}`), and practice modalities—are modeled cleanly through Pydantic DTOs, service layer metadata, and storage abstractions without modifying Phase 5 database models or executing Alembic migrations.

---

## 2. Phase 5 Database Entity Mapping & Relationships

BE-WS04 builds directly upon the authoritative Phase 5 models located in `psychhub_db.models.professionals`. No new database tables or column migrations are introduced during Wave 1.

```mermaid
erDiagram
    users ||--o| professional_profiles : "1:1 user_id"
    professional_categories ||--o{ professional_applications : "1:N category_id"
    professional_profiles ||--o{ professional_services : "1:N professional_profile_id"
    professional_profiles ||--o| professional_authorizations : "1:1 professional_profile_id"
    professional_profiles ||--o{ professional_credentials : "1:N professional_profile_id"

    professional_profiles {
        uuid id PK
        uuid user_id FK "Unique"
        string professional_title "128 chars"
        string headline "255 chars, Nullable"
        text bio
        int consultation_duration_minutes "Default 60"
        numeric default_hourly_rate "12,2"
        string currency "3 chars, Default KES"
        boolean is_published "Default False"
        timestamptz created_at
        timestamptz updated_at
    }

    professional_services {
        uuid id PK
        uuid professional_profile_id FK
        string title "255 chars"
        text description
        string service_type "32 chars"
        int duration_minutes "ck > 0"
        numeric price "12,2, ck >= 0"
        string currency "3 chars, Default KES"
        boolean is_active "Default True"
        timestamptz created_at
        timestamptz updated_at
    }

    professional_categories {
        uuid id PK
        string code "64 chars, Unique"
        string name "128 chars"
        text description
        boolean requires_licensing "Default True"
        string regulatory_body "255 chars, Nullable"
        boolean is_active "Default True"
        timestamptz created_at
    }

    professional_authorizations {
        uuid id PK
        uuid professional_profile_id FK "Unique"
        string authorization_status "32 chars"
        uuid authorized_by_user_id FK
        timestamptz authorized_at
        timestamptz expires_at
        text restrictions "Nullable"
        timestamptz created_at
        timestamptz updated_at
    }
```

### Table Specifications & Constraints:
- **`professional_profiles`**: Root clinical entity anchored 1:1 to `users.id` via unique constraint. `is_published` defaults strictly to `False`.
- **`professional_services`**: Discrete session offerings. Protected by database check constraints:
  - `ck_pro_service_duration`: `duration_minutes > 0`
  - `ck_pro_service_price`: `price >= 0`
- **`professional_authorizations`**: Platform legal authority to practice. Managed by BE-WS03; evaluated by BE-WS04 visibility engines. Statuses: `pending`, `authorized`, `restricted`, `suspended`, `expired`, `revoked`.

---

## 3. Professional Profile Creation, Biographical Modeling & Media Architecture

### 3.1 Biographical & Clinical Modeling
A practitioner initializes and maintains their profile through authenticated self-service endpoints:
1. **Clinical Title (`professional_title`)**: Formal statutory title (e.g., "Consultant Clinical Psychologist", "Licensed Marriage & Family Therapist"). Max 128 characters.
2. **Professional Headline (`headline`)**: High-impact clinical focus statement (e.g., "Adult Trauma, Cognitive Behavioral Therapy & Executive Burnout Specialist"). Max 255 characters.
3. **Clinical Narrative Bio (`bio`)**: Comprehensive statement covering clinical training, theoretical orientation, philosophy of care, and therapeutic expectations. Minimum 50 characters, maximum 5,000 characters.
4. **Languages Spoken (`languages`)**: Array of ISO 639-1 language codes (e.g., `["en", "sw"]`). Defaults to user locale (`UserProfile.locale`). Supported application-tier list includes:
   - `en` (English)
   - `sw` (Swahili)
   - `ki` (Kikuyu)
   - `luo` (Dholuo)
   - `kam` (Kamba)
   - `fr` (French)
5. **Years of Clinical Experience**: Dynamically queried and displayed from the practitioner's verified `ProfessionalApplication.years_of_experience`.
6. **Default Rates & Baseline Duration**:
   - `default_hourly_rate`: Standard reference rate in KES (Numeric 12,2). Must satisfy category pricing boundaries.
   - `consultation_duration_minutes`: Default session duration increment (default 60 minutes).

### 3.2 Media Architecture & Practitioner Avatar Photos
In accordance with Group A Storage Abstraction (`contracts.storage.provider.v1`):
1. **Zero-Binary Invariant:** Binary image files are **NEVER** received or stored by the backend application or PostgreSQL.
2. **Storage Classification:** Practitioner avatars are designated as `StorageClassificationEnum.PUBLIC_RESOURCE`.
3. **Presigned Upload Flow**:
   - Practitioner initiates avatar upload via `POST /api/v1/professionals/me/profile/avatar/presigned-upload`.
   - Backend validates requested MIME type (`image/jpeg`, `image/png`, `image/webp`) and size ($\le 5\text{ MB} = 5,242,880\text{ bytes}$).
   - Backend calls Group A `IStorageProvider.generate_presigned_put_url()` targeting Cloudflare R2 bucket (`psychhub-public-media`).
   - Object Key Format: `avatars/{user_id}/{sha256_prefix}.{ext}`.
   - Returns presigned PUT URL with 15-minute TTL.
   - Client uploads binary directly to Cloudflare R2 with `Content-Type` and SHA-256 integrity headers.
   - Client confirms upload via `POST /api/v1/professionals/me/profile/avatar/confirm`.
   - Profile DTOs construct the public CDN URL: `https://cdn.psychhub.ke/avatars/{user_id}/{sha256_prefix}.{ext}`.

---

## 4. The 3-Factor Public Profile Visibility Conjunction

The platform enforces strict clinical and statutory safety: an unverified practitioner or an authorized practitioner with no bookable services must never appear in public search directories or accept client inquiries.

### 4.1 Formal Visibility Conjunction
A profile is discoverable in the public directory and accessible via public endpoints if and only if:

$$\text{PubliclyVisible}(P) \iff \mathcal{F}_1(P) \land \mathcal{F}_2(P) \land \mathcal{F}_3(P)$$

Where:
- **Factor 1 ($\mathcal{F}_1$) — Active Statutory Authorization:**
  $$\mathcal{F}_1(P) \equiv (\exists A \in \text{authorizations} : A.\text{profile\_id} = P.\text{id} \land A.\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land A.\text{expires\_at} > \text{NOW}())$$
- **Factor 2 ($\mathcal{F}_2$) — Explicit Directory Publication:**
  $$\mathcal{F}_2(P) \equiv (P.\text{is\_published} = \text{True})$$
- **Factor 3 ($\mathcal{F}_3$) — Active Service Catalogue Offering:**
  $$\mathcal{F}_3(P) \equiv (\exists S \in \text{services} : S.\text{profile\_id} = P.\text{id} \land S.\text{is\_active} = \text{True})$$

```mermaid
flowchart TD
    Req([Inbound Public Directory Search / Profile GET]) --> Q1{Factor 1: Statutory Authorization\nstatus in ('authorized', 'restricted')\nAND expires_at > NOW?}
    
    Q1 -- Fails --> Deny[Exclude from Search / Return HTTP 404]
    Q1 -- Passes --> Q2{Factor 2: Publication Status\nis_published == True?}
    
    Q2 -- Fails --> Deny
    Q2 -- Passes --> Q3{Factor 3: Active Service Count\nCOUNT(active_services) >= 1?}
    
    Q3 -- Fails --> Deny
    Q3 -- Passes --> Grant([Include in Directory / Return Public Profile DTO])
```

### 4.2 Automated Unpublishing Triggers & Synchronization
The system triggers immediate, automated unpublishing (`is_published = False`) upon:
1. **Authorization Expiry:** Scheduled hourly background sweeper detects `now() >= expires_at`. Updates `authorization_status = 'expired'` and sets `is_published = False`.
2. **Administrative Suspension / Revocation:** Disciplinary action in BE-WS03 transitions authorization to `suspended` or `revoked`. Instantly forces `is_published = False`.
3. **Service Deactivation:** If a practitioner deactivates or deletes their last active service, an application hook automatically sets `is_published = False` and dispatches `professional.profile.unpublished`.
4. **Decoupled Identity Invariant:** All automated unpublishing actions leave `users.account_status = 'active'`.

---

## 5. Specialties Taxonomy and Professional Categories Mapping

### 5.1 Professional Categories (Statutory Kenyan Framework)
Managed via `professional_categories`, matching Kenyan mental health legislation:

| Category Code | Display Name | Statutory Regulatory Body | Governing Act / Authority | Licensing Required |
|:---|:---|:---|:---|:---|
| `counsellor` | Licensed Counsellor | Kenya Counsellors and Psychologists Association (KCPA) | Counsellors and Psychologists Act (No. 14 of 2014) | Yes |
| `counselling_psychologist` | Counselling Psychologist | KCPA / Kenya Psychological Association (KPA) | Counsellors and Psychologists Act (No. 14 of 2014) | Yes |
| `clinical_psychologist` | Clinical Psychologist | Kenya Psychological Association (KPA) / KMPDC | KPA Accreditation Framework / Cap 253 | Yes |
| `psychiatrist` | Consultant Psychiatrist | Kenya Medical Practitioners and Dentists Council (KMPDC) | Medical Practitioners and Dentists Act (Cap 253) | Yes |
| `mft` | Marriage & Family Therapist | KCPA / KPA Family Therapy Division | Counsellors and Psychologists Act (No. 14 of 2014) | Yes |
| `wellness_coach` | Certified Wellness Coach | International Coaching Federation (ICF) / Local Alliance | Non-statutory coaching framework | No |

### 5.2 Application-Tier Specialties Taxonomy (`SpecialtyEnum`)
To support rich multi-specialty tagging without mutating the Phase 5 schema, the application service tier defines the authoritative `SpecialtyEnum`:

```python
class SpecialtyEnum(str, Enum):
    # Mood & Affective Disorders
    DEPRESSION = "depression"
    BIPOLAR_DISORDER = "bipolar_disorder"
    MOOD_REGULATION = "mood_regulation"
    
    # Anxiety & Trauma
    ANXIETY_GENERALIZED = "anxiety_generalized"
    PANIC_DISORDER = "panic_disorder"
    TRAUMA_PTSD = "trauma_ptsd"
    COMPLEX_TRAUMA = "complex_trauma"
    OCD = "ocd"
    
    # Relationship & Systems
    COUPLES_THERAPY = "couples_therapy"
    MARRIAGE_COUNSELLING = "marriage_counselling"
    FAMILY_SYSTEMS = "family_systems"
    DIVORCE_SEPARATION = "divorce_separation"
    
    # Youth & Life Stages
    ADOLESCENT_HEALTH = "adolescent_health"
    YOUNG_ADULT_TRANSITIONS = "young_adult_transitions"
    GERIATRIC_MENTAL_HEALTH = "geriatric_mental_health"
    
    # Behavioral Health & Addictions
    SUBSTANCE_ADDICTION = "substance_addiction"
    ALCOHOL_RECOVERY = "alcohol_recovery"
    BEHAVIORAL_ADDICTION = "behavioral_addiction"
    EATING_DISORDERS = "eating_disorders"
    
    # Life Stress, Grief & Wellbeing
    GRIEF_BEREAVEMENT = "grief_bereavement"
    CAREER_BURNOUT = "career_burnout"
    EXECUTIVE_STRESS = "executive_stress"
    CHRONIC_ILLNESS_COPING = "chronic_illness_coping"
```

### 5.3 Storage & Query Resolution
Specialties are stored as JSON-serialized lists in the profile service metadata layer. The discovery engine indexes these tags in the application search cache (Redis) and PostgreSQL `profile.bio` structured header blocks, enabling rapid filtering without database schema migrations.

---

## 6. Discovery Engine & Multi-Facet Search Architecture

The discovery engine powers client matching through multi-attribute filtering, deterministic sorting, and cursor-based pagination.

### 6.1 Multi-Facet Search Filter Parameters

| Parameter | Type | Required | Description | Validation / Constraints |
|:---|:---|:---|:---|:---|
| `category` | `str` | Optional | Filter by statutory category code | Must exist in `professional_categories.code` |
| `specialty` | `List[str]` | Optional | Filter by clinical specialty tags | Must be valid `SpecialtyEnum` values |
| `language` | `str` | Optional | Filter by practitioner language | ISO 639-1 code (e.g., `en`, `sw`) |
| `min_price` | `Decimal` | Optional | Minimum session price across services | $\ge 0.00$ KES |
| `max_price` | `Decimal` | Optional | Maximum session price across services | $\le 50,000.00$ KES; $\ge \text{min\_price}$ |
| `session_type` | `str` | Optional | Filter by service type offered | `individual_therapy`, `couples_therapy`, etc. |
| `session_format` | `str` | Optional | Delivery modality | `telehealth_online`, `in_person`, `hybrid` |
| `gender` | `str` | Optional | Preferred practitioner gender | `female`, `male`, `no_preference` |
| `availability_window` | `str` | Optional | Next candidate slot window | `today`, `next_48_hours`, `this_week` |
| `query` | `str` | Optional | Free-text keyword search | Trigram match against `headline`, `bio`, `title` |

### 6.2 Deterministic Sorting Algorithms
Search queries support deterministic ranking:
- `relevance`: Text-search ranking score combined with profile completion score (default when `query` is present).
- `price_asc`: Lowest minimum active service price first.
- `price_desc`: Highest minimum active service price first.
- `experience_desc`: Highest verified `years_of_experience` first.
- `created_at_desc`: Newest verified practitioners first.

### 6.3 Pagination Protocol
In adherence to Group A Contract 3:
- Default `page = 1`, default `page_size = 20`.
- Hard ceiling: `page_size` is strictly capped at **100** (`ge=1, le=100`).
- Responses wrapped in standard `PaginatedResponse[ProfessionalDirectoryItemDTO]` containing total items, total pages, current page, and navigation flags.

---

## 7. Professional Service Catalogue

The service catalogue enables practitioners to define discrete, bookable consultation packages.

```mermaid
classDiagram
    class ProfessionalProfile {
        +UUID id
        +UUID user_id
        +String professional_title
        +Decimal default_hourly_rate
        +String currency
        +Boolean is_published
    }

    class ProfessionalService {
        +UUID id
        +UUID professional_profile_id
        +String title
        +String description
        +ServiceTypeEnum service_type
        +Int duration_minutes
        +Decimal price
        +String currency
        +Boolean is_active
        +validate_duration()
        +validate_price()
    }

    class ServiceTypeEnum {
        <<enumeration>>
        INDIVIDUAL_THERAPY
        COUPLES_THERAPY
        CONSULTATION
        PSYCHIATRIC_EVALUATION
        GROUP_SESSION
    }

    ProfessionalProfile "1" *-- "1..*" ProfessionalService : offers
    ProfessionalService --> ServiceTypeEnum : classified by
```

### 7.1 Service Types & Standard Durations
Services are classified into standardized clinical types:
1. **`individual_therapy`**: Standard 1-on-1 virtual or in-person psychotherapy. Durations: **50 or 60 minutes**.
2. **`couples_therapy`**: Multi-client relational therapy. Durations: **60 or 90 minutes**.
3. **`consultation`**: Introductory chemistry call, triage, or clinical second opinion. Durations: **30 or 50 minutes**.
4. **`psychiatric_evaluation`**: Comprehensive diagnostic and pharmacotherapy assessment. Durations: **60 or 90 minutes**.
5. **`group_session`**: Multi-client therapeutic support workshop. Durations: **60 or 90 minutes**.

**Duration Constraint Enforcement:** Permitted increments are restricted by application validation to **`{30, 50, 60, 90}` minutes**, satisfying the database constraint `ck_pro_service_duration: duration_minutes > 0`.

---

## 8. Professional-Defined Pricing within Platform Policy

### 8.1 Pricing Freedom & Platform Guardrails
Practitioners define their own rates subject to platform sanity boundaries:
- **Floor Price Guardrail:**
  - Paid clinical services must be configured at $\ge \text{KES } 500.00$ to maintain financial viability.
  - Exception: Pro-bono / introductory consultations may be configured at exactly **KES 0.00**.
- **Ceiling Price Guardrail:** Platform-wide upper bound of **KES 50,000.00** per session to protect against accidental entry errors.
- **Currency Standard:** All services default to **`KES`** (Kenyan Shillings, ISO 4217). Diaspora USD pricing is converted at payment checkout using real-time gateway exchange rates.

### 8.2 Pro-Bono ($0.00) Sessions & Anti-Abuse Controls
- Services configured with `price = Decimal("0.00")` satisfy `ck_pro_service_price: price >= 0`.
- **Financial Rule (Group E Alignment):** Pro-bono sessions bypass platform commission deduction ($G = 0, C = 0, \text{Net} = 0$). No row is inserted into `professional_earnings`.
- **Abuse Defense:** Clients are strictly limited to **one (1) free introductory consultation per practitioner**. Subsequent bookings with that practitioner require a paid service.

### 8.3 Platform Commission Integration (Group E Alignment)
Platform commission is deducted based on the practitioner's platform subscription tier:
- **Standard Tier (`standard_pro`):** Platform commission is **10.00%** of gross booking price.
- **Premium Tier (`premium_pro`):** Platform commission is **7.00%** of gross booking price.
- **Net Earning Formula:**
  $$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$
  Enforced by PostgreSQL CheckConstraint `ck_earnings_net_calc` in Group E.

### 8.4 Immutable Booking Price Snapshotting
When a client books a service in Group D:
1. Group D reads `ProfessionalService.price` and `ProfessionalService.currency`.
2. Group D writes `Booking.price_snapshot = service.price` and `Booking.currency_snapshot = service.currency`.
3. If the practitioner later edits the price of `ProfessionalService`, the confirmed booking is unaffected.

---

## 9. Profile Publication Lifecycle & Visibility Controls

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Practitioner Profile Created

    DRAFT --> PUBLISHED : publish() [Auth Active, is_published=True, Services >= 1]
    
    PUBLISHED --> HIDDEN : unpublish() [Practitioner Vacation / Pause]
    HIDDEN --> PUBLISHED : publish() [Practitioner Resumes]

    PUBLISHED --> DRAFT : auto_unpublish() [License Expired / Suspended]
    HIDDEN --> DRAFT : auto_unpublish() [License Expired / Suspended]

    PUBLISHED --> ARCHIVED : archive() [Account Deactivated / License Revoked]
    HIDDEN --> ARCHIVED : archive() [Account Deactivated / License Revoked]
    DRAFT --> ARCHIVED : archive() [Account Deactivated / License Revoked]

    ARCHIVED --> [*]
```

### Lifecycle States:
- **`DRAFT`**: Profile is under construction. Editable by practitioner; invisible to public.
- **`PUBLISHED`**: Profile satisfies all 3 visibility factors. Searchable in public directory.
- **`HIDDEN`**: Practitioner temporarily pauses discovery (e.g., booked out, vacation). Existing confirmed appointments remain active.
- **`ARCHIVED`**: Practitioner offboarded, account deactivated, or license permanently revoked. Read-only historical status.

---

## 10. Shareable Profile Links, Vanity Slugs & SEO Architecture

### 10.1 Composite Vanity URL Routing (Wave 1 Zero-Migration)
Because `ProfessionalProfile` lacks a dedicated `slug` column in Phase 5 schema, PsychHub generates deterministic composite vanity URLs:

$$\text{URL} = \text{https://psychhub.ke/p/}\{\text{title}\}\text{-}\{\text{name}\}\text{-}\{\text{category}\}\text{-}\{\text{short\_uuid}\}$$

**Example:**
- Profile ID: `e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51`
- Generated Route: `https://psychhub.ke/p/dr-jane-doe-clinical-psychologist-e4b2a1c0`

**Routing Resolution Algorithm:**
1. Router receives `/p/{slug}`.
2. Router parses the trailing 8-character hex string (`e4b2a1c0`).
3. Executes: `SELECT * FROM professional_profiles WHERE id::text LIKE 'e4b2a1c0%'`.
4. If found, verifies 3-factor visibility conjunction.
5. If public, renders profile. If slug text was modified but UUID prefix matches, router responds with `HTTP 301 Moved Permanently` to canonical vanity URL.

### 10.2 SEO & Structured Metadata Generation
Public profile pages dynamically render rich OpenGraph and Schema.org metadata:

```html
<!-- OpenGraph / Social Sharing -->
<meta property="og:type" content="profile" />
<meta property="og:title" content="Dr. Jane Doe | Consultant Clinical Psychologist on PsychHub" />
<meta property="og:description" content="Specializing in Adult Trauma, CBT & Executive Stress. Verified by Kenya Psychological Association." />
<meta property="og:image" content="https://cdn.psychhub.ke/avatars/a1b2c3d4/photo.jpg" />
<meta property="og:url" content="https://psychhub.ke/p/dr-jane-doe-clinical-psychologist-e4b2a1c0" />

<!-- Schema.org MedicalBusiness JSON-LD -->
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Physician",
  "name": "Dr. Jane Doe",
  "medicalSpecialty": ["ClinicalPsychology", "Psychotherapy"],
  "description": "Specializing in Adult Trauma, CBT & Executive Stress.",
  "currenciesAccepted": "KES",
  "priceRange": "KES 4000 - KES 6000",
  "image": "https://cdn.psychhub.ke/avatars/a1b2c3d4/photo.jpg"
}
</script>
```

---

## 11. Professional Operational Dashboard Requirements

The practitioner dashboard serves as operational mission control:

### 11.1 Verification Status Banner
- Prominently displays statutory licensing state:
  - **Authorized (Green):** Displays "Authorized to Practice" with expiration date (`expires_at`).
  - **Renewal Alert (Amber):** Displays "License Renewal Required in X Days" when $T \le 30$ days. Includes direct link to upload new license.
  - **Suspended / Expired (Red):** Displays "Practice Privileges Paused — Update Credentials".
- Provides real-time countdown to annual recheck date (`credential_verifications.recheck_required_at`).

### 11.2 Onboarding Checklist & Profile Completion Score
The dashboard evaluates onboarding milestones:
- [x] Biographical details and clinical narrative completed (+25%)
- [x] Verified avatar photo uploaded (+15%)
- [x] Practicing credentials approved by compliance (+30%)
- [x] At least one active consultation service created (+15%)
- [x] Profile published to public directory (+15%)

**Completion Score:** Dynamic score from $0\%$ to $100\%$. Practitioners below $70\%$ cannot publish.

### 11.3 Operational Summary Widgets
- **Active Services Count:** Number of currently bookable service offerings.
- **Profile Impressions (30 Days):** Anonymous view count tracking directory engagement.
- **Upcoming Consultations:** Next 3 scheduled appointments fetched via Group D.
- **Financial Balance Overview:**
  - **Accrued Earnings:** Unreleased funds held in escrow pending session completion.
  - **Available Balance:** Cleared funds meeting minimum payout threshold ($\ge \text{KES } 1,000.00$).

---

## 12. Mandatory Boundaries & Clinical Isolation Guarantees

In strict adherence to programme rules:

| # | Boundary Rule | Architectural Enforcement Mechanism |
|:---|:---|:---|
| **B1** | **Profile viewing NEVER creates a clinical relationship.** | Public profile view endpoints (`GET /api/v1/professionals/{identifier}`) perform read-only queries against `professional_profiles` and `professional_services`. Zero rows are written to `client_professional_relationships`. |
| **B2** | **Course purchase NEVER creates a clinical relationship.** | Purchasing educational programmes in Group C creates `enrolments` and payment records in Group E. It never inserts into `client_professional_relationships`. |
| **B3** | **Zero privileges without active authorization.** | Service creation and profile publishing require `RequireAuthorizedProfessional` dependency, asserting `authorization_status == 'authorized'` and `expires_at > now()`. |
| **B4** | **Decoupled human identity.** | Expiring or suspending practice privileges sets `profile.is_published = False` but strictly preserves `User.account_status = 'active'`. |
| **B5** | **Zero schema migrations in Wave 1.** | No new tables or migrations added to Phase 5 database package. |

---

## 13. Cross-Domain Dependency Architecture

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Web as Web / Mobile Frontend
    participant WS04 as BE-WS04 Profiles & Discovery
    participant WS03 as BE-WS03 Verification
    participant GroupD as Group D Availability & Booking
    participant GroupE as Group E Finance & Ledger

    Client->>Web: Searches directory (specialty, price)
    Web->>WS04: GET /api/v1/professionals?specialty=trauma_ptsd
    WS04->>WS04: Evaluates 3-factor visibility conjunction
    WS04-->>Web: 200 OK (Paginated practitioner list)

    Client->>Web: Selects therapist profile
    Web->>WS04: GET /api/v1/professionals/dr-jane-doe-e4b2a1c0
    WS04-->>Web: 200 OK (Full profile, bio, services)
    Note over Client,WS04: Viewing profile creates ZERO clinical relationships!

    Client->>Web: Selects 50-min Individual Therapy (KES 4,500)
    Web->>GroupD: POST /api/v1/bookings (profile_id, service_id, slot_id)
    GroupD->>WS04: Query service price & status
    WS04-->>GroupD: Service active, price=4500.00, currency=KES
    GroupD->>GroupD: Freezes Booking.price_snapshot = 4500.00 KES
    GroupD->>GroupE: Initiates payment intent (KES 4,500)
    GroupE-->>Web: STK Push / Checkout URL
```

---

## 14. Acceptance Criteria & Verification Matrix

- [x] **Criterion 1 (Biographical Completeness):** Practitioners can configure title, headline, bio, languages, default hourly rate, and consultation duration.
- [x] **Criterion 2 (Avatar Upload Integrity):** Avatar uploads use Cloudflare R2 presigned PUT URLs with SHA-256 validation; zero binary files stored in PostgreSQL.
- [x] **Criterion 3 (3-Factor Visibility Enforcement):** Profiles failing authorization, publication, or active service count are strictly excluded from public search and return HTTP 404 on direct ID lookups.
- [x] **Criterion 4 (Specialties Taxonomy):** `SpecialtyEnum` enables multi-specialty tagging and filtering at the application tier without database migrations.
- [x] **Criterion 5 (Service Catalogue & Guardrails):** Permitted service durations strictly validated to `{30, 50, 60, 90}` minutes; prices validated to $\ge 0.00$.
- [x] **Criterion 6 (Pro-Bono Sessions):** $0.00 sessions supported, bypassing Group E commission calculation, with 1-per-client rate limiting.
- [x] **Criterion 7 (Price Snapshotting):** Group D booking integration freezes service price and currency at booking creation.
- [x] **Criterion 8 (Shareable Vanity Routing):** Composite routing `/p/{slug}-{short_uuid}` functions deterministically without database schema changes.
- [x] **Criterion 9 (Clinical Isolation):** Viewing profiles or purchasing courses creates zero rows in `client_professional_relationships`.
- [x] **Criterion 10 (Decoupled Suspension):** Authorization expiration unpublishes profile while preserving `User.account_status = 'active'`.
