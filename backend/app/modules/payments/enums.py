"""Payment domain enumerations matching PostgreSQL CHECK constraints.

Provides string enums for payment statuses, obligation states, payment purposes,
refund types, subscription statuses, provider event processing states, and related
domain classifications used throughout the Payments & Financial Obligations module.
"""

from __future__ import annotations

from enum import Enum


class PaymentStatus(str, Enum):
    """Payment lifecycle states — mirrors ck_payment_status."""

    INITIATED = "initiated"
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class PaymentPurpose(str, Enum):
    """Classification of payment intent — mirrors ck_payment_purpose."""

    PROGRAMME_PURCHASE = "programme_purchase"
    SESSION_PAYMENT = "session_payment"
    SUBSCRIPTION_PAYMENT = "subscription_payment"
    TOP_UP = "top_up"


class ObligationStatus(str, Enum):
    """Financial obligation lifecycle states — mirrors ck_obligation_status."""

    PENDING = "pending"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    CANCELLED = "cancelled"
    WAIVED = "waived"


class ObligationType(str, Enum):
    """Type of financial obligation owed by the debtor."""

    PROGRAMME_PURCHASE = "programme_purchase"
    SESSION_PAYMENT = "session_payment"
    SUBSCRIPTION_PAYMENT = "subscription_payment"
    TOP_UP = "top_up"


class TargetType(str, Enum):
    """What entity the obligation or commission targets."""

    PROGRAMME = "programme"
    SESSION = "session"
    SUBSCRIPTION = "subscription"


class ProviderEventStatus(str, Enum):
    """Processing states for provider webhook events — mirrors ck_provider_event_status."""

    RECEIVED = "received"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"
    DUPLICATE = "duplicate"


class RefundType(str, Enum):
    """Refund classification — mirrors ck_refund_type."""

    FULL = "full"
    PARTIAL = "partial"


class RefundStatus(str, Enum):
    """Refund lifecycle states — mirrors ck_refund_status."""

    APPROVED = "approved"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class SubscriptionStatus(str, Enum):
    """Professional subscription lifecycle states — mirrors ck_subscription_status."""

    PENDING = "pending"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BillingInterval(str, Enum):
    """Subscription billing cadence — mirrors ck_plan_billing_interval."""

    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class ProviderType(str, Enum):
    """Payment provider classification — mirrors ck_provider_type."""

    MOBILE_MONEY = "mobile_money"
    CARD_GATEWAY = "card_gateway"
    BANK_TRANSFER = "bank_transfer"
    WALLET = "wallet"


class EarningStatus(str, Enum):
    """Professional earning lifecycle — mirrors ck_earning_status."""

    ACCRUED = "accrued"
    AVAILABLE = "available"
    PAID_OUT = "paid_out"
    REVERSED = "reversed"


class EarningSourceType(str, Enum):
    """Earning revenue source — mirrors ck_earning_source_type."""

    SESSION = "session"
    PROGRAMME = "programme"


class CommissionTargetType(str, Enum):
    """Commission rule target — mirrors ck_comm_target_type."""

    SESSION = "session"
    PROGRAMME = "programme"


__all__ = [
    "PaymentStatus",
    "PaymentPurpose",
    "ObligationStatus",
    "ObligationType",
    "TargetType",
    "ProviderEventStatus",
    "RefundType",
    "RefundStatus",
    "SubscriptionStatus",
    "BillingInterval",
    "ProviderType",
    "EarningStatus",
    "EarningSourceType",
    "CommissionTargetType",
]
