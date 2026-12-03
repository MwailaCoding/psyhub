## 2026-11-10T15:50:46Z
You are spec_miner_b_identity (Agent B01/B02 representative in Survey Phase).
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\
Read the original user request at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

Your task is to conduct an exhaustive specification survey for Workstream BE-WS02 (Identity, Authentication & Authorization):
1. Investigate authoritative database models in `database/src/psychhub_db/models/identity/` and related files:
   - Users, user profiles, roles, permissions, user_roles, role_permissions, auth sessions, email verifications, password resets, account status history, and security events.
   - Enums and status types: AccountStatus, SessionStatus, SecurityEventType, TokenType.
   - Look at `database/src/psychhub_db/security/apply_rls.py` and `database/tests/e2e/test_workflow_01_registration_rbac.py`.
2. Inspect existing upstream architecture and contracts:
   - `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
   - `docs/specifications/wave1_group_a/security_foundation_specification.md`
   - `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md`
   - `docs/specifications/wave1_group_a/api_and_dependency_architecture.md`
3. Map every required capability in BE-WS02:
   - Registration and account creation (single identity, client/professional/admin intent without automatic privileges).
   - Login, logout, credential validation with Argon2id (parameters from Group A).
   - Email verification lifecycle and rate-limiting.
   - Password recovery, reset tokens (hashed, single-use, TTL).
   - Secure server-managed browser sessions (HttpOnly, Secure, SameSite cookies, session tokens hashed in DB, idle vs absolute expiry, revocation on password reset / security event).
   - Account profiles and lifecycle (ACTIVE, SUSPENDED, DEACTIVATED, PENDING_VERIFICATION).
   - Role & permission assignment (RBAC matrix, permission inheritance, client/professional/admin separation).
   - Resource-level authorization (RLS context, tenant/user isolation, prevention of horizontal/vertical privilege escalation).
   - Authentication security events logging (failed logins, lockouts, session hijack detection, IP/User-Agent tracking).
   - Age-aware eligibility boundaries: strict boundary (no guardian accounts, no under-13 assumptions, explicit age confirmation flag, unresolved age policy flagged for confirmation).
4. Identify constraints, boundaries, cross-group dependencies (Group A for auth cookies/session middleware/Argon2id, Group F for audit logs/notifications), and open decisions.

Write your exhaustive report to:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md`
Follow the Handoff Protocol (Observation, Logic Chain, Caveats, Conclusion, Verification Method) in your handoff report and notify me via send_message when complete.
