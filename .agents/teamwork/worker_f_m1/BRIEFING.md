# BRIEFING — 2026-11-11T17:35:00Z

## Mission
Implement Milestone M1 (Administrative RBAC, Staff Management & Privilege Protection — Features 1–10) of PsychHub Phase 6 Batch 2 — Wave 8 (Group F), including schemas, service, router, API router mount, and test suite.

## 🔒 My Identity
- Archetype: worker_f_m1
- Roles: implementer, qa, specialist
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m1\
- Original parent: 5f3c9095-0f07-4c40-8866-94027fd8abdb
- Milestone: M1 (Administrative RBAC, Staff Management & Privilege Protection)

## 🔒 Key Constraints
- Superadmin is permanently deprecated (POST /api/v1/administration/staff/{user_id}/roles returns 400 Bad Request `ROLE_DEPRECATED`).
- Eight operational roles: `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer`.
- Server-side default-deny authorization on all administrative endpoints.
- Staff lifecycle management (active, suspended, deactivated) with account_status_history recording.
- Block account deactivation with 409 Conflict if active retention hold in `data_retention_holds`.
- Immediate session revocation killswitch: call `IdentityService.revoke_all_user_sessions(db, target_user_id, reason=...)` on suspension/deactivation.
- Anti-self-elevation invariants: cannot modify own roles (403), cannot modify own account status (403), cannot unlock own account (403), platform_admin cannot assign safeguarding roles, cannot deactivate or revoke sole remaining platform_admin.
- Brute-force lockout unlock endpoint clears failed_login_attempts=0, locked_until=None, records in administrative_actions.
- Platform settings CRUD with type validation, secret masking ("********"), non-destructive secret update, action logging.
- Platform announcements CRUD with type/audience filtering, date checks, action logging.
- Administrative action log querying with pagination and filters (`admin_user_id`).
- Exclusive write ownership: `backend/app/modules/administration/schemas.py`, `service.py`, `router.py`, `interfaces.py`, `__init__.py`, `backend/app/api/v1/api_router.py`, `backend/tests/unit/test_f01_admin_rbac.py`.

## Current Parent
- Conversation ID: 5f3c9095-0f07-4c40-8866-94027fd8abdb
- Updated: not yet

## Task Summary
- **What to build**: Full M1 implementation for administration module: schemas, service logic, routes, and comprehensive tests.
- **Success criteria**: All M1 features 1–10 fully implemented, all invariant enforcement active, tests pass 100%, existing tests pass without regression.
- **Interface contracts**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_m1_contracts\m1_contract_specifications.md`
- **Code layout**: `backend/app/modules/administration/`

## Change Tracker
- **Files modified**: none yet
- **Build status**: pending
- **Pending issues**: none

## Quality Status
- **Build/test result**: pending
- **Lint status**: pending
- **Tests added/modified**: pending

## Loaded Skills
None specified.

## Key Decisions Made
- Starting investigation of existing files and explorer blueprints.

## Artifact Index
- `DISPATCH.md` — assignment from orchestrator
- `BRIEFING.md` — persistent situational awareness
- `progress.md` — liveness heartbeat
