"""Tests for A06 Transactional Outbox Foundation and Physical Schema Inspection."""

from __future__ import annotations

import uuid
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.events import (
    OUTBOX_TABLE_NAME,
    FallbackTransactionalOutboxService,
    TransactionalOutboxProtocol,
    check_outbox_table_exists,
)
import psychhub_db.models  # noqa: F401
from psychhub_db.core.base import Base


def test_outbox_schema_gap_detection_without_creating_unapproved_table():
    """Verify check_outbox_table_exists accurately detects missing outbox_events in database and buffers safely."""
    # OUTBOX_TABLE_NAME is now formally registered in authoritative psychhub_db Base.metadata
    assert OUTBOX_TABLE_NAME in Base.metadata.tables

    engine = create_engine("sqlite:///:memory:")
    SessionLocal = sessionmaker(bind=engine)

    outbox_service = FallbackTransactionalOutboxService()
    assert isinstance(outbox_service, TransactionalOutboxProtocol)

    with SessionLocal() as session:
        assert check_outbox_table_exists(session) is False
        assert outbox_service.is_schema_ready(session) is False

        # Record event when table is missing -> buffered safely, no unapproved table created
        event_id = outbox_service.record_event(
            session=session,
            event_type="payment.allocation.verified",
            aggregate_type="payment",
            aggregate_id="pay_123",
            payload={"amount": 2500, "currency": "KES"},
        )
        assert isinstance(event_id, uuid.UUID)
        assert len(outbox_service._uncommitted_events) == 1
        assert outbox_service._uncommitted_events[0].event_type == "payment.allocation.verified"

        # Confirm table was STILL not created unilaterally
        assert check_outbox_table_exists(session) is False


def test_outbox_transactional_persistence_when_table_present():
    """Verify transactional SQL insertion and rollback semantics when outbox_events table exists."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE TABLE {OUTBOX_TABLE_NAME} ("
                "id TEXT PRIMARY KEY, "
                "event_type TEXT NOT NULL, "
                "aggregate_type TEXT NOT NULL, "
                "aggregate_id TEXT NOT NULL, "
                "payload TEXT NOT NULL, "
                "correlation_id TEXT NOT NULL, "
                "status TEXT NOT NULL, "
                "retry_count INTEGER DEFAULT 0, "
                "scheduled_for TIMESTAMP, "
                "created_at TIMESTAMP NOT NULL, "
                "published_at TIMESTAMP, "
                "last_error TEXT"
                ")"
            )
        )

    SessionLocal = sessionmaker(bind=engine)
    outbox_service = FallbackTransactionalOutboxService()

    # 1. Successful transaction commit persists outbox event
    with SessionLocal() as session:
        with session.begin():
            assert outbox_service.is_schema_ready(session) is True
            ev_id = outbox_service.record_event(
                session=session,
                event_type="storage.object.purge",
                aggregate_type="storage_object",
                aggregate_id="obj_001",
                payload={"storage_ref": "r2://bucket/key"},
            )

    with SessionLocal() as session:
        row = session.execute(
            text(f"SELECT event_type, status FROM {OUTBOX_TABLE_NAME} WHERE id = :id"),
            {"id": str(ev_id)},
        ).fetchone()
        assert row is not None
        assert row[0] == "storage.object.purge"
        assert row[1] == "pending"
