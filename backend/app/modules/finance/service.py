"""Finance, General Ledger, Subscriptions, Commissions & Payouts Service."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, joinedload

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.events.outbox import FallbackTransactionalOutboxService
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.finance.schemas import (
    CommissionCalculateRequest,
    CommissionCalculateResponse,
    PayoutBatchCreateRequest,
    ReconciliationRunRequest,
    SubscriptionActivateRequest,
    SubscriptionCancelRequest,
    SubscriptionCheckoutRequest,
)
from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
    PayoutItem,
    ReconciliationRecord,
)
from psychhub_db.models.payments import (
    CommissionRule,
    Payment,
    PaymentAllocation,
    ProfessionalEarning,
    ProfessionalSubscription,
    ProviderEvent,
    Refund,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalProfile

logger = logging.getLogger(__name__)


class FinanceService:
    """Core domain service for subscriptions, commissions, general ledger, and payouts."""

    # =========================================================================
    # 1. SUBSCRIPTION PLANS & LIFECYCLE
    # =========================================================================

    def list_subscription_plans(self, db: Session) -> List[SubscriptionPlan]:
        """Lists all active platform subscription tiers."""
        return SubscriptionLifecycleService().list_active_plans(db)

    def initiate_subscription_checkout(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: SubscriptionCheckoutRequest,
    ) -> Dict[str, Any]:
        """Initiates server-priced subscription checkout with a pending obligation."""
        return SubscriptionLifecycleService().initiate_subscription_checkout(
            db, principal, payload.plan_code
        )

    def activate_subscription(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: SubscriptionActivateRequest,
    ) -> ProfessionalSubscription:
        """Activates or renews a therapist subscription ONLY from a verified settled payment."""
        return SubscriptionLifecycleService().activate_with_allocation(
            db,
            principal,
            payload.plan_code,
            payload.payment_allocation_id,
        )

    def cancel_subscription(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: SubscriptionCancelRequest,
    ) -> ProfessionalSubscription:
        """Cancels caller's active subscription immediately or at period end."""
        return SubscriptionLifecycleService().cancel_subscription(
            db,
            principal,
            immediate=payload.immediate,
            reason=payload.reason,
        )

    def get_current_subscription(
        self, db: Session, principal: AuthenticatedPrincipal
    ) -> Optional[ProfessionalSubscription]:
        """Retrieves active, currently valid subscription for the caller's professional profile."""
        return SubscriptionLifecycleService().get_current_subscription(db, principal)

    # =========================================================================
    # 2. COMMISSION ENGINE
    # =========================================================================

    def list_commission_rules(self, db: Session) -> List[CommissionRule]:
        """Lists active platform commission rules."""
        rules = db.scalars(
            select(CommissionRule).where(CommissionRule.is_active == True)
        ).all()
        if not rules:
            # Seed defaults
            defaults = [
                ("standard_session_commission", "session", Decimal("10.00")),
                ("standard_programme_commission", "programme", Decimal("10.00")),
            ]
            for name, target, rate in defaults:
                rule = CommissionRule(
                    id=uuid4(),
                    rule_name=name,
                    target_type=target,
                    percentage_rate=rate,
                    fixed_fee=Decimal("0.00"),
                    currency="KES",
                    effective_from=datetime.now(timezone.utc),
                    is_active=True,
                )
                db.add(rule)
            db.commit()
            rules = db.scalars(select(CommissionRule).where(CommissionRule.is_active == True)).all()
        return list(rules)

    def calculate_commission(
        self, db: Session, payload: CommissionCalculateRequest
    ) -> CommissionCalculateResponse:
        """Calculates dynamic platform commission and net earning with HALF_UP rounding.

        Per PH-WAVE2-DEC-001: PsychHub absorbs gateway processing fees (processing_fee = 0.00).
        """
        now_utc = datetime.now(timezone.utc)
        currency = payload.currency.upper()
        normalized_target = "session" if payload.target_type == "booking" else payload.target_type
        if normalized_target not in ("session", "programme"):
            raise ValidationError(
                f"Unsupported commission target_type '{payload.target_type}'. "
                "Approved target types are 'session', 'booking', and 'programme'."
            )
        if currency != "KES":
            raise ValidationError(
                f"Unsupported currency '{currency}'. Approved currency is 'KES'."
            )
        if payload.gross_amount <= Decimal("0.00"):
            raise ValidationError("gross_amount must be strictly positive.")

        rate = Decimal("10.00")
        fixed_fee = Decimal("0.00")
        rule = db.execute(
            select(CommissionRule)
            .where(
                CommissionRule.target_type == normalized_target,
                CommissionRule.currency == currency,
                CommissionRule.is_active == True,
                CommissionRule.effective_from <= now_utc,
                or_(
                    CommissionRule.effective_to.is_(None),
                    CommissionRule.effective_to > now_utc,
                ),
            )
            .order_by(
                CommissionRule.effective_from.desc(),
                CommissionRule.created_at.desc(),
            )
        ).scalars().first()
        if rule:
            rate = rule.percentage_rate
            fixed_fee = rule.fixed_fee or Decimal("0.00")

        gross = payload.gross_amount
        commission = ((gross * rate / Decimal("100")) + fixed_fee).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        fee = Decimal("0.00")
        net = (gross - commission - fee).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        return CommissionCalculateResponse(
            gross_amount=gross,
            percentage_rate=rate,
            platform_commission=commission,
            processing_fee=fee,
            net_earning=net,
            currency=currency,
        )

    # =========================================================================
    # 3. PROFESSIONAL EARNINGS & PAYOUT ENGINE (MAKER-CHECKER)
    # =========================================================================

    def list_earnings(
        self, db: Session, principal: AuthenticatedPrincipal
    ) -> List[ProfessionalEarning]:
        """Lists earnings for the authenticated professional or all earnings for finance admins."""
        is_admin = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in principal.roles)
        if is_admin:
            return list(db.scalars(select(ProfessionalEarning).order_by(ProfessionalEarning.created_at.desc())).all())

        prof_profile = db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
        ).scalar_one_or_none()

        if not prof_profile:
            return []

        return list(
            db.scalars(
                select(ProfessionalEarning)
                .where(ProfessionalEarning.professional_profile_id == prof_profile.id)
                .order_by(ProfessionalEarning.created_at.desc())
            ).all()
        )

    def create_payout_batch(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: PayoutBatchCreateRequest,
    ) -> Payout:
        """Maker action: Aggregates professional earnings into a scheduled payout batch."""
        is_admin = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in principal.roles)
        if not is_admin:
            raise AuthorizationError("Only authorized finance managers can create payout batches.")
        if principal.id is None:
            raise AuthorizationError("Maker user identity is required to create payout batches.")

        currency = payload.currency.upper()
        # Lock ProfessionalProfile before ProfessionalEarning (canonical order)
        db.execute(
            select(ProfessionalProfile)
            .where(ProfessionalProfile.id == payload.professional_profile_id)
            .with_for_update()
        ).scalar_one_or_none()

        stmt = select(ProfessionalEarning).where(
            ProfessionalEarning.professional_profile_id == payload.professional_profile_id,
            ProfessionalEarning.currency == currency,
            ProfessionalEarning.status.in_(("accrued", "available")),
            ~exists(
                select(PayoutItem.id).where(PayoutItem.earning_id == ProfessionalEarning.id)
            ),
        )
        if payload.cutoff_date is not None:
            cutoff = (
                payload.cutoff_date.replace(tzinfo=timezone.utc)
                if payload.cutoff_date.tzinfo is None
                else payload.cutoff_date.astimezone(timezone.utc)
            )
            stmt = stmt.where(ProfessionalEarning.created_at <= cutoff)

        # Lock eligible earnings rows deterministically to prevent duplicate concurrent batching
        earnings = list(
            db.scalars(
                stmt.order_by(
                    ProfessionalEarning.created_at.asc(),
                    ProfessionalEarning.id.asc(),
                ).with_for_update()
            ).all()
        )

        total_amount = sum((e.net_earning for e in earnings), Decimal("0.00"))
        # Positive amount enforcement (minimum KES 1,000 threshold removed per partner policy)
        if total_amount <= Decimal("0.00"):
            raise ValidationError(
                f"Payout batch total ({currency} {total_amount}) must be strictly positive (> 0.00)."
            )

        now_utc = datetime.now(timezone.utc)
        payout_ref = f"PAYOUT-{uuid4().hex[:10].upper()}"

        payout = Payout(
            id=uuid4(),
            payout_reference=payout_ref,
            professional_profile_id=payload.professional_profile_id,
            total_amount=total_amount,
            currency=currency,
            payout_provider="mpesa_b2c",
            status="scheduled",
            failure_reason=None,
            created_by_user_id=principal.id,
            initiated_at=now_utc,
            created_at=now_utc,
        )
        db.add(payout)
        db.flush()

        for earning in earnings:
            item = PayoutItem(
                id=uuid4(),
                payout_id=payout.id,
                earning_id=earning.id,
                amount=earning.net_earning,
                currency=currency,
            )
            db.add(item)
            earning.status = "available"  # Reserved in payout batch

        db.commit()
        db.refresh(payout)
        logger.info("Created payout batch %s (total=%s) by maker %s", payout.id, total_amount, principal.id)
        return payout

    def approve_payout_batch(
        self,
        db: Session,
        checker_principal: AuthenticatedPrincipal,
        payout_id: UUID,
    ) -> Payout:
        """Checker action: Authorizes payout disbursement with Maker-Checker dual control.

        NOTE: Approval is NOT completion. This transitions payout from 'scheduled' to 'processing'
        and queues disbursement. Funds are NOT marked cleared and earnings are NOT marked 'paid_out'
        until verified settlement confirmation from the provider.
        """
        is_checker = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in checker_principal.roles)
        if not is_checker:
            raise AuthorizationError("Only authorized finance checkers can approve payout batches.")

        payout = db.execute(
            select(Payout)
            .where(Payout.id == payout_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not payout:
            raise NotFoundError(f"Payout batch '{payout_id}' not found.")

        if (
            payout.created_by_user_id is None
            or checker_principal.id is None
            or payout.created_by_user_id == checker_principal.id
        ):
            raise AuthorizationError(
                "Maker-Checker violation: payout batch requires distinct non-null maker and checker users."
            )

        if payout.status != "scheduled":
            raise ConflictError(f"Payout batch is in '{payout.status}' status and cannot be approved. Must be 'scheduled'.")

        now_utc = datetime.now(timezone.utc)
        payout.status = "processing"
        payout.approved_by_user_id = checker_principal.id
        payout.initiated_at = now_utc

        FallbackTransactionalOutboxService().record_event(
            session=db,
            event_type="payout.processing",
            aggregate_type="payout",
            aggregate_id=str(payout.id),
            payload={
                "payout_id": str(payout.id),
                "payout_reference": payout.payout_reference,
                "total_amount": str(payout.total_amount),
                "currency": payout.currency,
                "approved_by": str(checker_principal.id),
            },
        )

        db.commit()
        db.refresh(payout)
        logger.info("Approved payout batch %s (status=processing) by checker %s", payout.id, checker_principal.id)
        return payout

    def confirm_payout_settlement(
        self,
        db: Session,
        checker_principal: AuthenticatedPrincipal,
        payout_id: UUID,
        provider_payout_reference: str,
    ) -> Payout:
        """Confirms verified settlement from disbursement provider (e.g. M-Pesa B2C callback).

        Transitions status from 'processing' -> 'completed'.
        Marks linked professional earnings as 'paid_out'.
        Posts double-entry general ledger journal entries (Dr 2000 AP Professionals, Cr 1000 Cash Clearing).
        Idempotent: Replays with identical provider reference return completed payout without duplicate GL posting.
        """
        is_checker = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in checker_principal.roles)
        if not is_checker:
            raise AuthorizationError("Only authorized finance checkers can confirm payout settlement.")

        normalized_ref = (provider_payout_reference or "").strip()
        if not normalized_ref:
            raise ValidationError("provider_payout_reference cannot be empty or whitespace-only.")

        payout = db.execute(
            select(Payout)
            .where(Payout.id == payout_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not payout:
            raise NotFoundError(f"Payout batch '{payout_id}' not found.")

        # Idempotent replay check
        if payout.status == "completed":
            if payout.provider_payout_reference == normalized_ref:
                logger.info("Payout batch %s already confirmed completed with reference %s", payout_id, normalized_ref)
                return payout
            raise ConflictError(
                f"Payout batch '{payout_id}' is already completed with different reference '{payout.provider_payout_reference}'."
            )

        if payout.status != "processing":
            raise ConflictError(
                f"Payout batch is in '{payout.status}' status and cannot be confirmed for settlement. Must be in 'processing' status."
            )

        if (
            payout.created_by_user_id is None
            or payout.approved_by_user_id is None
            or payout.created_by_user_id == payout.approved_by_user_id
        ):
            raise AuthorizationError(
                "Maker-Checker violation: payout batch cannot settle without distinct non-null maker and checker approvals."
            )

        # Reject reuse of a provider payout reference across different payout batches
        ref_collision = db.execute(
            select(Payout).where(
                Payout.provider_payout_reference == normalized_ref,
                Payout.id != payout.id,
            )
        ).scalar_one_or_none()
        if ref_collision:
            raise ConflictError(
                f"Provider payout reference '{normalized_ref}' is already assigned to payout '{ref_collision.id}'."
            )

        now_utc = datetime.now(timezone.utc)
        payout.status = "completed"
        payout.provider_payout_reference = normalized_ref
        payout.completed_at = now_utc

        # Update linked earnings to paid_out
        for item in payout.items:
            earning = db.get(ProfessionalEarning, item.earning_id)
            if earning:
                earning.status = "paid_out"

        # General Ledger disbursement: Dr 2000 AP Professionals, Cr 1000 Cash Clearing
        cash_acc = self._ensure_account(db, "1000", "Cash & Payment Clearing", "asset", "debit")
        ap_acc = self._ensure_account(db, "2000", "Accounts Payable - Professionals", "liability", "credit")

        txn_ref = f"TXN-DISBURSE-{payout.payout_reference}"
        existing_txn = db.scalar(
            select(LedgerTransaction).where(LedgerTransaction.transaction_reference == txn_ref)
        )
        if not existing_txn:
            txn = LedgerTransaction(
                id=uuid4(),
                transaction_reference=txn_ref,
                transaction_type="professional_payout",
                description=f"Professional payout disbursement {payout.payout_reference}",
                source_document_type="payout",
                source_document_id=payout.id,
                is_posted=False,
                posted_at=None,
                created_at=now_utc,
            )
            db.add(txn)
            db.flush()

            e1 = LedgerEntry(
                id=uuid4(),
                transaction_id=txn.id,
                account_id=ap_acc.id,
                entry_type="debit",
                amount=payout.total_amount,
                currency=payout.currency,
                description="Clear professional payable liability",
                sequence_order=1,
                created_at=now_utc,
            )
            e2 = LedgerEntry(
                id=uuid4(),
                transaction_id=txn.id,
                account_id=cash_acc.id,
                entry_type="credit",
                amount=payout.total_amount,
                currency=payout.currency,
                description="Credit cash clearing on disbursement",
                sequence_order=2,
                created_at=now_utc,
            )
            db.add_all([e1, e2])
            db.flush()
            txn.is_posted = True
            txn.posted_at = now_utc
            db.flush()

        FallbackTransactionalOutboxService().record_event(
            session=db,
            event_type="payout.settled",
            aggregate_type="payout",
            aggregate_id=str(payout.id),
            payload={
                "payout_id": str(payout.id),
                "payout_reference": payout.payout_reference,
                "provider_reference": normalized_ref,
                "total_amount": str(payout.total_amount),
                "currency": payout.currency,
            },
        )

        db.commit()
        db.refresh(payout)
        logger.info("Settled payout batch %s (completed) with provider reference %s", payout.id, normalized_ref)
        return payout

    def fail_payout_settlement(
        self,
        db: Session,
        checker_principal: AuthenticatedPrincipal,
        payout_id: UUID,
        failure_reason: str,
    ) -> Payout:
        """Handles verified failure from disbursement provider (e.g. invalid phone number / M-Pesa error).

        Transitions status to 'failed'.
        Reverts linked professional earnings to 'available' and removes payout items so earnings can be re-batched.
        No cash clearing ledger entries are posted.
        """
        is_checker = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in checker_principal.roles)
        if not is_checker:
            raise AuthorizationError("Only authorized finance checkers can record payout failure.")

        normalized_reason = (failure_reason or "").strip()
        if not normalized_reason:
            raise ValidationError("failure_reason cannot be empty or whitespace-only.")

        payout = db.execute(
            select(Payout)
            .where(Payout.id == payout_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not payout:
            raise NotFoundError(f"Payout batch '{payout_id}' not found.")

        if payout.status == "failed":
            return payout

        if payout.status == "completed":
            raise ConflictError("Cannot mark an already completed payout as failed.")

        if payout.status not in ("scheduled", "processing"):
            raise ConflictError(f"Payout batch in '{payout.status}' status cannot be marked failed.")

        payout.status = "failed"
        payout.failure_reason = normalized_reason

        # Revert linked earnings back to available and release payout items
        for item in list(payout.items):
            earning = db.get(ProfessionalEarning, item.earning_id)
            if earning:
                earning.status = "available"
            db.delete(item)

        db.commit()
        db.refresh(payout)
        logger.info("Marked payout batch %s failed with reason: %s. Earnings reverted.", payout.id, normalized_reason)
        return payout

    def record_payout_timeout(
        self,
        db: Session,
        checker_principal: AuthenticatedPrincipal,
        payout_id: UUID,
        error_details: str,
    ) -> Payout:
        """Handles ambiguous provider response or network timeout.

        Leaves payout in 'processing' status to avoid duplicate disbursement or premature failure.
        Annotates failure_reason with pending reconciliation details.
        """
        is_checker = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in checker_principal.roles)
        if not is_checker:
            raise AuthorizationError("Only authorized finance checkers can record payout timeout.")

        payout = db.execute(
            select(Payout)
            .where(Payout.id == payout_id)
            .with_for_update()
        ).scalar_one_or_none()
        if not payout:
            raise NotFoundError(f"Payout batch '{payout_id}' not found.")

        if payout.status != "processing":
            raise ConflictError(f"Payout batch is in '{payout.status}' status. Timeout can only be recorded while processing.")

        payout.failure_reason = f"Provider query timed out / pending manual reconciliation: {error_details}"
        db.commit()
        db.refresh(payout)
        logger.warning("Payout batch %s timed out with provider. Kept in 'processing' pending reconciliation: %s", payout.id, error_details)
        return payout

    # =========================================================================
    # 4. GENERAL LEDGER INSPECTION & RECONCILIATION
    # =========================================================================

    def _ensure_account(self, db: Session, code: str, name: str, atype: str, nbal: str) -> LedgerAccount:
        acc = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == code)).scalar_one_or_none()
        if not acc:
            acc = LedgerAccount(
                id=uuid4(),
                account_code=code,
                account_name=name,
                account_type=atype,
                normal_balance=nbal,
                currency="KES",
                is_active=True,
            )
            db.add(acc)
            db.flush()
        return acc

    def list_ledger_accounts(
        self, db: Session, principal: Optional[AuthenticatedPrincipal] = None
    ) -> List[LedgerAccount]:
        """Lists chart of accounts."""
        if principal is not None and not any(
            r in ("admin", "super_admin", "finance_manager", "financial_controller")
            for r in principal.roles
        ):
            raise AuthorizationError("Only authorized finance personnel can inspect ledger accounts.")
        accounts = db.scalars(select(LedgerAccount).order_by(LedgerAccount.account_code.asc())).all()
        if not accounts:
            defaults = [
                ("1000", "Cash & Payment Clearing (M-Pesa/Bank)", "asset", "debit"),
                ("1100", "Accounts Receivable - Clients", "asset", "debit"),
                ("2000", "Accounts Payable - Professionals", "liability", "credit"),
                ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit"),
                ("4000", "Platform Commission Revenue", "revenue", "credit"),
                ("4100", "Subscription Revenue", "revenue", "credit"),
                ("5000", "Payment Gateway Processing Fees", "expense", "debit"),
                ("5100", "Refunds & Adjustments Expense", "expense", "debit"),
            ]
            for c, n, t, b in defaults:
                self._ensure_account(db, c, n, t, b)
            db.commit()
            accounts = db.scalars(select(LedgerAccount).order_by(LedgerAccount.account_code.asc())).all()
        return list(accounts)

    def list_ledger_transactions(
        self,
        db: Session,
        limit: int = 50,
        offset: int = 0,
        principal: Optional[AuthenticatedPrincipal] = None,
    ) -> List[LedgerTransaction]:
        """Lists general ledger transactions including entries."""
        if principal is not None and not any(
            r in ("admin", "super_admin", "finance_manager", "financial_controller")
            for r in principal.roles
        ):
            raise AuthorizationError("Only authorized finance personnel can inspect ledger transactions.")
        return list(
            db.scalars(
                select(LedgerTransaction)
                .options(joinedload(LedgerTransaction.entries))
                .order_by(LedgerTransaction.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).unique().all()
        )

    def run_reconciliation(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: ReconciliationRunRequest,
    ) -> ReconciliationRecord:
        """Executes automated three-way net cash reconciliation (inflows - refunds - payouts)."""
        is_admin = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in principal.roles)
        if not is_admin:
            raise AuthorizationError("Only finance managers can trigger reconciliation.")

        p_start = (
            payload.period_start.replace(tzinfo=timezone.utc)
            if payload.period_start.tzinfo is None
            else payload.period_start.astimezone(timezone.utc)
        )
        p_end = (
            payload.period_end.replace(tzinfo=timezone.utc)
            if payload.period_end.tzinfo is None
            else payload.period_end.astimezone(timezone.utc)
        )
        if p_end <= p_start:
            raise ValidationError("period_end must be strictly greater than period_start.")

        currency = payload.currency.upper()

        # Expected cash movement in window = settled payments - processed refunds - completed payouts - absorbed gateway fees
        alloc_min_subq = (
            select(
                PaymentAllocation.payment_id.label("payment_id"),
                func.min(PaymentAllocation.allocated_at).label("settled_at"),
            )
            .group_by(PaymentAllocation.payment_id)
            .subquery()
        )
        settled_ts = func.coalesce(
            alloc_min_subq.c.settled_at, Payment.updated_at, Payment.created_at
        )
        settled_payment_rows = db.execute(
            select(Payment.id, Payment.amount, Payment.checkout_request_id)
            .outerjoin(alloc_min_subq, alloc_min_subq.c.payment_id == Payment.id)
            .where(
                Payment.status.in_(("completed", "refunded")),
                Payment.currency == currency,
                settled_ts >= p_start,
                settled_ts <= p_end,
            )
        ).all()
        settled_payments = sum(
            (Decimal(row.amount) for row in settled_payment_rows), Decimal("0.00")
        )

        # Compute absorbed gateway fees independently from processed STK callback ProviderEvent metadata
        absorbed_gateway_fees = Decimal("0.00")
        checkout_ids = [
            row.checkout_request_id
            for row in settled_payment_rows
            if row.checkout_request_id
        ]
        if checkout_ids:
            cb_events = db.scalars(
                select(ProviderEvent).where(
                    ProviderEvent.event_type == "stk_callback",
                    ProviderEvent.processing_status == "processed",
                    ProviderEvent.event_id.in_(checkout_ids),
                )
            ).all()
            seen_checkout_ids: set[str] = set()
            for ev in cb_events:
                if ev.event_id in seen_checkout_ids:
                    continue
                try:
                    data = json.loads(ev.payload) if isinstance(ev.payload, str) else ev.payload
                    stk = (data or {}).get("Body", {}).get("stkCallback", {})
                    if stk.get("ResultCode") != 0:
                        continue
                    items = (stk.get("CallbackMetadata") or {}).get("Item") or []
                    gw_fee_val = None
                    tx_cost_val = None
                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        name = item.get("Name")
                        if name == "GatewayFee" and gw_fee_val is None:
                            gw_fee_val = item.get("Value")
                        elif name == "TransactionCost" and tx_cost_val is None:
                            tx_cost_val = item.get("Value")
                    raw_fee = gw_fee_val if gw_fee_val is not None else tx_cost_val
                    if raw_fee is not None:
                        fee_val = Decimal(str(raw_fee)).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                        if fee_val > Decimal("0.00"):
                            absorbed_gateway_fees += fee_val
                    seen_checkout_ids.add(ev.event_id)
                except (ValueError, TypeError, InvalidOperation):
                    continue

        settled_refunds = db.scalar(
            select(func.coalesce(func.sum(Refund.amount), Decimal("0.00"))).where(
                Refund.status == "completed",
                Refund.currency == currency,
                func.coalesce(Refund.processed_at, Refund.created_at) >= p_start,
                func.coalesce(Refund.processed_at, Refund.created_at) <= p_end,
            )
        ) or Decimal("0.00")

        settled_payouts = db.scalar(
            select(func.coalesce(func.sum(Payout.total_amount), Decimal("0.00"))).where(
                Payout.status == "completed",
                Payout.currency == currency,
                func.coalesce(Payout.completed_at, Payout.created_at) >= p_start,
                func.coalesce(Payout.completed_at, Payout.created_at) <= p_end,
            )
        ) or Decimal("0.00")

        expected_total = (
            settled_payments - settled_refunds - settled_payouts - absorbed_gateway_fees
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Actual posted GL net movement on Cash & Payment Clearing (Account 1000) in window
        gl_debits = db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount), Decimal("0.00")))
            .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
            .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
            .where(
                LedgerAccount.account_code == "1000",
                LedgerEntry.entry_type == "debit",
                LedgerEntry.currency == currency,
                LedgerTransaction.is_posted == True,
                func.coalesce(LedgerTransaction.posted_at, LedgerEntry.created_at) >= p_start,
                func.coalesce(LedgerTransaction.posted_at, LedgerEntry.created_at) <= p_end,
            )
        ) or Decimal("0.00")

        gl_credits = db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount), Decimal("0.00")))
            .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
            .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
            .where(
                LedgerAccount.account_code == "1000",
                LedgerEntry.entry_type == "credit",
                LedgerEntry.currency == currency,
                LedgerTransaction.is_posted == True,
                func.coalesce(LedgerTransaction.posted_at, LedgerEntry.created_at) >= p_start,
                func.coalesce(LedgerTransaction.posted_at, LedgerEntry.created_at) <= p_end,
            )
        ) or Decimal("0.00")

        actual_total = (gl_debits - gl_credits).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        discrepancy = (actual_total - expected_total).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        status_val = "balanced" if discrepancy == Decimal("0.00") else "discrepancy_found"

        now_utc = datetime.now(timezone.utc)
        recon = ReconciliationRecord(
            id=uuid4(),
            reconciliation_reference=(
                f"RECON-{now_utc.strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8].upper()}"
            ),
            reconciliation_type="daily_three_way",
            period_start=p_start,
            period_end=p_end,
            currency=currency,
            expected_total=expected_total,
            actual_total=actual_total,
            discrepancy=discrepancy,
            status=status_val,
            notes=(
                f"Reconciliation verified by {principal.email}. "
                f"Payments={settled_payments}, Refunds={settled_refunds}, Payouts={settled_payouts}, "
                f"GatewayFees={absorbed_gateway_fees}, GL_Dr={gl_debits}, GL_Cr={gl_credits}, "
                f"Discrepancy={discrepancy}"
            ),
            performed_by_user_id=principal.id,
            created_at=now_utc,
        )
        db.add(recon)
        db.commit()
        db.refresh(recon)
        logger.info("Completed reconciliation run %s: status=%s", recon.id, status_val)
        return recon

    def list_reconciliation_records(
        self, db: Session, principal: Optional[AuthenticatedPrincipal] = None
    ) -> List[ReconciliationRecord]:
        """Lists historical reconciliation runs."""
        if principal is not None and not any(
            r in ("admin", "super_admin", "finance_manager", "financial_controller")
            for r in principal.roles
        ):
            raise AuthorizationError("Only authorized finance personnel can inspect reconciliation records.")
        return list(
            db.scalars(
                select(ReconciliationRecord).order_by(ReconciliationRecord.created_at.desc())
            ).all()
        )


__all__ = ["FinanceService"]
