"""Pydantic v2 schemas for the Finance, Ledger, Subscriptions & Payouts module."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# =============================================================================
# SUBSCRIPTIONS
# =============================================================================


class SubscriptionPlanResponse(BaseModel):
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
    plan_code: str = Field(
        default="therapist_annual_kes",
        max_length=32,
        description="Target plan code (approved active plan: 'therapist_annual_kes')",
    )
    payment_allocation_id: Optional[UUID] = Field(
        default=None,
        description="Verified settled payment allocation ID binding paid activation.",
    )


class SubscriptionCheckoutRequest(BaseModel):
    plan_code: str = Field(
        default="therapist_annual_kes",
        max_length=32,
        description="Target plan code for subscription checkout ('therapist_annual_kes')",
    )


class SubscriptionCancelRequest(BaseModel):
    immediate: bool = Field(
        default=False,
        description="If true, cancels subscription immediately instead of at period end.",
    )
    reason: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional cancellation reason recorded in subscription_events.",
    )


class SubscriptionResponse(BaseModel):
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


class SubscriptionCheckoutResponse(BaseModel):
    subscription: SubscriptionResponse
    obligation_id: UUID
    obligation_type: str
    target_type: str
    target_id: UUID
    amount_due: Decimal
    currency: str
    plan_code: str
    billing_interval: str
    duration_days: int



# =============================================================================
# COMMISSIONS
# =============================================================================


class CommissionRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rule_name: str
    target_type: str
    percentage_rate: Decimal
    fixed_fee: Decimal
    currency: str
    effective_from: datetime
    effective_to: Optional[datetime] = None
    is_active: bool


class CommissionCalculateRequest(BaseModel):
    target_type: str = Field(..., description="'session', 'booking', or 'programme'")
    gross_amount: Decimal = Field(..., gt=Decimal("0.00"))
    currency: str = Field(default="KES", max_length=3)


class CommissionCalculateResponse(BaseModel):
    gross_amount: Decimal
    percentage_rate: Decimal
    platform_commission: Decimal
    processing_fee: Decimal
    net_earning: Decimal
    currency: str


# =============================================================================
# PROFESSIONAL EARNINGS
# =============================================================================


class ProfessionalEarningResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    professional_profile_id: UUID
    source_type: str
    source_id: UUID
    allocation_id: UUID
    gross_amount: Decimal
    platform_commission: Decimal
    processing_fee: Decimal
    net_earning: Decimal
    currency: str
    status: str
    created_at: datetime


# =============================================================================
# PAYOUTS & MAKER-CHECKER
# =============================================================================


class PayoutBatchCreateRequest(BaseModel):
    professional_profile_id: UUID
    cutoff_date: Optional[datetime] = None
    currency: str = Field(default="KES", max_length=3)


class PayoutConfirmRequest(BaseModel):
    provider_payout_reference: str = Field(
        ..., min_length=1, max_length=128, description="External provider settlement reference (e.g. M-Pesa B2C Receipt No)"
    )


class PayoutFailRequest(BaseModel):
    failure_reason: str = Field(
        ..., min_length=1, max_length=500, description="Verified reason for disbursement failure"
    )


class PayoutItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payout_id: UUID
    earning_id: UUID
    amount: Decimal
    currency: str


class PayoutBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payout_reference: str
    professional_profile_id: UUID
    total_amount: Decimal
    currency: str
    payout_provider: str
    status: str
    failure_reason: Optional[str] = None
    initiated_at: datetime
    completed_at: Optional[datetime] = None
    created_at: datetime
    items: List[PayoutItemResponse] = Field(default_factory=list)


# =============================================================================
# DOUBLE-ENTRY GENERAL LEDGER
# =============================================================================


class LedgerAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_code: str
    account_name: str
    account_type: str
    normal_balance: str
    currency: str
    is_active: bool
    created_at: datetime


class LedgerEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    transaction_id: UUID
    account_id: UUID
    entry_type: str
    amount: Decimal
    currency: str
    description: Optional[str] = None
    sequence_order: int


class LedgerTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    transaction_reference: str
    transaction_type: str
    description: Optional[str] = None
    source_document_type: str
    source_document_id: UUID
    is_posted: bool
    posted_at: Optional[datetime] = None
    created_at: datetime
    entries: List[LedgerEntryResponse] = Field(default_factory=list)


# =============================================================================
# RECONCILIATION
# =============================================================================


class ReconciliationRunRequest(BaseModel):
    period_start: datetime
    period_end: datetime
    currency: str = Field(default="KES", max_length=3)


class ReconciliationRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reconciliation_reference: str
    reconciliation_type: str
    period_start: datetime
    period_end: datetime
    currency: str
    expected_total: Decimal
    actual_total: Decimal
    discrepancy: Decimal
    status: str
    notes: Optional[str] = None
    performed_by_user_id: UUID
    created_at: datetime
