# Dispatch — Explorer: Backend Application Structure & Integration Points

## Mission
Inspect the backend application codebase, package structure, FastAPI application factory, existing configuration/database dependencies or stubs, shared contracts layout, and pytest testing configuration to determine exact integration points and target file paths for Specialist Agent A03.

## Working Directory
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_backend_inspection\`

## Authoritative Request & Documents
- Request: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- DB Package Analysis: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_a03_db_package\analysis.md`
- Spec Mining Analysis: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_a03_specs\analysis.md`

## Questions to Investigate
1. What is the root directory for the backend application? (e.g. `backend/app/`, `src/backend/`, `src/psychhub_api/`, etc.)
2. How is the FastAPI application structured? What did A01 implement (app factory, lifespan hooks, routers, settings, dependencies)?
3. Are there existing database dependencies, config modules, settings, or stubs in the backend? What are their paths?
4. Where do shared contracts live (e.g. `app/core/contracts/` or `contracts/`)?
5. How is the test suite structured (`backend/tests/`, `tests/`, `pytest.ini`, `conftest.py`)? What Python interpreter/virtual environment should be used to run backend tests?
6. What exact module/file paths should A03 create or modify for:
   - Database session provider (`get_db`, `get_rls_db`, `get_db_session`, `get_async_db`)
   - Transaction boundaries and helpers (`transaction_context`, `@transactional`, savepoints, read-only mode)
   - Connection pool lifecycle listeners
   - Shared contracts (`contracts.database.session.v1`)
   - Unit tests and integration tests
   - Integration documentation
7. Verify that no duplicate ORM models exist in the backend.

## Deliverables
- `analysis.md` in your working directory with detailed findings and exact file paths.
- `handoff.md` in your working directory summarizing findings and recommended implementation target paths.
- Send completion message to orchestrator (`c141095c-8c12-4356-8e6b-c56ced9ad1ec`).
