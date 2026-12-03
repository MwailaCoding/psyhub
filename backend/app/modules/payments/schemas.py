"""Pydantic v2 request/response schemas for the Payments & Financial Obligations module.

Provides typed DTOs for payment initiation, obligation management, M-Pesa callbacks,
refund processing, subscription lifecycle, and CloudEvents cross-group integration.
All monetary fields use Decimal to prevent floating-point precision errors.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# =============================================================================
# FINANCIAL OBLIGATION SCHEMAS
# =============================================================================


class ObligationCreateRequest(BaseModel):
    """Request payload for creating a new financial obligation."""

    obligation_type: str = Field(
        ...,
        description="Type of obligation (e.g. 'programme_purchase', 'session_payment').",
    )
    target_type: str = Field(
        ...,
        description="Entity type the obligation targets (e.g. 'programme', 'session').",
    )
    target_id: UUID = Field(..., description="UUID of the target entity.")
    amount_due: Decimal = Field(
        ..., gt=Decimal("0"), description="Total amount owed. Must be positive."
    )
    currency: str = Field(default="KES", max_length=3, description="ISO 4217 currency code.")
    due_date: datetime = Field(..., description="Payment deadline (ISO 8601 with timezone).")


class ObligationResponse(BaseModel):
    """Response DTO for a financial obligation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    debtor_user_id: UUID
    obligation_type: str
    target_type: str
    target_id: UUID
    amount_due: Decimal
    amount_paid: Decimal
    currency: str
    status: str
    due_date: datetime
    created_at: datetime
    updated_at: datetime


# =============================================================================
# PAYMENT SCHEMAS
# =============================================================================


class PaymentInitiateRequest(BaseModel):
    """Request payload for initiating a payment against an obligation."""

    obligation_id: UUID = Field(..., description="Financial obligation to pay against.")
    provider_code: str = Field(
        ...,
        max_length=32,
        description="Payment provider code (e.g. 'mpesa_stk').",
    )
    phone_number: str = Field(
        ...,
        min_length=10,
        max_length=15,
        description="Payer's phone number for STK push (e.g. '0712345678' or '254712345678').",
    )
    amount: Decimal = Field(
        ..., gt=Decimal("0"), description="Amount to pay. Must be positive."
    )
    currency: str = Field(default="KES", max_length=3, description="ISO 4217 currency code.")


class PaymentStatusResponse(BaseModel):
    """Response DTO for payment status queries."""

    model_config = ConfigDict(from_attributes=True)

    payment_id: UUID
    payment_reference: str
    status: str
    amount: Decimal
    currency: str
    provider_code: Optional[str] = None
    receipt_number: Optional[str] = None
    failure_reason: Optional[str] = None
    settled_at: Optional[datetime] = None
    created_at: datetime


# =============================================================================
# PAYMENT ALLOCATION SCHEMAS
# =============================================================================


class PaymentAllocationResponse(BaseModel):
    """Response DTO for a payment allocation linking payment to obligation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payment_id: UUID
    obligation_id: UUID
    allocated_amount: Decimal
    currency: str
    allocated_at: datetime


# =============================================================================
# REFUND SCHEMAS
# =============================================================================


class RefundCreateRequest(BaseModel):
    """Request payload for creating a refund."""

    payment_id: UUID = Field(..., description="Original payment ID.")
    payment_allocation_id: UUID = Field(
        ..., description="Specific allocation to refund against."
    )
    amount: Decimal = Field(
        ..., gt=Decimal("0"), description="Refund amount. Must be positive."
    )
    currency: str = Field(default="KES", max_length=3, description="ISO 4217 currency code.")
    refund_type: str = Field(
        default="partial",
        description="Refund type: 'full' or 'partial'.",
    )
    reason: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        description="Justification for the refund.",
    )


class RefundResponse(BaseModel):
    """Response DTO for a refund record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    refund_reference: str
    payment_id: UUID
    payment_allocation_id: UUID
    amount: Decimal
    currency: str
    refund_type: str
    status: str
    reason: str
    requested_by_user_id: UUID
    approved_by_user_id: Optional[UUID] = None
    provider_refund_reference: Optional[str] = None
    created_at: datetime
    processed_at: Optional[datetime] = None


