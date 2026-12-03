## 2026-11-10T16:01:24Z

You are worker_b_m1_identity, representing Agents B01 (Registration, Authentication & Sessions) and B02 (Roles, Permissions & Authorization).
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m1_identity\
Read the original user request at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read the project scope and feature inventory at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b\PROJECT.md
Read the comprehensive survey analysis at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP (You own and must author ONLY these 4 files):
1. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\01_BE_WS02_Identity_Authentication_Authorization_Specification.md`
2. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\04_Identity_and_Role_Architecture_Diagram.md`
3. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\05_Authentication_and_Session_Lifecycle_Diagram.md`
4. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\10_Authorization_and_Access_Control_Matrix.md`

REQUIREMENTS FOR YOUR DELIVERABLES:
1. `01_BE_WS02_Identity_Authentication_Authorization_Specification.md`:
   - Detailed, production-ready engineering specification for BE-WS02.
   - Complete technical coverage of:
     * Registration & account creation (single identity anchor, default `pending_verification` status, default `client` role upon verification, case-insensitive email uniqueness).
     * Login & logout with rate-limiting (sliding window Redis Lua script, 10 req/min fail-closed).
     * Email verification lifecycle (24h token TTL, single-use, cryptographic SHA-256 token hashing).
     * Password recovery and reset (ephemeral hashed token, 15-min TTL, atomic password update, automated session revocation).
     * Password hashing requirements: Argon2id ($m=65536\text{ KiB}, t=3, p=4$, salt $16\text{ bytes}$, key $32\text{ bytes}$), constant-time comparison, no plaintext.
     * Secure server-managed browser sessions (`psychhub_session` cookie, HttpOnly, Secure, SameSite=Lax, SHA-256 session token hash in PostgreSQL `auth_sessions`, IP and User-Agent capture, session hijacking detection).
     * Session expiration & revocation (24h idle sliding window, 7d absolute lifetime ceiling, individual and bulk revocation).
     * Account profiles & lifecycle state machine (`pending_verification` -> `active` -> `suspended` -> `deactivated`) with immutable audit logging in `account_status_history`.
     * Role and permission assignment (multi-role possession on central identity, code-defined RBAC-to-Permission mapping satisfying Group A Contract 2 without modifying Phase 5 models).
     * Resource-level authorization: PostgreSQL RLS context injection via session checkout hook (`set_config('app.current_user_id', ...)` and `set_config('app.current_role', ...)`), tenant/user isolation, prevention of horizontal/vertical privilege escalation.
     * Safeguarding access isolation: RLS strictly barring platform admin and support from accessing safeguarding cases/evidence.
     * Authentication security events logging (`security_events` table, failed login counters, exponential lockout at 5 attempts for 15 min).
     * Age-aware eligibility boundaries: strict prohibition of under-13 registration, zero guardian accounts/dashboards, explicit age confirmation flag, and unresolved adolescent (13-17) consent policy clearly marked.

2. `04_Identity_and_Role_Architecture_Diagram.md`:
   - High-fidelity Mermaid.js diagrams illustrating the Identity and Role Architecture:
     * Entity Relationship diagram linking `User`, `UserProfile`, `Role`, `UserRole`, `AuthSession`, `EmailVerification`, `AccountStatusHistory`, `SecurityEvent`.
     * Multi-Role Central Identity Model (one user holding multiple roles simultaneously without duplicate accounts).
     * Code-defined RBAC-to-Permission inheritance hierarchy.
     * Transaction-local PostgreSQL RLS context flow.

3. `05_Authentication_and_Session_Lifecycle_Diagram.md`:
   - Comprehensive Mermaid.js sequence and state diagrams:
     * Registration & email verification sequence diagram.
     * Login, Argon2id validation, and session cookie generation sequence diagram.
     * Dual-expiry session lifecycle state diagram (Idle timeout vs Absolute expiration).
     * Password reset and global session revocation sequence diagram.
     * Brute-force lockout and security event telemetry sequence diagram.

4. `10_Authorization_and_Access_Control_Matrix.md`:
   - Comprehensive tabular matrix mapping every system role (`client`, `professional`, `support_agent`, `moderator`, `compliance_officer`, `clinical_director`, `safeguarding_officer`, `super_admin`) to exact permissions and resource access levels.
   - Explicit distinction between Role-Based Access Control (RBAC) and Row-Level Security (RLS) enforcement.
   - Resource access boundaries for user profiles, clinical records, credential documents, and safeguarding cases.

MANDATORY BOUNDARIES:
- No guardian accounts, guardian dashboards, or guardian-management module.
- Do not assume under-13 registration eligibility.
- Do not invent regulatory approval.
- Do not grant professional privileges merely because an account exists.
- Do not create a therapist-client relationship through profile viewing or programme purchase.
- Do not duplicate Phase 5 database models or modify repository code.

Write all 4 deliverables directly to their target paths. When finished, write your handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m1_identity\handoff.md` and notify me via send_message.
