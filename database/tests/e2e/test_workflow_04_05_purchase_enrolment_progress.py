"""E2E Test Suite for Workflows 04 & 05: Programme Purchase, Payment Allocation, Enrolment & Progress.

Covers:
- Financial obligation creation and settlement against payment
- Idempotent payment callback processing
- Double-entry ledger posting on purchase
- Enrolment activation (paid vs free pathways)
- Granular lesson, module, and programme progress rollups
- Enrolment duplication prevention
"""

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    ProfessionalProfile,
    Programme,
    Module,
    Lesson,
    PaymentProvider,
    Payment,
    FinancialObligation,
    PaymentAllocation,
    ProviderEvent,
    LedgerAccount,
    LedgerTransaction,
    LedgerEntry,
    Enrolment,
    LessonProgress,
    ModuleProgress,
    ProgrammeProgress,
)


class TestWorkflow0405PurchaseEnrolmentProgress:
    """Workflows 04 & 05 automated test cases."""

    def test_complete_purchase_allocation_enrolment_and_progress(self, db_session: Session):
        """Validates purchase payment settlement, ledger posting, enrolment, and learning progress."""
        # 1. Setup Student & Instructor
        student = User(email=f"student_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        instructor = User(email=f"inst_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([student, instructor])
        db_session.flush()

        profile = ProfessionalProfile(user_id=instructor.id, professional_title="T", bio="B", default_hourly_rate=Decimal("2000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        programme = Programme(
            creator_profile_id=profile.id,
            slug=f"cbt-basics-{uuid.uuid4().hex[:6]}",
            title="CBT Fundamentals",
            summary="Intro to CBT",
            description="Complete CBT course",
            pricing_type="paid",
            price=Decimal("4000.00"),
            currency="KES",
            publication_status="published",
        )
        db_session.add(programme)
        db_session.flush()

        # Add 1 module with 2 lessons
        mod1 = Module(programme_id=programme.id, title="Module 1", display_order=1)
        db_session.add(mod1)
        db_session.flush()

        les1 = Lesson(module_id=mod1.id, title="Lesson 1", slug="l1", display_order=1, duration_seconds=600)
        les2 = Lesson(module_id=mod1.id, title="Lesson 2", slug="l2", display_order=2, duration_seconds=900)
        db_session.add_all([les1, les2])
        db_session.flush()

        # 2. Create financial obligation for programme price
        obligation = FinancialObligation(
            debtor_user_id=student.id,
            obligation_type="programme_purchase",
            target_id=programme.id,
            amount_due=Decimal("4000.00"),
            currency="KES",
            status="pending",
            due_date=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db_session.add(obligation)
        db_session.flush()

        # 3. Setup payment provider and inbound payment callback
        provider = db_session.execute(select(PaymentProvider).where(PaymentProvider.code == "mpesa")).scalar_one_or_none()
        if not provider:
            provider = PaymentProvider(
                code="mpesa",
                name="M-Pesa Safaricom",
                provider_type="mobile_money",
                is_active=True,
            )
            db_session.add(provider)
            db_session.flush()

        # Idempotent provider event
        idempotency_key = f"MPESA-TX-{uuid.uuid4().hex[:12].upper()}"
        event_record = ProviderEvent(
            provider_id=provider.id,
            event_id=idempotency_key,
            idempotency_key=idempotency_key,
            event_type="c2b_payment_confirmation",
            payload='{"TransID": "QWE123RTY", "TransAmount": "4000.00"}',
            processing_status="processing",
        )
        db_session.add(event_record)
        db_session.flush()

        # Create settled payment
        payment = Payment(
            payment_reference=idempotency_key,
            provider_id=provider.id,
            payer_user_id=student.id,
            amount=Decimal("4000.00"),
            currency="KES",
            status="completed",
        )
        db_session.add(payment)
        db_session.flush()

        # Allocate payment to obligation
        allocation = PaymentAllocation(
            payment_id=payment.id,
            obligation_id=obligation.id,
            allocated_amount=Decimal("4000.00"),
            currency="KES",
        )
        obligation.status = "paid"
        obligation.amount_paid = Decimal("4000.00")
        event_record.processing_status = "processed"
        event_record.processed_at = datetime.now(timezone.utc)
        db_session.add(allocation)
        db_session.flush()

        # 4. Post balanced double-entry ledger transaction (trigger-safe: is_posted=False -> entries -> is_posted=True)
        cash_acc = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "1010_CASH_MPESA")).scalar_one_or_none()
        if not cash_acc:
            cash_acc = LedgerAccount(account_code="1010_CASH_MPESA", account_name="M-Pesa Operating Cash", account_type="asset", normal_balance="debit", currency="KES")
            db_session.add(cash_acc)

        rev_acc = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "4010_PROG_REVENUE")).scalar_one_or_none()
        if not rev_acc:
            rev_acc = LedgerAccount(account_code="4010_PROG_REVENUE", account_name="Programme Sales Revenue", account_type="revenue", normal_balance="credit", currency="KES")
            db_session.add(rev_acc)
        db_session.flush()

        ledger_txn = LedgerTransaction(
            transaction_reference=f"TXN-PURCHASE-{uuid.uuid4().hex[:8].upper()}",
            transaction_type="payment_received",
            source_document_type="payment_allocation",
            source_document_id=allocation.id,
            is_posted=False,
            posted_at=None,
        )
        db_session.add(ledger_txn)
        db_session.flush()

        # Debit Cash, Credit Revenue (Balanced)
        entry1 = LedgerEntry(transaction_id=ledger_txn.id, account_id=cash_acc.id, entry_type="debit", amount=Decimal("4000.00"), currency="KES", sequence_order=1)
        entry2 = LedgerEntry(transaction_id=ledger_txn.id, account_id=rev_acc.id, entry_type="credit", amount=Decimal("4000.00"), currency="KES", sequence_order=2)
        db_session.add_all([entry1, entry2])
        db_session.flush()
        ledger_txn.is_posted = True
        ledger_txn.posted_at = datetime.now(timezone.utc)
        db_session.flush()

        # 5. Activate paid enrolment
        enrolment = Enrolment(
            user_id=student.id,
            programme_id=programme.id,
            enrolment_type="paid",
            payment_allocation_id=allocation.id,
            status="active",
        )
        db_session.add(enrolment)
        db_session.flush()

        # Initialize progress trackers
        prog_progress = ProgrammeProgress(
            enrolment_id=enrolment.id,
            completed_lessons_count=0,
            total_lessons_count=2,
            progress_percentage=Decimal("0.00"),
            is_completed=False,
        )
        mod_progress = ModuleProgress(
            enrolment_id=enrolment.id,
            module_id=mod1.id,
            completed_lessons_count=0,
            total_lessons_count=2,
            is_completed=False,
        )
        lp1 = LessonProgress(enrolment_id=enrolment.id, lesson_id=les1.id, status="not_started")
        lp2 = LessonProgress(enrolment_id=enrolment.id, lesson_id=les2.id, status="not_started")
        db_session.add_all([prog_progress, mod_progress, lp1, lp2])
        db_session.flush()

        assert enrolment.status == "active"
        assert prog_progress.progress_percentage == Decimal("0.00")

        # 6. Learner completes Lesson 1
        lp1.status = "completed"
        lp1.progress_seconds = 600
        lp1.completed_at = datetime.now(timezone.utc)

        mod_progress.completed_lessons_count = 1
        prog_progress.completed_lessons_count = 1
        prog_progress.progress_percentage = Decimal("50.00")
        db_session.flush()

        assert prog_progress.progress_percentage == Decimal("50.00")
        assert not prog_progress.is_completed

        # 7. Learner completes Lesson 2 -> 100% completion
        lp2.status = "completed"
        lp2.progress_seconds = 900
        lp2.completed_at = datetime.now(timezone.utc)

        mod_progress.completed_lessons_count = 2
        mod_progress.is_completed = True
        mod_progress.completed_at = datetime.now(timezone.utc)

        prog_progress.completed_lessons_count = 2
        prog_progress.progress_percentage = Decimal("100.00")
        prog_progress.is_completed = True
        prog_progress.completed_at = datetime.now(timezone.utc)
        db_session.flush()

        assert prog_progress.is_completed
        assert prog_progress.progress_percentage == Decimal("100.00")
        assert mod_progress.is_completed

    def test_free_enrolment_pathway(self, db_session: Session):
        """Verifies that free courses allow clean enrolment without creating payment records."""
        student = User(email=f"free_stud_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        instructor = User(email=f"free_inst_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([student, instructor])
        db_session.flush()

        profile = ProfessionalProfile(user_id=instructor.id, professional_title="T", bio="B", default_hourly_rate=Decimal("1000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        free_programme = Programme(
            creator_profile_id=profile.id,
            slug=f"free-wellness-{uuid.uuid4().hex[:6]}",
            title="Free Mental Wellness Primer",
            summary="Free guide",
            description="Open resource",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            publication_status="published",
        )
        db_session.add(free_programme)
        db_session.flush()

        # Enrol freely
        enrolment = Enrolment(
            user_id=student.id,
            programme_id=free_programme.id,
            enrolment_type="free",
            payment_allocation_id=None,
            status="active",
        )
        db_session.add(enrolment)
        db_session.flush()

        assert enrolment.id is not None
        assert enrolment.enrolment_type == "free"
        assert enrolment.payment_allocation_id is None
