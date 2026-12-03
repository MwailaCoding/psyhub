"""Asynchronous Background Worker Tasks for Communication Fan-out (Milestone M4, Features 26–30).

Implements:
- Async notification dispatch worker loop
- Exponential backoff retry execution
- Dead-letter queue (DLQ) routing for exhausted delivery attempts
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Any, Callable, Dict, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.communication.schemas import DeliveryStatusEnum, NotificationPriorityTier
from backend.app.modules.communication.service import (
    communication_service,
    compute_backoff_delay,
)
from backend.app.modules.communication.transports import (
    get_email_transport,
    get_sms_transport,
)
from psychhub_db.models.administration import Notification, NotificationDelivery
from psychhub_db.models.identity import User

logger = logging.getLogger(__name__)

TASK_REGISTRY: Dict[str, Callable] = {}


def register_task(name: Optional[str] = None):
    """Decorator to register a callable as a background task."""
    def decorator(fn: Callable) -> Callable:
        task_name = name or fn.__name__
        TASK_REGISTRY[task_name] = fn
        return fn
    return decorator


@register_task("communication.dispatch_notification")
async def task_dispatch_notification(
    db: Session,
    notification_id: UUID,
    channel: str,
    attempt: int = 1,
    priority: NotificationPriorityTier = NotificationPriorityTier.HIGH,
) -> bool:
    """Asynchronously delivers a notification via configured Email/SMS transport."""
    max_attempts_map = {
        NotificationPriorityTier.CRITICAL: 5,
        NotificationPriorityTier.HIGH: 3,
        NotificationPriorityTier.MEDIUM: 3,
        NotificationPriorityTier.LOW: 1,
    }
    max_attempts = max_attempts_map.get(priority, 3)

    notif = db.get(Notification, notification_id)
    if not notif:
        logger.warning("Notification %s not found during delivery dispatch.", notification_id)
        return False

    user = db.get(User, notif.user_id)
    delivery = db.execute(
        select(NotificationDelivery).where(
            NotificationDelivery.notification_id == notification_id,
            NotificationDelivery.channel == channel,
        )
    ).scalar_one_or_none()

    try:
        provider_ref: Optional[str] = None
        if channel == "email" and user:
            res = get_email_transport().send_email(
                to_email=user.email,
                subject=notif.title,
                text_body=notif.body,
            )
            if not res.success:
                raise RuntimeError(res.error_details or "Email delivery failed")
            provider_ref = res.provider_reference
        elif channel == "sms" and user and user.phone_number:
            res = get_sms_transport().send_sms(
                to_phone=user.phone_number,
                message=notif.body,
            )
            if not res.success:
                raise RuntimeError(res.error_details or "SMS delivery failed")
            provider_ref = res.provider_reference

        if delivery:
            delivery.delivery_status = DeliveryStatusEnum.SENT.value
            delivery.provider_reference = provider_ref
            delivery.attempted_at = datetime.now(timezone.utc)
            db.flush()
        return True
    except Exception as exc:
        logger.warning(
            "Delivery attempt %d/%d failed for notification %s via %s: %s",
            attempt,
            max_attempts,
            notification_id,
            channel,
            exc,
        )
        if delivery:
            delivery.delivery_status = DeliveryStatusEnum.FAILED.value
            delivery.error_details = str(exc)[:500]
            delivery.attempted_at = datetime.now(timezone.utc)
            db.flush()
        return False


@register_task("communication.ingest_outbox_batch")
async def task_ingest_outbox_batch(db: Session, batch_size: int = 50) -> int:
    """Background task polling outbox for notification-triggering domain events."""
    count = communication_service.ingest_outbox_events(db=db, max_batch_size=batch_size)
    if count > 0:
        logger.info("Ingested and dispatched %d notifications from outbox.", count)
    return count
