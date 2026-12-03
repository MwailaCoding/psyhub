# PsychHub Phase 6 Batch 2 — Wave 8 (Group F)
## Milestone M1: Administrative RBAC, Staff Management, Platform Settings & System Announcements
### Comprehensive API & Contract Specifications Deliverable

**Document Reference**: `PH-P6-B2-M1-CONTRACT-SPECIFICATIONS`  
**Author**: `spec_miner_m1_contracts` (Specification Miner Specialist)  
**Parent Orchestrator**: `5f3c9095-0f07-4c40-8866-94027fd8abdb`  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_m1_contracts\`  
**Date / UTC Timestamp**: 2026-11-11T17:35:00Z  
**Classification**: Authoritative Specification Mining Deliverable (Implementation-Ready)  

---

## 1. Architectural Scope & Milestone Objectives

Milestone M1 establishes the core administrative control plane for PsychHub Phase 6 Batch 2 (Wave 8 Group F). It implements the zero-superadmin governance model, replacing monolithic "root" administrator access with 8 bounded operational roles, least privilege access control, anti-self-elevation safeguards, immediate session revocation upon suspension/deactivation, dynamic typed configuration management with secret masking, audience-segmented system announcements, and immutable operational action logging.

### 1.1 In-Scope Endpoints (12 Core Endpoints + Canonical Aliases)
1. `GET /api/v1/administration/staff` (Staff listing, filtering, pagination)
2. `POST /api/v1/administration/staff` (Staff onboarding, role binding, default status)
3. `GET /api/v1/administration/staff/{user_id}` (Staff profile, roles, status history)
4. `PUT /api/v1/administration/staff/{user_id}/status` (Status mutation, session killswitch)
   - *Canonical Alias*: `PATCH /api/v1/admin/users/{user_id}/status`
5. `POST /api/v1/administration/staff/{user_id}/roles` (Role assignment, anti-self-elevation 403)
6. `DELETE /api/v1/administration/staff/{user_id}/roles/{role_name}` (Role revocation)
7. `POST /api/v1/administration/users/{user_id}/unlock` (Brute-force lockout reset)
   - *Canonical Alias*: `POST /api/v1/admin/users/{user_id}/reset-lockout`
8. `GET /api/v1/administration/platform-settings` (Configuration inspection, secret redaction)
   - *Canonical Alias*: `GET /api/v1/admin/settings`
9. `PUT /api/v1/administration/platform-settings/{setting_key}` (Dynamic setting update/upsert)
10. `GET /api/v1/administration/announcements` (Administrative announcements listing)
11. `POST /api/v1/administration/announcements` (Announcement creation & banner scheduling)
12. `GET /api/v1/administration/actions` (Immutable operational audit log inspection)

---

## 2. Physical Database Alignment & DDL Invariant Matrix

To prevent DDL constraint violations, all contract schemas align strictly with the physical tables in PostgreSQL 18 and models in `psychhub_db.models.administration`, `psychhub_db.models.identity`, and `psychhub_db.models.audit`, migrated under Alembic revision `031e6e8c762e_initial_schema.py`.

| Physical Table | SQLAlchemy Model | Primary Key | Foreign Keys | Key Constraints & Indexes | Alembic Schema Status |
|---|---|---|---|---|---|
| `users` | `psychhub_db.models.identity.User` | `id` (UUID) | None | `ck_user_status`: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`<br>Unique index: `ix_users_lower_email` on `lower(email)`<br>`failed_login_attempts` (`INTEGER`, default 0)<br>`locked_until` (`TIMESTAMPTZ`, nullable) | Present (`031e6e8c762e:179-195`) |
| `user_profiles` | `psychhub_db.models.identity.UserProfile` | `id` (UUID) | `user_id` -> `users.id` (ON DELETE CASCADE) | Unique `uq_user_profiles_user_id` on `user_id`<br>`first_name` (`VARCHAR(100)`), `last_name` (`VARCHAR(100)`) | Present (`031e6e8c762e:635-642`) |
| `roles` | `psychhub_db.models.identity.Role` | `id` (UUID) | None | Unique `uq_roles_name` on `name` (`VARCHAR(64)`)<br>`is_system_role` (`BOOLEAN`, default True) | Present (`031e6e8c762e:154-162`) |
| `user_roles` | `psychhub_db.models.identity.UserRole` | `id` (UUID) | `user_id` -> `users.id` (CASCADE)<br>`role_id` -> `roles.id` (CASCADE) | Unique `uq_user_roles_user_role` on `(user_id, role_id)`<br>`assigned_by_user_id` (`UUID`, nullable)<br>`assigned_at` (`TIMESTAMPTZ`, default `NOW()`) | Present (`031e6e8c762e:643-653`) |
| `auth_sessions` | `psychhub_db.models.identity.AuthSession` | `id` (UUID) | `user_id` -> `users.id` (CASCADE) | Unique `uq_auth_sessions_session_token_hash`<br>`is_revoked` (`BOOLEAN`, default False)<br>`revoked_at` (`TIMESTAMPTZ`, nullable)<br>`revocation_reason` (`VARCHAR(128)`, nullable) | Present (`031e6e8c762e:258-272`) |
| `account_status_history` | `psychhub_db.models.identity.AccountStatusHistory` | `id` (UUID) | `user_id` -> `users.id` (CASCADE) | `old_status` (`VARCHAR(32)`), `new_status` (`VARCHAR(32)`)<br>`reason` (`TEXT`), `changed_by_user_id` (`UUID`, nullable)<br>`changed_at` (`TIMESTAMPTZ`, default `NOW()`) | Present (`031e6e8c762e:196-206`) |
| `platform_settings` | `psychhub_db.models.administration.PlatformSetting` | `id` (UUID) | `updated_by_user_id` -> `users.id` (nullable) | Unique `uq_platform_settings_setting_key` on `setting_key` (`VARCHAR(128)`)<br>`ck_setting_type`: `setting_type IN ('string', 'integer', 'boolean', 'json')`<br>`setting_value` (`TEXT`), `is_sensitive` (`BOOLEAN`) | Present (`031e6e8c762e:461-475`) |
| `announcements` | `psychhub_db.models.administration.Announcement` | `id` (UUID) | `created_by_user_id` -> `users.id` | `ck_announcement_type`: `announcement_type IN ('info', 'warning', 'maintenance', 'feature')`<br>`ck_announcement_audience`: `target_audience IN ('all', 'professionals', 'clients', 'staff')`<br>`is_active` (`BOOLEAN`, default True)<br>`starts_at` (`TIMESTAMPTZ`), `ends_at` (`TIMESTAMPTZ`, nullable) | Present (`031e6e8c762e:221-236`) |
| `administrative_actions` | `psychhub_db.models.administration.AdministrativeAction` | `id` (UUID) | `admin_user_id` -> `users.id` (not null) | Index `ix_admin_actions_admin` on `admin_user_id`<br>Index `ix_admin_actions_target` on `(target_type, target_id)`<br>`action_type` (`VARCHAR(64)`), `target_type` (`VARCHAR(64)`), `target_id` (`VARCHAR(128)`), `description` (`TEXT`), `metadata_json` (`TEXT`, nullable) | Present (`031e6e8c762e:207-220`) |
| `data_retention_holds` | `psychhub_db.models.audit.DataRetentionHold` | `id` (UUID) | `user_id` -> `users.id` (CASCADE) | Check: `is_active` (`BOOLEAN`)<br>`hold_type` (`VARCHAR(64)`: `safeguarding_hold`, `legal_dispute`, `tax_investigation`, etc.) | Present (`031e6e8c762e:285-300`) |

