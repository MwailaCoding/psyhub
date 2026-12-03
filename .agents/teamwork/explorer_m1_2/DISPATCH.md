## 2026-11-10T11:00:39Z
You are teamwork_explorer (Milestone 1 Explorer 2: Connection & Session Management).
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_2\
You MUST read ORIGINAL_REQUEST.md before starting work: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

Additional context to read:
- Project Master Plan: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- Technical Constraints: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_2\constraints_report.md
- Environment Report: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_3_gen1\environment_report.md

Your task:
Analyze and design the database engine, session management, and transaction context manager for `database/src/psychhub_db/core/`:
1. Database Configuration (`config.py`):
   - Database URL construction, environment variable overrides (`PSYCHHUB_DB_URL`, `PSYCHHUB_DB_HOST`, `PORT`, `USER`, `PASSWORD`, `NAME`).
   - Default local development connection parameters targeting PostgreSQL 18.6 on localhost:5432.
2. Engine & Connection Pool (`engine.py`):
   - SQLAlchemy 2.x `create_engine` using `psycopg` (or `asyncpg` for async).
   - Connection pool settings (pool_size, max_overflow, pool_pre_ping=True).
   - Pool checkout / checkin event listeners: ensuring any transaction-local settings are cleaned up (e.g. `RESET ALL` or ensuring `SET LOCAL` is confined to active transactions).
3. Session Management & Transaction Context Manager (`session.py`):
   - `SessionLocal` factory (`sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)`).
   - `@contextmanager def transaction_context(user_id: UUID | None = None, role: str | None = None, tenant_id: UUID | None = None) -> Generator[Session, None, None]`
   - How `SET LOCAL app.current_user_id = ...` and `SET LOCAL app.current_role = ...` are executed within the transaction block so PostgreSQL Row-Level Security (RLS) can read `current_setting('app.current_user_id', true)` without leaking context across pooled connections.

Do NOT implement source code yourself. Provide concrete architectural designs, code snippets, and verification guidelines for the Lead Database Architect Worker.
Write your analysis to:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_2\analysis.md`
And write your final handoff in:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_2\handoff.md`

Remember to update progress.md in your working directory as you work. When finished, send a completion message to parent.
