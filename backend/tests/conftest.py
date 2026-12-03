"""PsychHub Backend Test Harness & FastAPI TestClient Fixtures."""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, Generator
from uuid import UUID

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

# Ensure project root and database src are on sys.path
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DB_SRC_PATH = os.path.join(REPO_ROOT, "database", "src")
if DB_SRC_PATH not in sys.path:
    sys.path.insert(0, DB_SRC_PATH)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api.dependencies.database import get_db
from backend.app.core.config import clear_settings_cache
from backend.app.main import create_app
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401 - register all ORM models

DEFAULT_TEST_DB_URL = os.getenv(
    "PSYCHHUB_TEST_DATABASE_URL",
    os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test"),
)


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    """Clear settings cache before and after each test."""
    clear_settings_cache()
    yield
    clear_settings_cache()


@pytest.fixture
def clean_env(monkeypatch):
    """Clears relevant PsychHub environment variables for isolated config testing."""
    keys_to_clear = [
        k for k in os.environ.keys()
        if k.startswith(("APP_", "SERVER_", "DATABASE_", "PSYCHHUB_", "REDIS_", "R2_", "STORAGE_", "MPESA_", "EMAIL_", "SMS_", "LOG_", "SESSION_", "CORS_"))
    ]
    for k in keys_to_clear:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    return monkeypatch


@pytest.fixture
def valid_dev_config() -> Dict[str, Any]:
    """Provides a canonical valid development configuration dictionary."""
    return {
        "app_name": "PsychHub Dev API",
        "app_env": "development",
        "app_debug": True,
        "server": {"host": "127.0.0.1", "port": 8000},
        "database": {"url": "postgresql+psycopg://user:dev_secret@localhost:5432/psychhub_dev"},
        "security": {
            "app_secret_key": "dev_secret_key_psychhub_minimum_32_characters_long",
            "session_cookie_secure": False,
            "cors_origins": ["http://localhost:3000"],
        },
        "storage": {
            "provider": "local",
            "r2_account_id": "dev_acc",
            "r2_access_key_id": "dev_key",
            "r2_secret_access_key": "dev_r2_secret_access_key_123456",
            "r2_bucket_name": "psychhub-dev-bucket",
        },
        "worker": {"redis_url": "redis://:redis_dev_secret@localhost:6379/0"},
        "mpesa": {"environment": "sandbox"},
        "logging": {"level": "DEBUG", "format": "console"},
    }


@pytest.fixture
def valid_prod_config() -> Dict[str, Any]:
    """Provides a canonical valid production configuration dictionary."""
    return {
        "app_name": "PsychHub Production API",
        "app_env": "production",
        "app_debug": False,
        "server": {"host": "0.0.0.0", "port": 8000},
        "database": {"url": "postgresql+psycopg://app_user:prod_strong_db_pass@db.internal.psychhub.ke:5432/psychhub_prod"},
        "security": {
            "app_secret_key": "prod_ultra_secure_random_cryptographic_secret_key_2026_psychhub",
            "session_cookie_secure": True,
            "cors_origins": ["https://app.psychhub.ke", "https://www.psychhub.ke"],
            "allowed_hosts": ["api.psychhub.ke", "app.psychhub.ke"],
        },
        "storage": {
            "provider": "r2",
            "r2_account_id": "cf_prod_acc_998877",
            "r2_access_key_id": "r2_prod_access_key_1122",
            "r2_secret_access_key": "r2_prod_secret_access_key_strong_value_998877",
            "r2_bucket_name": "psychhub-prod-private",
            "r2_public_url": "https://cdn.psychhub.ke",
        },
        "worker": {"redis_url": "rediss://:prod_redis_pass@redis.internal.psychhub.ke:6379/0"},
        "mpesa": {
            "environment": "production",
            "consumer_key": "mpesa_prod_key",
            "consumer_secret": "mpesa_prod_secret",
            "passkey": "mpesa_prod_passkey",
            "shortcode": "174379",
            "callback_url": "https://api.psychhub.ke/api/v1/payments/mpesa/callback",
            "webhook_secret": "mpesa_prod_webhook_secret_key",
        },
        "logging": {"level": "INFO", "format": "json"},
    }


@pytest.fixture(scope="session")
def test_engine() -> Generator[Engine, None, None]:
    """Provides a PostgreSQL test engine with transactional rollback isolation."""
    engine = None
    try:
        engine = create_engine(
            DEFAULT_TEST_DB_URL,
            pool_size=10,
            max_overflow=5,
            pool_pre_ping=True,
            isolation_level="READ COMMITTED",
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
    except Exception as exc:
        print(f"[TEST WARNING] PostgreSQL connection failed ({exc}). Falling back to SQLite.")
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
        )

    lock_conn = None
    try:
        skip_create_all = False
        if engine.dialect.name == "postgresql":
            lock_conn = engine.connect()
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
            Base.metadata.create_all(engine)
        yield engine
    finally:
        if lock_conn is not None:
            try:
                lock_conn.execute(text("SELECT pg_advisory_unlock_shared(2026112402)"))
                lock_conn.rollback()
            except Exception:
                pass
            lock_conn.close()
        if engine:
            engine.dispose()


@pytest.fixture(scope="function")
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provides a transactional session with automatic rollback after each test."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")

    yield session

    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provides a FastAPI TestClient wired to the isolated test db_session."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
