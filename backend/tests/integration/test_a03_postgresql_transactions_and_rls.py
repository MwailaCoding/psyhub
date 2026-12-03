"""
Specialist Agent A03 Live PostgreSQL 18.6 Integration Test Suite:
Connection & Pool Lifecycle, Transaction Commit/Rollback, Savepoint Nesting,
Read-Only Enforcement, RLS Context Propagation (A05 Coordination), and FastAPI DI.
"""

from __future__ import annotations

import asyncio
from datetime import date
import os
import uuid

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from psychhub_db.core.engine import create_db_engine
from psychhub_db.models.identity import User
from backend.app.core.contracts.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.core.database import (
    GUC_ROLE,
    GUC_TENANT_ID,
    GUC_USER_ID,
    clear_session_rls_context,
    db_error_boundary,
    get_current_rls_gucs,
    get_db,
    get_read_only_db,
    get_rls_db,
    savepoint,
    set_backend_engine,
    set_session_rls_context,
    set_transaction_rls_context,
    transaction_context,
    transactional,
    transactional_rls_context,
    verify_database_connection,
)
from backend.app.core.exceptions import DomainException, ReadOnlyTransactionError


@pytest.fixture(scope="module")
def pg_engine():
    """Create a dedicated PostgreSQL 18.6 test engine with pool listeners attached."""
    db_url = os.getenv(
        "PSYCHHUB_TEST_DATABASE_URL",
        os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_db"),
    )
    engine = create_db_engine(url=db_url, pool_size=2, max_overflow=2)
    set_backend_engine(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def pg_factory(pg_engine) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the PostgreSQL test engine."""
    return sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False, class_=Session)


def _build_test_user(email_prefix: str = "a03_test") -> User:
    uid = uuid.uuid4()
    return User(
        id=uid,
        email=f"{email_prefix}_{uid.hex[:10]}@psychhub.co.ke",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g",
        account_status="active",
        email_verified=True,
        phone_verified=False,
    )


class TestA03PostgreSQLConnectionAndPoolLifecycle:
    """Verify PostgreSQL connectivity, baseline settings, and pool checkin sanitization."""

    def test_verify_database_connection_and_baseline_settings(self, pg_engine):
        assert verify_database_connection(pg_engine) is True

        with pg_engine.connect() as conn:
            enc = conn.execute(text("SHOW client_encoding;")).scalar()
            assert enc == "UTF8"

    def test_pool_checkin_sanitizes_session_level_gucs(self):
        """Verify QueuePool on_checkin executes RESET ALL and clears lingering session GUCs."""
        db_url = os.getenv(
            "PSYCHHUB_TEST_DATABASE_URL",
            os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_db"),
        )
        single_conn_engine = create_db_engine(url=db_url, pool_size=1, max_overflow=0)
        try:
            # 1. Check out the single connection and set a session-level GUC (is_local=false)
            with single_conn_engine.connect() as conn1:
                conn1.execute(
                    text(
                        "SELECT set_config('app.current_user_id', 'leaked-user-id', false), "
                        "       set_config('app.current_role', 'super_admin', false), "
                        "       set_config('app.current_tenant_id', 'leaked-tenant', false);"
                    )
                )
                conn1.commit()

            # 2. Check out the exact same physical connection from the 1-connection pool
            with single_conn_engine.connect() as conn2:
                row = conn2.execute(
                    text(
                        "SELECT "
                        "current_setting('app.current_user_id', true) AS uid, "
                        "current_setting('app.current_role', true) AS role, "
                        "current_setting('app.current_tenant_id', true) AS tid;"
                    )
                ).mappings().first()
                assert row is not None
                assert (row["uid"] or "") == ""
                assert (row["role"] or "") == ""
                assert (row["tid"] or "") == ""
        finally:
            single_conn_engine.dispose()


class TestA03TransactionBoundariesCommitRollbackAndSavepoints:
    """Verify commit, automatic rollback, nested savepoints, read-only enforcement, and @transactional."""

    def test_transaction_context_commits_on_clean_exit(self, pg_factory):
        user = _build_test_user("commit_ok")
        user_id = user.id

        try:
            with transaction_context(factory=pg_factory) as session:
                session.add(user)

            # Verify persisted in a fresh session
            with pg_factory() as check_session:
                persisted = check_session.get(User, user_id)
                assert persisted is not None
                assert persisted.email == user.email
        finally:
            with transaction_context(factory=pg_factory) as cleanup_session:
                obj = cleanup_session.get(User, user_id)
                if obj is not None:
                    cleanup_session.delete(obj)

    def test_transaction_context_rolls_back_automatically_on_exception(self, pg_factory):
        user = _build_test_user("rollback_err")
        user_id = user.id

        with pytest.raises(ValueError, match="abort unit of work"):
            with transaction_context(factory=pg_factory) as session:
                session.add(user)
                session.flush()
                raise ValueError("abort unit of work")

        # Verify 0 rows persisted
        with pg_factory() as check_session:
            assert check_session.get(User, user_id) is None

    def test_nested_transaction_context_uses_savepoint_for_partial_rollback(self, pg_factory):
        outer_user = _build_test_user("outer_keep")
        inner_user = _build_test_user("inner_discard")
        outer_id = outer_user.id
        inner_id = inner_user.id

        try:
            with transaction_context(factory=pg_factory) as outer_session:
                outer_session.add(outer_user)
                outer_session.flush()

                # Nested transaction_context creates a SAVEPOINT and rolls back only inner_user
                with pytest.raises(RuntimeError, match="inner savepoint failure"):
                    with transaction_context(session=outer_session) as nested_session:
                        nested_session.add(inner_user)
                        nested_session.flush()
                        raise RuntimeError("inner savepoint failure")

                # Outer transaction remains active and healthy!
                assert outer_session.in_transaction()

            # Verify outer_user committed while inner_user rolled back
            with pg_factory() as check_session:
                assert check_session.get(User, outer_id) is not None
                assert check_session.get(User, inner_id) is None
        finally:
            with transaction_context(factory=pg_factory) as cleanup_session:
                obj = cleanup_session.get(User, outer_id)
                if obj is not None:
                    cleanup_session.delete(obj)

    def test_savepoint_helper_partial_rollback(self, pg_factory):
        outer_user = _build_test_user("sp_outer")
        inner_user = _build_test_user("sp_inner")

        try:
            with transaction_context(factory=pg_factory) as session:
                session.add(outer_user)
                session.flush()

                with pytest.raises(KeyError):
                    with savepoint(session):
                        session.add(inner_user)
                        session.flush()
                        raise KeyError("revert savepoint")

            with pg_factory() as check_session:
                assert check_session.get(User, outer_user.id) is not None
                assert check_session.get(User, inner_user.id) is None
        finally:
            with transaction_context(factory=pg_factory) as cleanup_session:
                obj = cleanup_session.get(User, outer_user.id)
                if obj is not None:
                    cleanup_session.delete(obj)

    def test_read_only_transaction_blocks_mutations_with_25006(self, pg_factory):
        """Verify read_only=True executes SET TRANSACTION READ ONLY; and rejects write queries."""
        user = _build_test_user("readonly_reject")

        with pytest.raises(ReadOnlyTransactionError) as exc_info:
            with db_error_boundary():
                with transaction_context(factory=pg_factory, read_only=True) as ro_session:
                    ro_session.add(user)
                    ro_session.flush()

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "READ_ONLY_TRANSACTION_VIOLATION"

    def test_transactional_decorator_sync_and_async(self, pg_factory):
        sync_user = _build_test_user("dec_sync")
        async_user = _build_test_user("dec_async")

        @transactional()
        def create_user_sync(u: User, db: Session | None = None) -> uuid.UUID:
            assert db is not None
            db.add(u)
            return u.id

        @transactional()
        async def create_user_async(u: User, db: Session | None = None) -> uuid.UUID:
            assert db is not None
            db.add(u)
            return u.id

        @transactional()
        def failing_service(u: User, db: Session | None = None) -> None:
            assert db is not None
            db.add(u)
            db.flush()
            raise RuntimeError("service failure")

        try:
            created_sync_id = create_user_sync(sync_user)
            created_async_id = asyncio.run(create_user_async(async_user))

            failed_user = _build_test_user("dec_fail")
            with pytest.raises(RuntimeError, match="service failure"):
                failing_service(failed_user)

            with pg_factory() as check_session:
                assert check_session.get(User, created_sync_id) is not None
                assert check_session.get(User, created_async_id) is not None
                assert check_session.get(User, failed_user.id) is None
        finally:
            with transaction_context(factory=pg_factory) as cleanup_session:
                for uid in (sync_user.id, async_user.id):
                    obj = cleanup_session.get(User, uid)
                    if obj is not None:
                        cleanup_session.delete(obj)


class TestA03RLSContextPropagationAndA05Coordination:
    """Verify R4: RLS transaction-local GUC injection, A05 principal coordination, and default-deny."""

    def test_rls_context_injection_with_authenticated_principal(self, pg_factory):
        user_id = uuid.uuid4()
        tenant_id = uuid.uuid4()
        principal = AuthenticatedPrincipal(
            id=user_id,
            email="therapist@psychhub.co.ke",
            account_status=AccountStatusEnum.ACTIVE,
            roles=["professional", "client"],
            permissions={"pro_profile:read:self"},
            tenant_id=tenant_id,
        )

        with transaction_context(factory=pg_factory, principal=principal) as session:
            gucs = get_current_rls_gucs(session)
            assert gucs[GUC_USER_ID] == str(user_id)
            assert gucs[GUC_ROLE] == "professional"
            assert gucs[GUC_TENANT_ID] == str(tenant_id)

        # Verify transaction-local revert in subsequent transaction
        with transaction_context(factory=pg_factory) as subsequent_session:
            gucs_after = get_current_rls_gucs(subsequent_session)
            assert gucs_after[GUC_USER_ID] == ""
            assert gucs_after[GUC_ROLE] == ""
            assert gucs_after[GUC_TENANT_ID] == ""

    def test_rls_override_role_validation_and_unauthorized_denial(self, pg_factory):
        principal = AuthenticatedPrincipal(
            id=uuid.uuid4(),
            email="multi@psychhub.co.ke",
            account_status=AccountStatusEnum.ACTIVE,
            roles=["client", "professional"],
            permissions=set(),
        )

        # Valid override to assigned role 'professional'
        with transactional_rls_context(principal=principal, override_role="professional") as session:
            gucs = get_current_rls_gucs(session)
            assert gucs[GUC_ROLE] == "professional"

        # Invalid override to unassigned role 'super_admin' -> denied (empty role string)
        with transactional_rls_context(principal=principal, override_role="super_admin") as session:
            gucs = get_current_rls_gucs(session)
            assert gucs[GUC_USER_ID] == str(principal.id)
            assert gucs[GUC_ROLE] == ""

    def test_clear_session_rls_context_resets_gucs_within_transaction(self, pg_factory):
        uid = uuid.uuid4()
        with transaction_context(factory=pg_factory, user_id=uid, role="client") as session:
            assert get_current_rls_gucs(session)[GUC_USER_ID] == str(uid)
            clear_session_rls_context(session)
            assert get_current_rls_gucs(session) == {
                GUC_USER_ID: "",
                GUC_ROLE: "",
                GUC_TENANT_ID: "",
            }


class TestA03FastAPIRouteDependencyIntegration:
    """Verify end-to-end FastAPI endpoint execution using get_db, get_rls_db, and get_read_only_db."""

    def test_fastapi_endpoints_with_session_dependencies(self, pg_engine):
        app = FastAPI()

        @app.exception_handler(DomainException)
        async def _handle_domain_exc(request, exc: DomainException):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "message": exc.message})

        @app.get("/test/plain-db")
        def route_plain_db(db: Session = Depends(get_db)):
            val = db.execute(text("SELECT 42")).scalar()
            return {"result": val}

        @app.post("/test/rls-db")
        def route_rls_db(uid: str, role: str, db: Session = Depends(get_rls_db)):
            set_transaction_rls_context(db, user_id=uid, role=role)
            return get_current_rls_gucs(db)

        @app.post("/test/read-only-mutation")
        def route_read_only_mutation(db: Session = Depends(get_read_only_db)):
            with db_error_boundary():
                user = _build_test_user("ro_route")
                db.add(user)
                db.flush()
            return {"status": "unexpected"}

        with TestClient(app) as client:
            res1 = client.get("/test/plain-db")
            assert res1.status_code == 200
            assert res1.json() == {"result": 42}

            test_uid = str(uuid.uuid4())
            res2 = client.post("/test/rls-db", params={"uid": test_uid, "role": "professional"})
            assert res2.status_code == 200
            assert res2.json()[GUC_USER_ID] == test_uid
            assert res2.json()[GUC_ROLE] == "professional"

            res3 = client.post("/test/read-only-mutation")
            assert res3.status_code == 403
            assert res3.json()["code"] == "READ_ONLY_TRANSACTION_VIOLATION"
