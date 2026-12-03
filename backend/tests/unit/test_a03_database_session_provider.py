"""
Specialist Agent A03 Unit & Contract Test Suite:
Database Session Provider, Request-Scoped Lifecycle, Transaction Boundaries,
Error Translation, and Architectural Non-Duplication Invariants.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError, TimeoutError as SATimeoutError
from sqlalchemy.orm import Session

import psychhub_db
from psychhub_db.models.identity import User
from backend.app.core.config import ValidatedAppSettings
from backend.app.core.contracts.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.core.contracts.v1.database import (
    DatabaseSessionProviderProtocol,
    DefaultDatabaseSessionProvider,
    TransactionContextProtocol,
    default_session_provider,
)
from backend.app.core.database import (
    GUC_ROLE,
    GUC_TENANT_ID,
    GUC_USER_ID,
    SessionLocal,
    clear_session_rls_context,
    db_error_boundary,
    get_current_rls_gucs,
    get_db,
    get_db_session,
    get_read_only_db,
    get_rls_db,
    get_rls_db_session,
    init_engine_from_settings,
    initialize_connection_on_connect,
    sanitize_connection_on_checkin,
    savepoint,
    set_session_rls_context,
    set_transaction_rls_context,
    transaction_context,
    transactional,
    transactional_rls_context,
    translate_db_exception,
    verify_database_connection,
)
from backend.app.core.exceptions import (
    ConcurrentModificationError,
    ConsentRequiredError,
    DatabaseCheckConstraintError,
    DatabasePoolExhaustedError,
    DuplicateResourceConflictError,
    ImmutableEntityModificationError,
    LedgerImbalanceError,
    ReadOnlyTransactionError,
    ReferenceIntegrityError,
    SlotUnavailableConflictError,
)


class TestA03DatabasePackageConsumptionAndContracts:
    """Verify R1 & R2: Independent psychhub_db consumption and shared contract compliance."""

    def test_psychhub_db_package_imported_correctly(self):
        assert hasattr(psychhub_db, "__version__")
        assert psychhub_db.__version__ == "0.1.0"
        assert SessionLocal.kw.get("autoflush") is False
        assert SessionLocal.kw.get("expire_on_commit") is False

    def test_shared_contract_v1_protocol_compliance(self):
        provider = DefaultDatabaseSessionProvider()
        assert isinstance(provider, DatabaseSessionProviderProtocol)
        assert isinstance(default_session_provider, DatabaseSessionProviderProtocol)
        assert isinstance(transaction_context, TransactionContextProtocol)

    def test_zero_orm_model_duplication_in_backend(self):
        """AC-R2-01: AST scan confirms zero DeclarativeBase subclasses or ORM table definitions in backend/app or app/."""
        repo_root = Path(__file__).resolve().parents[2]
        scan_dirs = [repo_root / "backend" / "app", repo_root / "app"]
        forbidden_bases = {"DeclarativeBase", "Base"}
        violations: list[str] = []

        for scan_dir in scan_dirs:
            if not scan_dir.exists():
                continue
            for py_file in scan_dir.rglob("*.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef):
                        for base in node.bases:
                            base_name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", None)
                            if base_name in forbidden_bases:
                                violations.append(f"{py_file}:{node.lineno} class {node.name}({base_name})")
                        for stmt in node.body:
                            if isinstance(stmt, ast.Assign):
                                for target in stmt.targets:
                                    if isinstance(target, ast.Name) and target.id == "__tablename__":
                                        violations.append(f"{py_file}:{stmt.lineno} {node.name}.__tablename__")

        assert violations == [], f"Duplicate ORM models detected outside psychhub_db: {violations}"

    def test_zero_alembic_duplication_in_backend(self):
        """AC-R2-02: Confirm backend contains no secondary alembic.ini or alembic/ directory."""
        backend_dir = Path(__file__).resolve().parents[2]
        repo_root = backend_dir.parent
        assert not (backend_dir / "alembic.ini").exists()
        assert not (backend_dir / "alembic").exists()
        assert (repo_root / "database" / "alembic.ini").exists()
        assert (repo_root / "database" / "alembic").is_dir()

    def test_zero_runtime_ddl_in_lifespan(self):
        """AC-R2-03: Confirm application lifespan does not call create_all or alembic upgrade."""
        backend_dir = Path(__file__).resolve().parents[2]
        lifespan_file = backend_dir / "app" / "core" / "lifespan.py"
        content = lifespan_file.read_text(encoding="utf-8")
        assert "create_all" not in content
        assert "alembic" not in content.lower()


class TestA03SessionLifecycleAndCleanup:
    """Verify R2: Request-scoped session lifecycle and deterministic cleanup in finally blocks."""

    def test_get_db_closes_session_on_normal_exit(self, monkeypatch):
        mock_session = MagicMock(spec=Session)
        mock_session.in_transaction.return_value = False
        monkeypatch.setattr("backend.app.core.database.dependencies.SessionLocal", lambda: mock_session)

        gen = get_db()
        yielded = next(gen)
        assert yielded is mock_session
        mock_session.close.assert_not_called()

        with pytest.raises(StopIteration):
            next(gen)

        mock_session.close.assert_called_once()

    def test_get_db_rolls_back_and_closes_session_on_exception(self, monkeypatch):
        mock_session = MagicMock(spec=Session)
        mock_session.in_transaction.return_value = True
        monkeypatch.setattr("backend.app.core.database.dependencies.SessionLocal", lambda: mock_session)

        gen = get_db()
        yielded = next(gen)
        assert yielded is mock_session

        with pytest.raises(RuntimeError, match="route failure"):
            gen.throw(RuntimeError("route failure"))

        mock_session.rollback.assert_called_once()
        mock_session.close.assert_called_once()

    def test_get_db_session_alias_lifecycle(self, monkeypatch):
        mock_session = MagicMock(spec=Session)
        mock_session.in_transaction.return_value = False
        monkeypatch.setattr("backend.app.core.database.dependencies.SessionLocal", lambda: mock_session)

        gen = get_db_session()
        assert next(gen) is mock_session
        with pytest.raises(StopIteration):
            next(gen)
        mock_session.close.assert_called_once()


class TestA03PoolSanitizationListenersUnit:
    """Verify connection pool listener resilience and invalidation on failure."""

    def test_sanitize_connection_on_checkin_executes_reset_all(self):
        mock_conn = MagicMock()
        mock_conn.autocommit = False
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_record = MagicMock()

        sanitize_connection_on_checkin(mock_conn, mock_record)

        mock_conn.rollback.assert_called_once()
        mock_cursor.execute.assert_called_once()
        executed_sql = mock_cursor.execute.call_args[0][0]
        assert "RESET ALL" in executed_sql
        assert "app.current_user_id" in executed_sql
        assert "app.current_role" in executed_sql
        assert "app.current_tenant_id" in executed_sql
        assert mock_conn.autocommit is False
        mock_record.invalidate.assert_not_called()

    def test_sanitize_connection_on_checkin_invalidates_on_error(self):
        mock_conn = MagicMock()
        mock_conn.rollback.side_effect = RuntimeError("broken socket")
        mock_record = MagicMock()

        sanitize_connection_on_checkin(mock_conn, mock_record)

        mock_record.invalidate.assert_called_once()

    def test_initialize_connection_on_connect_sets_utc_and_utf8(self):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_record = MagicMock()

        initialize_connection_on_connect(mock_conn, mock_record)

        calls = [c[0][0] for c in mock_cursor.execute.call_args_list]
        assert "SET timezone = 'UTC';" in calls
        assert "SET client_encoding = 'UTF8';" in calls
        mock_conn.rollback.assert_called_once()


class TestA03DatabaseExceptionTranslation:
    """Verify R3: PostgreSQL SQLSTATE and trigger exception translation to DomainException."""

    @staticmethod
    def _make_db_error(cls, sqlstate: str, message: str, constraint_name: str | None = None):
        orig = Exception(message)
        orig.sqlstate = sqlstate  # type: ignore[attr-defined]
        if constraint_name:
            diag = MagicMock()
            diag.constraint_name = constraint_name
            orig.diag = diag  # type: ignore[attr-defined]
        return cls("statement", {}, orig)

    def test_translate_gist_exclusion_violation_23p01(self):
        err = self._make_db_error(
            IntegrityError,
            "23P01",
            "conflicting key value violates exclusion constraint \"ex_slot_reservations_no_overlap\"",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, SlotUnavailableConflictError)
        assert translated.status_code == 409
        assert translated.code == "SLOT_ALREADY_RESERVED"

    def test_translate_unique_violation_23505(self):
        err = self._make_db_error(
            IntegrityError,
            "23505",
            "duplicate key value violates unique constraint \"uq_users_email\"",
            constraint_name="uq_users_email",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, DuplicateResourceConflictError)
        assert translated.status_code == 409
        assert translated.details.get("constraint") == "uq_users_email"

    def test_translate_foreign_key_violation_23503(self):
        err = self._make_db_error(
            IntegrityError,
            "23503",
            "insert or update on table violates foreign key constraint",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, ReferenceIntegrityError)
        assert translated.status_code == 422

    def test_translate_check_violation_23514(self):
        err = self._make_db_error(
            IntegrityError,
            "23514",
            "new row for relation violates check constraint \"ck_positive_amount\"",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, DatabaseCheckConstraintError)
        assert translated.status_code == 422

    def test_translate_read_only_violation_25006(self):
        err = self._make_db_error(
            ProgrammingError,
            "25006",
            "cannot execute INSERT in a read-only transaction",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, ReadOnlyTransactionError)
        assert translated.status_code == 403

    def test_translate_serialization_failure_40001(self):
        err = self._make_db_error(
            OperationalError,
            "40001",
            "could not serialize access due to concurrent update",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, ConcurrentModificationError)
        assert translated.status_code == 409

    def test_translate_ledger_imbalance_trigger_p0001(self):
        err = self._make_db_error(
            IntegrityError,
            "P0001",
            "trg_ledger_transaction_balance: Journal transaction is unbalanced (debits != credits)",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, LedgerImbalanceError)
        assert translated.status_code == 422

    def test_translate_immutable_ledger_entry_trigger_p0001(self):
        err = self._make_db_error(
            IntegrityError,
            "P0001",
            "trg_ledger_entry_immutable: Posted ledger entries are immutable",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, ImmutableEntityModificationError)
        assert translated.status_code == 403

    def test_translate_recording_consent_trigger_p0001(self):
        err = self._make_db_error(
            IntegrityError,
            "P0001",
            "trg_check_recording_consent: Active recording consent required",
        )
        translated = translate_db_exception(err)
        assert isinstance(translated, ConsentRequiredError)
        assert translated.status_code == 403

    def test_translate_pool_exhausted_timeout(self):
        err = SATimeoutError("QueuePool limit of size 10 overflow 20 reached, connection timed out")
        translated = translate_db_exception(err)
        assert isinstance(translated, DatabasePoolExhaustedError)
        assert translated.status_code == 503
        assert translated.headers.get("Retry-After") == "5"

    def test_db_error_boundary_context_manager(self):
        err = self._make_db_error(
            IntegrityError,
            "23P01",
            "exclusion constraint ex_slot_reservations_no_overlap",
        )
        with pytest.raises(SlotUnavailableConflictError):
            with db_error_boundary():
                raise err