> **CRITICAL SCHEMA AUDIT NOTE**: In earlier architectural narrative documents (`13_Database_Entity_Mapping_to_Phase_5.md`), `administrative_actions` had an informal draft column name `actor_user_id`. The authoritative physical database table and SQLAlchemy model `psychhub_db.models.administration.AdministrativeAction` use **`admin_user_id`**. All queries, ORM insertions, and foreign key bindings must strictly reference `admin_user_id`.

---

## 3. Authorization, RBAC & Security Invariants

### 3.1 Eight Bounded Operational Roles
1. `platform_admin`: System health, staff account provisioning, platform settings, announcements, brute-force lockout resets, and operational audit log access. Strictly barred from clinical intake data, therapy session notes, and safeguarding cases/evidence.
2. `compliance_officer`: Legal hold administration, DSR review and processing, regulatory reporting, and audit log inspection.
3. `credential_verifier`: Professional applicant credential review and licensing verification against statutory registries (KMPDC, KPA, KCPA).
4. `content_moderator`: Content moderation queues, educational programme review, and takedowns.
5. `support_agent`: Customer support ticket management, internal notes, brute-force lockout reset, and blind safeguarding transfer. Strictly barred from accessing confidential safeguarding cases.
6. `complaints_officer`: Formal grievance investigation, client-practitioner disputes, and disciplinary recommendations.
7. `safeguarding_lead`: Designated Safeguarding Lead (DSL) with oversight of all safeguarding cases, officer delegation, and statutory referrals. Operates under PostgreSQL Row-Level Security isolation.
8. `safeguarding_officer`: Designated Safeguarding Officer (DSO) with case-level crisis intervention, restricted via RLS exclusively to actively assigned cases (`safeguarding_assignments`).

### 3.2 Permanent Deprecation of `super_admin`
- The monolithic `super_admin` role is permanently deprecated from all administrative endpoints.
- Any attempt to assign `super_admin` via `POST /api/v1/administration/staff/{user_id}/roles` must be rejected with HTTP `400 Bad Request` (`code="ERR_DEPRECATED_ROLE"`).
- Administrative route guards must require specific operational roles (`platform_admin`, `compliance_officer`, `support_agent`) without granting blanket wildcard superadmin bypasses.

### 3.3 Anti-Self-Elevation Guard (Strict HTTP 403 Forbidden)
- An administrative caller holding `platform_admin` is strictly prohibited from modifying their own roles:
  ```python
  if str(target_user_id) == str(principal.id):
      raise AuthorizationException(
          message="Self-role assignment or elevation is strictly prohibited by administrative separation of duties.",
          code="ERR_SELF_ROLE_ELEVATION_PROHIBITED",
      )
  ```
- Similarly, an administrator cannot self-modify their own status to circumvent suspensions, or self-unlock their account.
- Furthermore, a `platform_admin` cannot assign the `safeguarding_lead` or `safeguarding_officer` role to anyone (including themselves) through ordinary staff endpoints; safeguarding roles require independent Clinical Governance / DSL ratification.

### 3.4 Immediate Session Revocation on Account Suspension / Deactivation
- When a staff member or user account status is updated to `suspended` or `deactivated` (or when `revoke_all_sessions = true`):
  1. The system atomically executes:
     ```sql
     UPDATE auth_sessions
     SET is_revoked = TRUE,
         revoked_at = NOW(),
         revocation_reason = :reason
     WHERE user_id = :target_user_id AND is_revoked = FALSE;
     ```
  2. The next HTTP request with any existing session token belonging to this user will fail at `backend/app/api/dependencies/auth.py:163` (`INVALID_OR_EXPIRED_SESSION`, HTTP 401).
  3. If token evaluation succeeds before DB lookup, line 205 of `auth.py` immediately checks `user.account_status in ('suspended', 'deactivated')` and raises HTTP 403 `AccountStatusError`.
  4. Session termination is guaranteed server-side within the same transaction.

### 3.5 Absolute Legal Hold Block on Account Deactivation
- Before transitioning an account status to `deactivated`:
  - Check whether an active retention hold exists in `data_retention_holds`:
    ```sql
    SELECT 1 FROM data_retention_holds 
    WHERE user_id = :target_user_id AND is_active = TRUE
    LIMIT 1;
    ```
  - If a row exists, the deactivation request must be rejected with HTTP `409 Conflict`:
    ```json
    {
      "code": "ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION",
      "message": "Account deactivation is legally blocked by active retention hold pursuant to Kenya DPA Section 40 and Children Act."
    }
    ```

---

## 4. Detailed Specification of the 12 Scoped Endpoints

### 4.1 Common Response Envelopes & Error Model

All endpoints use standard Pydantic models from `backend/app/core/contracts/response.py`:
- Single entity: `StandardResponse[T]` with `meta: ResponseMeta` and `data: T`
- Collection: `PaginatedResponse[T]` with `meta: ResponseMeta`, `pagination: PaginationMeta`, and `items: List[T]`
- Action/Command: `ActionResponse` with `meta: ResponseMeta`, `success: bool`, `message: str`, `resource_id: Optional[UUID]`
- Errors: RFC 7807 `ErrorResponse` with `meta: ResponseMeta`, `error_code: str`, `message: str`, `details: List[ErrorDetail]`, `code: str`

---

### Endpoint 1: `GET /api/v1/administration/staff`
- **Method**: `GET`
- **Path**: `/api/v1/administration/staff`
- **RBAC Guard**: `require_roles("platform_admin", "compliance_officer")` (Permission: `admin:users:read_status`)
- **Headers**:
  - `Authorization: Bearer <JWT>` (Required)
  - `X-Correlation-ID: <UUID>` (Optional, generated if missing)
