## 2026-11-10T22:56:39Z

You are specialist worker worker_b_refinement, reporting to B00 (Group Lead and Domain Architect).

Your working directory is:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_refinement

MANDATORY FIRST STEP:
Read the authoritative user request record at:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP:
You own exclusively:
- `backend/app/modules/identity/` (`router.py`, `service.py`, `schemas.py`)
- `backend/app/modules/professionals/` (`router.py`, `service.py`, `schemas.py`)
- `backend/tests/e2e/test_e2e_tier1_feature_coverage.py`
- `backend/tests/e2e/test_e2e_tier2_boundaries_security.py`
DO NOT modify files outside these paths.

SPECIFICATION & CONTEXT REFERENCES:
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_1\PROJECT.md`
- `c:\Users\Ledisha\Desktop\PsychHub\TEST_INFRA.md`
- `c:\Users\Ledisha\Desktop\PsychHub\TEST_READY.md`
- `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md`

OBJECTIVES & REQUIREMENTS:
Implement the 4 missing endpoints identified by the E2E test track to achieve 100% completion of the Feature Inventory (F01–F36):
1. **F06 — Global Session Revocation Route (`POST /api/v1/auth/sessions/revoke-all`)**:
   - In `backend/app/modules/identity/router.py` and `service.py`:
   - Endpoint: `POST /api/v1/auth/sessions/revoke-all`
   - Requires authenticated user via `get_current_principal`.
   - Revokes all active sessions for `current_user.user_id` in `auth_sessions` (`is_revoked = True, revocation_reason = 'user_revoked_all'`).
   - Clears the session cookie (`response.delete_cookie("psychhub_session")`).
   - Returns HTTP 200 with count of revoked sessions.

2. **F16 — Voluntary Application Withdrawal (`POST /api/v1/professionals/applications/{id}/withdraw`)**:
   - In `backend/app/modules/professionals/router.py` and `service.py`:
   - Endpoint: `POST /api/v1/professionals/applications/{application_id}/withdraw`
   - Verifies caller owns the application (`application.user_id == principal.user_id`).
   - Verifies status is in `('draft', 'submitted', 'under_review', 'resubmission_requested', 'changes_requested')`. If already approved or rejected, return HTTP 400.
   - Mutates status to `'withdrawn'`.
   - Returns HTTP 200 with updated application summary.

3. **F20 — Request Changes Route Alias (`POST /api/v1/compliance/applications/{id}/request-changes`)**:
   - In `backend/app/modules/professionals/router.py`:
   - Mount alias `POST /api/v1/compliance/applications/{application_id}/request-changes` alongside `request-info` so callers using either route succeed cleanly.

4. **F26 — Practitioner Avatar Presigned Upload (`POST /api/v1/professionals/me/profile/avatar/presigned-upload`)**:
   - In `backend/app/modules/professionals/router.py` and `service.py`:
   - Endpoint: `POST /api/v1/professionals/me/profile/avatar/presigned-upload`
   - Generates presigned PUT URL for Cloudflare R2 public bucket (`psychhub-public-media`).
   - Validates image MIME type (`image/jpeg`, `image/png`, `image/webp`) and size <= 5MB (5,242,880 bytes). Rejects invalid MIME or oversized with HTTP 422.
   - Returns HTTP 200 with `upload_url`, `storage_ref`, and `expires_in_seconds = 900`.

5. **Test & Verification**:
   - Add test cases in `backend/tests/e2e/test_e2e_tier1_feature_coverage.py` and `test_e2e_tier2_boundaries_security.py` asserting these 4 endpoints work cleanly.
   - Run full test verification:
     * `& "database\venv\Scripts\python.exe" -m pytest backend/tests/ -v`
     * `& "database\venv\Scripts\python.exe" -m pytest database/tests/ -v`
   - Ensure 100% pass rate. Document exact commands and results.

Deliverables:
- Write progress updates to `progress.md`.
- When done, write self-contained `handoff.md`.
- Send completion message to B00.
