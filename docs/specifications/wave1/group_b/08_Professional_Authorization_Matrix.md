# Professional Authorization Matrix & Statutory Credential Requirements

**Document Reference:** `docs/specifications/wave1/group_b/08_Professional_Authorization_Matrix.md`  
**Workstream:** BE-WS03 (Professional Onboarding & Verification)  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B03 (Professional Applications & Credentials) & Agent B04 (Verification Review & Professional Authorization)  
**Governing Baseline:** Phase 5 Database Models (`professional_categories`, `professional_authorizations`, `professional_credentials`), Group F Governance (`04_Professional_and_Programme_Moderation_Workflows.md`, `14_Authorization_Matrix.md`), Kenyan Statutory Legislation (Medical Practitioners and Dentists Act Cap 253, Counsellors and Psychologists Act No. 14 of 2014, Kenya Data Protection Act 2019).  
**Document Version:** 1.0.0 (Production-Ready Architecture Specification)  
**Status:** Approved for Implementation (Regulatory requirements flagged for corporate sign-off)  
**Timestamp:** 2026-11-10T17:45:00Z  

---

## 1. Executive Summary & Regulatory Governance Notice

This document establishes the authoritative **Category-Based Credential Matrix** and **Professional Authorization Matrix** for all healthcare practitioners offering clinical and wellness services on PsychHub.

> [!IMPORTANT]
> **Regulatory Notice & Confirmation Gate**:
> All statutory boards, regulatory acts, licensing rules, and mandatory insurance requirements listed herein represent the proposed regulatory baseline derived from Kenyan healthcare statutes and international best practice. In strict compliance with Wave 1 Mandatory Boundaries, all items requiring formal client stakeholder confirmation and legal sign-off are explicitly marked with `[NEEDS CONFIRMATION & APPROVAL]`.

---

## 2. Category-Based Credential Matrix

PsychHub models practitioner taxonomy via `professional_categories`. Each category defines strict educational thresholds, mandatory primary-source verified licenses, and clinical practice boundaries:

| Category Code | Category Title | Minimum Degree Required | Mandatory Statutory License / Registry `[NEEDS CONFIRMATION & APPROVAL]` | Professional Indemnity Insurance `[NEEDS CONFIRMATION & APPROVAL]` | Clinical Practice Boundaries on PsychHub |
|---|---|---|---|---|---|
| `psychiatrist` | Psychiatrist (Medical Doctor) | MBChB / MBBS + Master of Medicine (MMed) in Psychiatry | **Kenya Medical Practitioners and Dentists Council (KMPDC)** Annual Practicing License under Cap 253 `[NEEDS CONFIRMATION & APPROVAL]` | Mandatory: Minimum KES 10,000,000 / $100,000 coverage `[NEEDS CONFIRMATION & APPROVAL]` | Clinical assessment, psychiatric diagnosis, pharmacotherapy management, medical psychotherapy, crisis intervention. |
| `clinical_psychologist` | Clinical Psychologist | Master's or Doctoral Degree (MSc, MA, PsyD, PhD) in Clinical Psychology | **Kenya Counsellors and Psychologists Board (KCPB / KCPA)** Licensed Clinical Psychologist under Act No. 14 of 2014 `[NEEDS CONFIRMATION & APPROVAL]` | Mandatory: Minimum KES 5,000,000 / $50,000 coverage `[NEEDS CONFIRMATION & APPROVAL]` | Psychometric testing, diagnostic psychological evaluation, psychotherapy (CBT, DBT, psychodynamic), trauma therapy. |
| `counseling_psychologist` | Counseling Psychologist / Counselor | Master's or Postgraduate Diploma (MA, MSc, PGDip) in Counseling Psychology | **Kenya Counsellors and Psychologists Board (KCPB / KCPA)** Registered Counselor / Psychologist under Act No. 14 of 2014 `[NEEDS CONFIRMATION & APPROVAL]` | Mandatory: Minimum KES 2,000,000 / $25,000 coverage `[NEEDS CONFIRMATION & APPROVAL]` | Individual counseling, couples/relationship therapy, grief & loss, stress management, adolescent counseling (supervised). |
| `mental_health_social_worker` | Clinical Mental Health Social Worker | Bachelor's or Master's Degree (BSW, MSW) in Social Work with Clinical Specialization | **Kenya National Association of Social Workers (KNASW)** / National Council for Children's Services registration `[NEEDS CONFIRMATION & APPROVAL]` | Highly Recommended: Minimum KES 1,000,000 coverage `[NEEDS CONFIRMATION & APPROVAL]` | Psychosocial support, community mental health, family systemic intervention, case management, reintegration support. |
| `psychiatric_nurse` | Psychiatric / Mental Health Nurse | BSc in Nursing (BSN) or Higher Diploma in Mental Health & Psychiatric Nursing | **Nursing Council of Kenya (NCK)** Annual Practicing License as Registered Psychiatric Nurse `[NEEDS CONFIRMATION & APPROVAL]` | Mandatory: Minimum KES 3,000,000 coverage `[NEEDS CONFIRMATION & APPROVAL]` | Medication adherence monitoring, psychoeducation, recovery coaching, symptom tracking, supportive psychotherapy. |
| `wellness_coach` | Certified Wellness & Executive Coach | Accredited Coaching Certification (ICF ACC/PCC/MCC, EMCC, or equivalent accredited body) | Professional Coaching Credential from **International Coaching Federation (ICF)** or equivalent `[NEEDS CONFIRMATION & APPROVAL]` | Optional / Recommended `[NEEDS CONFIRMATION & APPROVAL]` | Goal setting, performance coaching, executive wellness, habit formation, non-clinical lifestyle guidance. **STRICTLY BARRED FROM CLINICAL THERAPY**. |

