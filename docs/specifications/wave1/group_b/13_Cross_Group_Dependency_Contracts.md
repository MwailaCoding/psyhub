# Cross-Group Dependency Contracts Specification

**Document Reference:** `docs/specifications/wave1/group_b/13_Cross_Group_Dependency_Contracts.md`  
**Workstream:** BE-WS02, BE-WS03, BE-WS04  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B00 (Group Lead / Domain Architect)  
**Governing Architecture:** Group A Contracts (`contracts.database.session.v1`, `contracts.auth.principal.v1`, `contracts.storage.provider.v1`), Group F Governance (`04_Professional_and_Programme_Moderation_Workflows.md`, `08_Audit_Event_Architecture.md`, `09_Sensitive_Access_Logging_Specification.md`), Group D Engagements, Group E Finance.  
**Document Version:** 1.0.0 (Production-Ready Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T18:00:00Z  

---

## 1. Executive Summary

This document establishes the binding architectural contracts and runtime integration interfaces between Group B (Identity, Authentication, Professional Onboarding, Verification, Profiles & Services) and external engineering groups:
- **Group A**: Shared Core, Storage Abstraction, Security Foundation, and Database Sessions.
- **Group F**: Administrative Operations, Moderation Workflows, Compliance Auditing, and Notifications.
- **Group D**: Teleconsultation Engagements, Availability Scheduling, and Client-Practitioner Bookings.
- **Group E**: Payments, Platform Commissions, Escrow, and Practitioner Payouts.

---

## 2. Contracts with Group A (Core, Security & Storage)

### 2.1 Database Session & Transaction-Local RLS Contract (`contracts.database.session.v1`)
Group B consumes database connections managed by Group A's engine. Every checkout hook for an authenticated request MUST execute:
```sql
SELECT set_config('app.current_user_id', :user_id, true);
SELECT set_config('app.current_role', :primary_role, true);
SELECT set_config('app.current_tenant_id', :tenant_id, true);
```
- **Binding Rule**: The boolean parameter `is_local = true` is strictly mandatory. It ensures that session variables exist exclusively for the duration of the current transaction (`SET LOCAL`), preventing context bleeding across connection pool recycles.
- **Connection Return Hook**: On connection check-in back to the pool, Group A's pool listener executes `DISCARD TEMP; RESET ALL;`.

### 2.2 Authenticated Principal Contract (`contracts.auth.principal.v1`)
Group B's session validator parses the inbound `psychhub_session` cookie and injects Group A's standardized `AuthenticatedPrincipal` into the FastAPI dependency graph:
```python
@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: UUID
    email: str
    account_status: str          # 'pending_verification', 'active', 'suspended', 'deactivated'
    email_verified: bool
    roles: Tuple[str, ...]       # ('client', 'professional', etc.)
    permissions: FrozenSet[str]  # {'profile:read', 'services:manage', ...}
    session_id: UUID
    is_impersonated: bool = False
    tenant_id: Optional[UUID] = None
```

### 2.3 Cloudflare R2 Storage Abstraction Contract (`contracts.storage.provider.v1`)
All credential evidence documents and practitioner profile avatars reside exclusively in private Cloudflare R2 object storage.
- **Zero Binary Policy**: PostgreSQL never receives binary data.
- **Presigned Upload Protocol**:
  - Max upload size: 20 MB (`20,971,520 bytes`).
  - Allowed MIME types: `application/pdf`, `image/png`, `image/jpeg`.
  - Presigned URL expiration: Fixed at 900 seconds (15 minutes).
- **Presigned Download Protocol**:
  - Presigned GET URLs generated only upon authorized, authenticated request.
  - Expiration: Fixed at 900 seconds (15 minutes).

---

## 3. Contracts with Group F (Administration, Moderation & Audit)

### 3.1 Credential Moderation & Authorization Roles
Group F administrators review onboarding applications and issue professional authorizations based on the following role boundaries:
- `credential_verifier`:
  - Granted `admin:professionals:read_applications`, `admin:professionals:verify_license`, `admin:credentials:view_private_documents`.
  - Authorized to claim applications, inspect evidence documents, record verification notes, and request changes.
- `compliance_officer`:
  - Possesses all `credential_verifier` privileges plus `admin:authorizations:issue`, `admin:authorizations:restrict`, `admin:authorizations:suspend`, `admin:authorizations:revoke`.
  - Authorized to approve applications, issue legal authorizations, and impose clinical practice restrictions.

### 3.2 Sensitive Access Logging Contract (`sensitive_access_events`)
Whenever a compliance officer, verifier, or system administrator accesses a credential document:
- **Mandatory Synchronous Insert**: An entry must be committed to `sensitive_access_events` prior to returning the presigned URL.
- **Target Domain**: Fixed value `'credential_document'`.
- **Action**: Enum value `'read'`, `'download'`, or `'export'`.
- **Access Reason**: Minimum 10 characters justifying access (e.g. "Primary-source statutory license audit").
- **Signature Sanitization**: The presigned URL persisted in audit logs or telemetry MUST have all HMAC and secret query parameters (e.g. `X-Amz-Signature`, `X-Amz-Credential`) strictly stripped.

### 3.3 Notification Dispatch Triggers
Group B emits event payloads consumed by Group F's notification engine:
- `pro_application_submitted`: Dispatched to compliance review queue upon applicant submission.
- `pro_application_changes_requested`: Dispatched to applicant when verifier flags deficient evidence.
- `pro_application_approved`: Dispatched to applicant on authorization activation.
- `pro_application_rejected`: Dispatched to applicant on formal rejection with appeal instructions.
- `pro_license_renewal_alert`: Dispatched at 30, 14, and 7 days prior to credential `expiry_date`.
- `pro_license_expired`: Dispatched on statutory license lapse and profile auto-unpublishing.

---

## 4. Contracts with Group D (Engagements & Bookings)

### 4.1 Service Booking Invariant
Group D's booking engine MUST verify practitioner authorization before permitting booking creation:
1. Query `professional_authorizations` for practitioner:
   - `authorization_status == 'authorized'`
   - `expires_at > CURRENT_TIMESTAMP`
2. If authorization status is `restricted`:
   - Enforce restriction rules (e.g., if `ADULTS_ONLY`, reject client booking if client's `age_bracket == '13-17'`).
3. If authorization is `suspended`, `expired`, `pending`, or `revoked`:
   - Reject booking with HTTP 403 Forbidden (`PROFESSIONAL_NOT_AUTHORIZED_FOR_BOOKING`).

### 4.2 Price & Currency Snapshot Immutability
When a booking is scheduled:
- Group D MUST read `ProfessionalService.price` and `ProfessionalService.currency`.
- Group D MUST store an immutable snapshot of `price_snapshot` and `currency_snapshot` on the booking record. Subsequent price modifications by the professional on `ProfessionalService` do NOT alter existing scheduled bookings.

### 4.3 Anti-Scope Boundary — Zero Relationship on Viewing
Viewing a public professional profile, browsing the practitioner directory, or purchasing a self-paced psychoeducational course does NOT establish a `ClientProfessionalRelationship` or any clinical duty of care. Clinical relationships exist exclusively when initiated via Group D's intake and booking workflows.

---

## 5. Contracts with Group E (Finance & Commissions)

### 5.1 Platform Commission Rates
When a booking is completed, Group E computes platform commission deductions from the gross service price:
- **Standard Practitioner Commission**: 10.00% deduction on gross service price.
- **Premium Tier Commission**: 7.00% deduction on gross service price.
- **Pro-Bono / Zero-Fee Exemption**: If `ProfessionalService.price == 0.00`, platform commission is exactly `0.00` and processing fee is `0.00`.

### 5.2 Net Earnings Formula Invariant
Practitioner net earnings are governed by the database CheckConstraint `ck_earnings_net_calc`:
$$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$
All amounts are represented in high-precision `NUMERIC(10,2)` with consistent currency matching.
