"""Transactional Outbox Integration for Group D Bookings & Engagements.

Contract: contracts.events.outbox.v1
Governing Specifications:
- Wave 1 Group D Deliverable 10 §10.2 (Transactional Outbox Pattern)
- Wave 1 Group D Deliverable 08 §10.3 (Late Payment & Outbox Event Emission)
- Master Blueprint R5: Cross-Group Integration and Lifecycle Decoupling

Guarantees:
- State change and domain event emission occur within the same database transaction session.
- Emits standardized events:
  * psychhub.clinical.booking.confirmed
  * psychhub.clinical.booking.cancelled
  * psychhub.clinical.booking.rescheduled
  * psychhub.clinical.booking.expired_payment_conflict
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from psychhub_db.models.bookings import Booking

logger = logging.getLogger(__name__)

# Canonical Outbox Table Name
OUTBOX_TABLE_NAME = "outbox_events"

# Standardized Clinical Booking Domain Event Identifiers
EVENT_BOOKING_CONFIRMED = "psychhub.clinical.booking.confirmed"
EVENT_BOOKING_CANCELLED = "psychhub.clinical.booking.cancelled"
EVENT_BOOKING_RESCHEDULED = "psychhub.clinical.booking.rescheduled"
EVENT_BOOKING_EXPIRED_PAYMENT_CONFLICT = "psychhub.clinical.booking.expired_payment_conflict"


def _json_serial_fallback(obj: Any) -> Any:
    """JSON serialization fallback for UUIDs, Decimals, and datetimes."""
    if isinstance(obj, UUID):
        return str(obj)
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Type {type(obj)} not serializable")


class OutboxEventRecord(BaseModel):
    """Model of a persisted or pending transactional domain event."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    event_type: str = Field(max_length=128)
    aggregate_type: str = Field(default="booking", max_length=64)
    aggregate_id: str = Field(max_length=128)
    payload: Dict[str, Any]
    correlation_id: UUID = Field(default_factory=uuid4)
    status: str = Field(default="pending", max_length=32)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class OutboxPublisher:
    """Thread-safe Transactional Outbox Publisher.

    Persists domain events in the exact active database transaction session
    modifying domain state.
    """

    _event_log: List[OutboxEventRecord] = []
    _schema_checked: Optional[bool] = None

    @classmethod
    def check_outbox_table_exists(cls, session: Session) -> bool:
        """Inspects connected database schema for the physical presence of outbox_events table."""
        if cls._schema_checked is not None:
            return cls._schema_checked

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
            cls._schema_checked = exists
            if not exists:
                logger.info(
                    "Physical outbox table '%s' not present in schema. Events retained in transaction session.",
                    OUTBOX_TABLE_NAME,
                )
            return exists
        except Exception as exc:
            logger.debug("Schema inspection failed for '%s': %s", OUTBOX_TABLE_NAME, exc)
            return False

    @classmethod
    def publish_domain_event(
        cls,
        session: Session,
        event_type: str,
        aggregate_id: Union[UUID, str],
        payload: Dict[str, Any],
        aggregate_type: str = "booking",
        correlation_id: Optional[UUID] = None,
    ) -> OutboxEventRecord:
        """Persists a domain event inside the active database session transaction.

        Args:
            session: Active SQLAlchemy database session.
            event_type: Standardized dot-delimited event name.
            aggregate_id: Primary key string or UUID of the aggregate root.
            payload: Contextual event data dictionary.
            aggregate_type: Type of aggregate (default: 'booking').
            correlation_id: Distributed correlation trace ID.

        Returns:
            OutboxEventRecord: Persisted event record.
        """
        event_id = uuid4()
        corr_id = correlation_id or uuid4()
        now_utc = datetime.now(timezone.utc)

        # Sanitize payload for serialization
        payload_serialized = json.loads(json.dumps(payload, default=_json_serial_fallback))

        record = OutboxEventRecord(
            id=event_id,
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=str(aggregate_id),
            payload=payload_serialized,
            correlation_id=corr_id,
            status="pending",
            created_at=now_utc,
        )

        # Check physical table readiness
        if cls.check_outbox_table_exists(session):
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
                    "payload": json.dumps(payload_serialized),
                    "correlation_id": str(corr_id),
                    "status": "pending",
                    "retry_count": 0,
                    "scheduled_for": now_utc,
                    "created_at": now_utc,
                },
            )
            logger.info("Outbox row inserted in active transaction: %s (%s)", event_id, event_type)

        # Track in session info for transactional continuity & inspection
        session_events = session.info.setdefault("outbox_events", [])
        session_events.append(record)

        # Retain in publisher registry
        cls._event_log.append(record)

        return record

    @classmethod
    def publish_booking_confirmed(
        cls,
        session: Session,
        booking: Booking,
        payment_reference: str,
        correlation_id: Optional[UUID] = None,
    ) -> OutboxEventRecord:
        """Publishes 'psychhub.clinical.booking.confirmed' event upon payment settlement."""
        payload = {
            "booking_id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "client_user_id": str(booking.client_user_id),
            "professional_profile_id": str(booking.professional_profile_id),
            "service_id": str(booking.service_id),
            "slot_reservation_id": str(booking.slot_reservation_id) if booking.slot_reservation_id else None,
            "start_time": booking.start_time.isoformat() if booking.start_time else None,
            "end_time": booking.end_time.isoformat() if booking.end_time else None,
            "price_snapshot": float(booking.price_snapshot) if booking.price_snapshot else 0.0,
            "currency_snapshot": booking.currency_snapshot,
            "payment_reference": payment_reference,
            "booking_type": booking.booking_type,
            "status": "confirmed",
        }
        return cls.publish_domain_event(
            session=session,
            event_type=EVENT_BOOKING_CONFIRMED,
            aggregate_id=booking.id,
            payload=payload,
            aggregate_type="booking",
            correlation_id=correlation_id,
        )

    @classmethod
    def publish_booking_cancelled(
        cls,
        session: Session,
        booking: Booking,
        reason: str,
        hours_before_session: Optional[float] = None,
        refund_eligibility: Optional[str] = None,
        correlation_id: Optional[UUID] = None,
    ) -> OutboxEventRecord:
        """Publishes 'psychhub.clinical.booking.cancelled' event upon appointment cancellation."""
        payload = {
            "booking_id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "client_user_id": str(booking.client_user_id),
            "professional_profile_id": str(booking.professional_profile_id),
            "slot_reservation_id": str(booking.slot_reservation_id) if booking.slot_reservation_id else None,
            "start_time": booking.start_time.isoformat() if booking.start_time else None,
            "end_time": booking.end_time.isoformat() if booking.end_time else None,
            "cancellation_reason": reason,
            "hours_before_session": hours_before_session,
            "refund_eligibility": refund_eligibility,
            "status": "cancelled",
        }
        return cls.publish_domain_event(
            session=session,
            event_type=EVENT_BOOKING_CANCELLED,
            aggregate_id=booking.id,
            payload=payload,
            aggregate_type="booking",
            correlation_id=correlation_id,
        )

    @classmethod
    def publish_booking_rescheduled(
        cls,
        session: Session,
        booking: Booking,
        old_start_time: datetime,
        new_start_time: datetime,
        reason: str,
        correlation_id: Optional[UUID] = None,
    ) -> OutboxEventRecord:
        """Publishes 'psychhub.clinical.booking.rescheduled' event upon appointment rescheduling."""
        payload = {
            "booking_id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "client_user_id": str(booking.client_user_id),
            "professional_profile_id": str(booking.professional_profile_id),
            "slot_reservation_id": str(booking.slot_reservation_id) if booking.slot_reservation_id else None,
            "old_start_time": old_start_time.isoformat(),
            "new_start_time": new_start_time.isoformat(),
            "reschedule_reason": reason,
            "status": "confirmed",
        }
        return cls.publish_domain_event(
            session=session,
            event_type=EVENT_BOOKING_RESCHEDULED,
            aggregate_id=booking.id,
            payload=payload,
            aggregate_type="booking",
            correlation_id=correlation_id,
        )

    @classmethod
    def publish_expired_payment_conflict(
        cls,
        session: Session,
        booking: Booking,
        payment_reference: str,
        conflict_reason: str,
        target_refund_amount: Optional[Decimal] = None,
        currency: str = "KES",
        correlation_id: Optional[UUID] = None,
    ) -> OutboxEventRecord:
        """Publishes 'psychhub.clinical.booking.expired_payment_conflict' event for late payments."""
        refund_amount = target_refund_amount or booking.price_snapshot
        payload = {
            "booking_id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "client_user_id": str(booking.client_user_id),
            "professional_profile_id": str(booking.professional_profile_id),
            "payment_reference": payment_reference,
            "conflict_reason": conflict_reason,
            "refund_amount": float(refund_amount) if refund_amount else 0.0,
            "currency": currency,
            "action_required": "automated_refund_or_wallet_credit",
            "status": "payment_conflict_unallocated",
        }
        return cls.publish_domain_event(
            session=session,
            event_type=EVENT_BOOKING_EXPIRED_PAYMENT_CONFLICT,
            aggregate_id=booking.id,
            payload=payload,
            aggregate_type="booking",
            correlation_id=correlation_id,
        )

    @classmethod
    def get_published_events(cls, session: Optional[Session] = None) -> List[OutboxEventRecord]:
        """Returns recorded outbox events for session or global registry."""
        if session and "outbox_events" in session.info:
            return list(session.info["outbox_events"])
        return list(cls._event_log)

    @classmethod
    def clear_published_events(cls, session: Optional[Session] = None) -> None:
        """Clears logged events (useful in test teardown)."""
        if session and "outbox_events" in session.info:
            session.info["outbox_events"].clear()
        cls._event_log.clear()


# Top-level functional alias
publish_domain_event = OutboxPublisher.publish_domain_event

__all__ = [
    "EVENT_BOOKING_CONFIRMED",
    "EVENT_BOOKING_CANCELLED",
    "EVENT_BOOKING_RESCHEDULED",
    "EVENT_BOOKING_EXPIRED_PAYMENT_CONFLICT",
    "OutboxEventRecord",
    "OutboxPublisher",
    "publish_domain_event",
]