- **Query Parameters**:
  | Parameter | Type | Required | Default | Validation / Constraint | Description |
  |---|---|---|---|---|---|
  | `page` | `int` | No | `1` | `ge=1` | Current page (1-indexed) |
  | `page_size` | `int` | No | `20` | `ge=1, le=100` | Items per page (max 100) |
  | `role` | `string` | No | `None` | Must match valid role slug | Filter staff by specific assigned role |
  | `status` | `string` | No | `None` | `pattern="^(pending_verification|active|suspended|deactivated)$"` | Filter by user account status |
  | `search` | `string` | No | `None` | `max_length=100` | Search filter across email, first name, last name |
- **Query Logic & Database Behavior**:
  - Joins `users`, `user_profiles`, `user_roles`, and `roles`.
  - Filters for users having at least one recognized staff role: `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer`, `financial_controller`.
  - Safely escapes search terms to prevent SQL wildcard injection.
  - Returns paginated results ordered by `users.created_at DESC`.
- **Response**: `HTTP 200 OK`
  - Envelope: `PaginatedResponse[StaffMemberDTO]`
  - Schema:
    ```json
    {
      "meta": {
        "correlation_id": "c1a2b3c4-d5e6-4f7a-8b9c-0d1e2f3a4b5c",
        "timestamp": "2026-11-11T17:35:00.000Z",
        "status_code": 200,
        "request_id": null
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
          "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
          "email": "agent.smith@psychhub.ke",
          "first_name": "Agent",
          "last_name": "Smith",
          "display_name": "Smith A.",
          "account_status": "active",
          "email_verified": true,
          "phone_number": "+254711000111",
          "phone_verified": true,
          "roles": ["support_agent"],
          "failed_login_attempts": 0,
          "locked_until": null,
          "created_at": "2026-10-15T08:00:00.000Z",
          "updated_at": "2026-11-01T12:00:00.000Z"
        }
      ]
    }
    ```
- **Error Responses**:
  - `401 Unauthorized`: Missing or invalid Bearer token.
  - `403 Forbidden`: Authenticated user lacks `platform_admin` or `compliance_officer`.
  - `422 Unprocessable Entity`: `page < 1` or `page_size > 100` or invalid status pattern.

---

### Endpoint 2: `POST /api/v1/administration/staff`
- **Method**: `POST`
- **Path**: `/api/v1/administration/staff`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:users:assign_role` / `role:assign:staff`)
- **Headers**:
  - `Authorization: Bearer <JWT>`
  - `Content-Type: application/json`
  - `Idempotency-Key: <UUID>` (Optional)
- **Request Body Schema (`StaffCreateRequest`)**:
  ```json
  {
    "email": "moderator.jane@psychhub.ke",
    "password": "CorrectHorseBattery2026!#",
    "first_name": "Jane",
    "last_name": "Wanjiku",
    "phone_number": "+254722000333",
    "roles": ["content_moderator"],
    "account_status": "active"
  }
  ```
  - Validation Rules:
    - `email`: Valid RFC 5322 email string. Stored in lowercase to satisfy `ix_users_lower_email`.
    - `password`: String, min 12, max 128 chars. Hashed with Argon2id prior to database storage.
    - `first_name`: String, 1–100 chars.
    - `last_name`: String, 1–100 chars.
    - `phone_number`: Optional string, max 32 chars.
    - `roles`: List[str], min length 1. Every role must exist in `roles` table and be an allowed staff role (excluding `super_admin`).
    - `account_status`: Optional string, default `"active"`. Allowed: `"active"` or `"pending_verification"`.
- **Database & Side Effect Behavior**:
  1. Checks case-insensitive email uniqueness in `users`. If exists, raises HTTP 409 Conflict (`code="EMAIL_ALREADY_EXISTS"`).
  2. Inserts row into `users` (`email_verified = True` if provisioned active, `failed_login_attempts = 0`, `locked_until = None`).
  3. Inserts row into `user_profiles` (`first_name`, `last_name`, `timezone="Africa/Nairobi"`, `locale="en"`).
  4. Inserts row(s) into `user_roles` linking `user.id` and each `role.id` with `assigned_by_user_id = principal.id`.
  5. Inserts operational audit record in `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "create_staff_user"`
     - `target_type = "user"`
     - `target_id = str(user.id)`
     - `description = "Direct administrative onboarding of staff member"`
     - `metadata_json = json.dumps({"roles": roles, "status": account_status})`
- **Response**: `HTTP 201 Created`
  - Envelope: `StandardResponse[StaffMemberDTO]`
- **Error Responses**:
  - `400 Bad Request`: Prohibited role specified (e.g. `super_admin`) or invalid role name.
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin caller.
  - `409 Conflict`: Email already registered.
  - `422 Unprocessable Entity`: Password < 12 characters or invalid email structure.

---

### Endpoint 3: `GET /api/v1/administration/staff/{user_id}`
- **Method**: `GET`
- **Path**: `/api/v1/administration/staff/{user_id}`
- **RBAC Guard**: `require_roles("platform_admin", "compliance_officer")` (Permission: `admin:users:read_status`)
- **Path Parameters**:
  - `user_id`: `UUID` (Target staff user ID)
- **Database Query Logic**:
  - Queries `users` by `id = user_id`.
  - Queries `user_profiles`, `user_roles` joined with `roles`.
  - Queries count of unrevoked, unexpired sessions in `auth_sessions`.
  - Queries recent entries in `account_status_history` for `user_id`.
  - If user exists but holds no staff roles, returns 404 or profile with clear indication.
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[StaffDetailDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "data": {
        "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
        "email": "agent.smith@psychhub.ke",
        "first_name": "Agent",
        "last_name": "Smith",
        "display_name": "Smith A.",
        "phone_number": "+254711000111",
        "account_status": "active",
        "email_verified": true,
        "phone_verified": true,
        "failed_login_attempts": 0,
        "locked_until": null,
        "roles": [
          {
            "role_name": "support_agent",
            "description": "Customer Support Specialist",
            "assigned_at": "2026-10-15T08:00:00.000Z"
          }
        ],
        "active_sessions_count": 1,
        "status_history": [
          {
            "old_status": "pending_verification",
            "new_status": "active",
            "reason": "Administrative staff onboarding",
            "changed_at": "2026-10-15T08:00:00.000Z",
            "changed_by_user_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d"
          }
        ],
        "created_at": "2026-10-15T08:00:00.000Z",
        "updated_at": "2026-11-01T12:00:00.000Z"
      }
    }
    ```
- **Error Responses**:
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Unauthorized role.
  - `404 Not Found`: User does not exist (`code="USER_NOT_FOUND"`).
  - `422 Unprocessable Entity`: Malformed UUID.

---