---

## 3. Credential Types & Evidence Documentation Schema

Evidence documents attached to `professional_credentials` must meet the following technical and verification specifications:

| Credential Type Code | Credential Name | Acceptable Evidence Documents | Maximum Upload Size | Allowed MIME Types | Primary-Source Verification Method |
|---|---|---|---|---|---|
| `degree_certificate` | Academic Degree Certificate | Official university degree scroll or certified academic transcript | 20 MB | `application/pdf`, `image/png`, `image/jpeg` | Direct university registrar contact or certified transcript check (`direct_contact`). |
| `statutory_license` | Statutory Practicing License | Current annual practicing certificate issued by statutory board | 20 MB | `application/pdf`, `image/png`, `image/jpeg` | Official statutory board online verification portal (`registry_lookup`). |
| `board_registration` | Board Registration Certificate | Permanent registration certificate with council/board register | 20 MB | `application/pdf`, `image/png`, `image/jpeg` | Board gazette notice or online register query (`registry_lookup`). |
| `malpractice_insurance` | Professional Indemnity Policy | Valid insurance certificate showing policy number, underwriter, coverage sum, and active dates | 20 MB | `application/pdf`, `image/png`, `image/jpeg` | Direct underwriter inquiry or policy validation portal (`direct_contact`). |
| `good_standing_cert` | Certificate of Good Standing | Formal letter from statutory board issued within preceding 6 months | 20 MB | `application/pdf`, `image/png`, `image/jpeg` | Direct registrar letter validation (`direct_contact`). |
| `identity_document` | National ID or Passport | Government-issued national identity card or international passport bio-page | 10 MB | `application/pdf`, `image/png`, `image/jpeg` | Visual comparison with applicant biometric details; fraud prevention check (`notarized_document`). |

---

## 4. Professional Practice Authorization Status Matrix

The legal and clinical permissions conferred by `professional_authorizations.authorization_status` are defined as follows:

| Authorization Status | Can Edit Profile? | Can Publish Profile to Public Directory? | Can Offer Clinical Services? | Can Accept New Client Bookings? | Can Conduct Scheduled Sessions? | Can View Prior Clinical Records? | Underlying `users.account_status` |
|---|---|---|---|---|---|---|---|
| `pending` | **Yes** (Drafts) | **No** | **No** | **No** | **No** | **No** | `active` |
| `authorized` | **Yes** | **Yes** (if `is_published=True` & `services>=1`) | **Yes** | **Yes** | **Yes** | **Yes** | `active` |
| `restricted` | **Yes** (Subject to scope) | **Yes** (Badged as restricted) | **Yes** (Within scope restrictions) | **Conditional** (Only permitted client types) | **Yes** | **Yes** | `active` |
| `suspended` | **Yes** (Read/Edit draft only) | **No** (Immediately hidden) | **No** | **No** (Bookings blocked) | **No** (Held in escrow/reassigned) | **Yes** (Read-only for legal defense) | `active` (Retains client privileges) |
| `expired` | **Yes** (To upload renewed license) | **No** (Hidden after grace period) | **No** | **No** (New bookings blocked) | **Conditional** (72h grace for booked sessions) | **Yes** (Read-only) | `active` (Retains client privileges) |
| `revoked` | **No** (Profile locked) | **No** (Permanently removed) | **No** | **No** | **No** | **No** (Escrowed to supervisor) | `active` or `suspended` (Determined by Admin) |

---

## 5. Practice Restriction Taxonomy

When an authorization is placed in `restricted` status, the `restrictions` JSONB column records explicit clinical condition objects:

```json
{
  "restrictions": [
    {
      "code": "ADULTS_ONLY",
      "description": "Practitioner is legally restricted to adult clients aged 18 and older. Minor therapy is prohibited.",
      "enforced_by_system": true,
      "applied_at": "2026-11-10T14:00:00Z",
      "applied_by_user_id": "7a353683-162e-4b2a-b684-297eb0ea7f65"
    },
    {
      "code": "MANDATED_CLINICAL_SUPERVISION",
      "description": "Practitioner must operate under a registered clinical supervisor. All case formulations require counter-signature.",
      "supervisor_user_id": "8b464794-273f-5c3b-c795-308fc1fb8a76",
      "enforced_by_system": true,
      "applied_at": "2026-11-10T14:00:00Z"
    },
    {
      "code": "TELEHEALTH_ONLY",
      "description": "In-person physical clinical consultations prohibited; digital teleconsultations permitted.",
      "enforced_by_system": true,
      "applied_at": "2026-11-10T14:00:00Z"
    }
  ]
}
```

---

## 6. Cross-Workstream Authorization Enforcements

1. **BE-WS04 Public Directory Filter**:
   Directory search queries MUST execute:
   ```sql
   WHERE pa.authorization_status = 'authorized'
     AND pa.expires_at > CURRENT_TIMESTAMP
     AND pp.is_published = TRUE
     AND (SELECT COUNT(*) FROM professional_services ps WHERE ps.professional_profile_id = pp.id AND ps.is_active = TRUE) >= 1
   ```
2. **BE-WS07/08 Booking Creation Gate**:
   Booking creation endpoints (Group D) MUST evaluate caller and professional authorization. If `authorization_status != 'authorized'` (or restricted against client's demographic), booking creation fails with HTTP 403 Forbidden (`{"code": "PROFESSIONAL_NOT_AUTHORIZED_FOR_BOOKING"}`).
3. **Group E Commission & Earnings Gate**:
   Payouts for completed services are held if the professional's authorization status transitions to `revoked` or `suspended` due to statutory malpractice investigations.
