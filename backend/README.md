# PsychHub Backend Modular Monolith

FastAPI modular monolith backend for PsychHub, integrated with the authoritative `psychhub_db` database package.

## Configuration & Environment Management

Configuration is managed via `backend/app/core/config.py` using `pydantic-settings` v2.
- Template: [`.env.example`](../.env.example)
- Full setup documentation: [`docs/setup/environment_setup_guide.md`](../docs/setup/environment_setup_guide.md)

## Running Tests

Execute the configuration and contract test suites from the repository root:

```powershell
& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_config.py backend/tests/contracts/test_config_contract.py -v
```