# =============================================================================
# SUBSCRIPTION SCHEMAS
# =============================================================================


class SubscriptionPlanResponse(BaseModel):
    """Response DTO for a subscription plan definition."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_code: str
    name: str
    description: Optional[str] = None
    billing_interval: str
    price: Decimal
    currency: str
    features: Optional[str] = None
    is_active: bool
    created_at: datetime


class SubscriptionActivateRequest(BaseModel):
    """Request payload for activating a professional subscription."""

    plan_code: str = Field(
        default="therapist_annual_kes",
        max_length=32,
        description="Code of the subscription plan to activate.",
    )
    payment_allocation_id: Optional[UUID] = Field(
        default=None,
        description="Verified settled payment allocation ID binding paid activation.",
    )


class SubscriptionResponse(BaseModel):
    """Response DTO for a professional subscription."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    professional_profile_id: UUID
    plan_id: UUID
    status: str
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    cancelled_at: Optional[datetime] = None
    payment_allocation_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime


# =============================================================================
# M-PESA CALLBACK SCHEMAS
# =============================================================================


class MpesaCallbackMetadataItem(BaseModel):
    """Single item within M-Pesa STK callback metadata."""

    Name: str
    Value: Optional[Any] = None


class MpesaCallbackMetadata(BaseModel):
    """Metadata block from M-Pesa STK callback."""

    Item: List[MpesaCallbackMetadataItem] = Field(default_factory=list)


class MpesaStkCallback(BaseModel):
    """M-Pesa STK push callback body."""

    MerchantRequestID: str
    CheckoutRequestID: str
    ResultCode: int
    ResultDesc: str
    CallbackMetadata: Optional[MpesaCallbackMetadata] = None


class MpesaStkCallbackBody(BaseModel):
    """Wrapper for the stkCallback field."""

    stkCallback: MpesaStkCallback


class MpesaCallbackPayload(BaseModel):
    """Top-level M-Pesa STK push callback payload from Safaricom."""

    Body: MpesaStkCallbackBody

    def get_metadata_value(self, name: str) -> Optional[Any]:
        """Extract a named value from the callback metadata items.

        Args:
            name: Metadata item name (e.g. 'MpesaReceiptNumber', 'Amount').

        Returns:
            The value if found, None otherwise.
        """
        callback = self.Body.stkCallback
        if callback.CallbackMetadata is None:
            return None
        for item in callback.CallbackMetadata.Item:
            if item.Name == name:
                return item.Value
        return None


# =============================================================================
# CROSS-GROUP INTEGRATION EVENT (CloudEvents v1.0)
# =============================================================================


class PaymentFulfilledEvent(BaseModel):
    """CloudEvents v1.0 formatted event emitted when an obligation is fully paid.

    Consumed by other domain modules (e.g. Bookings, Marketplace) to trigger
    downstream lifecycle transitions such as booking confirmation or enrolment
    activation.
    """

    specversion: str = Field(default="1.0", description="CloudEvents specification version.")
    type: str = Field(
        default="psychhub.payments.obligation.fulfilled",
        description="CloudEvents event type.",
    )
    source: str = Field(
        default="/psychhub/payments",
        description="CloudEvents event source URI.",
    )
    id: UUID = Field(..., description="Unique event identifier.")
    time: datetime = Field(..., description="Event timestamp (ISO 8601 UTC).")
    datacontenttype: str = Field(default="application/json")
    data: Dict[str, Any] = Field(
        ...,
        description=(
            "Event payload containing obligation_id, payment_id, "
            "target_type, target_id, amount_paid, and currency."
        ),
    )


__all__ = [
    "ObligationCreateRequest",
    "ObligationResponse",
    "PaymentInitiateRequest",
    "PaymentStatusResponse",
    "PaymentAllocationResponse",
    "RefundCreateRequest",
    "RefundResponse",
    "SubscriptionPlanResponse",
    "SubscriptionActivateRequest",
    "SubscriptionResponse",
    "MpesaCallbackMetadataItem",
    "MpesaCallbackMetadata",
    "MpesaStkCallback",
    "MpesaStkCallbackBody",
    "MpesaCallbackPayload",
    "PaymentFulfilledEvent",
]
