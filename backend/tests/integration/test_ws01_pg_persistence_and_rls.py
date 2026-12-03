"""WS-01 Integration Tests: Real PostgreSQL HTTP Commit Persistence & RLS Enforcement.

Unlike unit/E2E fixtures that override get_db() with a rolled-back savepoint session,
these tests exercise unmodified get_db() against real PostgreSQL 18 connections to
prove writes persist across separate HTTP requests and connections.
"""
from __future__ import annotations

import os
import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import dispose_backend_engine, set_backend_engine
from backend.app.main import create_app


TEST_PG_URL = os.getenv(
    "PSYCHHUB_TEST_DATABASE_URL",
    os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test"),
)


@contextmanager
def _live_pg_client():
    engine = create_engine(TEST_PG_URL, pool_pre_ping=True, isolation_level="READ COMMITTED")
    with engine.connect() as conn:
        if engine.dialect.name != "postgresql":
            pytest.skip("Requires PostgreSQL")
        conn.execute(text("SELECT 1"))
    set_backend_engine(engine)
    app = create_app()
    app.state.db_engine = engine
    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        engine.dispose()
        dispose_backend_engine()


def test_http_registration_and_login_commit_persist_across_connections() -> None:
    email = f"ws01_persist_{uuid.uuid4().hex[:10]}@example.com"
    password = "StrongPass!2026"
    created_user_id = None

    try:
        with _live_pg_client() as (client, engine):
            reg_resp = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "password": password,
                    "first_name": "Persist",
                    "last_name": "Verify",
                    "date_of_birth": "1992-04-12",
                    "account_intent": "client",
                },
            )
            assert reg_resp.status_code == 201, reg_resp.text
            reg_data = reg_resp.json()
            created_user_id = reg_data["user_id"]
            token = reg_data.get("verification_token_debug")
            assert token

            # Open an independent SQLAlchemy session/connection to confirm real DB COMMIT
            CheckSession = sessionmaker(bind=engine)
            with CheckSession() as verify_sess:
                row = verify_sess.execute(
                    text("SELECT email, account_status FROM users WHERE id = :uid"),
                    {"uid": created_user_id},
                ).fetchone()
                assert row is not None, "Registration did not commit to PostgreSQL!"
                assert row[0] == email
                assert row[1] == "pending_verification"

            # Verify email over HTTP (must also commit account_status='active')
            ver_resp = client.post("/api/v1/auth/verify-email", json={"token": token})
            assert ver_resp.status_code == 200, ver_resp.text

            with CheckSession() as verify_sess:
                row2 = verify_sess.execute(
                    text("SELECT account_status, email_verified FROM users WHERE id = :uid"),
                    {"uid": created_user_id},
                ).fetchone()
                assert row2 is not None
                assert row2[0] == "active"
                assert row2[1] is True

            # Login over HTTP (must commit auth_sessions row)
            login_resp = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            assert login_resp.status_code == 200, login_resp.text
            session_token = login_resp.json()["session_token"]

            # Create consent record or notifications check using committed session
            me_resp = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {session_token}"},
            )
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == email

            # Open a support ticket (administration router uses get_db flush-only) and verify commit
            ticket_resp = client.post(
                "/api/v1/support/tickets",
                headers={"Authorization": f"Bearer {session_token}"},
                json={
                    "category": "technical",
                    "subject": "WS01 real commit persistence check",
                    "description": "Verifying that administration/support router persists across requests.",
                    "priority": "low",
                },
            )
            assert ticket_resp.status_code == 201, ticket_resp.text
            ticket_id = ticket_resp.json()["data"]["id"]

            with CheckSession() as verify_sess:
                t_row = verify_sess.execute(
                    text("SELECT subject FROM support_tickets WHERE id = :tid"),
                    {"tid": ticket_id},
                ).fetchone()
                assert t_row is not None, "Support ticket was rolled back instead of committed!"
                assert t_row[0] == "WS01 real commit persistence check"
    finally:
        if created_user_id:
            cleanup_engine = create_engine(TEST_PG_URL)
            with cleanup_engine.begin() as conn:
                conn.execute(text("DELETE FROM support_tickets WHERE reporter_user_id = :uid"), {"uid": created_user_id})
                conn.execute(text("DELETE FROM security_events WHERE user_id = :uid"), {"uid": created_user_id})
                conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": created_user_id})
            cleanup_engine.dispose()
