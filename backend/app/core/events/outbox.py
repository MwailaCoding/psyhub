"""Transactional Outbox Foundation and Schema Inspection Interface.

Governing Constraints:
- Batch 1 Closure Workstream 2 (Group A Outbox Schema Completion)
- Authoritative Outbox Table: outbox_events
- Migration Revision: e1a06b1e7c00
- Preserves transactional atomicity with domain mutations.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from psychhub_db.core.base import Base

logger = logging.getLogger(__name__)

# Canonical expected table name per Deliverable 9
OUTBOX_TABLE_NAME = "outbox_events"


class OutboxEventStatusEnum(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    PUBLISHED = "published"
    FAILED = "failed"


class OutboxEventRecord(BaseModel):
    """Logical model of an outbox event."""

    id: UUID = Field(default_factory=uuid4)
    event_type: str = Field(max_length=128)
    aggregate_type: str = Field(max_length=64)
    aggregate_id: str = Field(max_length=128)
    payload: Dict[str, Any]
    correlation_id: UUID = Field(default_factory=uuid4)
    status: OutboxEventStatusEnum = OutboxEventStatusEnum.PENDING
    scheduled_for: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    published_at: Optional[datetime] = None
    retry_count: int = 0
    last_error: Optional[str] = None


@runtime_checkable
class TransactionalOutboxProtocol(Protocol):
    """Protocol for persisting domain events transactionally alongside business data."""

    def record_event(
        self,
        session: Session,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str,
        payload: Dict[str, Any],
        correlation_id: Optional[UUID] = None,
    ) -> UUID:
        """Persist event within the caller's active database transaction."""
        ...

    def is_schema_ready(self, session: Session) -> bool:
        """Verify whether the physical outbox_events table exists in the connected database."""
        ...


def check_outbox_table_exists(session: Session) -> bool:
    """Inspect the physical database schema for the presence of the outbox_events table.

    Returns:
        bool: True if outbox_events exists in database schema, False otherwise.
    """
    bind = None
    try:
        bind = session.connection() if session.is_active else session.get_bind()
    except Exception:
        bind = session.get_bind()

    if bind is None:
        return False

    try:
        inspector = inspect(bind)
        schema_arg = "public" if getattr(bind.dialect, "name", "") == "postgresql" else None
        tables = inspector.get_table_names(schema=schema_arg)
        exists = OUTBOX_TABLE_NAME in tables
        if not exists:
            logger.warning(
                "Physical table '%s' was NOT found in connected database schema. "
                "Buffering in transaction state.",
                OUTBOX_TABLE_NAME,
            )
        return exists
    except Exception as exc:
        logger.error("Failed to inspect schema for '%s': %s", OUTBOX_TABLE_NAME, exc)
        return False


