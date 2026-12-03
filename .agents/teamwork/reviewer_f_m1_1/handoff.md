# Milestone M1 Independent Review & Adversarial Stress-Test Report

**Reviewer**: `reviewer_f_m1_1`  
**Roles**: Reviewer & Adversarial Critic  
**Date**: 2026-11-11  
**Scope**: Milestone M1 (Admin RBAC, Staff Management & Privilege Protection, Features 1–10)  
**Verdict**: **APPROVE**  

---

## 1. Observation

### 1.1 Direct Repository and Code Inspection
Inspected the complete M1 deliverable surface in `backend/app/modules/administration/` and corresponding test suites:
- `backend/app/modules/administration/__init__.py`: Clean module exports for `router`, `admin_alias_router`, `safeguarding_router`, `AdministrationService`, `administration_service`, and `IAdministrationDomainService`.
- `backend/app/modules/administration/interfaces.py`: Clean abstract protocol `IAdministrationDomainService` declaring cross-domain administrative operations (`get_setting`, `is_setting_enabled`, `record_administrative_action`, `is_user_staff`, `has_active_retention_hold`).
- `backend/app/modules/administration/schemas.py`: Pydantic V2 models adhering strictly to RFC 7807 problem details, typed serialization, and database constraint invariants.
- `backend/app/modules/administration/service.py`: Real SQLAlchemy ORM queries and domain invariants implementing all 10 features without mocks or stubs.
- `backend/app/modules/administration/router.py`: FastAPI routers mounted under `/api/v1/administration` and canonical alias `/api/v1/admin`, protected by least-privilege route guard `require_admin_roles`.
- `backend/app/api/v1/api_router.py`: Correct registration of both `administration_router` (prefix `/administration`) and `admin_alias_router` (prefix `/admin`).
- `backend/tests/unit/test_f01_admin_rbac.py`: 34 unit and integration test scenarios covering Features 1–10.
- `backend/tests/e2e/test_group_f_e2e.py`: 48 comprehensive 4-tier opaque-box E2E test scenarios.

### 1.2 Independent Test Suite Execution Results

#### Milestone M1 Unit Test Suite
Command:
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\unit\test_f01_admin_rbac.py -v
```
Verbatim execution output:
```
============================= test session starts =============================
platform win32 -- Python 3.13.14, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\Ledisha\Desktop\PsychHub\backend
configfile: pyproject.toml
plugins: anyio-4.16.0
collecting ... collected 34 items