### Endpoint 4: `PUT /api/v1/administration/staff/{user_id}/status`
- **Method**: `PUT` (and `PATCH /api/v1/admin/users/{user_id}/status`)
- **Path**: `/api/v1/administration/staff/{user_id}/status`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:users:status_update`)
- **Path Parameters**:
  - `user_id`: `UUID`
- **Request Body Schema (`StaffStatusUpdateRequest`)**:
  ```json
  {
    "status": "suspended",
    "reason": "Suspected credential compromise reported by security monitoring.",
    "revoke_all_sessions": true
  }
  ```
  - Validation:
    - `status`: String, must match `pattern="^(active|suspended|deactivated)$"`.
    - `reason`: String, min 3, max 500 characters.
    - `revoke_all_sessions`: Boolean, default `True`.
- **Database & Side Effect Behavior**:
  1. Anti-Self-Modification Guard: If `user_id == principal.id`, reject with HTTP 403 Forbidden (`ERR_SELF_MODIFICATION_PROHIBITED`).
  2. Legal Hold Guard: If requested status is `"deactivated"`, verify that no active retention hold exists in `data_retention_holds` for `user_id`. If active hold exists, reject with HTTP 409 Conflict (`ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION`).
  3. Updates `users.account_status = status`, `users.updated_at = NOW()`.
  4. Inserts record into `account_status_history`:
     - `user_id = target_user.id`, `old_status = previous_status`, `new_status = status`, `reason = reason`, `changed_by_user_id = principal.id`, `changed_at = NOW()`.
  5. Session Revocation: If `status in ('suspended', 'deactivated')` or `revoke_all_sessions == True`:
     - Executes `UPDATE auth_sessions SET is_revoked = TRUE, revoked_at = NOW(), revocation_reason = :reason WHERE user_id = :user_id AND is_revoked = FALSE`.
     - Returns count of revoked sessions.
  6. Inserts immutable record into `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "update_staff_status"`
     - `target_type = "user"`
     - `target_id = str(user_id)`
     - `description = reason`
     - `metadata_json = json.dumps({"previous_status": prev, "new_status": status, "sessions_revoked": revoked_count})`
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[StaffStatusUpdateResponseDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "data": {
        "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
        "previous_status": "active",
        "current_status": "suspended",
        "sessions_revoked": 2,
        "reason": "Suspected credential compromise reported by security monitoring.",
        "updated_at": "2026-11-11T17:35:00.000Z"
      }
    }
    ```
- **Error Responses**:
  - `400 Bad Request`: Invalid status transition.
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin or anti-self-modification violation.
  - `404 Not Found`: Target user does not exist.
  - `409 Conflict`: Active retention hold blocks deactivation.

---

### Endpoint 5: `POST /api/v1/administration/staff/{user_id}/roles`
- **Method**: `POST`
- **Path**: `/api/v1/administration/staff/{user_id}/roles`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:users:assign_role` / `role:assign:staff`)
- **Path Parameters**:
  - `user_id`: `UUID`
- **Request Body Schema (`StaffRoleAssignRequest`)**:
  ```json
  {
    "role_name": "support_agent"
  }
  ```
  - Validation:
    - `role_name`: String, min 2, max 64 chars.
- **Business Logic & Anti-Self-Elevation Rules**:
  1. **Anti-Self-Elevation Guard**:
     ```python
     if str(user_id) == str(principal.id):
         raise AuthorizationException(
             message="Self-role assignment or elevation is strictly prohibited by administrative separation of duties.",
             code="ERR_SELF_ROLE_ELEVATION_PROHIBITED",
         )
     ```
     Returns HTTP `403 Forbidden`.
  2. **Deprecated Superadmin Guard**:
     If `role_name.strip().lower() == "super_admin"`, reject with HTTP `400 Bad Request` (`code="ERR_DEPRECATED_ROLE"`, message="The monolithic super_admin role has been permanently deprecated.").
  3. **Safeguarding Role Exclusivity**:
     Assignment of `safeguarding_lead` or `safeguarding_officer` is barred via ordinary staff endpoints; requires dedicated Safeguarding Governance elevation. If attempted, reject with HTTP `403 Forbidden` (`code="ERR_SAFEGUARDING_ISOLATION_VIOLATION"`).
  4. Role Verification: Validates `role_name` exists in `roles` table. If not, HTTP 400 Bad Request.
  5. Duplicate Assignment Guard: Checks `user_roles` for `(user_id, role_id)`. If exists (`uq_user_roles_user_role`), returns HTTP 409 Conflict (`code="DUPLICATE_ROLE_ASSIGNMENT"`).
  6. Inserts into `user_roles`: `user_id = user_id`, `role_id = role.id`, `assigned_by_user_id = principal.id`, `assigned_at = NOW()`.
  7. Inserts into `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "assign_role"`
     - `target_type = "user"`
     - `target_id = str(user_id)`
     - `description = f"Assigned role '{role_name}' to user"`
     - `metadata_json = json.dumps({"role_name": role_name, "role_id": str(role.id)})`
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[StaffRoleAssignmentDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "data": {
        "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
        "assigned_role": "support_agent",
        "assigned_at": "2026-11-11T17:35:00.000Z",
        "assigned_by_user_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
        "all_roles": ["client", "support_agent"]
      }
    }
    ```
- **Error Responses**:
  - `400 Bad Request`: Role does not exist or deprecated role requested.
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin, self-role assignment attempt, or safeguarding exclusivity breach.
  - `404 Not Found`: Target user does not exist.
  - `409 Conflict`: Target user already holds this role.

---

### Endpoint 6: `DELETE /api/v1/administration/staff/{user_id}/roles/{role_name}`
- **Method**: `DELETE`
- **Path**: `/api/v1/administration/staff/{user_id}/roles/{role_name}`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:users:assign_role` / `role:assign:staff`)
- **Path Parameters**:
  - `user_id`: `UUID`
  - `role_name`: `string`
- **Database & Business Invariants**:
  1. If `user_id == principal.id` and `role_name == "platform_admin"`:
     - Check if this user is the last active `platform_admin` on the platform. If so, reject with HTTP 400 Bad Request (`ERR_LAST_ADMIN_REVOCATION_PROHIBITED`).
  2. Resolves `role_id` for `role_name`.
  3. Queries `user_roles` for `(user_id, role_id)`. If not found, raises HTTP 404 Not Found (`code="ROLE_NOT_ASSIGNED"`).
  4. Deletes row from `user_roles`.
  5. Inserts into `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "revoke_role"`
     - `target_type = "user"`
     - `target_id = str(user_id)`
     - `description = f"Revoked role '{role_name}' from staff member"`
     - `metadata_json = json.dumps({"revoked_role": role_name})`
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[StaffRoleRevocationDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "data": {
        "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
        "revoked_role": "support_agent",
        "remaining_roles": ["client"],
        "message": "Role successfully revoked."
      }
    }
    ```
- **Error Responses**:
  - `400 Bad Request`: Attempting to revoke last platform_admin.
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin caller.
  - `404 Not Found`: Target user not found or role not assigned.

---

