# Handoff Report: Milestone M1 (Administrative RBAC, Staff Management & Privilege Protection)

**From**: `explorer_m1_rbac_staff`  
**To**: Parent Orchestrator (`5f3c9095-0f07-4c40-8866-94027fd8abdb`) / M1 Implementation Worker  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_rbac_staff\`  
**Date**: 2026-11-11T17:28:00Z  
**Type**: Hard Handoff (Investigation Complete)  

---

## 1. Observation

1. **Database Schema & Models Baseline**:
   - `database/src/psychhub_db/models/identity/__init__.py:33-61`: `User` model defines `account_status` (check constraint `IN ('pending_verification', 'active', 'suspended', 'deactivated')`), `failed_login_attempts` (`INTEGER`, default 0), and `locked_until` (`DateTime(timezone=True)`, nullable).
   - `database/src/psychhub_db/models/identity/__init__.py:82-90`: `Role` model defines `id: UUID`, `name: String(64)` (unique), `description: Text`, `is_system_role: Boolean`.
   - `database/src/psychhub_db/models/identity/__init__.py:92-107`: `UserRole` model defines `user_id: UUID`, `role_id: UUID`, `assigned_at: DateTime`, `assigned_by_user_id: UUID` with unique constraint `uq_user_roles_user_role`.
   - `database/src/psychhub_db/models/identity/__init__.py:109-122`: `AuthSession` defines `session_token_hash`, `is_revoked: Boolean`, `revoked_at: DateTime`, `revocation_reason: String(128)`.
   - `database/src/psychhub_db/models/identity/__init__.py:137-147`: `AccountStatusHistory` defines `user_id`, `old_status`, `new_status`, `reason`, `changed_by_user_id`, `changed_at`.
   - `database/src/psychhub_db/models/administration/__init__.py:744-772`: `AdministrativeAction` defines `admin_user_id`, `action_type`, `target_type`, `target_id`, `description`, `metadata_json`, `performed_at`.
   - `database/src/psychhub_db/models/audit/__init__.py`: `DataRetentionHold` defines `target_entity_type`, `target_entity_id`, `hold_type`, `is_active`.
   - All above tables are created and migrated in Alembic revision `031e6e8c762e_initial_schema.py`.

2. **Group B Identity Service & Session Revocation**:
   - `backend/app/modules/identity/service.py:352-386`:
     ```python
     @classmethod
     def revoke_all_user_sessions(cls, db: Session, user_id: UUID, reason: str = "user_revoked_all", ip_address: str = "127.0.0.1", user_agent: Optional[str] = None) -> int:
     ```
     Sets `is_revoked = True`, `revoked_at = now()`, `revocation_reason = reason` on all active sessions for `user_id`, and adds a `SecurityEvent`.
   - `backend/app/modules/identity/service.py:62-74`: `IdentityService._ensure_role(db, role_name)` looks up `Role` by name or creates it dynamically.

3. **Authentication & Authorization Dependencies Baseline**:
   - `backend/app/api/dependencies/auth.py:163-178`: Queries `AuthSession` with `is_revoked.is_(False)` and `expires_at > now`. If `is_revoked == True`, raises HTTP 401 `INVALID_OR_EXPIRED_SESSION`.
   - `backend/app/api/dependencies/auth.py:205-206`:
     ```python
     if user.account_status in ("suspended", "deactivated"):
         raise AccountStatusError(user.account_status)
     ```
     Raises HTTP 403 Forbidden if user is suspended or deactivated.
   - `backend/app/api/dependencies/auth.py:288-296`:
     ```python
     def require_roles(*roles_args):
         ...
         def _role_checker(principal: AuthenticatedPrincipal = Depends(require_active_principal)):
             if principal.has_role("platform_admin") or principal.has_role("super_admin"):
                 return principal
             if not any(principal.has_role(role) for role in allowed_roles):
                 raise PermissionDeniedError(f"Operation requires one of roles: {allowed_roles}")
             return principal
     ```
     Observed that `require_roles` contains a hardcoded wildcard bypass for `platform_admin` and `super_admin`.

4. **Administration Module State**:
   - `backend/app/modules/administration/router.py`: Contains empty stubs (`router` with prefix `"/administration"`, `safeguarding_router` with prefix `"/safeguarding"`).
   - `backend/app/modules/administration/interfaces.py`: Contains empty `IAdministrationDomainService`.
   - `backend/app/modules/administration/__init__.py`: Exports only stub routers.
   - `backend/app/api/v1/api_router.py`: Administration routers are currently NOT mounted in `api_router`.

5. **Test Harness Verification**:
   - Test command: `database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_b02_roles_and_authorization.py -v`.
   - Result: 4 passed in 4.96 seconds. Test suite and DB session mocking via SQLite in-memory and PostgreSQL fallback operate reliably.

---

## 2. Logic Chain

1. **Zero Auth Duplication Principle**:
   - Observation 1 and 2 establish that `User`, `Role`, `UserRole`, `AuthSession`, and `AccountStatusHistory` exist in the authoritative database package, and `IdentityService` already provides `register_user`, `_ensure_role`, and `revoke_all_user_sessions`.
   - Therefore, Group F must NOT create parallel administrator tables (e.g. `admins`) or separate auth session tokens. Staff accounts are central `User` accounts assigned operational roles.

2. **Immediate Session Revocation on Staff Status Changes**:
   - When a staff member is suspended (`account_status = 'suspended'`) or deactivated, calling `IdentityService.revoke_all_user_sessions(db, target_user_id, reason)` immediately sets `AuthSession.is_revoked = True` for all active sessions of that user (Observation 2).
   - When that staff member makes their next request, `get_current_principal` will reject their session with HTTP 401 (Observation 3). Even if they present a valid unrevoked token, line 205 of `auth.py` checks `user.account_status` and raises HTTP 403 `AccountStatusError`.
   - Therefore, status transitions combined with `revoke_all_user_sessions` provide immediate, guaranteed server-side session termination.

3. **Vulnerability in Generic `require_roles` & Dedicated Safeguarding Guards**:
   - Observation 3 shows that `require_roles` automatically returns `principal` if `principal.has_role("platform_admin")`.
   - Under BE-WS12 §3.2 and Group F acceptance criteria, `platform_admin` is strictly prohibited from accessing confidential safeguarding cases or clinical records.
   - If safeguarding routes used generic `require_roles("safeguarding_lead")`, `platform_admin` would bypass the check.
   - Therefore, dedicated guards (`require_safeguarding_lead`, `require_safeguarding_access`) that inspect roles without wildcard bypasses are mandatory to protect safeguarding isolation.

4. **Deprecation of `super_admin`**:
   - The monolithic `super_admin` role violates least privilege and Kenya DPA requirements.
   - Under M1 Feature 1, `super_admin` must be permanently deprecated: `POST /api/v1/admin/users/{user_id}/roles` must reject any request to assign `super_admin` with HTTP 400 Bad Request, and no administrative route should grant access based on `super_admin`.

5. **Anti-Self-Elevation Invariants**:
   - To prevent privilege escalation and circumventing disciplinary suspensions, administrators must be barred from self-modifying their roles, self-changing their account status, or self-unlocking locked accounts (`target_user_id == principal.id`).
   - Furthermore, `platform_admin` must NOT be allowed to assign `safeguarding_lead` or `safeguarding_officer` roles, as that would enable an admin to elevate into confidential safeguarding data.

6. **Lockout Management**:
   - Observation 1 shows `users.failed_login_attempts` and `users.locked_until`. When $\ge 5$ failures occur, login is blocked with HTTP 423.
   - Feature 7 requires `platform_admin` or `support_agent` to be able to reset this via `POST /api/v1/admin/users/{user_id}/reset-lockout`, which atomically clears `failed_login_attempts = 0`, `locked_until = None`, and logs the action in `administrative_actions`.

---

## 3. Caveats

1. **Alembic Head Revision Application on Live DB**:
   - As documented in `db_survey_report.md`, migration `e1a06b1e7c00_add_outbox_events_table.py` is present in the repository but has not been applied to the live PostgreSQL instance (`localhost:5432`). However, all M1 tables (`users`, `roles`, `user_roles`, `account_status_history`, `administrative_actions`, `auth_sessions`) were created in the base migration `031e6e8c762e` and are fully available on the live DB.
2. **PostgreSQL Safeguarding RLS Policy Bug in `apply_rls.py`**:
   - `apply_rls.py` currently hardcodes `super_admin` in `p_safeguarding_cases_access` and omits `safeguarding_lead`. While the application-layer dedicated guards protect safeguarding endpoints at the API gateway in M1, a separate database-level policy update is recommended for M3.
3. **Dual URL Prefixes**:
   - Specifications alternate between `/api/v1/admin/*` and `/api/v1/administration/*`. To guarantee 100% test scenario compatibility, the router should support both prefixes.

---

## 4. Conclusion

Milestone M1 (Features 1–7) is fully specified and architecturally ready for implementation:
1. **No New Migrations Needed**: All required entities (`users`, `roles`, `user_roles`, `account_status_history`, `administrative_actions`, `data_retention_holds`) already exist in `psychhub_db`.
2. **Strict File Ownership**: Implementation should occur exclusively in:
   - `backend/app/modules/administration/schemas.py`
   - `backend/app/modules/administration/dependencies.py`
   - `backend/app/modules/administration/service.py`
   - `backend/app/modules/administration/router.py`
   - `backend/app/modules/administration/__init__.py`
   - `backend/app/api/v1/api_router.py` (mount router)
   - `backend/tests/unit/test_f01_admin_rbac.py`
3. **Anti-Escalation & Safeguarding Enforced**: Dedicated guards eliminate the `platform_admin` bypass on safeguarding routes, self-modification is rejected with HTTP 403, and `super_admin` assignment is rejected with HTTP 400.

---

## 5. Verification Method

1. **Unit & Integration Test Suite**:
   Create and execute `backend/tests/unit/test_f01_admin_rbac.py` using:
   ```bash
   database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_f01_admin_rbac.py -v
   ```
2. **Required Passing Test Invariants**:
   - `test_superadmin_role_deprecation`: `POST /api/v1/admin/users/{id}/roles` with `role_name="super_admin"` returns HTTP 400.
   - `test_eight_operational_roles_assignment`: Assigning any of the 8 roles succeeds; duplicate returns HTTP 409.
   - `test_staff_suspension_immediate_session_revocation`: Suspending an active user calls `revoke_all_user_sessions`; subsequent requests with existing token return HTTP 401; record written in `account_status_history`.
   - `test_active_retention_hold_blocks_deactivation`: Deactivating a user with an active hold in `data_retention_holds` returns HTTP 409.
   - `test_anti_self_elevation`: Staff member calling `/roles`, `/status`, or `/reset-lockout` on their own ID returns HTTP 403.
   - `test_safeguarding_role_escalation_protection`: Non-DSL caller assigning `safeguarding_lead` or `safeguarding_officer` returns HTTP 403.
   - `test_brute_force_lockout_and_administrative_unlock`: Locked user returns HTTP 423; support agent unlocks via `/reset-lockout`; counters reset; audit row in `administrative_actions`.
   - `test_sole_platform_admin_protection`: Removing `platform_admin` from sole administrator returns HTTP 409.
