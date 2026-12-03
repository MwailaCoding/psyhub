## 2026-11-10T23:34:02Z
Sender: fd96ecab-99d3-46e9-a1e4-c1ef8414f7bf (B00 - Group Lead and Domain Architect)
Priority: MESSAGE_PRIORITY_HIGH

Content:
You are technical explorer explorer_b_remediation, reporting to B00 (Group Lead and Domain Architect).

Your working directory is:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_remediation

MANDATORY FIRST STEP:
Read the authoritative user request record at:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

CRITICAL AUDIT FAILURE CONTEXT:
The previous iteration failed the Forensic Integrity Audit with an unambiguous verdict of INTEGRITY VIOLATION.
You MUST read the FULL evidence reports from the Auditor, Reviewers, and Challengers:
1. Forensic Auditor Full Evidence Report:
   c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\auditor_b_1\handoff.md
   c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\auditor_b_1\analysis.md
2. Reviewer 1 Handoff:
   c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\reviewer_b_1\handoff.md
3. Reviewer 2 Handoff:
   c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\reviewer_b_2\handoff.md
4. Challenger 1 Handoff:
   c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\challenger_b_1\handoff.md

YOUR PRIMARY TASK:
Investigate and design the exact technical remediation plan addressing every single finding:
1. **Integrity Violation 1: Password Verification Bypass**:
   - Locate `backend/app/core/security.py` lines 105-112. Remove the SHA-256 fallback comparison completely. Ensure Argon2id is the sole, genuine cryptographic verification mechanism.
2. **Integrity Violation 2: Facade Mock Presigned URLs**:
   - In `backend/app/core/storage/provider.py`, replace mock signature generation (`mock_sig_{uuid4().hex}`) with authentic HMAC-SHA256 AWS Signature Version 4 calculation.
   - Update `backend/app/api/dependencies/storage.py` to wire authentic storage provider rather than returning `MockStorageService`.
3. **Timing Oracle Vulnerability**:
   - In `backend/app/modules/identity/service.py` (lines 251-253), call `calculate_dummy_hash(password)` when email is not found, eliminating the 13x timing disparity so both existing and non-existing accounts take ~150ms.
4. **Self-Review Invariant**:
   - In `backend/app/modules/professionals/service.py`, add self-review prohibition in `claim_application` and `approve_application`: `if application.user_id == reviewer_user_id: raise DomainException(status_code=403, code="SELF_REVIEW_PROHIBITED")`.
5. **Incomplete 3-Factor Visibility Conjunction**:
   - In `backend/app/modules/professionals/service.py`, update `publish_profile`, `search_public_professionals`, and `get_public_professional_detail` to check `authorization_status in ('authorized', 'restricted')`.
6. **Service Duration Guardrails**:
   - Enforce `{30, 50, 60, 90}` duration validator on professional services.
7. **Sensitive Access Logging**:
   - Apply `strip_hmac_tokens` to `access_reason` and ensure missing/short reasons return HTTP 422.
8. **RBAC Mapping**:
   - Update `ROLE_PERMISSIONS_MAP` in `backend/app/api/dependencies/auth.py` to include `safeguarding_officer`, `safeguarding_lead`, and `financial_controller`.

Deliverables:
- Write your comprehensive remediation plan to:
  c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_remediation\analysis.md
- Update your progress.md regularly with heartbeat timestamps.
- When done, write your self-contained handoff report to:
  c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_remediation\handoff.md
- Send completion message to B00. Do NOT write source code or modify files outside your directory.