### Endpoint 7: `POST /api/v1/administration/users/{user_id}/unlock`
- **Method**: `POST` (and `POST /api/v1/admin/users/{user_id}/reset-lockout`)
- **Path**: `/api/v1/administration/users/{user_id}/unlock`
- **RBAC Guard**: `require_roles("platform_admin", "support_agent")` (Permission: `admin:users:lockout_reset`)
- **Path Parameters**:
  - `user_id`: `UUID`
- **Request Body Schema (`UserUnlockRequest`)**:
  ```json
  {
    "verification_method": "phone_callback_verified",
    "verification_reference": "TICK-20261110-8F4A",
    "reason": "Customer identity confirmed via out-of-band telephone callback"
  }
  ```
  - Validation:
    - `verification_method`: String, 3–64 chars.
    - `verification_reference`: Optional string, max 128 chars.
    - `reason`: Optional string, default `"Administrative lockout reset following identity verification"`.
- **Database & Side Effect Behavior**:
  1. Queries `users` by `user_id`. If not found, raises HTTP 404 Not Found.
  2. Atomically executes:
     ```sql
     UPDATE users
     SET failed_login_attempts = 0,
         locked_until = NULL,
         updated_at = NOW()
     WHERE id = :user_id;
     ```
  3. Inserts record into `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "unlock_user_account"`
     - `target_type = "user"`
     - `target_id = str(user_id)`
     - `description = reason`
     - `metadata_json = json.dumps({"verification_method": verification_method, "verification_reference": verification_reference})`
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[UserUnlockResponseDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "data": {
        "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
        "failed_login_attempts": 0,
        "locked_until": null,
        "account_unlocked": true,
        "message": "User account successfully unlocked."
      }
    }
    ```
- **Error Responses**:
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-staff caller.
  - `404 Not Found`: User does not exist.

---

### Endpoint 8: `GET /api/v1/administration/platform-settings`
- **Method**: `GET` (and `GET /api/v1/admin/settings`)
- **Path**: `/api/v1/administration/platform-settings`
- **RBAC Guard**: `require_roles("platform_admin", "compliance_officer", "financial_controller")` (Permission: `admin:settings:read`)
- **Query Parameters**:
  | Parameter | Type | Required | Default | Validation / Constraint | Description |
  |---|---|---|---|---|---|
  | `setting_type` | `string` | No | `None` | `pattern="^(string|integer|boolean|json)$"` | Filter by data type |
  | `prefix` | `string` | No | `None` | `max_length=64` | Key prefix filter (e.g. `support.sla`) |
  | `include_sensitive` | `bool` | No | `False` | Boolean flag | If false or unprivileged, masks values |
- **Secret Redaction Invariant**:
  - If `is_sensitive == True`, the `setting_value` field in the response item is masked as `"********"` to prevent secret leakage in logs, frontend stores, or non-admin viewers.
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[List[PlatformSettingDTO]]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "data": [
        {
          "id": "3a4b5c6d-7e8f-9a0b-1c2d-3e4f5a6b7c8d",
          "setting_key": "support.sla.urgent_response_hours",
          "setting_value": "4",
          "setting_type": "integer",
          "description": "Urgent ticket SLA response target in hours",
          "is_sensitive": false,
          "updated_by_user_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
          "created_at": "2026-10-01T00:00:00.000Z",
          "updated_at": "2026-11-01T10:00:00.000Z"
        },
        {
          "id": "4b5c6d7e-8f9a-0b1c-2d3e-4f5a6b7c8d9e",
          "setting_key": "payment.mpesa.consumer_secret",
          "setting_value": "********",
          "setting_type": "string",
          "description": "Daraja API consumer secret key",
          "is_sensitive": true,
          "updated_by_user_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
          "created_at": "2026-10-01T00:00:00.000Z",
          "updated_at": "2026-11-01T10:00:00.000Z"
        }
      ]
    }
    ```
- **Error Responses**:
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Unauthorized role (e.g. `support_agent`, `content_moderator`).

---

### Endpoint 9: `PUT /api/v1/administration/platform-settings/{setting_key}`
- **Method**: `PUT`
- **Path**: `/api/v1/administration/platform-settings/{setting_key}`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:settings:write`)
- **Path Parameters**:
  - `setting_key`: `string` (min 2, max 128 characters, hierarchical dot-notation)
- **Request Body Schema (`PlatformSettingUpdateRequest`)**:
  ```json
  {
    "setting_value": "4",
    "setting_type": "integer",
    "description": "Urgent ticket SLA response target in hours",
    "is_sensitive": false
  }
  ```
  - Validation:
    - `setting_value`: String (raw serialized value).
    - `setting_type`: String, must match `pattern="^(string|integer|boolean|json)$"`.
    - `description`: Optional string, max 1000 characters.
    - `is_sensitive`: Boolean, default `False`.
- **Type Casting & Validation Engine**:
  - The service verifies that `setting_value` conforms to `setting_type`:
    - `integer`: `int(setting_value)` must succeed, rejects floats or non-digits -> HTTP 400 (`ERR_SETTING_TYPE_MISMATCH`).
    - `boolean`: `setting_value.strip().lower()` in `("true", "1", "yes", "t", "false", "0", "no", "f")` -> HTTP 400.
    - `json`: `json.loads(setting_value)` must parse successfully -> HTTP 400.
    - `string`: Valid UTF-8 string.
- **Database Upsert & Masking Behavior**:
  1. If `setting_value == "********"` on an existing sensitive setting, the update preserves the existing raw value (prevents clobbering secret with mask).
  2. Upserts into `platform_settings`:
     - Sets `setting_key`, `setting_value`, `setting_type`, `description`, `is_sensitive`, `updated_by_user_id = principal.id`, `updated_at = NOW()`.
  3. Inserts into `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "update_platform_setting"`
     - `target_type = "platform_setting"`
     - `target_id = setting_key`
     - `description = f"Updated setting {setting_key}"`
     - `metadata_json`:
       - If `is_sensitive == True`: `json.dumps({"is_sensitive": True, "checksum": hashlib.sha256(setting_value.encode()).hexdigest(), "setting_type": setting_type})`
       - If `is_sensitive == False`: `json.dumps({"new_value": setting_value, "setting_type": setting_type})`
- **Response**: `HTTP 200 OK`
  - Envelope: `StandardResponse[PlatformSettingDTO]` (with masked value if `is_sensitive=True`).
- **Error Responses**:
  - `400 Bad Request`: Casting error (`ERR_SETTING_TYPE_MISMATCH`).
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin.

---

### Endpoint 10: `GET /api/v1/administration/announcements`
- **Method**: `GET`
- **Path**: `/api/v1/administration/announcements`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:announcements:manage`)
- **Query Parameters**:
  | Parameter | Type | Required | Default | Validation / Constraint | Description |
  |---|---|---|---|---|---|
  | `page` | `int` | No | `1` | `ge=1` | Page number |
  | `page_size` | `int` | No | `20` | `ge=1, le=100` | Items per page |
  | `announcement_type` | `string` | No | `None` | `pattern="^(info|warning|maintenance|feature)$"` | Filter by announcement type |
  | `target_audience` | `string` | No | `None` | `pattern="^(all|professionals|clients|staff)$"` | Filter by audience cohort |
  | `is_active` | `bool` | No | `None` | Boolean | Filter active/inactive banners |
