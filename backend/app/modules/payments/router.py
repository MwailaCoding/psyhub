"""Payments & Financial Obligations REST API Router."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import (
    get_current_principal,
    require_active_principal,
    require_roles,
)
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import StandardResponse, success_response
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.modules.payments.schemas import (
    MpesaCallbackPayload,
    ObligationCreateRequest,
    ObligationResponse,
    PaymentAllocationResponse,
    PaymentInitiateRequest,
    PaymentStatusResponse,
    RefundCreateRequest,
    RefundResponse,
)
from backend.app.modules.payments.service import PaymentService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payments", tags=["Financial Obligations & M-Pesa Transactions"])


def get_payment_service() -> PaymentService:
    return PaymentService()


# =============================================================================
# 1. FINANCIAL OBLIGATIONS ENDPOINTS
# =============================================================================


@router.post(
    "/obligations",
    response_model=StandardResponse[ObligationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new financial obligation/intent for an authenticated user",
)
def create_financial_obligation(
    payload: ObligationCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    obligation = service.create_obligation(db, principal, payload)
    return success_response(data=ObligationResponse.model_validate(obligation))


@router.get(
    "/obligations/{id}",
    response_model=StandardResponse[ObligationResponse],
    summary="Get details of a financial obligation by ID",
)
def get_financial_obligation(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    obligation = service.get_obligation(db, id, principal)
    return success_response(data=ObligationResponse.model_validate(obligation))


# =============================================================================
# 2. PAYMENT INITIATION (M-PESA STK PUSH)
# =============================================================================


@router.post(
    "/initiate",
    response_model=StandardResponse[Dict[str, Any]],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Initiate Lipa Na M-Pesa Online STK Push against a financial obligation",
)
def initiate_stk_payment(
    payload: PaymentInitiateRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    result = service.initiate_payment(db, principal, payload)
    return success_response(data=result)


# =============================================================================
# 3. PAYMENT STATUS POLLING & INSPECTION
# =============================================================================


@router.get(
    "/{id}/status",
    response_model=StandardResponse[PaymentStatusResponse],
    summary="Poll the authoritative settlement status of a payment transaction",
)
def get_payment_status(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    payment = service.get_payment_status(db, id, principal)
    dto = PaymentStatusResponse(
        payment_id=payment.id,
        payment_reference=payment.payment_reference,
        status=payment.status,
        amount=payment.amount,
        currency=payment.currency,
        receipt_number=payment.provider_receipt_number,
        failure_reason=payment.failure_reason,
        created_at=payment.created_at,
        settled_at=payment.updated_at if payment.status == "completed" else None,
    )
    return success_response(data=dto)


@router.get(
    "/{id}",
    response_model=StandardResponse[PaymentStatusResponse],
    summary="Get complete payment record by ID",
)
def get_payment_details(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    payment = service.get_payment_status(db, id, principal)
    dto = PaymentStatusResponse(
        payment_id=payment.id,
        payment_reference=payment.payment_reference,
        status=payment.status,
        amount=payment.amount,
        currency=payment.currency,
        receipt_number=payment.provider_receipt_number,
        failure_reason=payment.failure_reason,
        created_at=payment.created_at,
        settled_at=payment.updated_at if payment.status == "completed" else None,
    )
    return success_response(data=dto)


# =============================================================================
# 4. M-PESA DARAJA WEBHOOK CALLBACKS
# =============================================================================


@router.post(
    "/mpesa/callback",
    status_code=status.HTTP_200_OK,
    summary="Public HTTPS callback receiver for Safaricom Daraja STK Push events",
)
async def receive_mpesa_stk_callback(
    request: Request,
    payload: MpesaCallbackPayload,
    secret: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    raw_body = (await request.body()).decode("utf-8", errors="replace")
    result = service.process_mpesa_callback(db, payload, raw_body, secret=secret)
    return {"ResultCode": 0, "ResultDesc": "Success", "data": result}


@router.post(
    "/callback",
    status_code=status.HTTP_200_OK,
    summary="Alias callback receiver for payment gateway events",
)
async def receive_payment_callback_alias(
    request: Request,
    payload: MpesaCallbackPayload,
    secret: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    raw_body = (await request.body()).decode("utf-8", errors="replace")
    result = service.process_mpesa_callback(db, payload, raw_body, secret=secret)
    return {"ResultCode": 0, "ResultDesc": "Success", "data": result}


# =============================================================================
# 5. REFUNDS & REVERSALS
# =============================================================================


@router.post(
    "/refunds",
    response_model=StandardResponse[RefundResponse],
    status_code=status.HTTP_200_OK,
    summary="Issue an authorized refund against a settled payment allocation",
)
def create_customer_refund(
    payload: RefundCreateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_roles("finance_manager", "financial_controller", "super_admin", "admin")
    ),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    refund = service.create_refund(db, principal, payload)
    return success_response(data=RefundResponse.model_validate(refund))


__all__ = ["router"]
