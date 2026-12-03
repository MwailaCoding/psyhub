"""Domain 5: Payments, Subscriptions, Commissions & Earnings Models."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    String,
    Boolean,
    Integer,
    Numeric,
    DateTime,
    Text,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from psychhub_db.core.base import Base


# ---------------------------------------------------------------------------
# Payment Provider
# ---------------------------------------------------------------------------


class PaymentProvider(Base):
    """Registry of integrated payment providers (M-Pesa, card gateways, etc.)."""

    __tablename__ = "payment_providers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider_type: Mapped[str] = mapped_column(
        String(32), default="mobile_money", nullable=False
    )
    configuration_ref: Mapped[Optional[str]] = mapped_column(
        String(256), nullable=True, doc="Reference to external config (never raw credentials)."
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')",
            name="ck_provider_type",
        ),
    )


# ---------------------------------------------------------------------------
# Payment
# ---------------------------------------------------------------------------


class Payment(Base):
    """Core payment record — one per initiated payment transaction."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    payment_reference: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_providers.id"), nullable=False
    )
    payer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    obligation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("financial_obligations.id", ondelete="SET NULL"),
        nullable=True,
    )
    checkout_request_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    merchant_request_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    provider_receipt_number: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    payment_purpose: Mapped[str] = mapped_column(
        String(32), default="programme_purchase", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="initiated", nullable=False
    )
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        "PaymentAllocation", back_populates="payment"
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_positive_amount"),
        CheckConstraint(
            "status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')",
            name="ck_payment_status",
        ),
        CheckConstraint(
            "payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')",
            name="ck_payment_purpose",
        ),
        Index("ix_payments_payer_status", "payer_user_id", "status"),
        Index("ix_payments_created_at", "created_at"),
        Index("ix_payments_obligation", "obligation_id"),
        Index(
            "uq_payments_checkout_request_id",
            "checkout_request_id",
            unique=True,
            postgresql_where=text("checkout_request_id IS NOT NULL"),
            sqlite_where=text("checkout_request_id IS NOT NULL"),
        ),
        Index(
            "uq_payments_provider_receipt_number",
            "provider_receipt_number",
            unique=True,
            postgresql_where=text("provider_receipt_number IS NOT NULL"),
            sqlite_where=text("provider_receipt_number IS NOT NULL"),
        ),
    )


# ---------------------------------------------------------------------------
# Provider Event (webhook idempotency)
# ---------------------------------------------------------------------------


class ProviderEvent(Base):
    """Idempotent record of webhook / callback events from payment providers."""

    __tablename__ = "provider_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_providers.id"), nullable=False
    )
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(32), default="received", nullable=False
    )
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')",
            name="ck_provider_event_status",
        ),
        Index("ix_provider_events_provider_type", "provider_id", "event_type"),
    )


# ---------------------------------------------------------------------------
# Financial Obligation
# ---------------------------------------------------------------------------


class FinancialObligation(Base):
    """A financial obligation owed by a user — programme purchase, session fee, etc."""

    __tablename__ = "financial_obligations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    debtor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    obligation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[str] = mapped_column(
        String(32), default="programme", nullable=False
    )
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount_due: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    due_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        "PaymentAllocation", back_populates="obligation"
    )

    __table_args__ = (
        CheckConstraint("amount_due > 0", name="ck_obligation_positive_amount"),
        CheckConstraint("amount_paid >= 0", name="ck_obligation_paid_non_negative"),
        CheckConstraint(
            "status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')",
            name="ck_obligation_status",
        ),
        Index("ix_obligations_debtor_status", "debtor_user_id", "status"),
        Index("ix_obligations_target", "target_type", "target_id"),
    )


# ---------------------------------------------------------------------------
# Payment Allocation
# ---------------------------------------------------------------------------


class PaymentAllocation(Base):
    """Links a payment to a financial obligation it (partially) satisfies."""

    __tablename__ = "payment_allocations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id"), nullable=False
    )
    obligation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_obligations.id"), nullable=False
    )
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    allocated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    payment: Mapped["Payment"] = relationship("Payment", back_populates="allocations")
    obligation: Mapped["FinancialObligation"] = relationship(
        "FinancialObligation", back_populates="allocations"
    )

    __table_args__ = (
        CheckConstraint(
            "allocated_amount > 0", name="ck_alloc_positive_amount"
        ),
        Index("ix_allocations_payment", "payment_id"),
        Index("ix_allocations_obligation", "obligation_id"),
    )


# ---------------------------------------------------------------------------
# Refund
# ---------------------------------------------------------------------------


class Refund(Base):
    """Refund record — tracks partial or full refunds against a payment allocation."""

    __tablename__ = "refunds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    refund_reference: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id"), nullable=False
    )
    payment_allocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_allocations.id"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    refund_type: Mapped[str] = mapped_column(
        String(16), default="full", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="approved", nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    provider_refund_reference: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_refund_positive_amount"),
        CheckConstraint(
            "refund_type IN ('full', 'partial')",
            name="ck_refund_type",
        ),
        CheckConstraint(
            "status IN ('approved', 'processing', 'completed', 'failed', 'rejected')",
            name="ck_refund_status",
        ),
    )