- **Query Behavior**:
  - Returns all system announcements (including future scheduled or expired) for platform administration.
  - Ordered by `starts_at DESC`.
- **Response**: `HTTP 200 OK`
  - Envelope: `PaginatedResponse[AnnouncementDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "pagination": { ... },
      "items": [
        {
          "id": "5c6d7e8f-9a0b-1c2d-3e4f-5a6b7c8d9e0f",
          "title": "Scheduled Platform Maintenance",
          "body": "PsychHub video consultation services will undergo scheduled maintenance on Saturday 02:00-04:00 EAT.",
          "announcement_type": "maintenance",
          "target_audience": "all",
          "is_active": true,
          "starts_at": "2026-11-15T02:00:00.000Z",
          "ends_at": "2026-11-15T04:00:00.000Z",
          "created_by_user_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
          "created_at": "2026-11-11T12:00:00.000Z"
        }
      ]
    }
    ```
- **Error Responses**:
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin.
  - `422 Unprocessable Entity`: Invalid query parameters.

---

### Endpoint 11: `POST /api/v1/administration/announcements`
- **Method**: `POST`
- **Path**: `/api/v1/administration/announcements`
- **RBAC Guard**: `require_roles("platform_admin")` (Permission: `admin:announcements:manage`)
- **Request Body Schema (`AnnouncementCreateRequest`)**:
  ```json
  {
    "title": "Scheduled Platform Maintenance",
    "body": "PsychHub video consultation services will undergo scheduled maintenance on Saturday 02:00-04:00 EAT.",
    "announcement_type": "maintenance",
    "target_audience": "all",
    "is_active": true,
    "starts_at": "2026-11-15T02:00:00.000Z",
    "ends_at": "2026-11-15T04:00:00.000Z"
  }
  ```
  - Validation:
    - `title`: String, 1–256 chars.
    - `body`: String, min 1 char.
    - `announcement_type`: String, check constraint `IN ('info', 'warning', 'maintenance', 'feature')`.
    - `target_audience`: String, check constraint `IN ('all', 'professionals', 'clients', 'staff')`.
    - `is_active`: Boolean, default `True`.
    - `starts_at`: Datetime (ISO 8601).
    - `ends_at`: Optional datetime. If provided, must satisfy `ends_at > starts_at`.
- **Database & Side Effect Behavior**:
  1. Validates `ends_at > starts_at` if `ends_at` is present. If violated, raises HTTP 400 Bad Request (`code="ERR_INVALID_TIME_RANGE"`).
  2. Inserts row into `announcements`:
     - `id = uuid4()`, `title = title`, `body = body`, `announcement_type = type`, `target_audience = audience`, `is_active = is_active`, `starts_at = starts_at`, `ends_at = ends_at`, `created_by_user_id = principal.id`, `created_at = NOW()`.
  3. Inserts into `administrative_actions`:
     - `admin_user_id = principal.id`
     - `action_type = "create_announcement"`
     - `target_type = "announcement"`
     - `target_id = str(announcement.id)`
     - `description = f"Created {announcement_type} announcement for audience {target_audience}"`
     - `metadata_json = json.dumps({"title": title, "type": announcement_type, "audience": target_audience})`
- **Response**: `HTTP 201 Created`
  - Envelope: `StandardResponse[AnnouncementDTO]`
- **Error Responses**:
  - `400 Bad Request`: `ends_at <= starts_at` or check constraint violation.
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Non-platform_admin.
  - `422 Unprocessable Entity`: Title empty or invalid enum value.

---

### Endpoint 12: `GET /api/v1/administration/actions`
- **Method**: `GET`
- **Path**: `/api/v1/administration/actions`
- **RBAC Guard**: `require_roles("platform_admin", "compliance_officer")` (Permission: `audit:logs:query` / `admin:all`)
- **Query Parameters**:
  | Parameter | Type | Required | Default | Validation / Constraint | Description |
  |---|---|---|---|---|---|
  | `page` | `int` | No | `1` | `ge=1` | Page number |
  | `page_size` | `int` | No | `20` | `ge=1, le=100` | Items per page |
  | `admin_user_id` | `UUID` | No | `None` | UUID format | Filter actions by acting staff member |
  | `action_type` | `string` | No | `None` | `max_length=64` | Filter by action verb (e.g. `assign_role`, `update_staff_status`) |
  | `target_type` | `string` | No | `None` | `max_length=64` | Filter by entity domain (`user`, `platform_setting`, `announcement`) |
  | `target_id` | `string` | No | `None` | `max_length=128` | Filter by target primary key |
  | `from_date` | `datetime` | No | `None` | ISO 8601 | Range start filter (`performed_at >= from_date`) |
  | `to_date` | `datetime` | No | `None` | ISO 8601 | Range end filter (`performed_at <= to_date`) |
- **Query & Index Behavior**:
  - Queries `administrative_actions` table.
  - Efficiently uses compound index `ix_admin_actions_target` on `(target_type, target_id)` and single index `ix_admin_actions_admin` on `admin_user_id`.
  - Ordered by `performed_at DESC`.
  - Append-only audit: Zero update or delete operations are exposed.
- **Response**: `HTTP 200 OK`
  - Envelope: `PaginatedResponse[AdministrativeActionDTO]`
  - Schema:
    ```json
    {
      "meta": { ... },
      "pagination": { ... },
      "items": [
        {
          "id": "6d7e8f9a-0b1c-2d3e-4f5a-6b7c8d9e0f1a",
          "admin_user_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
          "action_type": "assign_role",
          "target_type": "user",
          "target_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
          "description": "Assigned role 'support_agent' to user",
          "metadata_json": "{\"role_name\": \"support_agent\", \"role_id\": \"9c8b7a6d-5e4f-3a2b-1c0d-9e8f7a6b5c4d\"}",
          "performed_at": "2026-11-11T17:35:00.000Z"
        }
      ]
    }
    ```
- **Error Responses**:
  - `401 Unauthorized`: Unauthenticated.
  - `403 Forbidden`: Unauthorized role (non-admin, non-compliance).
  - `422 Unprocessable Entity`: Malformed date or pagination parameters.

---

