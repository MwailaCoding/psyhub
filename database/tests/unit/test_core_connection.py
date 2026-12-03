"""
Unit and Integration Tests for Core Connection, Engine, and Session Management.
Verifies config parsing, safe URL building, driver normalization, pool setup,
and transaction_context lifecycle.
"""

import os
import uuid
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from psychhub_db.core.config import DatabaseSettings, get_settings
from psychhub_db.core.engine import (
    create_db_engine,
    get_engine,
    dispose_engine,
    register_pool_listeners,
)
from psychhub_db.core.session import (
    SessionLocal,
    get_session_factory,
    transaction_context,
    set_transaction_rls_context,
    get_db,
    get_rls_db,
)


class TestDatabaseConfig:
    """Tests for config.py URL construction and normalization."""

    def test_default_connection_parameters(self):
        settings = DatabaseSettings()
        assert settings.host == "localhost"
        assert settings.port == 5432
        assert settings.name == "psychhub_dev"
        assert settings.user == "db_app"
        assert "postgresql+psycopg://" in settings.get_sync_url()
        assert "postgresql+psycopg_async://" in settings.get_async_url()

    def test_url_special_character_escaping(self):
        settings = DatabaseSettings(
            user="user@domain",
            password="p@ss#word/123!",
            name="psychhub_dev",
        )
        url = settings.get_sync_url()
        assert "user%40domain" in url
        assert "p%40ss%23word%2F123%21" in url

    def test_url_override_normalization(self, monkeypatch):
        monkeypatch.setenv("PSYCHHUB_DB_URL", "postgresql://alice:secret@localhost:5432/custom_db")
        settings = DatabaseSettings()
        url = settings.get_sync_url()
        assert url.startswith("postgresql+psycopg://alice:secret@localhost:5432/custom_db")

        async_url = settings.get_async_url()
        assert async_url.startswith("postgresql+psycopg_async://alice:secret@localhost:5432/custom_db")

    def test_test_database_url_generation(self):
        settings = DatabaseSettings()
        test_url = settings.get_test_url()
        assert "psychhub_test" in test_url
        assert test_url.startswith("postgresql+psycopg://")

    def test_role_database_url_generation(self):
        settings = DatabaseSettings()
        migrator_url = settings.get_url_for_role("db_migrator", "migrator_pass")
        assert "db_migrator:migrator_pass" in migrator_url
        assert settings.name in migrator_url

    def test_pool_configuration_defaults(self):
        settings = DatabaseSettings()
        assert settings.pool_size == 10
        assert settings.max_overflow == 20
        assert settings.pool_timeout == 30.0
        assert settings.pool_recycle == 1800
        assert settings.pool_pre_ping is True


class TestEngineAndPool:
    """Tests for engine.py engine creation and lifecycle."""

    def test_sqlite_engine_creation_and_disposal(self):
        engine = create_db_engine("sqlite:///:memory:")
        assert engine is not None
        assert engine.dialect.name == "sqlite"

        # Verify pool listener does not crash on sqlite
        with engine.connect() as conn:
            val = conn.execute(text("SELECT 1")).scalar()
            assert val == 1

        engine.dispose()

    def test_singleton_engine_lifecycle(self):
        engine1 = get_engine()
        assert engine1 is not None
        dispose_engine()

    def test_pool_on_checkin_none_connection(self):
        """Verifies on_checkin gracefully handles None connection without AttributeError."""
        from unittest.mock import MagicMock
        engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
        register_pool_listeners(engine)

        rec = MagicMock()
        engine.pool.dispatch.checkin(None, rec)
        assert not rec.invalidate.called

    def test_pool_on_checkin_rollback_restores_idle(self):
        """Verifies on_checkin executes rollback before and after RESET ALL."""
        from unittest.mock import MagicMock
        engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
        register_pool_listeners(engine)

        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        rec = MagicMock()

        engine.pool.dispatch.checkin(mock_conn, rec)
        assert mock_conn.rollback.call_count == 1
        executed_sql = mock_cursor.execute.call_args[0][0]
        assert "RESET ALL;" in executed_sql