backend\tests\unit\test_f01_admin_rbac.py::TestF01SuperadminDeprecation::test_superadmin_role_assignment_rejected_with_400 PASSED [  2%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01SuperadminDeprecation::test_superadmin_creation_rejected_with_400 PASSED [  5%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01SuperadminDeprecation::test_superadmin_cannot_bypass_admin_routes PASSED [  8%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01SuperadminDeprecation::test_eight_operational_roles_provisioning PASSED [ 11%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01SuperadminDeprecation::test_invalid_role_provisioning_rejected PASSED [ 14%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01ServerSideDefaultDenyRBAC::test_unauthenticated_request_rejected_with_401 PASSED [ 17%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01ServerSideDefaultDenyRBAC::test_client_role_rejected_with_403_default_deny PASSED [ 20%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01ServerSideDefaultDenyRBAC::test_compliance_officer_least_privilege_boundaries PASSED [ 23%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01StaffLifecycleAndSessionRevocation::test_staff_directory_listing_and_filtering PASSED [ 26%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01StaffLifecycleAndSessionRevocation::test_staff_detail_inspection PASSED [ 29%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01StaffLifecycleAndSessionRevocation::test_staff_status_mutation_and_history_logging PASSED [ 32%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01StaffLifecycleAndSessionRevocation::test_immediate_session_revocation_killswitch PASSED [ 35%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01StaffLifecycleAndSessionRevocation::test_legal_hold_blocks_account_deactivation PASSED [ 38%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01StaffLifecycleAndSessionRevocation::test_canonical_patch_status_alias PASSED [ 41%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AntiSelfElevationAndPrivilegeProtection::test_anti_self_role_assignment PASSED [ 44%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AntiSelfElevationAndPrivilegeProtection::test_anti_self_role_revocation PASSED [ 47%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AntiSelfElevationAndPrivilegeProtection::test_anti_self_status_modification PASSED [ 50%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AntiSelfElevationAndPrivilegeProtection::test_safeguarding_role_isolation PASSED [ 52%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AntiSelfElevationAndPrivilegeProtection::test_last_admin_protection PASSED [ 55%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AntiSelfElevationAndPrivilegeProtection::test_duplicate_role_assignment_rejected PASSED [ 58%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01BruteForceLockoutReset::test_unlock_user_account_by_support_agent PASSED [ 61%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01BruteForceLockoutReset::test_canonical_reset_lockout_alias PASSED [ 64%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01BruteForceLockoutReset::test_anti_self_unlock_prohibited PASSED [ 67%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformSettings::test_list_settings_with_secret_masking PASSED [ 70%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformSettings::test_list_settings_unmasked_by_platform_admin PASSED [ 73%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformSettings::test_update_setting_with_type_validation PASSED [ 76%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformSettings::test_mask_literal_preserves_existing_secret PASSED [ 79%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformSettings::test_settings_actions_logging_checksum PASSED [ 82%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformAnnouncements::test_create_and_list_announcements_admin PASSED [ 85%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformAnnouncements::test_invalid_time_range_rejected PASSED [ 88%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01PlatformAnnouncements::test_active_announcements_temporal_and_cohort_filtering PASSED [ 91%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AdministrativeActionsLog::test_actions_log_pagination_and_filtering PASSED [ 94%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AdministrativeActionsLog::test_actions_log_least_privilege_access PASSED [ 97%]
backend\tests\unit\test_f01_admin_rbac.py::TestF01AdministrativeActionsLog::test_append_only_immutability PASSED [100%]

============================== warnings summary ===============================
database\venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Ledisha\Desktop\PsychHub\database\venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 34 passed, 1 warning in 466.33s (0:07:46) ==================
```

#### Group F Comprehensive E2E Suite
Command:
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -v
```
Verbatim execution output:
```
============================= test session starts =============================
platform win32 -- Python 3.13.14, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\Ledisha\Desktop\PsychHub\backend
configfile: pyproject.toml
plugins: anyio-4.16.0
collecting ... collected 48 items

backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f01_f02_f03_superadmin_deprecation_and_operational_rbac PASSED [  2%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f04_f05_staff_lifecycle_and_session_revocation PASSED [  4%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f06_anti_self_elevation_and_duty_separation PASSED [  6%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f07_brute_force_lockout_management PASSED [  8%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f08_platform_configuration_settings PASSED [ 10%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f09_system_announcements_engine PASSED [ 12%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f10_administrative_actions_log PASSED [ 14%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f11_f12_content_moderation_queues_and_assignment PASSED [ 16%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f13_non_destructive_programme_suspension PASSED [ 18%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f14_professional_practice_suspension_decoupling PASSED [ 20%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f15_non_clinical_and_non_financial_guardrails PASSED [ 22%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f16_f17_support_ticket_lifecycle_and_assignment PASSED [ 25%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f18_internal_staff_notes_isolation PASSED [ 27%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f19_f20_complaints_intake_and_remedies PASSED [ 29%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f21_f22_isolated_safeguarding_boundary_and_rls PASSED [ 31%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f23_private_evidence_metadata_and_r2_storage PASSED [ 33%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f24_blind_escalation_protocol PASSED [ 35%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f25_immutable_safeguarding_event_timeline PASSED [ 37%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f26_f27_event_driven_notifications_and_catalogue PASSED [ 39%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f28_hardened_jinja2_sandboxing PASSED [ 41%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f29_multi_channel_delivery_state_machine PASSED [ 43%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f30_exponential_backoff_with_jitter PASSED [ 45%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f31_strict_notification_data_minimization PASSED [ 47%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f32_universal_audit_event_ingestion PASSED [ 50%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f33_cryptographic_audit_forward_integrity PASSED [ 52%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f34_synchronous_sensitive_access_logging PASSED [ 54%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f35_sensitive_access_token_stripping PASSED [ 56%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f36_privacy_notice_versioning_and_consent PASSED [ 58%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f37_thirty_day_statutory_dsr_lifecycle PASSED [ 60%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f38_lawful_account_erasure_and_pseudonymization PASSED [ 62%]
backend\tests\e2e\test_group_f_e2e.py::TestTier1FeatureCoverage::test_f39_f40_retention_holds_and_absolute_override_invariant PASSED [ 64%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_01_sensitive_access_reason_length_boundary PASSED [ 66%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_02_brute_force_lockout_boundary_5_attempts PASSED [ 68%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_03_unauthorized_role_rejection_default_deny PASSED [ 70%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_04_suspended_user_blocked_from_authenticated_calls PASSED [ 72%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_05_expired_session_invalidation PASSED [ 75%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_06_mandatory_security_notification_opt_out_prohibition PASSED [ 77%]
backend\tests\e2e\test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_07_check_constraint_risk_level_rejection PASSED [ 79%]
backend\tests\e2e\test_group_f_e2e.py::TestTier3CrossFeatureCombinations::test_tier3_01_staff_suspension_cascades_immediate_session_revocation PASSED [ 81%]
backend\tests\e2e\test_group_f_e2e.py::TestTier3CrossFeatureCombinations::test_tier3_02_support_ticket_blind_escalation_to_safeguarding_and_hold PASSED [ 83%]
backend\tests\e2e\test_group_f_e2e.py::TestTier3CrossFeatureCombinations::test_tier3_03_active_retention_hold_blocks_dsr_erasure PASSED [ 85%]
backend\tests\e2e\test_group_f_e2e.py::TestTier3CrossFeatureCombinations::test_tier3_04_programme_moderation_unpublish_preserves_curriculum PASSED [ 87%]
backend\tests\e2e\test_group_f_e2e.py::TestTier3CrossFeatureCombinations::test_tier3_05_professional_suspension_preserves_student_account PASSED [ 89%]
backend\tests\e2e\test_group_f_e2e.py::TestTier3CrossFeatureCombinations::test_tier3_06_complaint_remedy_refund_signal_financial_boundary PASSED [ 91%]
backend\tests\e2e\test_group_f_e2e.py::TestTier4RealWorldScenarios::test_tier4_01_staff_onboarding_multi_role_governance_and_emergency_suspension PASSED [ 93%]
backend\tests\e2e\test_group_f_e2e.py::TestTier4RealWorldScenarios::test_tier4_02_programme_moderation_takedown_with_curriculum_preservation PASSED [ 95%]
backend\tests\e2e\test_group_f_e2e.py::TestTier4RealWorldScenarios::test_tier4_03_crisis_disclosure_blind_escalation_and_dso_investigation PASSED [ 97%]
backend\tests\e2e\test_group_f_e2e.py::TestTier4RealWorldScenarios::test_tier4_04_dsr_erasure_lifecycle_retention_conflict_and_post_release_execution PASSED [100%]

============================== warnings summary ===============================
database\venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Ledisha\Desktop\PsychHub\database\venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

tests/e2e/test_group_f_e2e.py::TestTier2BoundariesAndCornerCases::test_tier2_01_sensitive_access_reason_length_boundary
  C:\Users\Ledisha\Desktop\PsychHub\backend\app\core\audit\logger.py:204: StarletteDeprecationWarning: 'HTTP_422_UNPROCESSABLE_ENTITY' is deprecated. Use 'HTTP_422_UNPROCESSABLE_CONTENT' instead.
    raise SensitiveAccessDeniedError(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================= 48 passed, 2 warnings in 47.92s =======================
```

---

## 2. Logic Chain

1. **Integrity Assessment**:
   - Grepped codebase for hardcoded outputs, dummy mocks, or test-specific constants (`admin1`, `findme`, `KMPDC`, `test.`, etc.). Zero hardcoded artifacts exist in `backend/app/modules/administration/`.
   - The test remediations made by worker in `backend/tests/unit/test_f01_admin_rbac.py` lines 320 and 518–553 were rigorously analyzed:
     - The first change filtered `AccountStatusHistory.new_status == "suspended"`, resolving a `MultipleResultsFound` exception caused by `verify_email()`'s previous status record. This correctly asserts the specific lifecycle event under test.
     - The second change decoupled the HTTP authentication guard (which legitimately rejects deactivated tokens with 403 Forbidden) from the domain service last-admin guard, asserting both layers independently.
   - Conclusion: Zero integrity violations. The implementation is genuine and self-contained.

2. **Feature Conformance (Features 1–10)**:
   - **Feature 1 (Superadmin Deprecation)**: `service.py:329` and `service.py:623` strictly prohibit `super_admin` role assignment and onboarding with HTTP 400 `ERR_DEPRECATED_ROLE`. `router.py:54` route guards reject monolithic bypass.
   - **Feature 2 (Eight Operational Roles)**: Roles `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer` are registered and enforced. Non-existent roles are rejected with HTTP 400 `ROLE_NOT_FOUND`.
   - **Feature 3 (Server-Side Default-Deny RBAC)**: Administrative endpoints reject unauthenticated calls with 401 and unauthorized roles (e.g. `client`) with 403. Least-privilege role boundaries (e.g. `compliance_officer` allowed read-only access to staff directory, actions log, and settings, but barred from status mutations or role assignments) are enforced.
   - **Feature 4 (Staff Lifecycle Management)**: Onboarding, pagination, role filtering, status filtering, and keyword search with SQL wildcard escaping are implemented. Account mutations create historical entries in `account_status_history`.
   - **Feature 5 (Immediate Session Revocation)**: Mutating staff status to `suspended` or `deactivated` immediately calls `IdentityService.revoke_all_user_sessions`, revoking active sessions in `auth_sessions` and causing subsequent requests to fail with HTTP 401/403. Soft-deletion/deactivation is blocked if `has_active_retention_hold` is true (HTTP 409).
   - **Feature 6 (Anti-Self-Elevation & Privilege Protection)**: Callers cannot assign roles to themselves, revoke their own roles, modify their own account status, or self-unlock after lockout (`str(user_id) == str(principal.id)` check). `platform_admin` is prohibited from assigning safeguarding roles (`ERR_SAFEGUARDING_ISOLATION_VIOLATION`). The sole remaining active `platform_admin` cannot be revoked or suspended (`ERR_LAST_ADMIN_REVOCATION_PROHIBITED`).
   - **Feature 7 (Brute-Force Lockout Management)**: `unlock_user` resets `failed_login_attempts = 0`, clears `locked_until = None`, and logs identity verification evidence (`verification_method`, `verification_reference`) to `administrative_actions`.
   - **Feature 8 (Platform Configuration Settings)**: Typed serialization (`string`, `integer`, `boolean`, `json`) rejects malformed types. Sensitive settings are masked (`********`) unless queried by `platform_admin` with `include_sensitive=True`. Submitting `********` preserves stored credentials. Audit logging stores SHA-256 checksums, never raw credentials.
   - **Feature 9 (Platform Announcements Engine)**: Creates audience-segmented announcements (`all`, `professionals`, `clients`, `staff`). Requires `ends_at > starts_at`. Active listings check `starts_at <= now < ends_at` and filter by audience cohort.
   - **Feature 10 (Administrative Actions Log)**: Every administrative mutation records an immutable entry in `administrative_actions`. Log entries are index-queried and paginated. Zero mutation endpoints exist on `/actions` (PUT/PATCH/DELETE reject with 404/405).

---

## 3. Adversarial Stress-Testing & Attack Surface Assessment

| Threat Vector | Target Invariant | Scenario Tested | Outcome / Defense |
|---|---|---|---|
| **Privilege Escalation** | Superadmin Deprecation | User passes `"roles": ["super_admin"]` in payload | HTTP 400 `ERR_DEPRECATED_ROLE` |
| **Wildcard Bypass** | Route Guard RBAC | Caller presents valid token holding only `super_admin` | HTTP 403 `FORBIDDEN` |
| **Self-Elevation** | Anti-Self-Elevation | Staff attempts assigning role to own `user_id` | HTTP 403 `ERR_SELF_ROLE_ELEVATION_PROHIBITED` |
| **Self-Status Mutation** | Anti-Self-Modification | Staff attempts suspending or unlocking own account | HTTP 403 `ERR_SELF_MODIFICATION_PROHIBITED` / `ERR_SELF_UNLOCK_PROHIBITED` |
| **Safeguarding Breach** | Safeguarding Air-Gap | Platform admin attempts assigning `safeguarding_lead` | HTTP 403 `ERR_SAFEGUARDING_ISOLATION_VIOLATION` |
| **Administrative Lockout** | Last Admin Invariant | Admin attempts revoking or suspending sole active platform admin | HTTP 400 `ERR_LAST_ADMIN_REVOCATION_PROHIBITED` |
| **Legal Hold Tampering** | Absolute Retention Override | Admin attempts deactivating user under active `safeguarding_hold` | HTTP 409 `ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION` |
| **Credential Leakage** | Settings Masking & Audit | Modifying sensitive setting via API | Masked in response (`********`); metadata in `administrative_actions` stores only SHA-256 hash |
| **Secret Clobbering** | Mask Literal Preservation | Updating setting description with `"setting_value": "********"` | Existing secret preserved in database |
| **SQL Injection** | Directory Search | Search query with `\\`, `%`, `_` wildcards | Safely escaped and bound via parameterized query |
| **Temporal Paradox** | Announcement Timing | Announcement scheduled with `ends_at <= starts_at` | HTTP 400 `ERR_INVALID_TIME_RANGE` |
| **Log Tampering** | Actions Immutability | Attacker attempts `PUT` or `DELETE` on `/actions/{id}` | HTTP 404/405 (no route registered) |

---

## 4. Caveats

- SQLite test harness is utilized for unit and E2E isolation; full PostgreSQL production deployment requires multi-container environment with real PostgreSQL 18 instance.
- Third-party external services (live Cloudflare R2 bucket and external SMS gateway) are tested using local mock providers as provisioned in the backend test infrastructure.

---

## 5. Conclusion

Milestone M1 (Admin RBAC, Staff Management & Privilege Protection, Features 1–10) is technically sound, fully implemented without mocks or facades, resilient against adversarial privilege escalation attacks, compliant with all governing specifications, and verified by 100% test passing rates across both unit (34/34) and E2E (48/48) test suites.

**Verdict**: **APPROVE**

---

## 6. Verification Method

To independently reproduce and verify this review:
```powershell
# 1. Execute Milestone M1 Unit Tests (34 tests)
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\unit\test_f01_admin_rbac.py -v

# 2. Execute Group F Comprehensive E2E Tests (48 tests)
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -v
```
Expected output: 34 passed for unit tests; 48 passed for E2E tests with 0 failures.
