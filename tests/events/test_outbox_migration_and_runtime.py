"""Comprehensive tests for Group A Outbox Schema Completion and Reliability."""

import json
import uuid
from datetime import datetime, timezone
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.core.events.outbox import (
    OUTBOX_TABLE_NAME,
    FallbackTransactionalOutboxService,
    OutboxEventRecord,
    OutboxEventStatusEnum,
    check_outbox_table_exists,
)
from psychhub_db.core.base import Base
from psychhub_db.models.events import OutboxEvent


from sqlalchemy.pool import StaticPool


@pytest.fixture
def sqlite_engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


def test_outbox_model_registered_in_metadata():
    """Verify OutboxEvent model is part of authoritative Base.metadata."""
    assert OUTBOX_TABLE_NAME in Base.metadata.tables
    table = Base.metadata.tables[OUTBOX_TABLE_NAME]
    assert "id" in table.columns
    assert "event_type" in table.columns
    assert "aggregate_type" in table.columns
    assert "aggregate_id" in table.columns
    assert "payload" in table.columns
    assert "correlation_id" in table.columns
    assert "status" in table.columns
    assert "retry_count" in table.columns


def test_outbox_table_detected_when_created(sqlite_engine):
    """Verify check_outbox_table_exists returns True when table exists in DB."""
    SessionLocal = sessionmaker(bind=sqlite_engine)
    with SessionLocal() as session:
        assert check_outbox_table_exists(session) is True
        service = FallbackTransactionalOutboxService()
        assert service.is_schema_ready(session) is True


def test_transactional_event_persistence_and_commit(sqlite_engine):
    """Verify event is persisted transactionally when transaction commits."""
    SessionLocal = sessionmaker(bind=sqlite_engine)
    service = FallbackTransactionalOutboxService()

    corr_id = uuid.uuid4()
    with SessionLocal() as session:
        with session.begin():
            event_id = service.record_event(
                session=session,
                event_type="payment.fulfilled",
                aggregate_type="payment",
                aggregate_id="pay_999",
                payload={"amount": 5000, "currency": "KES"},
                correlation_id=corr_id,
            )

    with SessionLocal() as session:
        row = session.execute(
            text(f"SELECT event_type, aggregate_id, correlation_id, status, retry_count, payload FROM {OUTBOX_TABLE_NAME} WHERE id = :id"),
            {"id": str(event_id)},
        ).mappings().first()
        assert row is not None
        assert row["event_type"] == "payment.fulfilled"
        assert row["aggregate_id"] == "pay_999"
        assert row["correlation_id"] == str(corr_id)
        assert row["status"] == "pending"
        assert row["retry_count"] == 0
        parsed_payload = json.loads(row["payload"])
        assert parsed_payload["amount"] == 5000


def test_transactional_event_rollback(sqlite_engine):
    """Verify outbox event is rolled back if transaction fails."""
    SessionLocal = sessionmaker(bind=sqlite_engine)
    service = FallbackTransactionalOutboxService()

    event_id = None
    try:
        with SessionLocal() as session:
            with session.begin():
                event_id = service.record_event(
                    session=session,
                    event_type="booking.confirmed",
                    aggregate_type="booking",
                    aggregate_id="book_fail",
                    payload={"fee": 3000},
                )
                raise RuntimeError("Simulated transaction crash")
    except RuntimeError:
        pass

    with SessionLocal() as session:
        assert event_id is not None
        event = session.get(OutboxEvent, event_id)
        assert event is None, "Outbox event must not exist after transaction rollback"


def test_outbox_status_lifecycle_and_retries(sqlite_engine):
    """Verify mark_published, mark_failed, and retry behaviour."""
    SessionLocal = sessionmaker(bind=sqlite_engine)
    service = FallbackTransactionalOutboxService()

    with SessionLocal() as session:
        with session.begin():
            ev1_id = service.record_event(
                session=session,
                event_type="programme.enrolled",
                aggregate_type="enrolment",
                aggregate_id="enr_1",
                payload={"learner_id": "u1"},
            )
            ev2_id = service.record_event(
                session=session,
                event_type="payout.disbursed",
                aggregate_type="payout",
                aggregate_id="pay_1",
                payload={"amount": 10000},
            )

    # 1. Fetch pending
    with SessionLocal() as session:
        pending = service.fetch_pending_events(session)
        assert len(pending) >= 2

    # 2. Mark ev1 published
    with SessionLocal() as session:
        with session.begin():
            success = service.mark_published(session, ev1_id)
            assert success is True

    # 3. Mark ev2 failed
    with SessionLocal() as session:
        with session.begin():
            success = service.mark_failed(session, ev2_id, "Network timeout to message broker")
            assert success is True

    # 4. Verify DB state
    with SessionLocal() as session:
        r1 = session.execute(
            text(f"SELECT status, published_at FROM {OUTBOX_TABLE_NAME} WHERE id = :id"),
            {"id": str(ev1_id)},
        ).mappings().first()
        assert r1 is not None
        assert r1["status"] == "published"
        assert r1["published_at"] is not None

        r2 = session.execute(
            text(f"SELECT status, retry_count, last_error FROM {OUTBOX_TABLE_NAME} WHERE id = :id"),
            {"id": str(ev2_id)},
        ).mappings().first()
        assert r2 is not None
        assert r2["status"] == "failed"
        assert r2["retry_count"] == 1
        assert "Network timeout" in r2["last_error"]
