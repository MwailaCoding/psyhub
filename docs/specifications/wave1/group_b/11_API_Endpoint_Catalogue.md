# Group B Master API Endpoint Catalogue

**Document Reference:** `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md`  
**Workstream:** BE-WS02, BE-WS03, BE-WS04  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B00 (Group Lead / Domain Architect), Agent B01 (Auth & Sessions), Agent B04 (Compliance & Verification), Agent B06 (Profiles & Services)  
**Governing Baseline:** Group A API Architecture (`api_and_dependency_architecture.md`), Phase 5 Database Schema (`psychhub_db`), OpenAPI 3.1 Standards.  
**Document Version:** 1.0.0 (Production-Ready Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T17:50:00Z  

---

## 1. Global API Conventions & Standards

All endpoints across Group B workstreams adhere strictly to the shared API conventions formulated by Group A:
- **Base Prefix**: `/api/v1`
- **Authentication**: Primary browser authentication via `psychhub_session` cookie (`HttpOnly; Secure; SameSite=Lax`). Non-browser programmatic clients support `Authorization: Bearer <session_token>`.
- **Response Format**: JSON envelopes with RFC 7807 compliant error bodies.
- **Audit Integration**: All state-mutating requests synchronously log `audit_events` or `security_events`.
- **RLS Activation**: Every database session activates transaction-local `SET LOCAL app.current_user_id` and `app.current_role`.

---

## 2. Workstream BE-WS02: Identity, Authentication & Sessions Endpoints

### 2.1 `POST /api/v1/auth/register`
- **Description**: Registers a new central identity, user profile, and assigns the default `client` role.
- **Auth / Role Required**: Anonymous (`None`).
- **Rate Limit**: 10 requests / minute per IP.
- **Request Body**:
  ```json
  {
    "email": "string (valid email, max 255)",
    "password": "string (12-128 chars, 1 upper, 1 lower, 1 digit, 1 special)",
    "first_name": "string (1-100 chars)",
    "last_name": "string (1-100 chars)",
    "phone_number": "string (optional, E.164 format)",
    "account_intent": "string (enum: 'client', 'professional')",
    "date_of_birth": "string (date, YYYY-MM-DD, age >= 13)",
    "timezone": "string (optional, default 'Africa/Nairobi')",
    "locale": "string (optional, default 'en-KE')"
  }
  ```
- **Responses**:
  - `201 Created`:
    ```json
    {
      "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "email": "user@example.com",
      "account_status": "pending_verification",
      "email_verified": false,
      "message": "Registration successful. Please verify your email."
    }
    ```
  - `409 Conflict`: `{"code": "EMAIL_ALREADY_EXISTS", "message": "An account with that email already exists."}`
  - `422 Unprocessable Entity`: `{"code": "INELIGIBLE_AGE", "message": "Users under 13 are not eligible."}`

### 2.2 `POST /api/v1/auth/verify-email`
- **Description**: Confirms email address using single-use 24-hour verification token. Transitions account to `active`.
- **Auth / Role Required**: Anonymous (`None`).
- **Request Body**: `{"token": "string (raw verification token)"}`
- **Responses**:
  - `200 OK`: `{"status": "active", "email_verified": true, "message": "Email verified successfully."}`
  - `400 Bad Request`: `{"code": "TOKEN_ALREADY_USED", "message": "Verification token has already been used."}`
  - `410 Gone`: `{"code": "TOKEN_EXPIRED", "message": "Verification token has expired."}`

### 2.3 `POST /api/v1/auth/login`
- **Description**: Authenticates credentials via Argon2id, resets failed attempts, creates `auth_sessions` row, and issues `psychhub_session` cookie.
- **Auth / Role Required**: Anonymous (`None`).
- **Rate Limit**: 10 attempts / minute per IP and email.
- **Request Body**: `{"email": "string", "password": "string"}`
- **Responses**:
  - `200 OK`:
    - Headers: `Set-Cookie: psychhub_session=...; Path=/; HttpOnly; Secure; SameSite=Lax`
    - Body:
      ```json
      {
        "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
        "email": "user@example.com",
        "roles": ["client"],
        "account_status": "active"
      }
      ```
  - `401 Unauthorized`: `{"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."}`
  - `423 Locked`: `{"code": "ACCOUNT_LOCKED", "message": "Account locked due to consecutive failed attempts.", "retry_after_seconds": 900}`

### 2.4 `POST /api/v1/auth/logout`
- **Description**: Explicitly revokes active server session and invalidates client cookie.
- **Auth / Role Required**: Authenticated User.
- **Responses**:
  - `200 OK`:
    - Headers: `Set-Cookie: psychhub_session=; Path=/; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT`
    - Body: `{"message": "Logged out successfully."}`

### 2.5 `POST /api/v1/auth/forgot-password`
- **Description**: Initiates password recovery. Dispatches email token if account exists. Zero user enumeration.
- **Auth / Role Required**: Anonymous (`None`).
- **Request Body**: `{"email": "string"}`
- **Responses**:
  - `200 OK`: `{"message": "If an account exists with that email, a password reset link has been dispatched."}`

### 2.6 `POST /api/v1/auth/reset-password`
- **Description**: Consumes 15-minute reset token, updates password hash, and terminates all active sessions.
- **Auth / Role Required**: Anonymous (`None`).
- **Request Body**: `{"token": "string", "new_password": "string"}`
- **Responses**:
  - `200 OK`: `{"message": "Password updated successfully. Please log in with your new password."}`
  - `400 Bad Request`: `{"code": "INVALID_OR_EXPIRED_RESET_TOKEN"}`

---

## 3. Workstream BE-WS03: Professional Onboarding & Verification Endpoints

### 3.1 `POST /api/v1/professionals/applications`
- **Description**: Initializes or updates a draft professional onboarding application.
- **Auth / Role Required**: Authenticated User (`client` role minimum).
- **Request Body**:
  ```json
  {
    "category_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "personal_statement": "string (min 100 chars)",
    "years_of_experience": 5
  }
  ```
- **Responses**:
  - `201 Created`: `{"application_id": "...", "status": "draft"}`
  - `409 Conflict`: `{"code": "ACTIVE_APPLICATION_EXISTS", "message": "User already has an application under review."}`

### 3.2 `POST /api/v1/professionals/credentials/upload-url`
- **Description**: Generates a 15-minute presigned Cloudflare R2 PUT URL for direct binary upload.
- **Auth / Role Required**: Authenticated User.
- **Request Body**:
  ```json
  {
    "file_name": "license.pdf",
    "mime_type": "application/pdf",
    "file_size_bytes": 2048500
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "upload_url": "https://storage.psychhub.internal/psychhub-production-media/credentials/...",
      "storage_ref": "credentials/3fa85f64/.../license.pdf",
      "expires_in_seconds": 900
    }
    ```
  - `422 Unprocessable Entity`: `{"code": "INVALID_MIME_OR_SIZE", "message": "File exceeds 20MB limit or has disallowed MIME type."}`

### 3.3 `POST /api/v1/professionals/credentials`
- **Description**: Registers uploaded credential document metadata and creates credential record.
- **Auth / Role Required**: Authenticated User.
- **Request Body**:
  ```json
  {
    "application_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "credential_type": "statutory_license",
    "issuing_authority": "Kenya Medical Practitioners and Dentists Council (KMPDC)",
    "credential_number": "A-12345",
    "issue_date": "2024-01-01",
    "expiry_date": "2025-12-31",
    "storage_ref": "credentials/3fa85f64/.../license.pdf",
    "file_name": "license.pdf",
    "file_size_bytes": 2048500,
    "mime_type": "application/pdf",
    "sha256_checksum": "a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e"
  }
  ```
- **Responses**:
  - `201 Created`: `{"credential_id": "...", "verification_status": "pending"}`

### 3.4 `POST /api/v1/professionals/applications/{id}/submit`
- **Description**: Formally submits application for administrative vetting. Locks draft editing.
- **Auth / Role Required**: Application Owner.
- **Responses**:
  - `200 OK`: `{"application_id": "...", "status": "submitted"}`
  - `422 Unprocessable Entity`: `{"code": "MISSING_MANDATORY_CREDENTIALS", "message": "Category requires statutory practicing license and degree certificate."}`

### 3.5 `POST /api/v1/compliance/applications/{id}/claim`
- **Description**: Compliance officer/verifier claims application from review queue.
- **Auth / Role Required**: Role `credential_verifier` or `compliance_officer`.
- **Responses**:
  - `200 OK`: `{"application_id": "...", "status": "under_review", "reviewer_user_id": "..."}`

### 3.6 `GET /api/v1/compliance/credentials/{id}/document-view`
- **Description**: Generates 15-minute presigned GET URL for credential document inspection. Synchronously logs sensitive access.
- **Auth / Role Required**: Role `credential_verifier` or `compliance_officer`.
- **Headers**: `X-Access-Reason: string (min 10 chars, mandatory)`
- **Responses**:
  - `200 OK`: `{"download_url": "https://storage.psychhub.internal/...", "expires_in_seconds": 900}`
  - `422 Unprocessable Entity`: `{"code": "ACCESS_REASON_REQUIRED", "message": "Valid access justification must be provided (min 10 characters)."}`

### 3.7 `POST /api/v1/compliance/applications/{id}/approve`
- **Description**: Approves application, creates `ProfessionalAuthorization(status='authorized')`, and assigns `professional` role in `user_roles`.
- **Auth / Role Required**: Role `compliance_officer`.
- **Responses**:
  - `200 OK`: `{"application_id": "...", "status": "approved", "authorization_id": "...", "authorization_status": "authorized"}`

---

## 4. Workstream BE-WS04: Professional Profiles & Services Endpoints

### 4.1 `GET /api/v1/professionals/me/profile`
- **Description**: Retrieves authenticated practitioner's own profile and onboarding status.
- **Auth / Role Required**: Authenticated User.
- **Responses**:
  - `200 OK`: Full profile JSON, category info, and authorization status.

### 4.2 `PUT /api/v1/professionals/me/profile`
- **Description**: Updates profile details (headline, bio, consultation duration, default rate).
- **Auth / Role Required**: Profile Owner.
- **Request Body**:
  ```json
  {
    "professional_title": "Dr. Wanjiku Kamau, Consultant Psychiatrist",
    "headline": "Specializing in Adult Mood Disorders & Medical Psychotherapy",
    "bio": "Over 12 years of clinical experience in mood disorders...",
    "consultation_duration_minutes": 50,
    "default_hourly_rate": 8000.00,
    "currency": "KES"
  }
  ```
- **Responses**:
  - `200 OK`: Updated profile object.

### 4.3 `POST /api/v1/professionals/me/profile/publish`
- **Description**: Toggles profile publication. Enforces 3-Factor Conjunction (`authorized` + `expires_at > now()` + `services >= 1`).
- **Auth / Role Required**: Profile Owner (`professional` role).
- **Responses**:
  - `200 OK`: `{"is_published": true, "public_url": "/p/dr-wanjiku-kamau-3fa85f64"}`
  - `403 Forbidden`: `{"code": "AUTHORIZATION_REQUIRED", "message": "Profile cannot be published without active clinical authorization."}`
  - `422 Unprocessable Entity`: `{"code": "NO_ACTIVE_SERVICES", "message": "At least one active service must be defined prior to publishing."}`

### 4.4 `GET /api/v1/public/professionals`
- **Description**: Public directory search with multi-faceted filtering.
- **Auth / Role Required**: Public / Anonymous.
- **Query Parameters**:
  - `query`: Free-text search string
  - `category`: Category code (`psychiatrist`, `clinical_psychologist`, etc.)
  - `min_price` / `max_price`: Numeric fee bounds
  - `currency`: ISO currency code (`KES`, `USD`)
  - `page`: Integer (default 1)
  - `limit`: Integer (default 20, max 100)
- **Responses**:
  - `200 OK`: Paginated list of publicly visible practitioners matching 3-factor conjunction.

### 4.5 `GET /api/v1/public/professionals/{slug_or_id}`
- **Description**: Public practitioner profile detail page including active published services.
- **Auth / Role Required**: Public / Anonymous.
- **Responses**:
  - `200 OK`: Public practitioner profile JSON with active services catalogue.
  - `404 Not Found`: If profile not published, practitioner not authorized, or ID does not exist.

### 4.6 `POST /api/v1/professionals/me/services`
- **Description**: Creates a new service offering in practitioner's catalogue.
- **Auth / Role Required**: Profile Owner (`professional` role).
- **Request Body**:
  ```json
  {
    "title": "Initial Psychiatric Clinical Evaluation",
    "description": "Comprehensive diagnostic evaluation and medical history...",
    "service_type": "clinical_evaluation",
    "duration_minutes": 60,
    "price": 8500.00,
    "currency": "KES",
    "is_active": true
  }
  ```
- **Responses**:
  - `201 Created`: `{"service_id": "...", "title": "...", "price": 8500.00}`

### 4.7 `GET /api/v1/professionals/me/dashboard`
- **Description**: Aggregates practitioner dashboard metrics (onboarding progress, verification alerts, booking counts, earnings preview).
- **Auth / Role Required**: Authenticated User.
- **Responses**:
  - `200 OK`:
    ```json
    {
      "profile_completion_percentage": 100,
      "verification_banner": {
        "status": "authorized",
        "expires_at": "2027-11-10T14:00:00Z",
        "renewal_required": false
      },
      "active_services_count": 3,
      "total_bookings_completed": 42,
      "estimated_net_earnings": 298500.00,
      "currency": "KES"
    }
    ```
