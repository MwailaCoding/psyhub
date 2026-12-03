# Technical Exploration & Architecture Report: Milestone M1 (Administrative RBAC, Staff Management & Privilege Protection)

**Document Identifier**: `PH-P6-B2-M1-RBAC-STAFF-REPORT`  
**Milestone**: M1 (Features 1–7)  
**Author**: `explorer_m1_rbac_staff` (Technical Explorer, Wave 8 — Group F)  
**Parent Orchestrator**: `5f3c9095-0f07-4c40-8866-94027fd8abdb`  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_rbac_staff\`  
**Date / Timestamp**: 2026-11-11T17:27:00Z  
**Classification**: Implementation Blueprint & Technical Architecture Survey  

---

## 1. Executive Summary & Problem Boundary

### 1.1 Scope & Objective
Milestone M1 delivers the core operational, administrative, and access-control foundation for **PsychHub Phase 6 Batch 2 — Wave 8 (Group F)**. This report provides an exhaustive, forensic exploration and concrete implementation recommendations for **Features 1 through 7**:
1. **Feature 1**: Superadmin Deprecation & Least Privilege (BE-WS12 §3.1)
2. **Feature 2**: Eight Discrete Operational Role Definitions (BE-WS12 §3.2)
3. **Feature 3**: Server-Side Default-Deny RBAC & Dedicated Route Guards (BE-WS12 §3.3)
4. **Feature 4**: Staff Lifecycle Management & Status History (BE-WS12 §3.4)
5. **Feature 5**: Immediate Session Revocation Killswitch (BE-WS12 §3.4)
6. **Feature 6**: Anti-Self-Elevation & Separation of Duties Invariants (BE-WS12 §3.5)
7. **Feature 7**: Brute-Force Lockout Management & Administrative Unlocking (BE-WS12 §3.6)

### 1.2 Core Architectural Invariant
PsychHub handles regulated digital mental health consultations, sensitive psychiatric intakes, and statutory child protection / safeguarding incidents governed by the **Kenya Data Protection Act (DPA) 2019**, **Kenya Children Act 2022**, and healthcare licensing boards (**KMPDC**, **KPA**, **KCPA**). In this environment, a monolithic, all-powerful `super_admin` role represents an intolerable compliance and security vulnerability. 

Milestone M1 dismantles the monolithic "superadmin" bypass, decomposing platform administration into eight bounded, least-privilege operational roles, enforcing immediate session invalidation on staff suspension, preventing self-escalation or self-unlocking, and providing dedicated guards that strictly prevent platform administrators from accessing confidential safeguarding cases.

---

## 2. Administrative RBAC & Role Mapping (Features 1, 2 & 3)

### 2.1 Complete Deprecation of `super_admin`
1. **Current Baseline State**:
   - `super_admin` currently appears in `backend/app/api/dependencies/auth.py` lines 122–125 (`ROLE_PERMISSIONS_MAP`), line 291 in `require_roles`, and in `backend/app/core/contracts/auth.py` line 48 in `AuthenticatedPrincipal.primary_role`.
   - In `backend/app/api/dependencies/auth.py:291`:
     ```python
     if principal.has_role("platform_admin") or principal.has_role("super_admin"):
         return principal
     ```
     This creates a blanket wildcard bypass across any endpoint guarded by `require_roles`.
2. **Mandatory Deprecation Invariants**:
   - **Zero Superadmin Assignment**: The role `super_admin` must NOT be assignable via any API endpoint. If an administrator attempts to assign `super_admin` via `POST /api/v1/admin/users/{user_id}/roles`, the service must reject the request with HTTP 400 Bad Request (`code: "ROLE_DEPRECATED"`, detail: `"The 'super_admin' role has been permanently deprecated under least-privilege governance."`).
   - **Deprecation from Role Registry**: In `ROLE_PERMISSIONS_MAP`, the `super_admin` entry should be phased out or emptied of administrative wildcard permissions.
   - **Default-Deny Access**: No endpoint should check for `has_role("super_admin")`. All administrative access must require explicit, least-privilege operational roles.

### 2.2 The Eight Bounded Operational Roles
The 8 operational roles mapped to `psychhub_db.models.identity.Role` are:

| Role Identifier | Operational Title | Primary Domain Boundary | Permitted Capabilities | Prohibited Capabilities (Strictly Enforced) |
|---|---|---|---|---|
| `platform_admin` | Platform Administrator | Platform operations, configuration, announcements, staff provisioning. | Manage user account status (`active`, `suspended`, `deactivated`); reset brute-force lockouts; assign non-safeguarding staff roles; manage `platform_settings`; manage `announcements`; inspect `administrative_actions`. | **CANNOT** view clinical records, therapist session notes, or safeguarding cases/evidence. **CANNOT** verify professional credentials or modify financial ledgers. |
| `compliance_officer` | Regulatory Compliance Officer | Legal compliance, DSR requests, statutory audits, retention holds. | Oversee formal complaints; view user status history; inspect operational and sensitive access logs; trigger/release statutory retention holds; process DSR erasure/access. | **CANNOT** access raw safeguarding clinical evidence. **CANNOT** mutate financial ledgers or publish/unpublish marketplace courses. |
| `credential_verifier` | Credential Verification Specialist | Professional practitioner onboarding, identity validation, license checks. | Review `professional_applications`; verify practicing licenses against KMPDC/KPA/KCPA registries; issue and suspend `professional_authorizations`. | **CANNOT** access customer support tickets, complaints, or safeguarding cases. **CANNOT** modify platform settings or user credentials. |
| `content_moderator` | Content Moderation Specialist | Educational resource reviews, curriculum moderation, course takedowns. | Review flagged `programmes`, `lessons`, `resources`, `profiles`; issue content warnings; suspend programmes (`publication_status = 'suspended'`). | **CANNOT** view client personal details, therapy bookings, support tickets, or safeguarding data. **CANNOT** permanently delete curriculum structures. |
| `support_agent` | Customer Support Specialist | End-user customer support, ticket resolution, lockout resets. | Triage, assign, and respond to `support_tickets`; author internal staff notes (`is_internal_note = True`); execute blind escalation to safeguarding; reset lockouts. | **CANNOT** access safeguarding cases once escalated. **CANNOT** view complaints against professionals. **CANNOT** modify platform settings or user roles. |
| `complaints_officer` | Complaints & Ethics Officer | Client-practitioner disputes, disciplinary investigations, formal sanctions. | Manage `complaints` and `complaint_reviews`; interview parties; recommend practice suspensions; issue warning sanctions; execute blind escalation to safeguarding. | **CANNOT** access safeguarding cases. **CANNOT** directly alter financial ledgers (must issue refund recommendations to Group E). |
| `safeguarding_lead` | Designated Safeguarding Lead (DSL) | Executive crisis oversight, life safety, statutory child/adult protection. | Global visibility over all `safeguarding_cases`, `evidence`, and `events`; assign safeguarding officers; notify Kenyan statutory authorities (Police, CPS); trigger legal holds. | **CANNOT** modify platform settings or user passwords. Operates under strict transaction-local RLS isolation. |
| `safeguarding_officer` | Designated Safeguarding Officer (DSO) | Case-level crisis intervention, clinical risk assessment, protective actions. | Access, document, and manage ONLY safeguarding cases actively assigned via `safeguarding_assignments`; upload evidence metadata to private R2 storage. | **CANNOT** view unassigned safeguarding cases. **CANNOT** access general support tickets, complaints, or platform settings. |

### 2.3 Integration with Group B Identity Architecture
Group F reuses Group B identity components with **zero auth duplication**:
1. **User Entity (`psychhub_db.models.identity.User`)**:
   - Primary key: `id: UUID`.
   - Tracks: `account_status`, `failed_login_attempts`, `locked_until`.
2. **Role Association (`UserRole` & `Role`)**:
   - `UserRole.user_id` -> `users.id`, `UserRole.role_id` -> `roles.id`.
   - `Role.name`: string matching one of the 8 role identifiers.
   - Unique constraint: `uq_user_roles_user_role` (`user_id`, `role_id`).
   - Multi-role union: A staff member can hold multiple roles (e.g., `support_agent` + `credential_verifier`).
3. **Canonical Principal (`AuthenticatedPrincipal`)**:
   - Defined in `backend/app/core/contracts/auth.py`.
   - Attributes: `id`, `email`, `account_status`, `roles: List[str]`, `permissions: Set[str]`.
   - Role check: `principal.has_role(role_name)`.
   - Permission check: `principal.has_permission(permission_name)`.
4. **Registry Harmonization**:
   - In `backend/app/api/dependencies/auth.py`, `ROLE_PERMISSIONS_MAP` must be augmented to include:
     - `complaints_officer` permissions (`complaints:cases:read`, `complaints:cases:investigate`, `complaints:cases:apply_sanction`, etc.).
     - `content_moderator` aliased to `moderator` permissions (`forum:read`, `forum:moderate`, `review:moderate`, `admin:programmes:review`, `admin:programmes:takedown`).
   - In `backend/app/core/contracts/auth.py:47`, update `primary_role` hierarchy:
     ```python
     priority_hierarchy = [
         "platform_admin",
         "safeguarding_lead",
         "compliance_officer",
         "clinical_director",
         "safeguarding_officer",
         "complaints_officer",
         "credential_verifier",
         "content_moderator",
         "moderator",
         "support_agent",
         "financial_controller",
         "professional",
         "client",
     ]
     ```

### 2.4 Dedicated Guards vs. Generic `require_roles` (Safeguarding Isolation)
1. **Vulnerability Identified**:
   In `backend/app/api/dependencies/auth.py` lines 288–296:
   ```python
   def require_roles(*roles_args):
       ...
       def _role_checker(principal = Depends(require_active_principal)):
           if principal.has_role("platform_admin") or principal.has_role("super_admin"):
               return principal
           if not any(principal.has_role(role) for role in allowed_roles):
               raise PermissionDeniedError(f"Operation requires one of roles: {allowed_roles}")
           return principal
       return _role_checker
   ```
   Because `require_roles` automatically passes if `principal.has_role("platform_admin")`, any route using `require_roles("safeguarding_lead")` would inadvertently grant access to `platform_admin`!
2. **Required Implementation Pattern (Dedicated Guards)**:
   Group F must implement dedicated route dependencies in `backend/app/modules/administration/dependencies.py`:
   ```python
   def require_safeguarding_lead(
       principal: AuthenticatedPrincipal = Depends(require_active_principal),
   ) -> AuthenticatedPrincipal:
       """Strict guard: Exclusively Designated Safeguarding Lead. No admin bypass."""
       if not principal.has_role("safeguarding_lead"):
           raise PermissionDeniedError("Access restricted exclusively to Designated Safeguarding Lead.")
       return principal

   def require_safeguarding_access(
       principal: AuthenticatedPrincipal = Depends(require_active_principal),
   ) -> AuthenticatedPrincipal:
       """Strict guard: Certified safeguarding personnel only. No admin bypass."""
       if not (principal.has_role("safeguarding_lead") or principal.has_role("safeguarding_officer")):
           raise PermissionDeniedError("Access restricted exclusively to certified Safeguarding personnel.")
       return principal

   def require_platform_admin(
       principal: AuthenticatedPrincipal = Depends(require_active_principal),
   ) -> AuthenticatedPrincipal:
       """Guard requiring platform_admin."""
       if not principal.has_role("platform_admin"):
           raise PermissionDeniedError("Operation requires 'platform_admin' role.")
       return principal

   def require_lockout_reset_permission(
       principal: AuthenticatedPrincipal = Depends(require_active_principal),
   ) -> AuthenticatedPrincipal:
       """Allows platform_admin or support_agent to reset user account lockouts."""
       if not (principal.has_role("platform_admin") or principal.has_role("support_agent")):
           raise PermissionDeniedError("Operation requires 'platform_admin' or 'support_agent' role.")
       return principal

   def require_user_status_permission(
       principal: AuthenticatedPrincipal = Depends(require_active_principal),
   ) -> AuthenticatedPrincipal:
       """Allows platform_admin or compliance_officer to mutate user status."""
       if not (principal.has_role("platform_admin") or principal.has_role("compliance_officer")):
           raise PermissionDeniedError("Operation requires 'platform_admin' or 'compliance_officer' role.")
       return principal
   ```

---

## 3. Staff Lifecycle Management (Features 4 & 5)

### 3.1 Account Status Transitions & State Machine
The staff lifecycle is governed by the `account_status` column in `users` with allowed values:
`pending_verification`, `active`, `suspended`, `deactivated`.

```
       [ pending_verification ]
                  │
                  ▼ verify_email / verify_phone (Group B)
             [ active ] ◄─────────────────────────┐
                  │                               │
        ┌─────────┴──────────┐                    │ reactivate_account
        ▼                    ▼                    │
  [ suspended ]        [ deactivated ] ───────────┘
