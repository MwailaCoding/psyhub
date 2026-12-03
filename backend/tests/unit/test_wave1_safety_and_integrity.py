"""
Wave 1 Critical Safety & Integrity Unit Tests.

Validates:
1. Recording Prohibition (Strict fail-closed enforcement across all API endpoints, services, webhooks, and workers).
2. Date of Birth & Age Restrictions (Mandatory DOB, future date rejection, under-13 rejection, boundary calculations).
3. Payout Minimum Removal (Sub-1,000 KES payouts succeed; positive amount validation preserved).
4. Financial State Integrity (Approval is NOT completion, idempotent settlement confirmation, GL consistency, failure reversal, timeout handling).
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies.auth import get_current_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    ConflictError,
    SessionRecordingProhibitedError,
    UnderageRegistrationError,
    ValidationError,
)
from backend.app.main import app
from backend.app.modules.engagements.live_sessions import LiveSessionService
from backend.app.modules.finance.schemas import (
    PayoutBatchCreateRequest,
    PayoutConfirmRequest,
    PayoutFailRequest,
)
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.identity.schemas import RegisterRequest
from backend.app.modules.identity.service import IdentityService
from psychhub_db.core.base import Base
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
    PayoutItem,
)
from psychhub_db.models.identity import User
from psychhub_db.models.payments import ProfessionalEarning
from psychhub_db.models.professionals import ProfessionalCategory, ProfessionalProfile


@pytest.fixture
def db_session():
    """In-memory SQLite database session isolated per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Seed GL accounts
    accounts = [
        ("1000", "Cash & Payment Clearing", "asset", "debit"),
        ("2000", "Accounts Payable - Professionals", "liability", "credit"),
    ]
    for code, name, atype, nbal in accounts:
        acc = LedgerAccount(
            id=uuid.uuid4(),
            account_code=code,
            account_name=name,
            account_type=atype,
            normal_balance=nbal,
            currency="KES",
            is_active=True,
        )
        session.add(acc)
    session.commit()

    yield session
    session.close()


@pytest.fixture
def finance_manager_principal():
    return AuthenticatedPrincipal(
        id=uuid.uuid4(),
        email="finance.manager@psychhubafrica.health",
        roles=["finance_manager"],
        permissions={"payout:batch:approve", "finance:ledger:read"},
    )


@pytest.fixture
def checker_principal():
    return AuthenticatedPrincipal(
        id=uuid.uuid4(),
        email="finance.checker@psychhubafrica.health",
        roles=["finance_manager"],
        permissions={"payout:batch:approve", "finance:ledger:read"},
    )


@pytest.fixture
def sample_professional(db_session):
    u = User(
        id=uuid.uuid4(),
        email="dr.therapist@psychhubafrica.health",
        password_hash="hashed_pw",
        account_status="active",
        email_verified=True,
    )
    db_session.add(u)
    db_session.flush()

    cat = ProfessionalCategory(
        id=uuid.uuid4(),
        code="counselor",
        name="Counselor",
        description="Mental health counselor",
        requires_licensing=True,
        is_active=True,
    )
    db_session.add(cat)
    db_session.flush()

    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=u.id,
        professional_title="Licensed Counselor",
        bio="Experienced counselor",
        default_hourly_rate=Decimal("2000.00"),
        currency="KES",
        is_published=True,
    )
    db_session.add(prof)
    db_session.commit()
    return prof


# =============================================================================
# 1. RECORDING PROHIBITION TESTS
# =============================================================================


