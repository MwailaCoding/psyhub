# Plan — Agent A04: Typed Configuration Management & Secure Environment Validation

## Mission
Implement typed application settings, multi-environment separation (development, test, staging, production), fail-closed security validation for required/critical environment variables, secret redaction, safe `.env.example`, and an automated test suite for the PsychHub backend, reporting to A00 (Foundation Group Lead).

## Core Requirements (R1–R5)
- **R1: Existing Configuration Inspection & Interface Coordination**: Inspect existing repository configuration files, environment handling, and conventions. Coordinate configuration interfaces and ownership with leads A00 and A01.
- **R2: Typed Application Settings & Multi-Environment Separation**: Implement typed application settings separating development, test, staging, and production environments. Support secret injection through environment variables or approved secret management.
- **R3: Environment Validation & Security Fail-Closed Guardrails**: Validate required environment variables, ensuring security-critical missing settings fail closed safely. Prevent secret values from being logged and do not expose configuration values in exception messages.
- **R4: Safe Example Configuration & Environment Documentation**: Create a safe `.env.example` containing placeholders only, and provide environment setup documentation. Do not commit `.env` files, credentials, tokens, or production secrets, and do not invent real credentials.
- **R5: Automated Testing Suite**: Implement automated tests verifying required settings, optional settings, invalid values, missing production secrets, and safe error behavior.

## Execution Phases

### Phase 0: Survey & Technical Spec Mining (3 Parallel Agents)
- **Agent 1 (`teamwork_spec_miner`)**: `spec_miner_a04_specs`
  - Mines `docs/specifications/wave1_group_a/configuration_and_environment_matrix.md`, `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf`, and `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (`contracts.config.access.v1`).
  - Catalogs all required environment variables, default values, secret handling, multi-environment behavior, and fail-closed rules.
- **Agent 2 (`teamwork_explorer`)**: `explorer_a04_repo_config`
  - Inspects existing backend repository configuration (`backend/app/core/config.py`, `backend/app/core/`, `.env*`, etc.).
  - Inspects current Pydantic settings version (pydantic-settings / pydantic v2), environment loading conventions, and integration points with FastAPI app lifecycle (A01), DB (A02/A03), storage, and logging.
- **Agent 3 (`teamwork_explorer`)**: `explorer_a04_test_env`
  - Inspects pytest setup, existing test suites (`backend/tests/`), mypy configuration, type checking setup, and test environment isolation.
  - Documents how configuration tests should be structured and executed without modifying developer environments or leaking credentials.

### Phase 1: Synthesis & Decomposition (PROJECT.md / SCOPE.md)
- Synthesize findings from Phase 0 agents.
- Formulate precise architectural decomposition, file ownership boundaries, and verification targets.
- Create/update `PROJECT.md` and `SCOPE.md`.

### Phase 2: Implementation via Worker
- Dispatch `teamwork_worker` (`worker_a04_config`):
  - Implement typed settings with Pydantic v2 / Pydantic Settings.
  - Multi-environment mode switching (`ENVIRONMENT`: `development`, `test`, `staging`, `production`).
  - SecretStr / secret protection preventing secrets from leaking into logs or exception traces.
  - Fail-closed validation for production secrets and critical variables.
  - Create safe `.env.example` with non-sensitive placeholders.
  - Create environment setup documentation in `docs/` or `backend/docs/`.
  - Implement comprehensive automated pytest test suite (`backend/tests/core/test_config.py` or specified location).
  - Worker runs tests with `pytest` and type checks with `mypy` to verify 100% pass rate.

### Phase 3: Multi-Agent Independent Verification Gate
- Dispatch 2 Reviewers (`teamwork_reviewer`): Code review for correctness, security, multi-environment logic, and typing.
- Dispatch 2 Challengers (`teamwork_challenger`): Adversarial stress testing (missing env vars, invalid types, secret leak attempts, exception message sanitization, production edge cases).
- Dispatch 1 Forensic Auditor (`teamwork_auditor`): Forensic integrity verification (zero dummy code, authentic fail-closed validation, no committed secrets, no bypasses).

### Phase 4: Delivery Report & Handoff to Lead A00
- Evaluate gate in `GATE_STATUS.md`.
- Compile final delivery report and message Lead A00 (`ab27498c-2b97-49c1-98a6-e581a3b24053`).
