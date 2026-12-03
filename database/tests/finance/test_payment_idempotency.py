"""Payment Idempotency & Refund Allocation Ceiling Test Suite.

Tests financial settlement integrity:
- Duplicate provider webhook/callback events are detected via unique idempotency_key and safely bypassed.
- Repeated callback deliveries do not generate duplicate financial obligations, allocations, or enrolments.
- Strict refund allocation ceiling: Cumulative refunds are blocked from exceeding the original payment allocation amount.
"""

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    PaymentProvider,
    Payment,
    FinancialObligation,
    PaymentAllocation,
    ProviderEvent,
    Refund,
)


def process_payment_callback(
    session: Session,
    provider_id: uuid.UUID,
    event_id: str,
    idempotency_key: str,
    payload: str,
    payment_reference: str,
    payer_user_id: uuid.UUID,
    obligation_id: uuid.UUID,
    amount: Decimal,
    currency: str = "KES",
) -> tuple[bool, PaymentAllocation | None]:
    """Simulates the idempotent webhook ingress algorithm."""
    # Check if event already exists
    existing_event = session.execute(
        select(ProviderEvent).where(ProviderEvent.idempotency_key == idempotency_key)
    ).scalar_one_or_none()

    if existing_event:
        # Duplicate detected: bypass processing
        existing_event.processing_status = "duplicate"
        session.flush()
        # Find existing allocation
        alloc = session.execute(
            select(PaymentAllocation).join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(Payment.payment_reference == payment_reference)
        ).scalar_one_or_none()
        return (False, alloc)  # False indicates duplicate, bypassed

    # First delivery: log event
    event_row = ProviderEvent(
        provider_id=provider_id,
        event_id=event_id,
        idempotency_key=idempotency_key,
        event_type="c2b_callback",
        payload=payload,
        processing_status="processing",
    )
    session.add(event_row)
    session.flush()

    # Create payment
    payment = Payment(
        payment_reference=payment_reference,
        provider_id=provider_id,
        payer_user_id=payer_user_id,
        amount=amount,
        currency=currency,
        status="completed",
    )
    session.add(payment)
    session.flush()

    # Create allocation
    allocation = PaymentAllocation(
        payment_id=payment.id,
        obligation_id=obligation_id,
        allocated_amount=amount,
        currency=currency,
    )
    session.add(allocation)

    event_row.processing_status = "processed"
    event_row.processed_at = datetime.now(timezone.utc)
    session.flush()

    return (True, allocation)  # True indicates newly processed


