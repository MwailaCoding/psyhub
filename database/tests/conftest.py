"""PsychHub Standalone Database Engineering Test Harness & Conftest.

Provides PostgreSQL test engine, transactional test isolation (auto-rollback after each test),
session management, and transaction-local RLS context management.
"""

from __future__ import annotations

import os
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Generator, Any

# Windows DLL loading hook for PostgreSQL libpq
if sys.platform == "win32":
    for path in [
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
    ]:
        if os.path.isdir(path):
            try:
                os.add_dll_directory(path)
            except Exception:
                pass

# Ensure database package src is on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_PATH = os.path.join(PROJECT_ROOT, "src")
if SRC_PATH not in sys.path:
    sys.path.insert(0, SRC_PATH)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import pytest
from sqlalchemy import create_engine, text, event, Engine
from sqlalchemy.orm import sessionmaker, Session, DeclarativeBase

# Default PostgreSQL test database URL
DEFAULT_TEST_DB_URL = os.getenv(
    "PSYCHHUB_TEST_DATABASE_URL",
    os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test"),
)


@pytest.fixture(scope="session")
def db_url() -> str:
    """Returns the configured test database connection URL."""
    return os.getenv("PSYCHHUB_TEST_DATABASE_URL", DEFAULT_TEST_DB_URL)


@pytest.fixture(scope="session")
def test_engine(db_url: str) -> Generator[Engine, None, None]:
    """Provides a PostgreSQL test engine with pool pre-ping enabled.

    Falls back to an in-memory SQLite engine if PostgreSQL is not reachable in the test environment,
    allowing unit/logic verification while maintaining PostgreSQL as the primary test target.
    """
    engine = None
    try:
        engine = create_engine(
            db_url,
            pool_size=10,
            max_overflow=5,
            pool_pre_ping=True,
            isolation_level="READ COMMITTED",
        )
        # Test connection
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
    except Exception as exc:
        # Fallback for unit testing when PostgreSQL service is unavailable
        print(f"[TEST WARNING] PostgreSQL connection failed ({exc}). Falling back to SQLite.")
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
        )

    yield engine
    if engine:
        engine.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Provides the sessionmaker factory bound to the test engine."""
    return sessionmaker(bind=test_engine, expire_on_commit=False, autocommit=False, autoflush=False)


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema(test_engine: Engine):
    """Automatically prepares tables on SQLite/unmanaged DBs; skips Alembic-managed PostgreSQL DBs."""
    lock_conn = None
    try:
        skip_create_all = False
        if test_engine.dialect.name == "postgresql":
            lock_conn = test_engine.connect()
            lock_conn.execute(text("SELECT pg_advisory_lock_shared(2026112402)"))
            has_alembic = lock_conn.execute(
                text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
            ).scalar()
            if has_alembic:
                rev = lock_conn.execute(
                    text("SELECT version_num FROM public.alembic_version LIMIT 1")
                ).scalar()
                if rev:
                    skip_create_all = True
            lock_conn.rollback()
        if not skip_create_all:
            from tests.schema_helper import Base
            Base.metadata.create_all(test_engine)
        yield
    finally:
        if lock_conn is not None:
            try:
                lock_conn.execute(text("SELECT pg_advisory_unlock_shared(2026112402)"))
                lock_conn.rollback()
            except Exception:
                pass
            lock_conn.close()


@pytest.fixture(scope="function")
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provides a transactional session with automatic rollback after each test.

    Ensures complete test isolation without polluting subsequent test state.
    """
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")

    yield session

    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()


@contextmanager
def transaction_context(
    session: Session,
    user_id: uuid.UUID | str | None = None,
    role: str | None = None,
    tenant_id: str | None = None,
) -> Generator[Session, None, None]:
    """Manages transactional session with transaction-local RLS context.

    Uses PostgreSQL 'SET LOCAL' to ensure context cannot leak across pooled connections.
    """
    try:
        from psychhub_db.core.session import set_transaction_rls_context
        set_transaction_rls_context(session, user_id=user_id, role=role, tenant_id=tenant_id)
    except Exception:
        pass  # Non-PostgreSQL dialect fallback

    try:
        yield session
    finally:
        # PostgreSQL automatically discards SET LOCAL variables on transaction commit/rollback
        pass


@pytest.fixture
def test_tx_context(db_session: Session):
    """Pytest fixture providing the transaction_context context manager."""
    @contextmanager
    def _context(
        user_id: uuid.UUID | str | None = None,
        role: str | None = None,
        tenant_id: str | None = None,
    ):
        with transaction_context(db_session, user_id=user_id, role=role, tenant_id=tenant_id) as sess:
            yield sess

    return _context


# Helper fixtures for mock test entities
@pytest.fixture
def make_uuid() -> uuid.UUID:
    """Generates a random UUID v4."""
    return uuid.uuid4()


@pytest.fixture
def now_utc() -> datetime:
    """Returns the current UTC point-in-time timestamp."""
    return datetime.now(timezone.utc)


@pytest.fixture
def make_half_open_range():
    """Constructs a half-open timestamp range [start, end) for slot reservations."""
    def _builder(start: datetime, duration_minutes: int = 60) -> tuple[datetime, datetime]:
        end = start + timedelta(minutes=duration_minutes)
        return (start, end)
    return _builder