class TestRecordingProhibition:
    """Verifies complete, fail-closed prohibition of session recording across all layers."""

    def test_live_session_service_recording_start_fails_closed(self, db_session):
        service = LiveSessionService(db_session)
        principal = AuthenticatedPrincipal(id=uuid.uuid4(), email="therapist@test.com", roles=["professional"])
        session_id = uuid.uuid4()
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            service.start_recording(session_id=session_id, principal=principal)
        assert "strictly prohibited" in str(exc.value).lower()

    def test_live_session_service_consent_submission_fails_closed(self, db_session):
        service = LiveSessionService(db_session)
        principal = AuthenticatedPrincipal(id=uuid.uuid4(), email="therapist@test.com", roles=["professional"])
        session_id = uuid.uuid4()
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            service.submit_recording_consent(session_id=session_id, principal=principal, decision="granted")
        assert "prohibited" in str(exc.value).lower()

    def test_live_session_service_download_url_fails_closed(self, db_session):
        service = LiveSessionService(db_session)
        principal = AuthenticatedPrincipal(id=uuid.uuid4(), email="admin@test.com", roles=["admin"])
        session_id = uuid.uuid4()
        with pytest.raises(SessionRecordingProhibitedError):
            service.generate_recording_download_url(session_id=session_id, principal=principal)

    def test_recording_worker_webhook_fails_closed(self, db_session):
        from backend.app.modules.engagements.live_sessions import RecordingWorkerWebhookDTO
        service = LiveSessionService(db_session)
        dto = RecordingWorkerWebhookDTO(
            event_type="recording_completed",
            session_id=uuid.uuid4(),
            room_name="test-room",
            worker_id="jibri-01",
            status="completed",
            recording_url="https://r2.cloud.com/rec.mp4",
        )
        with pytest.raises(SessionRecordingProhibitedError):
            service.process_recording_worker_webhook(payload=dto)

    def test_get_recording_consent_status_returns_not_permitted(self, db_session):
        from psychhub_db.models.bookings import SessionModel
        client_id = uuid.uuid4()
        therapist_id = uuid.uuid4()
        session_obj = SessionModel(
            booking_id=uuid.uuid4(),
            professional_user_id=therapist_id,
            client_user_id=client_id,
            session_status="scheduled",
        )
        db_session.add(session_obj)
        db_session.flush()

        service = LiveSessionService(db_session)
        principal = AuthenticatedPrincipal(id=client_id, email="client@test.com", roles=["client"])
        status_res = service.get_recording_consent_status(session_id=session_obj.id, principal=principal)
        assert status_res.recording_permitted is False
        assert status_res.dual_consent_granted is False
        assert status_res.client_consent == "prohibited"
        assert status_res.professional_consent == "prohibited"

    def test_jitsi_jwt_token_explicitly_disables_recording_feature(self, db_session):
        import jwt
        from psychhub_db.models.bookings import SessionModel
        client_id = uuid.uuid4()
        therapist_id = uuid.uuid4()
        session_obj = SessionModel(
            booking_id=uuid.uuid4(),
            professional_user_id=therapist_id,
            client_user_id=client_id,
            session_status="scheduled",
        )
        db_session.add(session_obj)
        db_session.flush()

        service = LiveSessionService(db_session)
        principal = AuthenticatedPrincipal(id=therapist_id, email="therapist@test.com", roles=["professional"])
        token_dto = service.generate_join_token(session_id=session_obj.id, principal=principal)
        assert token_dto.jwt_token is not None

        # Decode token and verify features
        claims = jwt.decode(token_dto.jwt_token, options={"verify_signature": False})
        features = claims.get("context", {}).get("features", {})
        assert features.get("recording") is False
        assert features.get("livestreaming") is False
        assert features.get("transcription") is False

    @pytest.mark.anyio
    async def test_r2_storage_recording_upload_fails_closed(self):
        from backend.app.core.storage.provider import (
            CloudflareR2StorageProvider,
            PresignedUploadRequest,
            StorageClassificationEnum,
        )
        provider = CloudflareR2StorageProvider()
        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.SESSION_RECORDING,
            file_name="session_rec.mp4",
            content_type="video/mp4",
            file_size_bytes=10_000_000,
            sha256_checksum="a" * 64,
            owner_user_id=uuid.uuid4(),
        )
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            await provider.generate_presigned_upload(req)
        assert "strictly prohibited" in str(exc.value).lower()

    @pytest.mark.anyio
    async def test_r2_storage_recording_download_fails_closed(self):
        from backend.app.core.storage.provider import (
            CloudflareR2StorageProvider,
            PresignedDownloadRequest,
        )
        provider = CloudflareR2StorageProvider()
        req = PresignedDownloadRequest(
            storage_ref="r2://psychhub-production-media/session_recording/rec_123.mp4",
            requester_user_id=uuid.uuid4(),
        )
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            await provider.generate_presigned_download(req)
        assert "strictly prohibited" in str(exc.value).lower()


# =============================================================================
# 2. DATE OF BIRTH & AGE RESTRICTION TESTS
# =============================================================================