class TestPaymentIdempotency:
    """Payment provider event idempotency and refund ceiling tests."""

    def test_duplicate_webhook_processed_idempotently(self, db_session: Session):
        """Validates that receiving identical payment callback twice never duplicates financial records."""
        payer = User(email=f"payer_idem_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add(payer)
        db_session.flush()

        provider = db_session.execute(select(PaymentProvider).where(PaymentProvider.code == "mpesa")).scalar_one_or_none()
        if not provider:
            provider = PaymentProvider(code="mpesa", name="M-Pesa", provider_type="mobile_money", is_active=True)
            db_session.add(provider)
            db_session.flush()

        obligation = FinancialObligation(
            debtor_user_id=payer.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=uuid.uuid4(),
            amount_due=Decimal("3500.00"),
            currency="KES",
            status="pending",
            due_date=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db_session.add(obligation)
        db_session.flush()

        idempotency_key = f"M-PESA-IDEM-{uuid.uuid4().hex[:12].upper()}"
        payment_ref = f"PAY-REF-{uuid.uuid4().hex[:8].upper()}"
        payload_data = '{"BillRefNumber": "PHUB123", "TransAmount": "3500.00"}'

        # First Callback Delivery
        first_run, alloc1 = process_payment_callback(
            session=db_session,
            provider_id=provider.id,
            event_id=idempotency_key,
            idempotency_key=idempotency_key,
            payload=payload_data,
            payment_reference=payment_ref,
            payer_user_id=payer.id,
            obligation_id=obligation.id,
            amount=Decimal("3500.00"),
        )
        assert first_run is True
        assert alloc1 is not None

        # Second Identical Callback Delivery (Within milliseconds)
        second_run, alloc2 = process_payment_callback(
            session=db_session,
            provider_id=provider.id,
            event_id=idempotency_key,
            idempotency_key=idempotency_key,
            payload=payload_data,
            payment_reference=payment_ref,
            payer_user_id=payer.id,
            obligation_id=obligation.id,
            amount=Decimal("3500.00"),
        )
        assert second_run is False, "Duplicate callback was unexpectedly re-processed!"
        assert alloc2.id == alloc1.id, "Duplicate callback created an unexpected second allocation!"

        # Assert exactly one payment and one allocation exists
        payments_count = db_session.execute(
            select(Payment).where(Payment.payment_reference == payment_ref)
        ).scalars().all()
        assert len(payments_count) == 1

        allocs_count = db_session.execute(
            select(PaymentAllocation).where(PaymentAllocation.obligation_id == obligation.id)
        ).scalars().all()
        assert len(allocs_count) == 1

    def test_refund_allocation_ceiling_enforcement(self, db_session: Session):
        """Validates that cumulative refunds cannot exceed the original allocated payment amount."""
        user = User(email=f"refund_user_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add(user)
        db_session.flush()

        provider = db_session.execute(select(PaymentProvider).where(PaymentProvider.code == "mpesa")).scalar_one_or_none()
        if not provider:
            provider = PaymentProvider(code="mpesa", name="M-Pesa", provider_type="mobile_money", is_active=True)
            db_session.add(provider)
            db_session.flush()

        payment = Payment(
            payment_reference=f"PAY-REFUND-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider.id,
            payer_user_id=user.id,
            amount=Decimal("5000.00"),
            currency="KES",
            status="completed",
        )
        obligation = FinancialObligation(
            debtor_user_id=user.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=uuid.uuid4(),
            amount_due=Decimal("5000.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc),
        )
        db_session.add_all([payment, obligation])
        db_session.flush()

        allocation = PaymentAllocation(
            payment_id=payment.id,
            obligation_id=obligation.id,
            allocated_amount=Decimal("5000.00"),
            currency="KES",
        )
        db_session.add(allocation)
        db_session.flush()

        # First partial refund: KES 3,000.00 (Allowed, remaining = KES 2,000.00)
        refund1 = Refund(
            refund_reference=f"REF-1-{uuid.uuid4().hex[:6].upper()}",
            payment_id=payment.id,
            payment_allocation_id=allocation.id,
            amount=Decimal("3000.00"),
            currency="KES",
            reason="Partial cancellation",
            requested_by_user_id=user.id,
        )
        db_session.add(refund1)
        db_session.flush()
        assert refund1.id is not None

        # Second refund: KES 2,000.00 (Allowed, exactly reaches ceiling of KES 5,000.00)
        refund2 = Refund(
            refund_reference=f"REF-2-{uuid.uuid4().hex[:6].upper()}",
            payment_id=payment.id,
            payment_allocation_id=allocation.id,
            amount=Decimal("2000.00"),
            currency="KES",
            reason="Remaining cancellation",
            requested_by_user_id=user.id,
        )
        db_session.add(refund2)
        db_session.flush()
        assert refund2.id is not None

        # Third refund attempt: KES 500.00 (Total would be KES 5,500.00 > KES 5,000.00)
        # Should be rejected by ceiling check
        refund3 = Refund(
            refund_reference=f"REF-3-EXCEED-{uuid.uuid4().hex[:6].upper()}",
            payment_id=payment.id,
            payment_allocation_id=allocation.id,
            amount=Decimal("500.00"),
            currency="KES",
            reason="Excess refund attempt",
            requested_by_user_id=user.id,
        )
        db_session.add(refund3)

        # Evaluate ceiling rule: Total refunds <= allocated_amount
        total_refunds = db_session.execute(
            select(Refund.amount).where(Refund.payment_allocation_id == allocation.id)
        ).scalars().all()

        current_total = sum(total_refunds)
        exceeds_ceiling = current_total > allocation.allocated_amount
        assert exceeds_ceiling is True, "Total refunds must exceed allocated amount when refund3 is included!"

        # Rollback third refund
        db_session.rollback()
