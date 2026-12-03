## 2026-11-11T17:16:59Z

You are explorer_m1_rbac_staff, a technical exploration agent for Milestone M1 (Administrative RBAC, Staff Management & Privilege Protection) of PsychHub Phase 6 Batch 2 — Wave 8 (Group F).

## Working Directory
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_rbac_staff\`
Write all metadata, reports, and progress ONLY within your working directory.

## Authoritative User Request
Read verbatim: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`

## Project Architecture & Prior Survey Context
Read and reference:
- Project Blueprint: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen1\PROJECT.md`
- Backend Survey: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_backend_survey\backend_survey_report.md`
- Database Survey: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_survey_db\db_survey_report.md`
- Spec Mining Report: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\spec_mining_report.md`

## Milestone M1 Investigation Focus (Features 1–7)
Analyze and produce concrete implementation recommendations for:
1. **Administrative RBAC & Role Mapping**:
   - 8 bounded operational roles: `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer`.
   - Complete deprecation of `super_admin`.
   - How to integrate with Group B `UserRole`, `Role`, `AuthenticatedPrincipal`, and `require_active_principal`.
   - Dedicated guards vs generic `require_roles` (ensuring safeguarding separation).
2. **Staff Lifecycle Management**:
   - Status transitions (`active`, `suspended`, `deactivated`) on `users.account_status`.
   - Immediate session revocation: calling `IdentityService.revoke_all_user_sessions(db, user_id, reason)` on suspension/deactivation.
   - Recording status transitions in `account_status_history`.
3. **Privilege Protection & Anti-Self-Elevation**:
   - Preventing staff from modifying their own roles (`target_user_id != principal.id`).
   - Preventing staff from unlocking their own account.
   - Restricting assignment of `safeguarding_lead` / `safeguarding_officer` to prevent unauthorized admin escalation.
4. **Brute-Force Lockout Management**:
   - Resetting `failed_login_attempts` to 0 and `locked_until` to None.
   - Auto-recording `administrative_actions`.

## Deliverables
1. `progress.md` with timestamps.
2. Comprehensive investigation report: `m1_rbac_staff_report.md` in your working directory.
3. Structured `handoff.md` (Observation, Logic Chain, Caveats, Conclusion, Verification Method).
4. Send completion message via `send_message` to parent orchestrator.
Do NOT modify or write source code directly.