```

#### Transition Invariants:
1. **`active` -> `suspended`**:
   - Authorized roles: `platform_admin`, `compliance_officer`.
   - Input: `target_user_id: UUID`, `reason: str`.
   - Side Effects:
     - `users.account_status = 'suspended'`.
     - Record inserted in `account_status_history`.
     - `IdentityService.revoke_all_user_sessions(db, target_user_id, reason=...)` executed immediately.
     - Record inserted in `administrative_actions`.
2. **`suspended` -> `active`**:
   - Authorized roles: `platform_admin`.
   - Input: `target_user_id: UUID`, `reason: str`.
   - Side Effects:
     - `users.account_status = 'active'`.
     - Record inserted in `account_status_history` and `administrative_actions`.
3. **`active` / `suspended` -> `deactivated`**:
   - Authorized roles: `platform_admin`.
   - Precondition Invariant (**Absolute Retention Invariant**):
     Query `data_retention_holds` for active holds on this user:
     ```python
     active_hold = db.execute(
         select(DataRetentionHold).where(
             DataRetentionHold.target_entity_type == "user",
             DataRetentionHold.target_entity_id == str(target_user_id),
             DataRetentionHold.is_active.is_(True),
         )
     ).scalar_one_or_none()
     if active_hold:
         raise ConflictError(
             f"Cannot deactivate user subject to active data retention hold ({active_hold.hold_reference}).",
             code="ACTIVE_RETENTION_HOLD"
         )
     ```
   - Side Effects:
     - `users.account_status = 'deactivated'`.
     - Immediate session revocation via `IdentityService.revoke_all_user_sessions`.
     - Record inserted in `account_status_history` and `administrative_actions`.

### 3.2 Immediate Session Revocation Killswitch
1. **Execution Protocol**:
   When an administrator suspends or deactivates a user account, the service calls:
   ```python
   sessions_revoked_count = IdentityService.revoke_all_user_sessions(
       db=db,
       user_id=target_user_id,
       reason=f"Administrative account {new_status}: {reason}",
       ip_address=request_ip,
       user_agent=request_user_agent,
   )
   ```
2. **Runtime Verification**:
   - In `backend/app/modules/identity/service.py:352`, `revoke_all_user_sessions`:
     - Sets `is_revoked = True`, `revoked_at = NOW()`, `revocation_reason = reason` on all active sessions in `auth_sessions`.
     - Creates a `SecurityEvent(event_type="sessions_revoked_all")`.
   - On any subsequent API request from the target user:
     - `get_current_principal` (`backend/app/api/dependencies/auth.py:164`) queries `AuthSession` with `is_revoked.is_(False)`. Because `is_revoked == True`, it immediately raises HTTP 401 Unauthorized (`"INVALID_OR_EXPIRED_SESSION"`).
     - Furthermore, line 205 checks `user.account_status in ("suspended", "deactivated")` and raises `AccountStatusError` (HTTP 403 Forbidden).
   - This provides **two-layer defense-in-depth**: session token revocation + account status block.

### 3.3 Historical Auditing in `account_status_history`
Every status transition must write an immutable audit row in `psychhub_db.models.identity.AccountStatusHistory`:
- `id`: UUID.
- `user_id`: Target user UUID.
- `old_status`: String (`"active"`, `"suspended"`, etc.).
- `new_status`: String (`"suspended"`, `"active"`, `"deactivated"`).
- `reason`: Mandatory non-empty string explaining the transition.
- `changed_by_user_id`: Acting administrator's user UUID (`principal.id`).
- `changed_at`: UTC timestamp (`datetime.now(timezone.utc)`).

---

## 4. Privilege Protection & Anti-Self-Elevation (Feature 6)

### 4.1 Anti-Self-Mutation Invariants
To prevent rogue administrators or compromised accounts from self-escalating, granting themselves immunity, or unfreezing their own disciplinary sanctions, the following invariants are enforced:

1. **No Self-Role Modification**:
   ```python
   if target_user_id == principal.id:
       raise PermissionDeniedError("Staff members are strictly prohibited from modifying their own roles.")
   ```
   - Attempt to assign or remove roles on `target_user_id == principal.id` returns **HTTP 403 Forbidden** (`code: "FORBIDDEN"`).
2. **No Self-Status Modification**:
   ```python
   if target_user_id == principal.id:
       raise PermissionDeniedError("Staff members are strictly prohibited from modifying their own account status.")
   ```
   - An administrator cannot suspend, reactivate, or deactivate their own account.
3. **No Self-Lockout Reset**:
   ```python
   if target_user_id == principal.id:
       raise PermissionDeniedError("Staff members cannot reset lockouts on their own accounts.")
   ```
   - An administrator cannot clear their own `failed_login_attempts` or `locked_until`.

### 4.2 Safeguarding Role Exclusivity & Escalation Prevention
1. **The Risk**:
   If a `platform_admin` could freely assign `safeguarding_lead` or `safeguarding_officer`, an administrator could grant themselves access to confidential safeguarding cases, bypassing the PostgreSQL RLS boundary.
2. **The Enforcement Rule**:
   - `platform_admin` CANNOT assign `safeguarding_lead` or `safeguarding_officer`.
   - Only an authenticated user currently holding the `safeguarding_lead` role can assign `safeguarding_officer` or transfer `safeguarding_lead`:
     ```python
     if role_name in ("safeguarding_lead", "safeguarding_officer"):
         if not principal.has_role("safeguarding_lead"):
             raise PermissionDeniedError(
                 f"Role '{role_name}' can only be assigned by the Designated Safeguarding Lead."
             )
     ```
   - This ensures air-gapped segregation between general IT administration and child/adult safeguarding operations.

### 4.3 Sole Administrator Protection (Anti-Orphan Invariant)
To prevent accidental platform paralysis:
- When removing the `platform_admin` role from a user or deactivating a `platform_admin` account:
  The service counts all remaining active users with role `platform_admin`:
  ```python
  admin_count_stmt = (
      select(func.count(UserRole.id))
      .join(Role, Role.id == UserRole.role_id)
      .join(User, User.id == UserRole.user_id)
      .where(
          Role.name == "platform_admin",
          User.account_status == "active",
          User.id != target_user_id,
      )
  )
  remaining_admins = db.execute(admin_count_stmt).scalar() or 0
  if remaining_admins == 0:
      raise ConflictError("Cannot remove or deactivate the sole remaining active platform administrator.")
  ```

---

## 5. Brute-Force Lockout Management (Feature 7)

### 5.1 Lockout Mechanism Baseline
- As verified in `backend/app/modules/identity/service.py:268` and `psychhub_db.models.identity.User`:
  - `failed_login_attempts`: integer counter incremented on wrong password.
  - At $\ge 5$ consecutive failures:
    `user.locked_until = now + timedelta(minutes=15)` (or 30 mins per spec).
    `SecurityEvent(event_type="account_locked")` inserted.
    HTTP 423 Locked (`AccountLockedError`) returned.
  - While `user.locked_until > now`, all authentication attempts fail with HTTP 423.

### 5.2 Administrative Unlock Protocol
1. **Endpoint**: `POST /api/v1/admin/users/{user_id}/reset-lockout`  
   *Alias*: `POST /api/v1/admin/users/{user_id}/unlock`
2. **Authorized Roles**: `platform_admin`, `support_agent` (per Authorization Matrix §3 line 57: `admin:users:lockout_reset`).
3. **Execution Logic**:
   ```python
   # 1. Anti-self-unlock invariant
   if target_user_id == principal.id:
       raise PermissionDeniedError("Staff members cannot reset lockouts on their own accounts.")

   # 2. Query target user
   target_user = db.get(User, target_user_id)
   if not target_user:
       raise ResourceNotFoundError("User", str(target_user_id))

   previous_attempts = target_user.failed_login_attempts

   # 3. Atomic reset
   target_user.failed_login_attempts = 0
   target_user.locked_until = None
   target_user.updated_at = datetime.now(timezone.utc)

   # 4. Mandatory audit trail in administrative_actions
   action_log = AdministrativeAction(
       admin_user_id=principal.id,
       action_type="unlock_user_account",
       target_type="user",
       target_id=str(target_user.id),
       description=reason or "Administrative lockout reset following identity verification",
       metadata_json=json.dumps({
           "verification_method": verification_method,
           "verification_reference": verification_reference,
           "previous_failed_attempts": previous_attempts,
       }),
       performed_at=datetime.now(timezone.utc),
   )
   db.add(action_log)
   db.flush()
   ```
4. **Response**: HTTP 200 OK containing:
   ```json
   {
     "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
     "failed_login_attempts": 0,
     "locked_until": null,
     "account_unlocked": true
   }
   ```

---

## 6. Detailed API Contracts & Schemas

### 6.1 Pydantic Request & Response Models (`backend/app/modules/administration/schemas.py`)

```python
"""Pydantic schemas for Platform Administration & Staff RBAC (M1)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, Field


# --- User Status Management Schemas ---

class UserStatusUpdateRequest(BaseModel):
    """Request payload to update user account status."""
    status: str = Field(
        ...,
        description="New account status: 'active', 'suspended', or 'deactivated'",
        example="suspended",
    )
    reason: str = Field(
        ...,
        min_length=5,
        max_length=500,
        description="Mandatory justification for status change",
        example="Suspected credential compromise detected by monitoring",
    )
    revoke_all_sessions: bool = Field(
        default=True,
        description="Whether to immediately revoke all active authentication sessions",
    )


class UserStatusUpdateResponse(BaseModel):
    """Response payload for account status mutation."""
    user_id: UUID
    previous_status: str
    current_status: str
    updated_at: datetime
    sessions_revoked: int


# --- Lockout Management Schemas ---

class ResetLockoutRequest(BaseModel):
    """Request payload for administrative account unlock."""
    verification_method: Optional[str] = Field(
        default="identity_verification",
        description="Channel through which identity was confirmed: phone_callback, id_document, support_ticket",
    )
    verification_reference: Optional[str] = Field(
        default=None,
        description="Reference ticket or document ID proving identity verification",
    )
    reason: Optional[str] = Field(
        default="Administrative lockout reset following identity verification",
        description="Justification note for operational audit log",
    )


class ResetLockoutResponse(BaseModel):
    """Response payload for account unlock."""
    user_id: UUID
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None
    account_unlocked: bool = True


# --- Role Assignment Schemas ---

class AssignRoleRequest(BaseModel):
    """Request payload to assign an operational role."""
    role_name: str = Field(
        ...,
        description="Operational role identifier to assign",
        example="support_agent",
    )
    reason: Optional[str] = Field(
        default=None,
        description="Administrative justification for role grant",
    )


class RemoveRoleResponse(BaseModel):
    user_id: UUID
    role_removed: str
    remaining_roles: List[str]


class UserRoleResponse(BaseModel):
    """Response showing current assigned roles for a user."""
    user_id: UUID
    email: str
    roles: List[str]
    assigned_at: datetime


# --- Staff Inspection Schemas ---

class StaffUserListItem(BaseModel):
    """Summary item for staff listing."""
    id: UUID
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    account_status: str
    roles: List[str]
    failed_login_attempts: int
    locked_until: Optional[datetime] = None
    created_at: datetime


class StaffListResponse(BaseModel):
    items: List[StaffUserListItem]
    total: int
    page: int
    page_size: int


class AdministrativeActionListItem(BaseModel):
    id: UUID
    admin_user_id: UUID
    action_type: str
    target_type: str
    target_id: str
    description: str
    metadata_json: Optional[str] = None
    performed_at: datetime


class AdministrativeActionListResponse(BaseModel):
    items: List[AdministrativeActionListItem]
    total: int
    page: int
    page_size: int
```

---

## 7. Concrete Implementation Recommendations & File Plan

To execute Milestone M1 cleanly while preserving modular boundaries and zero-auth duplication, the following file implementation structure is recommended:

### 7.1 File Modification & Creation Summary

| File Path | Action | Description |
|---|---|---|
| `backend/app/modules/administration/schemas.py` | Create | Pydantic request/response schemas for M1 (status, lockout, roles, staff list, actions). |
| `backend/app/modules/administration/dependencies.py` | Create | Dedicated route guards (`require_platform_admin`, `require_safeguarding_lead`, `require_lockout_reset_permission`, etc.). |
| `backend/app/modules/administration/service.py` | Create | Core `AdministrationService` implementing status transitions, session killswitch, lockout reset, role grants, anti-self-elevation checks, and audit logging. |
| `backend/app/modules/administration/router.py` | Overwrite | Mount M1 endpoints under `/admin` and `/administration`. |
| `backend/app/modules/administration/__init__.py` | Update | Re-export `AdministrationService`, `router`, schemas, and dependencies. |
| `backend/app/api/v1/api_router.py` | Update | Mount `administration_router` so `/api/v1/admin/*` and `/api/v1/administration/*` are live. |
| `backend/app/api/dependencies/auth.py` | Update | Add `complaints_officer` and `content_moderator` to `ROLE_PERMISSIONS_MAP`. |
| `backend/app/core/contracts/auth.py` | Update | Update `primary_role` hierarchy to include `complaints_officer` and `content_moderator`. |
| `backend/tests/unit/test_f01_admin_rbac.py` | Create | Comprehensive unit test suite covering Features 1–7. |

### 7.2 Service Implementation Blueprint (`AdministrationService`)
The service should be implemented in `backend/app/modules/administration/service.py` with the following key methods:

1. `update_user_status(db: Session, principal: AuthenticatedPrincipal, target_user_id: UUID, new_status: str, reason: str, revoke_all_sessions: bool = True) -> UserStatusUpdateResponse`:
   - Enforce anti-self-mutation: `target_user_id != principal.id`.
   - Validate status: must be one of `("active", "suspended", "deactivated")`.
   - If `new_status == "deactivated"`: verify no active `data_retention_holds` exist for this user.
   - If `target_user` has role `platform_admin` and `new_status != "active"`: verify remaining active `platform_admin` count > 0.
   - Mutate `target_user.account_status = new_status`.
   - Insert `AccountStatusHistory` row.
   - If `new_status in ("suspended", "deactivated")` or `revoke_all_sessions`:
     Call `IdentityService.revoke_all_user_sessions(db, target_user_id, reason=f"Account {new_status}: {reason}")`.
   - Insert `AdministrativeAction` row.
   - Return `UserStatusUpdateResponse`.

2. `reset_user_lockout(db: Session, principal: AuthenticatedPrincipal, target_user_id: UUID, verification_method: Optional[str], verification_reference: Optional[str], reason: Optional[str]) -> ResetLockoutResponse`:
   - Enforce anti-self-unlock: `target_user_id != principal.id`.
   - Fetch target user; 404 if not found.
   - Set `target_user.failed_login_attempts = 0`, `target_user.locked_until = None`.
   - Insert `AdministrativeAction(action_type="unlock_user_account", ...)`.
   - Return `ResetLockoutResponse`.

3. `assign_user_role(db: Session, principal: AuthenticatedPrincipal, target_user_id: UUID, role_name: str, reason: Optional[str]) -> UserRoleResponse`:
   - Enforce anti-self-role-mutation: `target_user_id != principal.id`.
   - Reject deprecated `super_admin`: raise HTTP 400 Bad Request.
   - Validate `role_name` in permitted roles:
     `("platform_admin", "compliance_officer", "credential_verifier", "content_moderator", "support_agent", "complaints_officer", "safeguarding_lead", "safeguarding_officer")`.
   - If `role_name in ("safeguarding_lead", "safeguarding_officer")`: verify `principal.has_role("safeguarding_lead")`.
   - Ensure role exists via `IdentityService._ensure_role(db, role_name)`.
   - Check if already assigned; if so, raise HTTP 409 Conflict (`code: "ROLE_ALREADY_ASSIGNED"`).
   - Insert `UserRole(user_id=target_user_id, role_id=role.id, assigned_by_user_id=principal.id)`.
   - Insert `AdministrativeAction(action_type="assign_role", ...)`.
   - Return updated roles.

4. `remove_user_role(db: Session, principal: AuthenticatedPrincipal, target_user_id: UUID, role_name: str, reason: Optional[str]) -> RemoveRoleResponse`:
   - Enforce anti-self-role-mutation: `target_user_id != principal.id`.
   - If `role_name == "platform_admin"`: check sole administrator protection invariant.
   - If `role_name in ("safeguarding_lead", "safeguarding_officer")`: verify `principal.has_role("safeguarding_lead")`.
   - Delete `UserRole` record.
   - Insert `AdministrativeAction(action_type="remove_role", ...)`.
   - Return updated roles list.

---

## 8. Verification Strategy & Test Scenarios

The implementation must be verified via unit, integration, and security tests under `backend/tests/unit/test_f01_admin_rbac.py`.

### 8.1 Test Matrix

| Test Identifier | Test Name | Target Invariant | Expected Behavior |
|---|---|---|---|
| **TC-M1-01** | `test_superadmin_role_deprecation` | Complete deprecation of `super_admin` | Calling `POST /api/v1/admin/users/{id}/roles` with `"super_admin"` returns HTTP 400 Bad Request (`ROLE_DEPRECATED`). |
| **TC-M1-02** | `test_eight_operational_roles_assignment` | Assignment of 8 bounded roles | Each of the 8 roles can be assigned by authorized callers; duplicate assignment returns HTTP 409 Conflict. |
| **TC-M1-03** | `test_staff_suspension_immediate_session_revocation` | Status mutation & session revocation | Suspending staff member writes `account_status_history`, marks `auth_sessions.is_revoked = True`, and immediate subsequent request with old token returns HTTP 401. |
| **TC-M1-04** | `test_active_retention_hold_blocks_deactivation` | Absolute Retention Invariant | When `data_retention_holds` has active hold on user, `PATCH /api/v1/admin/users/{id}/status` with `"deactivated"` returns HTTP 409 Conflict. |
| **TC-M1-05** | `test_anti_self_elevation_role_mutation` | Anti-self-mutation | Administrator calling `POST /api/v1/admin/users/{self_id}/roles` returns HTTP 403 Forbidden. |
| **TC-M1-06** | `test_anti_self_status_mutation` | Anti-self-status | Administrator calling `PATCH /api/v1/admin/users/{self_id}/status` returns HTTP 403 Forbidden. |
| **TC-M1-07** | `test_anti_self_unlock` | Anti-self-unlock | Administrator calling `POST /api/v1/admin/users/{self_id}/reset-lockout` returns HTTP 403 Forbidden. |
| **TC-M1-08** | `test_safeguarding_role_escalation_protection` | Safeguarding exclusivity | `platform_admin` attempting to assign `safeguarding_lead` or `safeguarding_officer` returns HTTP 403 Forbidden. Only `safeguarding_lead` can assign safeguarding roles. |
| **TC-M1-09** | `test_brute_force_lockout_and_administrative_unlock` | Lockout reset | Account locked after 5 failures returns HTTP 423; `support_agent` resets lockout; counter is 0, `locked_until` is None, `administrative_actions` row exists; subsequent login succeeds. |
| **TC-M1-10** | `test_safeguarding_dedicated_guards_reject_platform_admin` | Safeguarding route isolation | `platform_admin` token calling dedicated safeguarding dependency raises HTTP 403 Forbidden, preventing wildcard bypass. |
| **TC-M1-11** | `test_sole_platform_admin_protection` | Orphan admin lockout | Removing `platform_admin` role from the sole remaining administrator returns HTTP 409 Conflict. |

### 8.2 Execution Command
```bash
database/venv/Scripts/python.exe -m pytest backend/tests/unit/test_f01_admin_rbac.py -v
```

---

## 9. Conclusion & Actionable Recommendations

1. **Architecture Ready**: All database models (`User`, `Role`, `UserRole`, `AccountStatusHistory`, `AuthSession`, `AdministrativeAction`, `DataRetentionHold`) are fully present in `psychhub_db`. No new database migrations are needed for M1.
2. **Zero Auth Duplication**: Staff accounts are central `User` records in `users`. Session revocation directly reuses Group B `IdentityService.revoke_all_user_sessions`.
3. **Safeguarding Separation**: Dedicated guards must be introduced in `backend/app/modules/administration/dependencies.py` to prevent the wildcard bypass in `require_roles`.
4. **Implementation Boundaries**: The M1 worker should implement `schemas.py`, `dependencies.py`, `service.py`, `router.py` in `backend/app/modules/administration/`, mount the router in `api_router.py`, and implement `test_f01_admin_rbac.py`.