## 5. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|---|---|---|---|---|---|---|
| 1 | Staff Management | Staff Directory Query | Retrieve paginated list of staff members with role, status, and search filters | `page`, `page_size`, `role`, `status`, `search` | `PaginatedResponse[StaffMemberDTO]` | HTTP 401, 403, 422 | `docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md:243-247`, `14_Authorization_Matrix.md:55` |
| 2 | Staff Management | Staff Member Onboarding | Provision central user account with staff profile and assigned operational role(s) | `StaffCreateRequest` (email, password, first_name, last_name, phone, roles, account_status) | `StandardResponse[StaffMemberDTO]` (HTTP 201) | HTTP 400 (bad role), 401, 403, 409 (duplicate email), 422 | `01_BE_WS12_Detailed_Engineering_Specification.md:243-247`, `database/src/psychhub_db/models/identity/__init__.py:33-107` |
| 3 | Staff Management | Staff Detail Inspection | Retrieve complete staff profile, assigned roles with metadata, and status history | `user_id: UUID` | `StandardResponse[StaffDetailDTO]` | HTTP 401, 403, 404, 422 | `01_BE_WS12_Detailed_Engineering_Specification.md:243-247` |
| 4 | Staff Lifecycle | Account Status & Session Revocation | Mutate account status (`active`, `suspended`, `deactivated`) with immediate server-side session killswitch | `user_id: UUID`, `StaffStatusUpdateRequest` (status, reason, revoke_all_sessions) | `StandardResponse[StaffStatusUpdateResponseDTO]` | HTTP 400 (bad transition), 401, 403 (self-mod), 404, 409 (legal hold) | `01_BE_WS12_Detailed_Engineering_Specification.md:120-149`, `12_API_and_Event_Contract_Catalogue.md:83-109` |
| 5 | Staff RBAC | Operational Role Assignment | Grant operational role to user with anti-self-elevation 403 guard | `user_id: UUID`, `StaffRoleAssignRequest` (role_name) | `StandardResponse[StaffRoleAssignmentDTO]` | HTTP 400 (bad role), 401, 403 (anti-self-elevation / safeguarding), 404, 409 (duplicate) | `01_BE_WS12_Detailed_Engineering_Specification.md:172-177`, `14_Authorization_Matrix.md:58`, `16_Test_Scenarios_and_Acceptance_Criteria.md:31-42` |
| 6 | Staff RBAC | Operational Role Revocation | Revoke assigned operational role from staff member | `user_id: UUID`, `role_name: string` | `StandardResponse[StaffRoleRevocationDTO]` | HTTP 400 (last admin), 401, 403, 404 | `01_BE_WS12_Detailed_Engineering_Specification.md:172-177`, `14_Authorization_Matrix.md:58` |
| 7 | Account Security | Brute-Force Lockout Reset | Reset consecutive failed login attempts and unlock account | `user_id: UUID`, `UserUnlockRequest` (verification_method, verification_reference, reason) | `StandardResponse[UserUnlockResponseDTO]` | HTTP 401, 403, 404 | `01_BE_WS12_Detailed_Engineering_Specification.md:144-163`, `12_API_and_Event_Contract_Catalogue.md:111-133`, `16_Test_Scenarios_and_Acceptance_Criteria.md:43-55` |
| 8 | Configuration | Dynamic Platform Settings Query | Inspect typed platform configuration store with automatic secret masking | `setting_type`, `prefix`, `include_sensitive` | `StandardResponse[List[PlatformSettingDTO]]` | HTTP 401, 403 | `01_BE_WS12_Detailed_Engineering_Specification.md:179-221`, `14_Authorization_Matrix.md:51` |
| 9 | Configuration | Platform Setting Update & Upsert | Update or insert typed setting with strict type casting and secret audit hashing | `setting_key: string`, `PlatformSettingUpdateRequest` (setting_value, setting_type, description, is_sensitive) | `StandardResponse[PlatformSettingDTO]` | HTTP 400 (type mismatch), 401, 403 | `01_BE_WS12_Detailed_Engineering_Specification.md:179-221`, `14_Authorization_Matrix.md:52` |
| 10 | Announcements | Admin Announcement Directory | List all platform banners with type, audience, and active filters | `page`, `page_size`, `announcement_type`, `target_audience`, `is_active` | `PaginatedResponse[AnnouncementDTO]` | HTTP 401, 403, 422 | `01_BE_WS12_Detailed_Engineering_Specification.md:222-237`, `14_Authorization_Matrix.md:53` |
| 11 | Announcements | Announcement Scheduling | Create and publish broadcast banner alert with audience segmentation | `AnnouncementCreateRequest` (title, body, announcement_type, target_audience, is_active, starts_at, ends_at) | `StandardResponse[AnnouncementDTO]` (HTTP 201) | HTTP 400 (ends_at <= starts_at), 401, 403, 422 | `01_BE_WS12_Detailed_Engineering_Specification.md:222-237`, `14_Authorization_Matrix.md:53` |
| 12 | Audit Integrity | Operational Action Log Inspection | Query immutable audit log of staff mutations with index-backed filters | `page`, `page_size`, `admin_user_id`, `action_type`, `target_type`, `target_id`, `from_date`, `to_date` | `PaginatedResponse[AdministrativeActionDTO]` | HTTP 401, 403, 422 | `01_BE_WS12_Detailed_Engineering_Specification.md:164-175`, `14_Authorization_Matrix.md:88-89` |
| 13 | Cross-Domain Compatibility | User Account Status Alias | Canonical alias endpoint `PATCH /api/v1/admin/users/{user_id}/status` | Same as Endpoint 4 | Same as Endpoint 4 | Same as Endpoint 4 | `12_API_and_Event_Contract_Catalogue.md:84-109` |
| 14 | Cross-Domain Compatibility | Account Lockout Reset Alias | Canonical alias endpoint `POST /api/v1/admin/users/{user_id}/reset-lockout` | Same as Endpoint 7 | Same as Endpoint 7 | Same as Endpoint 7 | `12_API_and_Event_Contract_Catalogue.md:111-133` |
| 15 | Cross-Domain Compatibility | Settings Query Alias | Canonical alias endpoint `GET /api/v1/admin/settings` | Same as Endpoint 8 | Same as Endpoint 8 | Same as Endpoint 8 | `01_BE_WS12_Detailed_Engineering_Specification.md:218` |

---

## 6. Edge Cases & Boundary Conditions

