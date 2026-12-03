# Credential Verification Workflow & Evidence Audit Specification

**Document Reference:** `docs/specifications/wave1/group_b/07_Credential_Verification_Workflow.md`  
**Workstream:** BE-WS03 (Professional Onboarding & Verification)  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B03 (Professional Applications & Credentials) & Agent B04 (Verification Review & Professional Authorization)  
**Governing Baseline:** Phase 5 Database Models (`psychhub_db.models.professionals`, `psychhub_db.models.audit`), Group A Storage Architecture (`storage_abstraction_architecture_diagram.md`), Group F Sensitive Access Logging (`09_Sensitive_Access_Logging_Specification.md`), E2E Integration Suite (`test_workflow_02_professional_verification.py`).  
**Document Version:** 1.0.0 (Production-Ready Architecture Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T17:40:00Z  

---

## 1. Executive Summary & Verification Standards

Workstream **BE-WS03** mandates primary-source verification for all health practitioners delivering clinical psychological and mental health interventions on PsychHub. In compliance with Kenyan statutory regulations (including the Medical Practitioners and Dentists Act Cap 253, the Counsellors and Psychologists Act No. 14 of 2014, and the Data Protection Act 2019), self-attestation is strictly insufficient for clinical authorization.

### Core Verification Invariants
1. **Primary-Source Regulatory Verification**: Every clinical license must be validated against official statutory registries (or direct registrar communication) before clinical practice authorization is granted.
2. **Zero Binary Storage in PostgreSQL**: Credential files are uploaded directly to private Cloudflare R2 object storage via presigned URLs. PostgreSQL maintains only cryptographically audited metadata (`storage_ref`, `sha256_checksum`, `file_size_bytes`, `mime_type`).
3. **Mandatory Sensitive Access Logging**: Inspecting or downloading a private practitioner credential document requires a synchronous entry in `sensitive_access_events` with `target_data_domain = 'credential_document'`, an explicit business justification ($\ge 10$ characters), and complete sanitization of HMAC signature query tokens.
4. **Periodic Recheck Scheduling**: Authorizations and credentials enforce explicit expiration dates (`expiry_date`, `expires_at`, `recheck_required_at`), triggering background verification sweepers and automated renewal workflows.

---

## 2. End-to-End Credential Verification Workflow Diagram

```mermaid
flowchart TD
    subgraph S1["Phase 1: Evidence Ingestion (Applicant)"]
        A1["Applicant Selects Credential Type (License, Degree, Malpractice)"] --> A2["Client Requests Upload URL (POST /api/v1/professionals/credentials/upload-url)"]
        A2 --> A3["Server Validates MIME (PDF/PNG/JPEG) & Size <= 20MB"]
        A3 --> A4["Server Issues 15-Min Presigned Cloudflare R2 PUT URL"]
        A4 --> A5["Applicant Direct PUT Binary to Cloudflare R2 Bucket"]
        A5 --> A6["Applicant Submits Metadata + Checksum to API (POST .../credentials)"]
        A6 --> A7["Database Stores Credential Record (status='pending')"]
    end

    subgraph S2["Phase 2: Administrative Triage & Review Claim (Verifier)"]
        B1["Application Queued in Compliance Triage Portal"] --> B2["Verifier Claims Application (POST .../applications/{id}/claim)"]
        B2 --> B3["Verifier Initiates Credential Inspection"]
    end

    subgraph S3["Phase 3: Secure Evidence Inspection & Sensitive Access Logging"]
        C1["Verifier Requests Document View Link"] --> C2{"Verifier Inputs Access Reason (>= 10 chars)?"}
        C2 -- "No" --> C3["Reject Request: HTTP 422 Access Reason Required"]
        C2 -- "Yes" --> C4["Record Synchronous Audit Log in sensitive_access_events"]
        C4 --> C5["Generate 15-Min Presigned GET URL (Strip X-Amz-Signature from Audit Log)"]
        C5 --> C6["Verifier Inspects Degree / License in Secure Viewer"]
    end

    subgraph S4["Phase 4: Primary-Source Verification Execution"]
        D1["Identify Issuing Authority / Regulatory Body"] --> D2{"Verification Method Available"}
        D2 -- "Online Portal" --> D3["Method: registry_lookup (KMPDC / KCPA Portal Search)"]
        D2 -- "Registrar Inquiry" --> D4["Method: direct_contact (Official Email / Phone to Board)"]
        D2 -- "Apostille / Notary" --> D5["Method: notarized_document (Legal Counsel Affidavit)"]
        D2 -- "API Partner" --> D6["Method: third_party_service (Background Check Provider)"]
        
        D3 --> D7{"Registry Record Matches Applicant & License Status Active?"}
        D4 --> D7
        D5 --> D7
        D6 --> D7
        
        D7 -- "Deficient / Expired / Illegible" --> D8["Mark Credential: rejected or changes_requested"]
        D8 --> D9["Trigger Application Changes Requested Workflow"]
        
        D7 -- "Confirmed Valid & Current" --> D10["Mark Credential: verified in professional_credentials"]
        D10 --> D11["Insert Row into credential_verifications Table"]
    end

    subgraph S5["Phase 5: Authorization Determination & Activation"]
        E1{"All Mandatory Credentials for Category Verified?"}
        E1 -- "No" --> E2["Hold Application in under_review"]
        E1 -- "Yes" --> E3["Compliance Officer Issues ProfessionalAuthorization"]
        E3 --> E4["Set authorization_status = 'authorized', expires_at = NOW() + 1 Year"]
        E4 --> E5["Assign 'professional' Role to User in user_roles"]
        E5 --> E6["Emit Compliance Audit Event 'professional.authorization.issued'"]
        E6 --> E7["Practitioner Notified: Practice Privileges Activated"]
    end

    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> S5
```

---

## 3. Storage Abstraction & Presigned URL Protocol

### 3.1 Cloudflare R2 Upload Flow
All document uploads bypass the application server to minimize latency, prevent memory bloat, and isolate binary file handling:

```mermaid
sequenceDiagram
    autonumber
    actor Practitioner as Applicant
    participant API as PsychHub Backend API
    participant R2 as Cloudflare R2 Storage (Private Bucket)
    participant DB as PostgreSQL Database

    Practitioner->>API: POST /api/v1/professionals/credentials/upload-url<br/>{file_name: "license.pdf", mime_type: "application/pdf", file_size_bytes: 2048500}
    
    alt File Size > 20 MB or Invalid MIME
        API-->>Practitioner: HTTP 422 Unprocessable Entity ("Invalid file size or format")
    else Validation Successful
        API->>API: Generate storage_ref = "credentials/{user_id}/{uuid4()}.pdf"
        API->>R2: Request S3 Presigned PUT URL (TTL = 900s)
        API-->>Practitioner: HTTP 200 OK {upload_url: "https://...", storage_ref: "..."}
    end

    Practitioner->>R2: PUT binary payload to presigned upload_url
    R2-->>Practitioner: HTTP 200 OK (ETag, Checksum)

    Practitioner->>API: POST /api/v1/professionals/credentials<br/>{storage_ref: "...", sha256_checksum: "...", credential_type: "license", ...}
    API->>R2: HeadObject (verify binary exists, size matches, and MIME matches)
    API->>DB: INSERT INTO credential_documents (storage_ref, sha256_checksum, file_size_bytes, mime_type)
    API->>DB: INSERT INTO professional_credentials (credential_type, verification_status='pending')
    API-->>Practitioner: HTTP 201 Created
```

### 3.2 Secure Document Access & Sensitive Access Audit Protocol
Every time a compliance officer or verifier views or downloads a credential document, the following sequence is executed:

```mermaid
sequenceDiagram
    autonumber
    actor Verifier as Credential Verifier
    participant API as PsychHub Backend API
    participant DB as PostgreSQL Database
    participant R2 as Cloudflare R2 Storage

    Verifier->>API: GET /api/v1/compliance/credentials/{credential_id}/document-view<br/>Header: X-Access-Reason: "Annual practicing license primary-source recheck"
    
    alt Missing or Insufficient Reason (< 10 chars)
        API-->>Verifier: HTTP 422 Unprocessable Entity ("Access reason must be at least 10 characters")
    else Valid Reason Provided
        API->>DB: BEGIN TRANSACTION
        API->>DB: INSERT INTO sensitive_access_events (<br/>actor_user_id, target_data_domain='credential_document',<br/>resource_id=credential_id, action='read', access_reason=...)
        API->>R2: Generate S3 Presigned GET URL (TTL = 900s)
        API->>DB: COMMIT TRANSACTION
        API-->>Verifier: HTTP 200 OK {download_url: "https://...", expires_in_seconds: 900}
    end

    Verifier->>R2: GET binary document via download_url
    R2-->>Verifier: Binary Document Stream
```

---

## 4. Primary-Source Verification Methods

The database enforces verification method categories via the `verification_method` column in `credential_verifications`:

| Verification Method Code | Method Name | Description | Required Verification Evidence / Metadata |
|---|---|---|---|
| `registry_lookup` | Statutory Registry Lookup | Direct search in the online verification portal of an official statutory licensing body. | Portal URL, search query timestamp, registrar confirmation ID, registry status screenshot reference. |
| `direct_contact` | Registrar Direct Communication | Direct phone call, email, or formal dispatch to the registrar or licensing board secretariat. | Registrar officer name, official email thread ID / phone log timestamp, written confirmation reference. |
| `notarized_document` | Legal Affidavit / Notarization | Verification of high court advocate notarized or apostilled true copies for foreign credentials. | Notary public registration number, stamp date, legal validation certificate reference. |
| `third_party_service` | Accredited Verification Vendor | API or platform query through an accredited credentials verification agency. | Verification transaction ID, vendor response payload hash, match confidence score. |

---

## 5. Credential Expiry Sweepers & Automated Re-Verification Protocol

To prevent unauthorized clinical practice with lapsed statutory credentials, PsychHub runs an automated verification sweeper:

```mermaid
sequenceDiagram
    autonumber
    participant Sweeper as Background Verification Cron Sweeper (Daily 02:00 UTC)
    participant DB as PostgreSQL Database
    participant Notif as Notification Engine (Group F)
    participant Directory as Public Directory Cache

    Sweeper->>DB: SELECT * FROM professional_credentials WHERE expiry_date <= CURRENT_DATE AND verification_status = 'verified'
    
    loop For each expired credential
        Sweeper->>DB: UPDATE professional_credentials SET verification_status = 'expired'
        Sweeper->>DB: SELECT * FROM professional_authorizations WHERE professional_profile_id = :profile_id
        
        alt Credential is a Mandatory Practicing License
            Sweeper->>DB: UPDATE professional_authorizations SET authorization_status = 'expired', updated_at = NOW()
            Sweeper->>DB: UPDATE professional_profiles SET is_published = False WHERE id = :profile_id
            Sweeper->>Directory: Invalidate Directory Cache for Professional
            Sweeper->>Notif: Dispatch pro_license_expired Alert (Grace Period: 30 days)
            Sweeper->>DB: INSERT INTO audit_events ('professional.authorization.expired')
        else Non-Mandatory Supporting Credential
            Sweeper->>Notif: Dispatch pro_supporting_credential_expired Alert
        end
    end
```