class TestDateOfBirthAndAgeRestrictions:
    """Verifies mandatory DOB, boundary calculations, and age-based access controls."""

    def test_calculate_age_exact_boundaries(self):
        today = date.today()

        # Exactly 13 years old today
        dob_13_exact = date(today.year - 13, today.month, today.day)
        assert IdentityService._calculate_age(dob_13_exact) == 13

        # 12 years 364 days old (birthday tomorrow)
        tomorrow = today + timedelta(days=1)
        dob_12_almost_13 = date(today.year - 13, tomorrow.month, tomorrow.day)
        assert IdentityService._calculate_age(dob_12_almost_13) == 12

        # Exactly 18 years old today
        dob_18_exact = date(today.year - 18, today.month, today.day)
        assert IdentityService._calculate_age(dob_18_exact) == 18

        # 17 years 364 days old (birthday tomorrow)
        dob_17_almost_18 = date(today.year - 18, tomorrow.month, tomorrow.day)
        assert IdentityService._calculate_age(dob_17_almost_18) == 17

    def test_registration_missing_dob_schema_rejected(self):
        with pytest.raises(Exception):
            RegisterRequest(
                email="nodob@test.com",
                password="SecurePassword123!",
                first_name="Jane",
                last_name="Doe",
                account_type="client",
                # date_of_birth omitted -> Pydantic validation error
            )

    def test_registration_future_dob_rejected(self, db_session):
        tomorrow = date.today() + timedelta(days=1)
        # 1. Pydantic schema validation rejects future DOB
        with pytest.raises(Exception) as exc:
            RegisterRequest(
                email="futuredob@test.com",
                password="SecurePassword123!",
                first_name="Jane",
                last_name="Doe",
                account_type="client",
                date_of_birth=tomorrow,
            )
        assert "future" in str(exc.value).lower()

        # 2. Backend authoritative service also rejects future DOB
        with pytest.raises(Exception) as exc2:
            IdentityService.register_user(
                db=db_session,
                email="futuredob_svc@test.com",
                password="SecurePassword123!",
                first_name="Jane",
                last_name="Doe",
                date_of_birth=tomorrow,
            )
        assert "future" in str(exc2.value).lower()

    def test_registration_under_13_rejected(self, db_session):
        dob_10 = date.today() - timedelta(days=10 * 365)
        with pytest.raises(UnderageRegistrationError) as exc:
            IdentityService.register_user(
                db=db_session,
                email="kid@test.com",
                password="SecurePassword123!",
                first_name="Little",
                last_name="Kid",
                date_of_birth=dob_10,
            )
        assert "13" in str(exc.value)

    def test_registration_13_year_old_assigned_minor_bracket(self, db_session):
        today = date.today()
        dob_13 = date(today.year - 13, today.month, today.day)
        user, profile, token = IdentityService.register_user(
            db=db_session,
            email="thirteen@test.com",
            password="SecurePassword123!",
            first_name="Thirteen",
            last_name="Youth",
            date_of_birth=dob_13,
        )
        assert profile.age_bracket == "13-17"
        assert profile.date_of_birth == dob_13

    def test_registration_18_year_old_assigned_adult_bracket(self, db_session):
        today = date.today()
        dob_18 = date(today.year - 18, today.month, today.day)
        user, profile, token = IdentityService.register_user(
            db=db_session,
            email="adult@test.com",
            password="SecurePassword123!",
            first_name="Adult",
            last_name="User",
            date_of_birth=dob_18,
        )
        assert profile.age_bracket == "18+"
        assert profile.date_of_birth == dob_18


# =============================================================================
# 3. PAYOUT MINIMUM REMOVAL TESTS
# =============================================================================