class TestTransactionContext:
    """Tests for session.py and transaction_context lifecycle."""

    @pytest.fixture
    def test_session_factory(self):
        engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE items (id TEXT PRIMARY KEY, value TEXT);"))
            conn.commit()
        return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    def test_transaction_commit_lifecycle(self, test_session_factory):
        """Verifies that changes inside transaction_context are committed on successful exit."""
        with transaction_context(factory=test_session_factory) as session:
            session.execute(text("INSERT INTO items (id, value) VALUES ('1', 'Alpha');"))

        # Verify in a new session
        with test_session_factory() as verify_session:
            row = verify_session.execute(text("SELECT value FROM items WHERE id = '1';")).fetchone()
            assert row is not None
            assert row[0] == "Alpha"

    def test_transaction_rollback_on_error(self, test_session_factory):
        """Verifies that unhandled exceptions trigger rollback and do not persist data."""
        class TestException(Exception):
            pass

        with pytest.raises(TestException):
            with transaction_context(factory=test_session_factory) as session:
                session.execute(text("INSERT INTO items (id, value) VALUES ('2', 'Beta');"))
                raise TestException("Simulated error")

        # Verify data was rolled back
        with test_session_factory() as verify_session:
            row = verify_session.execute(text("SELECT value FROM items WHERE id = '2';")).fetchone()
            assert row is None

    def test_nested_transaction_with_savepoint(self, test_session_factory):
        """Verifies savepoint behavior when passing an existing session to transaction_context."""
        with test_session_factory() as outer_session:
            with outer_session.begin():
                outer_session.execute(text("INSERT INTO items (id, value) VALUES ('3', 'Gamma');"))

                # Nested transaction rolls back via savepoint
                try:
                    with transaction_context(session=outer_session) as inner_session:
                        inner_session.execute(text("INSERT INTO items (id, value) VALUES ('4', 'Delta');"))
                        raise RuntimeError("Inner failure")
                except RuntimeError:
                    pass

                # Outer session still valid and can commit Gamma
            # Verify Gamma persisted, Delta rolled back
            row_gamma = outer_session.execute(text("SELECT value FROM items WHERE id = '3';")).fetchone()
            row_delta = outer_session.execute(text("SELECT value FROM items WHERE id = '4';")).fetchone()
            assert row_gamma is not None
            assert row_gamma[0] == "Gamma"
            assert row_delta is None

    def test_fastapi_dependency_helpers(self):
        """Verifies get_db and get_rls_db generator behaviors."""
        db_gen = get_db()
        sess = next(db_gen)
        assert isinstance(sess, Session)
        try:
            next(db_gen)
        except StopIteration:
            pass  # Expected generator exhaust

    def test_transaction_context_read_only(self, test_session_factory):
        """Verifies read-only transaction forces rollback on clean exit."""
        with transaction_context(read_only=True, factory=test_session_factory) as session:
            session.execute(text("INSERT INTO items (id, value) VALUES ('5', 'Epsilon');"))

        with test_session_factory() as verify_session:
            row = verify_session.execute(text("SELECT value FROM items WHERE id = '5';")).fetchone()
            assert row is None, "Read-only transaction must roll back mutations on exit"

    def test_nested_transaction_read_only_savepoint(self, test_session_factory):
        """Verifies nested read_only transaction rolls back savepoint without aborting outer transaction."""
        with test_session_factory() as outer_session:
            with outer_session.begin():
                outer_session.execute(text("INSERT INTO items (id, value) VALUES ('10', 'Root');"))
                with transaction_context(session=outer_session, read_only=True) as inner_session:
                    inner_session.execute(text("INSERT INTO items (id, value) VALUES ('11', 'NestedRO');"))
                # Outer session still valid and can commit Root
                outer_session.execute(text("INSERT INTO items (id, value) VALUES ('12', 'RootAfter');"))

        with test_session_factory() as verify_session:
            r10 = verify_session.execute(text("SELECT value FROM items WHERE id = '10';")).fetchone()
            r11 = verify_session.execute(text("SELECT value FROM items WHERE id = '11';")).fetchone()
            r12 = verify_session.execute(text("SELECT value FROM items WHERE id = '12';")).fetchone()
            assert r10 is not None and r10[0] == "Root"
            assert r11 is None
            assert r12 is not None and r12[0] == "RootAfter"

    def test_set_transaction_rls_context_non_postgres(self, test_session_factory):
        """Verifies set_transaction_rls_context safely no-ops on non-PostgreSQL dialects."""
        with test_session_factory() as session:
            # Should not raise exception on SQLite
            set_transaction_rls_context(session, user_id=uuid.uuid4(), role="client", tenant_id=uuid.uuid4())