| # | Feature | Input / Condition | Observed / Required Behavior |
|---|---|---|---|
| 1 | Staff Listing | `page=0` or `page=-1` | Rejected with HTTP 422 Validation Error (`page must be >= 1`). |
| 2 | Staff Listing | `page_size=101` | Rejected with HTTP 422 Validation Error (`page_size must be <= 100`). |
| 3 | Staff Listing | `search` containing `%` or `_` SQL wildcards | System safely escapes wildcards prior to executing ILIKE query, preventing wildcard injection and full-table scan DOS. |
| 4 | Staff Onboarding | Email differing only by casing (e.g. `Staff@PsychHub.KE`) | Collision detected on unique index `ix_users_lower_email` (`lower(email)`); rejected with HTTP 409 Conflict (`code="EMAIL_ALREADY_EXISTS"`). |
| 5 | Staff Onboarding | Password length < 12 characters | Rejected with HTTP 422 Validation Error (`String should have at least 12 characters`). |
| 6 | Staff Onboarding | Attempting to assign `super_admin` role | Rejected with HTTP 400 Bad Request (`code="ERR_DEPRECATED_ROLE"`). |
| 7 | Staff Status Mutation | Administrator attempting to suspend or deactivate their own account (`user_id == principal.id`) | Rejected with HTTP 403 Forbidden (`code="ERR_SELF_MODIFICATION_PROHIBITED"`). |
| 8 | Staff Status Mutation | Account status transition to `deactivated` while user has active legal hold in `data_retention_holds` | Rejected with HTTP 409 Conflict (`code="ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION"`). Absolute legal hold overrides soft-deletion. |
| 9 | Staff Status Mutation | Account status transition to `suspended` | Atomically executes `UPDATE auth_sessions SET is_revoked = TRUE ... WHERE user_id = :id AND is_revoked = FALSE`. All subsequent requests with existing tokens immediately return HTTP 401. |
| 10 | Staff Role Assignment | Administrator assigning any role to their own user ID (`user_id == principal.id`) | Rejected with HTTP 403 Forbidden (`code="ERR_SELF_ROLE_ELEVATION_PROHIBITED"`). Separation of duties prevents self-elevation. |
| 11 | Staff Role Assignment | Assigning `safeguarding_lead` or `safeguarding_officer` through `/administration/staff/{user_id}/roles` | Rejected with HTTP 403 Forbidden (`code="ERR_SAFEGUARDING_ISOLATION_VIOLATION"`). Safeguarding roles cannot be self-assigned or provisioned via general administration. |
| 12 | Staff Role Assignment | Assigning a role that the user already holds | Violates unique constraint `uq_user_roles_user_role`; rejected with HTTP 409 Conflict (`code="DUPLICATE_ROLE_ASSIGNMENT"`). |
| 13 | Staff Role Revocation | Revoking the sole remaining `platform_admin` on the platform | Rejected with HTTP 400 Bad Request (`code="ERR_LAST_ADMIN_REVOCATION_PROHIBITED"`). Prevents platform lockout. |
| 14 | Account Lockout Reset | Calling unlock on an account that is already unlocked (`failed_login_attempts == 0` and `locked_until is None`) | Operation is idempotent: sets `failed_login_attempts = 0`, returns HTTP 200 OK (`account_unlocked = true`), and logs administrative action. |
| 15 | Platform Settings Query | Sensitive setting with `is_sensitive == True` | `setting_value` is strictly redacted to `"********"` in the response payload. |
| 16 | Platform Setting Update | Setting `setting_type = 'integer'` with `setting_value = '12.5'` or `'abc'` | Rejected with HTTP 400 Bad Request (`code="ERR_SETTING_TYPE_MISMATCH"`). Floats and strings cannot be cast to integer. |
| 17 | Platform Setting Update | Setting `setting_type = 'boolean'` with `setting_value = 'enabled'` | Rejected with HTTP 400 Bad Request (`code="ERR_SETTING_TYPE_MISMATCH"`). Permissible boolean literals: `true`, `false`, `1`, `0`, `yes`, `no`, `t`, `f`. |
| 18 | Platform Setting Update | Setting `setting_type = 'json'` with `setting_value = '{"unclosed":'` | Rejected with HTTP 400 Bad Request (`code="ERR_SETTING_TYPE_MISMATCH"`). Invalid JSON syntax is caught before persistence. |
| 19 | Platform Setting Update | Updating an existing sensitive setting while submitting `setting_value = "********"` | The service recognizes the mask literal and preserves the existing raw secret in the database instead of overwriting it with the mask. |
| 20 | Platform Setting Update | Logging setting update in `administrative_actions` when `is_sensitive == True` | Secret is NOT written to `metadata_json`; recorded as `{"is_sensitive": true, "checksum": sha256(val)}` to guarantee zero credential leakage into logs. |
| 21 | Announcement Creation | `ends_at <= starts_at` (e.g. ends in the past relative to starts) | Rejected with HTTP 400 Bad Request (`code="ERR_INVALID_TIME_RANGE"`). `ends_at` must be strictly greater than `starts_at`. |
| 22 | Announcement Creation | `announcement_type` outside `('info', 'warning', 'maintenance', 'feature')` | Rejected with HTTP 422 Validation Error per Pydantic model and check constraint `ck_announcements_ck_announcement_type`. |
| 23 | Announcement Creation | `target_audience` outside `('all', 'professionals', 'clients', 'staff')` | Rejected with HTTP 422 Validation Error per Pydantic model and check constraint `ck_announcements_ck_announcement_audience`. |
| 24 | Operational Actions Log | Querying log as `support_agent`, `content_moderator`, or non-staff | Rejected with HTTP 403 Forbidden. Audit inspection is strictly restricted to `platform_admin` and `compliance_officer`. |
| 25 | Operational Actions Log | Modification attempt (e.g. `PUT /actions/{id}` or `DELETE /actions/{id}`) | HTTP 405 Method Not Allowed. Zero mutation endpoints exist; table is append-only. |

---

## 7. Implementation Blueprint for M1 Workers

To ensure seamless integration and avoid duplicate implementations, the M1 implementation worker should follow this precise module layout:

```
backend/app/modules/administration/
├── __init__.py           # Exports router and safeguarding_router
├── router.py             # Route handlers for all 12 scoped endpoints
├── schemas.py            # Pydantic request and response models
├── service.py            # AdministrationService (business logic, validations, audit logging)
└── interfaces.py         # IAdministrationDomainService contract
```

### Route Mount Registration in `backend/app/api/v1/api_router.py`:
```python
from backend.app.modules.administration.router import router as administration_router
api_router.include_router(administration_router)
```

With `api_router.prefix = "/api/v1"` and `router.prefix = "/administration"`, all routes mount cleanly at:
- `/api/v1/administration/staff`
- `/api/v1/administration/staff/{user_id}`
- `/api/v1/administration/staff/{user_id}/status`
- `/api/v1/administration/staff/{user_id}/roles`
- `/api/v1/administration/staff/{user_id}/roles/{role_name}`
- `/api/v1/administration/users/{user_id}/unlock`
- `/api/v1/administration/platform-settings`
- `/api/v1/administration/platform-settings/{setting_key}`
- `/api/v1/administration/announcements`
- `/api/v1/administration/actions`
And alias routes under `/admin/*` can be registered on the same router or secondary alias router for 100% specification compatibility.
