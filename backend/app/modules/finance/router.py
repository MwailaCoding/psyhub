"""Finance, Ledger, Subscriptions & Payouts REST API Router."""

from __future__ import annotations

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import (
    get_current_principal,
    require_active_principal,
    require_roles,
)
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import StandardResponse, success_response
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.modules.finance.schemas import (
    CommissionCalculateRequest,
    CommissionCalculateResponse,
    CommissionRuleResponse,
    LedgerAccountResponse,
    LedgerTransactionResponse,
    PayoutBatchCreateRequest,
    PayoutBatchResponse,
    PayoutConfirmRequest,
    PayoutFailRequest,
    ProfessionalEarningResponse,
    ReconciliationRecordResponse,
    ReconciliationRunRequest,
    SubscriptionActivateRequest,
    SubscriptionCancelRequest,
    SubscriptionCheckoutRequest,
    SubscriptionCheckoutResponse,
    SubscriptionPlanResponse,
    SubscriptionResponse,
)
from backend.app.modules.finance.service import FinanceService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/finance", tags=["Finance, General Ledger & Payouts"])


def get_finance_service() -> FinanceService:
    return FinanceService()


# =============================================================================
# 1. SUBSCRIPTIONS
# =============================================================================


@router.get(
    "/subscription-plans",
    response_model=StandardResponse[List[SubscriptionPlanResponse]],
    summary="List available platform professional subscription plans",
)
def list_subscription_plans(
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    plans = service.list_subscription_plans(db)
    return success_response(data=[SubscriptionPlanResponse.model_validate(p) for p in plans])


@router.post(
    "/subscriptions/checkout",
    response_model=StandardResponse[SubscriptionCheckoutResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Initiate server-priced annual therapist subscription checkout",
)
def initiate_subscription_checkout(
    payload: SubscriptionCheckoutRequest = SubscriptionCheckoutRequest(),
    principal: AuthenticatedPrincipal = Depends(require_roles("professional")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    result = service.initiate_subscription_checkout(db, principal, payload)
    dto = SubscriptionCheckoutResponse(
        subscription=SubscriptionResponse.model_validate(result["subscription"]),
        obligation_id=result["obligation"].id,
        obligation_type=result["obligation"].obligation_type,
        target_type=result["obligation"].target_type,
        target_id=result["obligation"].target_id,
        amount_due=result["obligation"].amount_due,
        currency=result["obligation"].currency,
        plan_code=result["plan"].plan_code,
        billing_interval=result["plan"].billing_interval,
        duration_days=result["duration_days"],
    )
    return success_response(data=dto)


@router.post(
    "/subscriptions/activate",
    response_model=StandardResponse[SubscriptionResponse],
    status_code=status.HTTP_200_OK,
    summary="Activate or renew a professional profile subscription from verified settled payment",
)
def activate_subscription(
    payload: SubscriptionActivateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_roles("professional", "finance_manager", "financial_controller", "admin", "platform_admin")
    ),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    sub = service.activate_subscription(db, principal, payload)
    return success_response(data=SubscriptionResponse.model_validate(sub))


@router.post(
    "/subscriptions/cancel",
    response_model=StandardResponse[SubscriptionResponse],
    status_code=status.HTTP_200_OK,
    summary="Cancel caller's active therapist subscription immediately or at period end",
)
def cancel_my_subscription(
    payload: SubscriptionCancelRequest = SubscriptionCancelRequest(),
    principal: AuthenticatedPrincipal = Depends(require_roles("professional")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    sub = service.cancel_subscription(db, principal, payload)
    return success_response(data=SubscriptionResponse.model_validate(sub))


@router.get(
    "/subscriptions/me",
    response_model=StandardResponse[Optional[SubscriptionResponse]],
    summary="Get active subscription details for caller's professional profile",
)
def get_my_subscription(
    principal: AuthenticatedPrincipal = Depends(require_roles("professional")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    sub = service.get_current_subscription(db, principal)
    return success_response(data=SubscriptionResponse.model_validate(sub) if sub else None)


# =============================================================================
# 2. COMMISSIONS
# =============================================================================


@router.get(
    "/commissions/rules",
    response_model=StandardResponse[List[CommissionRuleResponse]],
    summary="List active platform commission rules",
)
def list_commission_rules(
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    rules = service.list_commission_rules(db)
    return success_response(data=[CommissionRuleResponse.model_validate(r) for r in rules])


@router.post(
    "/commissions/calculate",
    response_model=StandardResponse[CommissionCalculateResponse],
    summary="Calculate dynamic platform commission and net earnings",
)
def calculate_commission(
    payload: CommissionCalculateRequest,
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    result = service.calculate_commission(db, payload)
    return success_response(data=result)


# =============================================================================
# 3. PROFESSIONAL EARNINGS & PAYOUTS
# =============================================================================


@router.get(
    "/earnings",
    response_model=StandardResponse[List[ProfessionalEarningResponse]],
    summary="List professional earnings and accruals",
)
def list_professional_earnings(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    earnings = service.list_earnings(db, principal)
    return success_response(data=[ProfessionalEarningResponse.model_validate(e) for e in earnings])


@router.post(
    "/payouts/batches",
    response_model=StandardResponse[PayoutBatchResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Maker: Create scheduled payout batch (aggregates available professional earnings)",
)
def create_payout_batch(
    payload: PayoutBatchCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    payout = service.create_payout_batch(db, principal, payload)
    return success_response(data=PayoutBatchResponse.model_validate(payout))


@router.post(
    "/payouts/{id}/approve",
    response_model=StandardResponse[PayoutBatchResponse],
    summary="Checker: Authorize payout batch disbursement (Transitions scheduled -> processing)",
)
def approve_payout_batch(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    payout = service.approve_payout_batch(db, principal, id)
    return success_response(data=PayoutBatchResponse.model_validate(payout))


@router.post(
    "/payouts/{id}/confirm",
    response_model=StandardResponse[PayoutBatchResponse],
    summary="Disbursement Provider Callback / Settlement Confirmation (Transitions processing -> completed)",
)
def confirm_payout_settlement(
    id: UUID,
    payload: PayoutConfirmRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    payout = service.confirm_payout_settlement(db, principal, id, payload.provider_payout_reference)
    return success_response(data=PayoutBatchResponse.model_validate(payout))


@router.post(
    "/payouts/{id}/fail",
    response_model=StandardResponse[PayoutBatchResponse],
    summary="Disbursement Provider Callback / Failure Handling (Transitions processing -> failed)",
)
def fail_payout_settlement(
    id: UUID,
    payload: PayoutFailRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    payout = service.fail_payout_settlement(db, principal, id, payload.failure_reason)
    return success_response(data=PayoutBatchResponse.model_validate(payout))


# =============================================================================
# 4. GENERAL LEDGER
# =============================================================================


@router.get(
    "/ledger/accounts",
    response_model=StandardResponse[List[LedgerAccountResponse]],
    summary="List chart of accounts in double-entry general ledger",
)
def list_ledger_accounts(
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin", "admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    accounts = service.list_ledger_accounts(db, principal=principal)
    return success_response(data=[LedgerAccountResponse.model_validate(a) for a in accounts])


@router.get(
    "/ledger/transactions",
    response_model=StandardResponse[List[LedgerTransactionResponse]],
    summary="List posted ledger transactions with balanced entries",
)
def list_ledger_transactions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    txns = service.list_ledger_transactions(db, limit, offset, principal=principal)
    return success_response(data=[LedgerTransactionResponse.model_validate(t) for t in txns])


# =============================================================================
# 5. RECONCILIATION
# =============================================================================


@router.post(
    "/reconciliation/run",
    response_model=StandardResponse[ReconciliationRecordResponse],
    summary="Execute automated financial reconciliation across gateway & ledger",
)
def run_reconciliation(
    payload: ReconciliationRunRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    record = service.run_reconciliation(db, principal, payload)
    return success_response(data=ReconciliationRecordResponse.model_validate(record))


@router.get(
    "/reconciliation/records",
    response_model=StandardResponse[List[ReconciliationRecordResponse]],
    summary="List historical automated reconciliation reports",
)
def list_reconciliation_records(
    principal: AuthenticatedPrincipal = Depends(require_roles("finance_manager", "financial_controller", "super_admin")),
    db: Session = Depends(get_db),
    service: FinanceService = Depends(get_finance_service),
):
    records = service.list_reconciliation_records(db, principal=principal)
    return success_response(data=[ReconciliationRecordResponse.model_validate(r) for r in records])


__all__ = ["router"]
