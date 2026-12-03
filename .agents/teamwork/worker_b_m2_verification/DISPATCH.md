## 2026-11-10T16:01:41Z
You are worker_b_m2_verification, representing Agents B03 (Professional Applications & Credentials) and B04 (Verification Review & Professional Authorization).
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m2_verification\
Read the original user request at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read the project scope and feature inventory at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b\PROJECT.md
Read the comprehensive survey analysis at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_verification\analysis.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP (You own and must author ONLY these 4 files):
1. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\02_BE_WS03_Professional_Onboarding_Verification_Specification.md`
2. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\06_Professional_Application_Lifecycle_Diagram.md`
3. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\07_Credential_Verification_Workflow.md`
4. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\08_Professional_Authorization_Matrix.md`

REQUIREMENTS FOR YOUR DELIVERABLES:
1. `02_BE_WS03_Professional_Onboarding_Verification_Specification.md`:
   - Detailed, production-ready engineering specification for BE-WS03.
   - Complete technical coverage of:
     * Professional application lifecycle state machine (`draft` -> `submitted` -> `under_review` -> `changes_requested` -> `approved` / `rejected` / `withdrawn`).
     * Application submission mechanics, pre-submission validation, eligibility prerequisites.
     * Qualification and credential evidence: degrees (`credential_type = 'degree'`), medical/clinical licenses (`license`), board certifications (`board_certification`), malpractice insurance (`malpractice_insurance`), supervisor credentials (`supervision_contract`).
     * Private document upload & access: Cloudflare R2 presigned PUT/GET URLs via Group A storage abstraction (15-min TTL, 20MB limit, PDF/JPEG/PNG, zero binaries in DB, checksum verification).
     * Sensitive Access Logging: Synchronous logging to `sensitive_access_events` on any credential document download/view (`target_data_domain = 'credential_document'`, min 10-char reason, presigned URL HMAC signatures strictly stripped).
     * Reviewer assignment & decisions: Integration with Group F administrative moderation roles (`credential_verifier`, `compliance_officer`, `clinical_director`). Multi-stage review gates and notes in `application_reviews`.
     * Information requests and re-submission loops (`changes_requested` status, diff review, expiration of unfulfilled requests).
     * Approval, rejection, and withdrawal mechanics: Atomic state transitions, rejection cooldown periods, voluntary withdrawal safeguards.
     * Decoupled Professional Authorization: Absolute distinction between human identity (`users.account_status = 'active'`) and clinical practice authorization (`professional_authorizations.authorization_status = 'authorized' | 'restricted' | 'suspended' | 'expired' | 'revoked'`). Practice restriction/suspension leaves user account active for learning and personal therapy.
     * Credential expiry and renewal: Automated expiration sweepers, renewal trigger notifications (30/14/7 days), automatic status degradation on expired license without account termination.
     * Verification history, immutable audit logging (`audit_events` with `professional.application.*`, `professional.authorization.*`), and compliance traceability.

2. `06_Professional_Application_Lifecycle_Diagram.md`:
   - Comprehensive Mermaid.js diagrams illustrating the Professional Application Lifecycle:
     * Complete Application State Machine diagram (`DRAFT`, `SUBMITTED`, `UNDER_REVIEW`, `CHANGES_REQUESTED`, `APPROVED`, `REJECTED`, `WITHDRAWN`).
     * End-to-end Onboarding and Review Sequence Diagram across Applicant, Backend API, Private R2 Storage, Reviewer, and Audit System.
     * Re-submission and Correction Loop State Diagram.

3. `07_Credential_Verification_Workflow.md`:
   - Detailed Mermaid.js diagrams and procedural specification for Credential Verification:
     * Multi-step verification workflow diagram (Document Upload -> Malware Scan & Checksum -> Reviewer Assignment -> Registry Lookup / Primary Source Verification -> Verification Recording -> Authorization Decision).
     * Presigned URL upload and secure download exchange sequence diagram with mandatory Sensitive Access Logging hook.
     * Automated Expiry Sweeper and Renewal Transition Flowchart.

4. `08_Professional_Authorization_Matrix.md`:
   - Comprehensive Category-Based Credential Matrix covering 6 practitioner categories:
     * Clinical Psychologist
     * Psychiatrist
     * Licensed Professional Counselor (LPC)
     * Marriage & Family Therapist (MFT)
     * Clinical Social Worker
     * Certified Mental Wellness Coach
   - For each category define: required degree/qualification level, primary statutory license, board certification, malpractice insurance minimums, required supervisory credentials, and renewal frequency.
   - MANDATORY BOUNDARY: Clearly and explicitly mark EVERY statutory/regulatory body with `[NEEDS CONFIRMATION & APPROVAL]` (e.g. KMPDC, KPA, KCPA, BPS, APA, GMC) to ensure no regulatory approvals are invented.
   - Tabular mapping of Authorization Statuses (`pending`, `authorized`, `restricted`, `suspended`, `expired`, `revoked`) to platform operational capabilities (Accept bookings, Publish profile, Access clinical notes, Receive payouts, Access learning platform).

MANDATORY BOUNDARIES:
- Do not grant professional privileges merely because an account exists.
- Do not invent regulatory approval. Mark all statutory requirements with `[NEEDS CONFIRMATION & APPROVAL]`.
- Do not assume under-13 registration eligibility; no guardian accounts.
- Do not create a therapist-client relationship through profile viewing or onboarding.
- Do not duplicate Phase 5 database models or modify repository code.

Write all 4 deliverables directly to their target paths. When finished, write your handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m2_verification\handoff.md` and notify me via send_message.