# ---------------------------------------------------------------------------
# Subscription Plan
# ---------------------------------------------------------------------------


class SubscriptionPlan(Base):
    """Platform subscription tier definitions for professionals."""

    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    plan_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    billing_interval: Mapped[str] = mapped_column(
        String(16), default="monthly", nullable=False
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    features: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, doc="JSON-serialized feature list for display purposes."
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_plan_non_negative_price"),
        CheckConstraint(
            "billing_interval IN ('monthly', 'quarterly', 'annual')",
            name="ck_plan_billing_interval",
        ),
    )


# ---------------------------------------------------------------------------
# Professional Subscription
# ---------------------------------------------------------------------------


class ProfessionalSubscription(Base):
    """Active, cancelled, or expired subscription of a professional to a plan."""

    __tablename__ = "professional_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    professional_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professional_profiles.id"),
        nullable=False,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subscription_plans.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payment_allocation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_allocations.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    payment_allocation: Mapped[Optional["PaymentAllocation"]] = relationship("PaymentAllocation")

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'active', 'past_due', 'cancelled', 'expired')",
            name="ck_subscription_status",
        ),
        CheckConstraint(
            "current_period_end > current_period_start",
            name="ck_subscription_period_order",
        ),
        Index("ix_prof_subscriptions_profile_status", "professional_profile_id", "status"),
        Index("ix_prof_subscriptions_allocation", "payment_allocation_id"),
        Index(
            "ix_prof_subscriptions_eligibility",
            "professional_profile_id",
            "status",
            "current_period_end",
        ),
        Index(
            "uq_prof_sub_one_active",
            "professional_profile_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "uq_prof_sub_payment_allocation",
            "payment_allocation_id",
            unique=True,
            postgresql_where=text("payment_allocation_id IS NOT NULL"),
            sqlite_where=text("payment_allocation_id IS NOT NULL"),
        ),
    )


# ---------------------------------------------------------------------------
# Subscription Lifecycle Events (Immutable Audit Trail)
# ---------------------------------------------------------------------------


class SubscriptionEvent(Base):
    """Immutable audit log of subscription lifecycle transitions."""

    __tablename__ = "subscription_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professional_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    professional_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professional_profiles.id"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    old_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    old_period_start: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    old_period_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    new_period_start: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    new_period_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payment_allocation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_allocations.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created_pending', 'activated', 'renewed', "
            "'cancelled', 'expired', 'marked_past_due', 'payment_linked')",
            name="ck_sub_event_type",
        ),
        Index("ix_subscription_events_sub_created", "subscription_id", "created_at"),
        Index("ix_subscription_events_profile", "professional_profile_id"),
    )


# ---------------------------------------------------------------------------
# Commission Rule
# ---------------------------------------------------------------------------


class CommissionRule(Base):
    """Platform commission rules applied to session or programme revenue."""

    __tablename__ = "commission_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    target_type: Mapped[str] = mapped_column(
        String(32), default="session", nullable=False
    )
    percentage_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("10.00"), nullable=False
    )
    fixed_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    effective_to: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "percentage_rate >= 0 AND percentage_rate <= 100",
            name="ck_comm_rate_range",
        ),
        CheckConstraint("fixed_fee >= 0", name="ck_comm_fixed_fee_non_negative"),
        CheckConstraint(
            "target_type IN ('session', 'programme')",
            name="ck_comm_target_type",
        ),
    )


# ---------------------------------------------------------------------------
# Professional Earning
# ---------------------------------------------------------------------------


class ProfessionalEarning(Base):
    """Calculated earning for a professional from a completed service or programme sale."""

    __tablename__ = "professional_earnings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    professional_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professional_profiles.id"),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    allocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_allocations.id"),
        unique=True,
        nullable=False,
    )
    commission_rule_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("commission_rules.id"), nullable=True
    )
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    platform_commission: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    processing_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    net_earning: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="accrued", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("gross_amount > 0", name="ck_earning_positive_gross"),
        CheckConstraint("platform_commission >= 0", name="ck_earning_commission_non_negative"),
        CheckConstraint("processing_fee >= 0", name="ck_earning_fee_non_negative"),
        CheckConstraint(
            "net_earning = gross_amount - platform_commission - processing_fee",
            name="ck_earning_net_calculation",
        ),
        CheckConstraint(
            "status IN ('accrued', 'available', 'paid_out', 'reversed')",
            name="ck_earning_status",
        ),
        CheckConstraint(
            "source_type IN ('session', 'programme')",
            name="ck_earning_source_type",
        ),
        Index("ix_earnings_profile_status", "professional_profile_id", "status"),
    )


__all__ = [
    "PaymentProvider",
    "Payment",
    "ProviderEvent",
    "FinancialObligation",
    "PaymentAllocation",
    "Refund",
    "SubscriptionPlan",
    "ProfessionalSubscription",
    "SubscriptionEvent",
    "CommissionRule",
    "ProfessionalEarning",
]
