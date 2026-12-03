# Task: Spec Miner A01 Survey 3 (Verification & Test Specification Mining)

## Objective
Extract all verification requirements, test expectations, and scripts relevant to A01:
1. Examine `scripts/verify_wave1_group_a.py` or any other verification scripts in `scripts/`.
2. Inspect `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` and related test criteria.
3. Review `docs/qa/` (if present) for test strategies, fixtures, or contract requirements.
4. Document the exact pytest test suite needed for A01:
   - Application factory determinism tests
   - Startup and shutdown lifecycle execution tests (resource allocation and cleanup)
   - Router registration and mount point verification tests
   - Dependency override tests for testing
   - Import boundary and circular dependency prevention tests
   - Configuration / environment setting tests
5. Identify required linters (flake8, ruff, black, mypy, etc.) and commands to run them.

## Output
Write detailed findings to `.agents/teamwork/spec_miner_a01_survey_3/handoff.md`.