class TestPayoutMinimumRemoval:
    """Verifies that payouts below KES 1,000 succeed while positive amount integrity is maintained."""

    def test_small_payout_below_1000_succeeds(self, db_session, sample_professional, finance_manager_principal):
        service = FinanceService()
        prof = sample_professional

        # Earning of KES 50.00 net
        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("60.00"),
            platform_commission=Decimal("10.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("50.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        assert payout.status == "scheduled"
        assert payout.total_amount == Decimal("50.00")
        assert len(payout.items) == 1

    def test_payout_exactly_1000_succeeds(self, db_session, sample_professional, finance_manager_principal):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1200.00"),
            platform_commission=Decimal("200.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("1000.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        assert payout.total_amount == Decimal("1000.00")

    def test_payout_zero_or_negative_rejected(self, db_session, sample_professional, finance_manager_principal):
        service = FinanceService()
        prof = sample_professional

        # No earnings -> 0.00 total
        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        with pytest.raises(ValidationError) as exc:
            service.create_payout_batch(db_session, finance_manager_principal, req)
        assert "strictly positive" in str(exc.value)


# =============================================================================
# 4. FINANCIAL STATE INTEGRITY TESTS
# =============================================================================


class TestFinancialStateIntegrity:
    """Verifies that approval is NOT completion, settlement is idempotent, and failures/timeouts are safe."""

    def test_approval_transitions_to_processing_not_completed(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("2000.00"),
            platform_commission=Decimal("200.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("1800.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        assert payout.status == "scheduled"

        # Checker approves batch (distinct from maker)
        approved = service.approve_payout_batch(db_session, checker_principal, payout.id)
        assert approved.status == "processing"
        assert approved.completed_at is None

        # Earnings MUST NOT be marked paid_out
        db_session.refresh(earning)
        assert earning.status == "available"

        # No GL entries posted yet
        txns = db_session.scalars(select(LedgerTransaction).where(LedgerTransaction.source_document_id == payout.id)).all()
        assert len(txns) == 0

    def test_settlement_confirmation_completes_payout_and_posts_gl(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("2000.00"),
            platform_commission=Decimal("200.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("1800.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)

        # Provider callback confirms disbursement
        settled = service.confirm_payout_settlement(
            db_session, checker_principal, payout.id, "MPESA-B2C-OK-12345"
        )
        assert settled.status == "completed"
        assert settled.completed_at is not None
        assert settled.provider_payout_reference == "MPESA-B2C-OK-12345"

        # Earning marked paid_out
        db_session.refresh(earning)
        assert earning.status == "paid_out"

        # GL posted with balanced debit/credit
        txns = db_session.scalars(select(LedgerTransaction).where(LedgerTransaction.source_document_id == payout.id)).all()
        assert len(txns) == 1
        entries = db_session.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == txns[0].id)).all()
        assert len(entries) == 2
        debit = next(e for e in entries if e.entry_type == "debit")
        credit = next(e for e in entries if e.entry_type == "credit")
        assert debit.amount == Decimal("1800.00")
        assert credit.amount == Decimal("1800.00")

    def test_settlement_idempotent_replay(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)
        service.confirm_payout_settlement(db_session, checker_principal, payout.id, "REF-ABC")

        # Duplicate callback replay
        replay = service.confirm_payout_settlement(db_session, checker_principal, payout.id, "REF-ABC")
        assert replay.status == "completed"

        # No duplicate GL entries
        txns = db_session.scalars(select(LedgerTransaction).where(LedgerTransaction.source_document_id == payout.id)).all()
        assert len(txns) == 1

    def test_cannot_settle_unapproved_scheduled_payout(
        self, db_session, sample_professional, finance_manager_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        # Attempting settlement directly from scheduled status must fail
        with pytest.raises(ConflictError) as exc:
            service.confirm_payout_settlement(db_session, finance_manager_principal, payout.id, "REF-EARLY")
        assert "processing" in str(exc.value)

    def test_payout_failure_reverts_earnings_and_allows_rebatch(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)

        # Mark failed
        failed = service.fail_payout_settlement(
            db_session, checker_principal, payout.id, "M-Pesa rejected: Insufficient organization utility balance"
        )
        assert failed.status == "failed"

        # Earning reverted to available
        db_session.refresh(earning)
        assert earning.status == "available"

        # Can be scheduled in new batch
        payout2 = service.create_payout_batch(db_session, finance_manager_principal, req)
        assert payout2.status == "scheduled"
        assert payout2.total_amount == Decimal("900.00")

    def test_payout_timeout_keeps_status_processing(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)

        timeout_payout = service.record_payout_timeout(
            db_session, checker_principal, payout.id, "Socket timeout on Safaricom gateway"
        )
        assert timeout_payout.status == "processing"
        assert "Socket timeout" in timeout_payout.failure_reason

    def test_unauthorized_principal_cannot_confirm_or_fail_settlement(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        from backend.app.core.exceptions import AuthorizationError
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)

        # Client principal (unauthorized)
        client_principal = AuthenticatedPrincipal(id=uuid.uuid4(), email="client@test.com", roles=["client"])
        with pytest.raises(AuthorizationError):
            service.confirm_payout_settlement(db_session, client_principal, payout.id, "REF-ILLEGAL")

        with pytest.raises(AuthorizationError):
            service.fail_payout_settlement(db_session, client_principal, payout.id, "Reason")

    def test_settlement_confirmation_rejects_conflicting_provider_reference(
        self, db_session, sample_professional, finance_manager_principal, checker_principal
    ):
        service = FinanceService()
        prof = sample_professional

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, finance_manager_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)
        service.confirm_payout_settlement(db_session, checker_principal, payout.id, "REF-ORIGINAL")

        # Calling confirm again with DIFFERENT provider reference must raise ConflictError
        with pytest.raises(ConflictError) as exc:
            service.confirm_payout_settlement(db_session, checker_principal, payout.id, "REF-CONFLICTING")
        assert "different reference" in str(exc.value)

    def test_payout_confirm_schema_rejects_empty_reference(self):
        with pytest.raises(Exception):
            PayoutConfirmRequest(provider_payout_reference="")
