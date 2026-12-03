# Dispatch: Spec Miner QA and Acceptance Requirements (B07)

- **Role**: QA Specification Investigator
- **Agent Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\`
- **Original Request**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`

## Mission
Investigate and extract the authoritative QA, verification, testing, and acceptance reporting requirements for Group B (B07) from `docs/qa/` and test suites in `database/tests/`.

## Specific Instructions
1. Review `docs/qa/`, focusing on:
   - `05_postgresql_verification_matrix.md` (PostgreSQL RLS, session, transaction requirements for Group B)
   - `07_security_and_privacy_test_matrix.md` (Credential privacy, R2 storage privacy, authentication & session security)
   - `14_g5_backend_acceptance_report_template.md` (Handoff report format and acceptance criteria)
   - `02_master_test_strategy.md`, `06_cross_module_workflow_test_catalogue.md`, `12_independent_acceptance_checklist.md`
2. Review existing test layout in `database/tests/` (unit, integration, e2e, fixtures, conftest).
3. Detail all required test scenarios:
   - Registration & RBAC (`test_workflow_01_registration_rbac.py`)
   - Professional Verification (`test_workflow_02_professional_verification.py`)
   - Credential privacy & R2 access control
   - Multi-role and default-deny permission enforcement
   - RLS context isolation
   - Profile discovery & visibility rules
   - Service catalogue validation
4. Define the exact structure and criteria required for the consolidated Group B handoff report (BLOCKED, IN PROGRESS, READY FOR REVIEW, or ACCEPTED).

## Output Requirements
Write your detailed findings to `analysis.md` and your final report to `handoff.md` in your working directory.
Include exact section and file citations.

## 2026-11-10T21:49:36Z
You are spec_miner_b_impl_qa, a QA Specification Investigator for PsychHub Phase 6 Batch 1 Group B (Identity and Professional Management).

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\
Original Request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Dispatch Instructions: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\DISPATCH.md

Your mission:
Extract authoritative QA, testing, and acceptance verification requirements for Group B (B07) from `docs/qa/` and `database/tests/`:
1. Read `ORIGINAL_REQUEST.md` and your `DISPATCH.md`.
2. Analyze `docs/qa/`, specifically:
   - `05_postgresql_verification_matrix.md`: RLS policies, connection isolation, transaction safety, session handling for Group B.
   - `07_security_and_privacy_test_matrix.md`: Credential privacy, Cloudflare R2 private bucket isolation, authentication security, role separation, lockout.
   - `14_g5_backend_acceptance_report_template.md`: Acceptance criteria structure, report sections, status definitions (BLOCKED, IN PROGRESS, READY FOR REVIEW, ACCEPTED).
   - `02_master_test_strategy.md`, `06_cross_module_workflow_test_catalogue.md`, `12_independent_acceptance_checklist.md`.
3. Inspect `database/tests/` to identify existing test suites, runners, fixtures, and targets:
   - `database/tests/e2e/test_workflow_01_registration_rbac.py`
   - `database/tests/e2e/test_workflow_02_professional_verification.py`
   - Additional unit, mocked, and integration test coverage needed.
4. Define the 4-tier test strategy for Group B:
   - Tier 1: Feature coverage (isolated happy paths per feature)
   - Tier 2: Boundary & corner cases (limits, edge cases, error conditions, invalid transitions)
   - Tier 3: Cross-feature combinations (multi-role, auth + RLS + session rotation, application -> verification -> profile)
   - Tier 4: Real-world workflows (end-to-end registration, verification, profile discovery, booking-prep)
5. Outline the exact criteria and verification evidence required for the B07 Independent QA Handoff Report.
6. Write your detailed analysis to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\analysis.md` and your structured handoff to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\handoff.md`.
7. Once finished, use send_message to report completion back to the parent orchestrator.