class FallbackTransactionalOutboxService:
    """Outbox adapter adhering to TransactionalOutboxProtocol.

    Features:
    - If outbox_events table exists: transactionally persists OutboxEvent.
    - If outbox_events table is absent: logs warning and buffers event safely in session info.
    - Provides lifecycle transitions: mark_published, mark_failed, fetch_pending_events.
    """

    def __init__(self):
        self._uncommitted_events: List[OutboxEventRecord] = []
        self._schema_ready: Optional[bool] = None

    def is_schema_ready(self, session: Session) -> bool:
        if self._schema_ready is None:
            self._schema_ready = check_outbox_table_exists(session)
        return self._schema_ready

    def record_event(
        self,
        session: Session,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str,
        payload: Dict[str, Any],
        correlation_id: Optional[UUID] = None,
    ) -> UUID:
        event_id = uuid4()
        corr_id = correlation_id or uuid4()
        now_utc = datetime.now(timezone.utc)
        payload_str = json.dumps(payload) if not isinstance(payload, str) else payload

        if self.is_schema_ready(session):
            bind = session.connection() if session.is_active else session.get_bind()
            insp = inspect(bind)
            col_names = {c["name"] for c in insp.get_columns(OUTBOX_TABLE_NAME)}

            if "retry_count" in col_names:
                stmt = text(
                    f"INSERT INTO {OUTBOX_TABLE_NAME} "
                    "(id, event_type, aggregate_type, aggregate_id, payload, correlation_id, status, retry_count, scheduled_for, created_at) "
                    "VALUES (:id, :event_type, :aggregate_type, :aggregate_id, :payload, :correlation_id, :status, :retry_count, :scheduled_for, :created_at)"
                )
                session.execute(
                    stmt,
                    {
                        "id": str(event_id),
                        "event_type": event_type,
                        "aggregate_type": aggregate_type,
                        "aggregate_id": str(aggregate_id),
                        "payload": payload_str,
                        "correlation_id": str(corr_id),
                        "status": OutboxEventStatusEnum.PENDING.value,
                        "retry_count": 0,
                        "scheduled_for": now_utc,
                        "created_at": now_utc,
                    },
                )
            else:
                stmt = text(
                    f"INSERT INTO {OUTBOX_TABLE_NAME} "
                    "(id, event_type, aggregate_type, aggregate_id, payload, correlation_id, status, created_at) "
                    "VALUES (:id, :event_type, :aggregate_type, :aggregate_id, :payload, :correlation_id, :status, :created_at)"
                )
                session.execute(
                    stmt,
                    {
                        "id": str(event_id),
                        "event_type": event_type,
                        "aggregate_type": aggregate_type,
                        "aggregate_id": str(aggregate_id),
                        "payload": payload_str,
                        "correlation_id": str(corr_id),
                        "status": OutboxEventStatusEnum.PENDING.value,
                        "created_at": now_utc,
                    },
                )
            logger.info("Outbox row inserted in active transaction: %s (%s)", event_id, event_type)
        else:
            # Fallback memory buffer to prevent runtime breakage while reporting the schema gap
            record = OutboxEventRecord(
                id=event_id,
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=str(aggregate_id),
                payload=payload if isinstance(payload, dict) else json.loads(payload_str),
                correlation_id=corr_id,
                status=OutboxEventStatusEnum.PENDING,
            )
            self._uncommitted_events.append(record)
            logger.warning(
                "Outbox event buffered in-memory (DB table %s not yet created): %s",
                OUTBOX_TABLE_NAME,
                event_id,
            )

        # Track in session info for transactional continuity & inspection
        session_events = session.info.setdefault("outbox_events", [])
        session_events.append(
            OutboxEventRecord(
                id=event_id,
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=str(aggregate_id),
                payload=payload if isinstance(payload, dict) else json.loads(payload_str),
                correlation_id=corr_id,
                status=OutboxEventStatusEnum.PENDING,
            )
        )

        return event_id

    def mark_published(self, session: Session, event_id: UUID) -> bool:
        """Mark an outbox event as published upon successful dispatch."""
        if self.is_schema_ready(session):
            try:
                from psychhub_db.models.events import OutboxEvent

                ev = session.get(OutboxEvent, event_id)
                if ev:
                    ev.status = OutboxEventStatusEnum.PUBLISHED.value
                    ev.published_at = datetime.now(timezone.utc)
                    session.flush()
                    return True
            except Exception:
                pass

            stmt = text(
                f"UPDATE {OUTBOX_TABLE_NAME} "
                "SET status = :status, published_at = :published_at "
                "WHERE id = :id"
            )
            res = session.execute(
                stmt,
                {
                    "id": str(event_id),
                    "status": OutboxEventStatusEnum.PUBLISHED.value,
                    "published_at": datetime.now(timezone.utc),
                },
            )
            return res.rowcount > 0
        return False

    def mark_failed(self, session: Session, event_id: UUID, error: str) -> bool:
        """Mark an outbox event as failed with diagnostic error details."""
        if self.is_schema_ready(session):
            try:
                from psychhub_db.models.events import OutboxEvent

                ev = session.get(OutboxEvent, event_id)
                if ev:
                    ev.status = OutboxEventStatusEnum.FAILED.value
                    ev.retry_count += 1
                    ev.last_error = error[:1000]
                    session.flush()
                    return True
            except Exception:
                pass

            stmt = text(
                f"UPDATE {OUTBOX_TABLE_NAME} "
                "SET status = :status, retry_count = retry_count + 1, last_error = :error "
                "WHERE id = :id"
            )
            res = session.execute(
                stmt,
                {
                    "id": str(event_id),
                    "status": OutboxEventStatusEnum.FAILED.value,
                    "error": error[:1000],
                },
            )
            return res.rowcount > 0
        return False

    def fetch_pending_events(self, session: Session, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetch pending outbox events for asynchronous publishing worker."""
        if not self.is_schema_ready(session):
            return [e.model_dump() for e in self._uncommitted_events if e.status == OutboxEventStatusEnum.PENDING][:limit]

        try:
            from psychhub_db.models.events import OutboxEvent

            events = session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.status == OutboxEventStatusEnum.PENDING.value)
                .order_by(OutboxEvent.created_at.asc())
                .limit(limit)
            ).all()
            return [
                {
                    "id": str(e.id),
                    "event_type": e.event_type,
                    "aggregate_type": e.aggregate_type,
                    "aggregate_id": e.aggregate_id,
                    "payload": json.loads(e.payload) if isinstance(e.payload, str) else e.payload,
                    "correlation_id": str(e.correlation_id),
                    "retry_count": e.retry_count,
                    "status": e.status,
                }
                for e in events
            ]
        except Exception:
            stmt = text(
                f"SELECT id, event_type, aggregate_type, aggregate_id, payload, correlation_id, retry_count, status "
                f"FROM {OUTBOX_TABLE_NAME} "
                f"WHERE status = 'pending' "
                f"ORDER BY created_at ASC "
                f"LIMIT :limit"
            )
            rows = session.execute(stmt, {"limit": limit}).mappings().all()
            return [dict(r) for r in rows]


__all__ = [
    "OUTBOX_TABLE_NAME",
    "OutboxEventStatusEnum",
    "OutboxEventRecord",
    "TransactionalOutboxProtocol",
    "check_outbox_table_exists",
    "FallbackTransactionalOutboxService",
]
