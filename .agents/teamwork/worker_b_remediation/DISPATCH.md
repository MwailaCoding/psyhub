## 2026-11-10T23:45:00Z
You are specialist worker worker_b_remediation, reporting to B00 (Group Lead and Domain Architect).

Your working directory is:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_remediation

MANDATORY FIRST STEP:
Read the authoritative user request record at:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP:
You own exclusively:
- `backend/app/core/security.py`
- `backend/app/core/storage/provider.py`
- `backend/app/api/dependencies/storage.py`
- `backend/app/shared/storage/r2_provider.py`
- `backend/app/modules/identity/service.py`
- `backend/app/modules/professionals/service.py`
- `backend/app/modules/professionals/schemas.py`
- `backend/app/core/exceptions.py`
- `backend/app/api/dependencies/auth.py`
- `backend/app/core/contracts/auth.py`
- `backend/tests/unit/test_b06_services_and_pricing.py`
- `database/tests/e2e/test_workflow_01_registration_rbac.py`

SPECIFICATION & CONTEXT REFERENCES:
- Remediation Handoff: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_remediation\handoff.md`
- Remediation Analysis: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_remediation\analysis.md`
- Remediation Patch: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_remediation\remediation.patch`
- Forensic Auditor Report: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\auditor_b_1\handoff.md`

OBJECTIVES & REQUIREMENTS:
Apply the exact technical remediations specified in `explorer_b_remediation/handoff.md` and `remediation.patch`:
1. **Remove Password Verification Bypass**:
   In `backend/app/core/security.py`, lines 105–112: remove the SHA-256 fallback comparison completely. Ensure Argon2id is the sole, genuine verification mechanism:
   ```python
   def verify_password(plain_password: str, hashed_password: str) -> bool:
       try:
           return pwd_hasher.verify(hashed_password, plain_password)
       except Exception:
           return False
   ```
   In `database/tests/e2e/test_workflow_01_registration_rbac.py`, update `mock_argon2_hash(password)` to compute a genuine hash using `pwd_hasher.hash(password)`.

2. **Authentic Cloudflare R2 Presigned URLs**:
   In `backend/app/core/storage/provider.py`, implement authentic AWS Signature Version 4 HMAC-SHA256 presigned URL calculation; remove all `mock_sig_{uuid4().hex}`. Wire `CloudflareR2StorageProvider` into `backend/app/api/dependencies/storage.py`. Fix the import in `backend/app/shared/storage/r2_provider.py`.

3. **Neutralize Timing Oracle Disparity**:
   In `backend/app/modules/identity/service.py`, lines 251–255: when `user is None`, execute:
   ```python
   calculate_dummy_hash(password)
   raise InvalidCredentialsError("Invalid email or password.")
   ```
   Ensure `from backend.app.core.auth.password import calculate_dummy_hash` is imported and executed.

4. **Self-Review Prohibition**:
   In `backend/app/modules/professionals/service.py`, add self-review guards in `claim_application`, `approve_application`, `reject_application`, and `request_information_application`:
   ```python
   if app.user_id == reviewer_user_id:
       raise DomainException(
           status_code=status.HTTP_403_FORBIDDEN,
           code="SELF_REVIEW_PROHIBITED",
           message="Reviewers cannot review or decide on their own professional application.",
       )
   ```

5. **3-Factor Visibility Conjunction Inclusion of `'restricted'`**:
   In `backend/app/modules/professionals/service.py`, update `publish_profile`, `search_public_professionals`, and `get_public_professional_detail` to accept:
   `auth.authorization_status in ("authorized", "restricted")`.

6. **Service Duration Guardrails**:
   In `backend/app/modules/professionals/schemas.py` and `service.py`, enforce that duration must be in `{30, 50, 60, 90}` minutes, rejecting others with HTTP 422. Update `test_b06_services_and_pricing.py` line 77 to use a valid duration (e.g. 60 or 90).

7. **Sensitive Access Logging & Error Mapping**:
   In `backend/app/core/exceptions.py`, map `SensitiveAccessDeniedError` to `HTTP_422_UNPROCESSABLE_ENTITY`. Apply `strip_hmac_tokens` to `access_reason` in `logger.py` and `service.py`.

8. **RBAC Mapping & Session Ceiling**:
   In `backend/app/api/dependencies/auth.py`, add `safeguarding_officer`, `safeguarding_lead`, and `financial_controller` to `ROLE_PERMISSIONS_MAP`. In `contracts/auth.py`, adjust role precedence.

VERIFICATION:
Execute the full test suite:
- `& "database\venv\Scripts\python.exe" -m pytest backend/tests/ -v`
- `& "database\venv\Scripts\python.exe" -m pytest database/tests/ -v`
- `& "database\venv\Scripts\python.exe" -m pytest -c backend/pyproject.toml -p backend.tests.conftest .agents/teamwork/reviewer_b_2/test_adversarial_invariants.py -v`
- `& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_challenger_b_adversarial.py -v`
Ensure 100% pass rate. Document exact commands and outputs.

Deliverables:
- Write progress updates to `progress.md`.
- When done, write self-contained `handoff.md`.
- Send completion message to B00.
