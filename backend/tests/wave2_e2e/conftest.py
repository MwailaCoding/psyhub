"""Wave 2 Opaque-Box E2E Fixtures, Factories, Daraja Sandbox Mocks & Ledger Helpers."""
from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from backend.app.core.config import clear_settings_cache
from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from backend.tests.conftest import DEFAULT_TEST_DB_URL
from psychhub_db.models.finance import LedgerAccount, LedgerEntry, LedgerTransaction
from psychhub_db.models.identity import User, UserProfile, UserRole
from psychhub_db.models.payments import (
    CommissionRule,
    PaymentProvider,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)

WAVE2_WEBHOOK_SECRET = "wave2_e2e_webhook_secret_2026"
DEFAULT_PASSWORD = "Wave2StrongPassword!2026"


@dataclass
class AuthActor:
    user_id: UUID
    email: str
    password: str
    headers: Dict[str, str]
    cookies: Dict[str, str]
    roles: List[str]
    login_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TherapistBundle:
    actor: AuthActor
    profile: ProfessionalProfile
    authorization: Optional[ProfessionalAuthorization]
    service: Optional[ProfessionalService]
    subscription: Optional[ProfessionalSubscription]

    @property
    def profile_id(self) -> UUID:
        return self.profile.id

    @property
    def user_id(self) -> UUID:
        return self.actor.user_id

    @property
    def headers(self) -> Dict[str, str]:
        return self.actor.headers

    @property
    def service_id(self) -> Optional[UUID]:
        return self.service.id if self.service else None


@pytest.fixture(autouse=True, scope="session")
def _wave2_sqlite_savepoint_isolation(test_engine):
    """Ensure SQLite fallback honors connection.begin() / SAVEPOINT rollback across sequential tests."""
    if test_engine.dialect.name != "sqlite":
        yield
        return

    def _on_connect(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None

    def _on_begin(conn):
        conn.exec_driver_sql("BEGIN")

    event.listen(test_engine, "connect", _on_connect)
    event.listen(test_engine, "begin", _on_begin)

    # Also ensure any already-pooled SingletonThreadPool connection has isolation_level=None
    raw_conn = test_engine.raw_connection()
    try:
        if getattr(raw_conn, "driver_connection", None) is not None:
            raw_conn.driver_connection.isolation_level = None
    finally:
        raw_conn.close()

    try:
        yield
    finally:
        if event.contains(test_engine, "connect", _on_connect):
            event.remove(test_engine, "connect", _on_connect)
        if event.contains(test_engine, "begin", _on_begin):
            event.remove(test_engine, "begin", _on_begin)


@pytest.fixture(autouse=True, scope="function")
def _wave2_hermetic_env(monkeypatch, test_engine):
    """Enforce hermetic sandbox environment for every Wave 2 E2E test."""
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("APP_DEBUG", "true")
    monkeypatch.setenv("MPESA_ENVIRONMENT", "sandbox")
    monkeypatch.setenv("MPESA_WEBHOOK_SECRET", WAVE2_WEBHOOK_SECRET)
    monkeypatch.setenv("STORAGE_PROVIDER", "memory")
    monkeypatch.setenv("EMAIL_PROVIDER", "mock")
    monkeypatch.setenv("SMS_PROVIDER", "mock")
    monkeypatch.delenv("MPESA_CONSUMER_KEY", raising=False)
    monkeypatch.delenv("MPESA_CONSUMER_SECRET", raising=False)
    monkeypatch.delenv("MPESA_PASSKEY", raising=False)

    if test_engine.dialect.name == "postgresql":
        monkeypatch.setenv("DATABASE_URL", DEFAULT_TEST_DB_URL)

    clear_settings_cache()
    yield
    clear_settings_cache()


@pytest.fixture
def mpesa_webhook_secret() -> str:
    return WAVE2_WEBHOOK_SECRET


@pytest.fixture(autouse=True, scope="function")
def wave2_seed_data(db_session: Session):
    """Idempotently ensure baseline commercial seed rows exist inside the test savepoint."""
    now = datetime.now(timezone.utc)

    # 1. Subscription Plans: only therapist_annual_kes active; legacy monthly inactive
    plans_spec = [
        ("therapist_annual_kes", "Therapist Annual KES", "annual", Decimal("2000.00"), True),
        ("basic_pro", "Basic Pro (Legacy)", "monthly", Decimal("2500.00"), False),
        ("standard_pro", "Standard Pro (Legacy)", "monthly", Decimal("5000.00"), False),
        ("premium_pro", "Premium Pro (Legacy)", "monthly", Decimal("9000.00"), False),
    ]
    for code, name, interval, price, active in plans_spec:
        plan = db_session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == code)
        ).scalar_one_or_none()
        if plan is None:
            db_session.add(
                SubscriptionPlan(
                    id=uuid.uuid4(),
                    plan_code=code,
                    name=name,
                    description=f"{name} plan",
                    billing_interval=interval,
                    price=price,
                    currency="KES",
                    is_active=active,
                )
            )
        else:
            plan.is_active = active
            if code == "therapist_annual_kes":
                plan.price = Decimal("2000.00")
                plan.billing_interval = "annual"
                plan.currency = "KES"

    # 2. Commission Rules: 10% active, legacy 7% inactive
    rules_spec = [
        ("standard_session_commission", "session", Decimal("10.00"), True),
        ("standard_programme_commission", "programme", Decimal("10.00"), True),
        ("premium_session_commission", "session", Decimal("7.00"), False),
    ]
    for rname, ttype, rate, active in rules_spec:
        rule = db_session.execute(
            select(CommissionRule).where(CommissionRule.rule_name == rname)
        ).scalar_one_or_none()
        if rule is None:
            db_session.add(
                CommissionRule(
                    id=uuid.uuid4(),
                    rule_name=rname,
                    target_type=ttype,
                    percentage_rate=rate,
                    fixed_fee=Decimal("0.00"),
                    currency="KES",
                    effective_from=now - timedelta(days=1),
                    effective_to=None,
                    is_active=active,
                )
            )
        else:
            rule.is_active = active
            rule.percentage_rate = rate
            rule.fixed_fee = Decimal("0.00")
            if rule.effective_from is not None:
                eff_from = (
                    rule.effective_from.replace(tzinfo=timezone.utc)
                    if rule.effective_from.tzinfo is None
                    else rule.effective_from
                )
                if eff_from > now:
                    rule.effective_from = now - timedelta(days=1)

    # 3. Chart of Accounts (1000..5100)
    accounts_spec = [
        ("1000", "Cash Clearing", "asset", "debit"),
        ("1100", "Accounts Receivable", "asset", "debit"),
        ("2000", "Professional Payables", "liability", "credit"),
        ("2100", "Escrow / Deferred Revenue", "liability", "credit"),
        ("4000", "Platform Commission Revenue", "revenue", "credit"),
        ("4100", "Therapist Subscription Revenue", "revenue", "credit"),
        ("5000", "Payment Gateway Processing Fees", "expense", "debit"),
        ("5100", "Refunds Expense", "expense", "debit"),
    ]
    for code, name, acc_type, norm_bal in accounts_spec:
        acc = db_session.execute(
            select(LedgerAccount).where(LedgerAccount.account_code == code)
        ).scalar_one_or_none()
        if acc is None:
            db_session.add(
                LedgerAccount(
                    id=uuid.uuid4(),
                    account_code=code,
                    account_name=name,
                    account_type=acc_type,
                    normal_balance=norm_bal,
                    currency="KES",
                    is_active=True,
                )
            )
        else:
            acc.is_active = True

    # 4. Payment Providers
    providers_spec = [
        ("mpesa_c2b", "Safaricom M-Pesa C2B", "mobile_money"),
        ("mpesa_b2c", "Safaricom M-Pesa B2C", "mobile_money"),
    ]
    for pcode, pname, ptype in providers_spec:
        prov = db_session.execute(
            select(PaymentProvider).where(PaymentProvider.code == pcode)
        ).scalar_one_or_none()
        if prov is None:
            db_session.add(
                PaymentProvider(
                    id=uuid.uuid4(),
                    code=pcode,
                    name=pname,
                    provider_type=ptype,
                    configuration_ref=f"sandbox/{pcode}",
                    is_active=True,
                )
            )
        else:
            prov.is_active = True

    # 5. Default ProfessionalCategory
    ProfessionalServiceManager.ensure_default_category(db_session)
    db_session.flush()


@pytest.fixture
def wave2_user_factory(client: TestClient, db_session: Session):
    """Register, verify email, optionally attach roles, and log in a UUID-unique actor."""

    def _create_user(
        *,
        prefix: str = "user",
        email: Optional[str] = None,
        password: str = DEFAULT_PASSWORD,
        first_name: str = "Wanjiku",
        last_name: str = "Mwangi",
        date_of_birth: str = "1990-05-15",
        account_intent: str = "client",
        roles: Optional[List[str]] = None,
        account_status: str = "active",
    ) -> AuthActor:
        unique_email = email or f"w2_{prefix}_{uuid.uuid4().hex[:12]}@psychhub.ke"
        reg_resp = client.post(
            "/api/v1/auth/register",
            json={
                "email": unique_email,
                "password": password,
                "first_name": first_name,
                "last_name": last_name,
                "date_of_birth": date_of_birth,
                "account_intent": account_intent,
            },
        )
        assert reg_resp.status_code == 201, f"Register failed ({reg_resp.status_code}): {reg_resp.text}"
        reg_data = reg_resp.json()
        user_id = UUID(reg_data["user_id"])

        ver_token = reg_data.get("verification_token_debug")
        if ver_token:
            ver_resp = client.post("/api/v1/auth/verify-email", json={"token": ver_token})
            assert ver_resp.status_code == 200, f"Verify failed ({ver_resp.status_code}): {ver_resp.text}"

        if roles:
            existing_role_ids = {
                ur.role_id
                for ur in db_session.execute(
                    select(UserRole).where(UserRole.user_id == user_id)
                ).scalars().all()
            }
            for role_name in roles:
                role = IdentityService._ensure_role(db_session, role_name)
                if role.id not in existing_role_ids:
                    db_session.add(UserRole(user_id=user_id, role_id=role.id))
                    existing_role_ids.add(role.id)
            db_session.flush()

        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": unique_email, "password": password},
        )
        assert login_resp.status_code == 200, f"Login failed ({login_resp.status_code}): {login_resp.text}"
        login_data = login_resp.json()
        session_token = login_data["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}
        cookies = {"psychhub_session": login_resp.cookies.get("psychhub_session", session_token)}

        if account_status != "active":
            user_obj = db_session.get(User, user_id)
            assert user_obj is not None
            user_obj.account_status = account_status
            db_session.flush()

        return AuthActor(
            user_id=user_id,
            email=unique_email,
            password=password,
            headers=headers,
            cookies=cookies,
            roles=list(login_data.get("roles", roles or ["client"])),
            login_data=login_data,
        )

    return _create_user


@pytest.fixture
def client_actor(wave2_user_factory) -> AuthActor:
    return wave2_user_factory(
        prefix="client",
        first_name="Amina",
        last_name="Otieno",
        roles=["client", "learner"],
    )


@pytest.fixture
def finance_maker(wave2_user_factory) -> AuthActor:
    return wave2_user_factory(
        prefix="fin_maker",
        first_name="Finance",
        last_name="Maker",
        roles=["finance_manager"],
    )


@pytest.fixture
def finance_checker(wave2_user_factory) -> AuthActor:
    return wave2_user_factory(
        prefix="fin_checker",
        first_name="Finance",
        last_name="Checker",
        roles=["finance_manager"],
    )


@pytest.fixture
def compliance_actor(wave2_user_factory) -> AuthActor:
    return wave2_user_factory(
        prefix="compliance",
        first_name="Compliance",
        last_name="Officer",
        roles=["compliance_officer", "credential_verifier", "clinical_director"],
    )


@pytest.fixture
def moderator_actor(wave2_user_factory) -> AuthActor:
    return wave2_user_factory(
        prefix="moderator",
        first_name="Content",
        last_name="Moderator",
        roles=["content_moderator", "moderator"],
    )


@pytest.fixture
def admin_actor(wave2_user_factory) -> AuthActor:
    return wave2_user_factory(
        prefix="admin",
        first_name="Platform",
        last_name="Admin",
        roles=["platform_admin", "super_admin"],
    )


@pytest.fixture
def therapist_factory(client: TestClient, db_session: Session, wave2_user_factory, wave2_seed_data):
    """Provision a therapist with configurable authorization, service, and subscription preconditions."""

    def _create_therapist(
        *,
        prefix: str = "therapist",
        title: Optional[str] = None,
        bio: str = "Licensed clinical psychologist specializing in CBT and trauma recovery.",
        account_status: str = "active",
        auth_status: Optional[str] = "authorized",
        auth_expires_delta: timedelta = timedelta(days=365),
        is_published: bool = False,
        create_service: bool = True,
        service_price: Decimal = Decimal("2500.00"),
        service_duration: int = 50,
        sub_status: Optional[str] = "active",
        period_start_offset: timedelta = timedelta(days=-5),
        period_end_offset: timedelta = timedelta(days=360),
        cancel_at_period_end: bool = False,
        cancelled_at: Optional[datetime] = None,
        payment_allocation_id: Optional[UUID] = None,
    ) -> TherapistBundle:
        suffix = uuid.uuid4().hex[:8]
        actor = wave2_user_factory(
            prefix=prefix,
            first_name="Dr",
            last_name=f"Njoroge_{suffix}",
            account_intent="professional",
            roles=["professional"],
            account_status=account_status,
        )
        now = datetime.now(timezone.utc)
        profile = ProfessionalProfile(
            user_id=actor.user_id,
            professional_title=title or f"Dr. Njoroge {suffix}",
            headline="Clinical Psychologist",
            bio=bio,
            consultation_duration_minutes=service_duration,
            default_hourly_rate=service_price,
            currency="KES",
            is_published=is_published,
        )
        db_session.add(profile)
        db_session.flush()

        auth_obj: Optional[ProfessionalAuthorization] = None
        if auth_status is not None:
            auth_obj = ProfessionalAuthorization(
                professional_profile_id=profile.id,
                authorization_status=auth_status,
                authorized_by_user_id=actor.user_id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + auth_expires_delta,
            )
            db_session.add(auth_obj)
            db_session.flush()

        service_obj: Optional[ProfessionalService] = None
        if create_service:
            service_obj = ProfessionalService(
                professional_profile_id=profile.id,
                title=f"Individual Psychotherapy ({suffix})",
                description="50-minute evidence-based clinical psychotherapy session.",
                service_type="individual_therapy",
                duration_minutes=service_duration,
                price=service_price,
                currency="KES",
                is_active=True,
            )
            db_session.add(service_obj)
            db_session.flush()

        sub_obj: Optional[ProfessionalSubscription] = None
        if sub_status is not None:
            plan = db_session.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
            ).scalar_one()
            sub_obj = ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=profile.id,
                plan_id=plan.id,
                status=sub_status,
                current_period_start=now + period_start_offset,
                current_period_end=now + period_end_offset,
                cancel_at_period_end=cancel_at_period_end,
                cancelled_at=cancelled_at,
                payment_allocation_id=payment_allocation_id,
            )
            db_session.add(sub_obj)
            db_session.flush()

        return TherapistBundle(
            actor=actor,
            profile=profile,
            authorization=auth_obj,
            service=service_obj,
            subscription=sub_obj,
        )

    return _create_therapist


def onboard_therapist_via_api(
    client: TestClient,
    db_session: Session,
    wave2_user_factory,
    compliance_actor: AuthActor,
    *,
    prefix: str = "onboard_pro",
) -> Tuple[AuthActor, ProfessionalProfile]:
    """Full opaque-box HTTP practitioner onboarding (register -> apply -> credential -> submit -> claim -> approve)."""
    actor = wave2_user_factory(
        prefix=prefix,
        first_name="Grace",
        last_name=f"Wambui_{uuid.uuid4().hex[:6]}",
        account_intent="professional",
    )
    cat = ProfessionalServiceManager.ensure_default_category(db_session)
    db_session.flush()

    app_resp = client.post(
        "/api/v1/professionals/applications",
        headers=actor.headers,
        json={
            "category_id": str(cat.id),
            "personal_statement": "Licensed clinical psychologist with 7 years of supervised therapy experience.",
            "years_of_experience": 7,
        },
    )
    assert app_resp.status_code == 201, f"Create application failed: {app_resp.text}"
    application_id = app_resp.json()["id"]

    checksum = hashlib.sha256(f"cred-{uuid.uuid4().hex}".encode("utf-8")).hexdigest()
    cred_resp = client.post(
        "/api/v1/professionals/credentials",
        headers=actor.headers,
        json={
            "credential_type": "national_license",
            "issuing_authority": "Kenya Counsellors and Psychologists Board",
            "credential_number": f"KCPB-{uuid.uuid4().hex[:8].upper()}",
            "issue_date": "2023-01-15",
            "expiry_date": "2028-01-15",
            "storage_ref": f"credentials/{actor.user_id}/license_{uuid.uuid4().hex[:8]}.pdf",
            "file_name": "license.pdf",
            "file_size_bytes": 102400,
            "mime_type": "application/pdf",
            "sha256_checksum": checksum,
        },
    )
    assert cred_resp.status_code == 201, f"Register credential failed: {cred_resp.text}"

    sub_resp = client.post(
        f"/api/v1/professionals/applications/{application_id}/submit",
        headers=actor.headers,
    )
    assert sub_resp.status_code == 200, f"Submit application failed: {sub_resp.text}"

    claim_resp = client.post(
        f"/api/v1/compliance/applications/{application_id}/claim",
        headers=compliance_actor.headers,
    )
    assert claim_resp.status_code == 200, f"Claim application failed: {claim_resp.text}"

    approve_resp = client.post(
        f"/api/v1/compliance/applications/{application_id}/approve",
        headers=compliance_actor.headers,
    )
    assert approve_resp.status_code == 200, f"Approve application failed: {approve_resp.text}"

    # Re-login so actor's AuthSession / login_data reflects newly granted 'professional' role
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": actor.email, "password": actor.password},
    )
    assert relogin.status_code == 200
    relogin_data = relogin.json()
    actor.headers = {"Authorization": f"Bearer {relogin_data['session_token']}"}
    actor.roles = list(relogin_data.get("roles", actor.roles))

    profile = db_session.execute(
        select(ProfessionalProfile).where(ProfessionalProfile.user_id == actor.user_id)
    ).scalar_one()
    return actor, profile


def build_stk_callback_payload(
    checkout_request_id: str,
    *,
    merchant_request_id: str = "MR-WAVE2-MOCK",
    result_code: int = 0,
    result_desc: str = "The service request is processed successfully.",
    amount: Optional[Any] = None,
    receipt_number: Optional[str] = None,
    omit_receipt: bool = False,
    phone_number: int = 254712345678,
    gateway_fee: Optional[Any] = None,
    currency: Optional[str] = None,
) -> Dict[str, Any]:
    """Construct a synthetic Safaricom Daraja STK callback payload."""
    stk: Dict[str, Any] = {
        "MerchantRequestID": merchant_request_id,
        "CheckoutRequestID": checkout_request_id,
        "ResultCode": result_code,
        "ResultDesc": result_desc,
    }
    if result_code == 0:
        items: List[Dict[str, Any]] = []
        if amount is not None:
            items.append({"Name": "Amount", "Value": float(amount) if isinstance(amount, Decimal) else amount})
        if not omit_receipt:
            items.append(
                {
                    "Name": "MpesaReceiptNumber",
                    "Value": receipt_number if receipt_number is not None else f"RCP{uuid.uuid4().hex[:9].upper()}",
                }
            )
        items.append({"Name": "TransactionDate", "Value": 20261125120000})
        items.append({"Name": "PhoneNumber", "Value": phone_number})
        if gateway_fee is not None:
            items.append(
                {
                    "Name": "GatewayFee",
                    "Value": float(gateway_fee) if isinstance(gateway_fee, Decimal) else gateway_fee,
                }
            )
        if currency is not None:
            items.append({"Name": "Currency", "Value": currency})
        stk["CallbackMetadata"] = {"Item": items}
    return {"Body": {"stkCallback": stk}}


def post_mpesa_callback(
    client: TestClient,
    payload: Dict[str, Any],
    *,
    secret: Optional[str] = WAVE2_WEBHOOK_SECRET,
    omit_secret: bool = False,
    path: str = "/api/v1/payments/mpesa/callback",
):
    """Send mocked Daraja STK callback with optional `?secret=` query parameter."""
    params = None if (omit_secret or secret is None) else {"secret": secret}
    return client.post(path, params=params, json=payload)


def pay_obligation_via_stk(
    client: TestClient,
    actor_headers: Dict[str, str],
    obligation_id: str | UUID,
    amount: Decimal | str | float,
    *,
    phone_number: str = "0712345678",
    receipt_number: Optional[str] = None,
    gateway_fee: Optional[Decimal | float] = None,
    secret: str = WAVE2_WEBHOOK_SECRET,
    currency: str = "KES",
) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    """Initiate STK push and settle via synthetic callback; assert 202 + 200."""
    init_resp = client.post(
        "/api/v1/payments/initiate",
        headers=actor_headers,
        json={
            "obligation_id": str(obligation_id),
            "provider_code": "mpesa_stk",
            "phone_number": phone_number,
            "amount": str(Decimal(str(amount)).quantize(Decimal("0.01"))),
            "currency": currency,
        },
    )
    assert init_resp.status_code == 202, f"Payment initiate failed ({init_resp.status_code}): {init_resp.text}"
    init_data = init_resp.json()["data"]

    rcp = receipt_number or f"RCP{uuid.uuid4().hex[:9].upper()}"
    cb_payload = build_stk_callback_payload(
        init_data["checkout_request_id"],
        merchant_request_id=init_data["merchant_request_id"],
        result_code=0,
        amount=Decimal(str(amount)),
        receipt_number=rcp,
        gateway_fee=gateway_fee,
    )
    cb_resp = post_mpesa_callback(client, cb_payload, secret=secret)
    assert cb_resp.status_code == 200, f"STK callback failed ({cb_resp.status_code}): {cb_resp.text}"
    return init_data, cb_resp.json(), rcp


def subscribe_therapist_via_stk(
    client: TestClient,
    therapist_headers: Dict[str, str],
    *,
    receipt_number: Optional[str] = None,
    gateway_fee: Optional[Decimal | float] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], str]:
    """Run annual subscription checkout -> initiate -> STK callback."""
    chk_resp = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=therapist_headers,
        json={"plan_code": "therapist_annual_kes"},
    )
    assert chk_resp.status_code == 201, f"Subscription checkout failed ({chk_resp.status_code}): {chk_resp.text}"
    chk_data = chk_resp.json()["data"]
    init_data, cb_data, rcp = pay_obligation_via_stk(
        client,
        therapist_headers,
        chk_data["obligation_id"],
        Decimal(str(chk_data["amount_due"])),
        receipt_number=receipt_number,
        gateway_fee=gateway_fee,
    )
    return chk_data, init_data, cb_data, rcp


def create_published_programme(
    client: TestClient,
    author_headers: Dict[str, str],
    *,
    title: Optional[str] = None,
    pricing_type: str = "paid",
    price: Decimal = Decimal("4000.00"),
) -> Dict[str, Any]:
    """Create a valid programme with 1 published module, 1 preview lesson, 1 full lesson, and publish it."""
    suffix = uuid.uuid4().hex[:8]
    prog_resp = client.post(
        "/api/v1/author/programmes",
        headers=author_headers,
        json={
            "title": title or f"Trauma Recovery Foundations {suffix}",
            "summary": "Structured clinical psychoeducation programme for adults.",
            "description": "Comprehensive evidence-based modules covering grounding, regulation, and resilience.",
            "pricing_type": pricing_type,
            "price": str(price if pricing_type == "paid" else Decimal("0.00")),
            "currency": "KES",
            "difficulty_level": "all_levels",
        },
    )
    assert prog_resp.status_code == 201, f"Create programme failed ({prog_resp.status_code}): {prog_resp.text}"
    prog = prog_resp.json()

    mod_resp = client.post(
        f"/api/v1/author/programmes/{prog['id']}/modules",
        headers=author_headers,
        json={"title": "Module 1: Grounding", "description": "Core skills", "is_published": True},
    )
    assert mod_resp.status_code == 201, f"Create module failed: {mod_resp.text}"
    mod = mod_resp.json()

    prev_resp = client.post(
        f"/api/v1/author/programmes/{prog['id']}/modules/{mod['id']}/lessons",
        headers=author_headers,
        json={
            "title": "Introduction Preview",
            "content_type": "article",
            "body_content": "Welcome preview lesson content.",
            "is_preview": True,
            "is_published": True,
        },
    )
    assert prev_resp.status_code == 201, f"Create preview lesson failed: {prev_resp.text}"
    prev_lesson = prev_resp.json()

    full_resp = client.post(
        f"/api/v1/author/programmes/{prog['id']}/modules/{mod['id']}/lessons",
        headers=author_headers,
        json={
            "title": "Deep Clinical Exercise",
            "content_type": "article",
            "body_content": "Private paid lesson clinical body.",
            "is_preview": False,
            "is_published": True,
        },
    )
    assert full_resp.status_code == 201, f"Create full lesson failed: {full_resp.text}"
    full_lesson = full_resp.json()

    pub_resp = client.post(
        f"/api/v1/author/programmes/{prog['id']}/publish",
        headers=author_headers,
        json={"reason": "Ready for public launch"},
    )
    assert pub_resp.status_code == 200, f"Publish programme failed ({pub_resp.status_code}): {pub_resp.text}"

    return {
        "programme": prog,
        "module": mod,
        "preview_lesson": prev_lesson,
        "full_lesson": full_lesson,
        "publication": pub_resp.json(),
    }


def configure_availability_and_get_slots(
    client: TestClient,
    profile_id: UUID,
    service_id: UUID,
    therapist_headers: Dict[str, str],
    *,
    days_ahead: int = 3,
) -> List[Dict[str, Any]]:
    """Configure 7-day working hours and return all open slots in the upcoming window."""
    blocks = [
        {"day_of_week": d, "start_time": "08:00", "end_time": "18:00"}
        for d in range(0, 7)
    ]
    rules_resp = client.put(
        f"/api/v1/availability/professionals/{profile_id}/rules",
        headers=therapist_headers,
        json={
            "professional_profile_id": str(profile_id),
            "timezone": "Africa/Nairobi",
            "buffer_minutes": 10,
            "advance_notice_hours": 1,
            "max_advance_booking_days": 30,
            "weekly_working_hours": blocks,
            "calendar_overrides": [],
        },
    )
    assert rules_resp.status_code == 200, f"Update rules failed ({rules_resp.status_code}): {rules_resp.text}"

    start_d = (datetime.now(timezone.utc) + timedelta(days=days_ahead)).date()
    end_d = start_d + timedelta(days=2)
    slots_resp = client.get(
        f"/api/v1/availability/professionals/{profile_id}/slots",
        params={
            "service_id": str(service_id),
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
        },
    )
    assert slots_resp.status_code == 200, f"Get slots failed ({slots_resp.status_code}): {slots_resp.text}"
    slots = slots_resp.json()["data"]["available_slots"]
    assert len(slots) > 0, "Expected at least one available consultation slot"
    return slots


def configure_availability_and_get_slot(
    client: TestClient,
    profile_id: UUID,
    service_id: UUID,
    therapist_headers: Dict[str, str],
    *,
    days_ahead: int = 3,
) -> str:
    """Configure 7-day working hours and return the first open slot ISO start_time."""
    return configure_availability_and_get_slots(
        client, profile_id, service_id, therapist_headers, days_ahead=days_ahead
    )[0]["start_time"]


def assert_ledger_balanced_for_source(
    db_session: Session,
    source_document_type: str,
    source_document_id: UUID,
) -> List[LedgerTransaction]:
    """Assert at least one posted LedgerTransaction exists for the source and balances per currency."""
    txns = list(
        db_session.scalars(
            select(LedgerTransaction).where(
                LedgerTransaction.source_document_type == source_document_type,
                LedgerTransaction.source_document_id == source_document_id,
            )
        ).all()
    )
    assert txns, f"Expected LedgerTransaction for {source_document_type}:{source_document_id}"
    for txn in txns:
        assert txn.is_posted is True, f"LedgerTransaction {txn.id} is not posted"
        entries = list(
            db_session.scalars(
                select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)
            ).all()
        )
        assert len(entries) >= 2, f"LedgerTransaction {txn.id} must have >=2 entries"
        by_currency: Dict[str, Tuple[Decimal, Decimal]] = {}
        for entry in entries:
            dr, cr = by_currency.get(entry.currency, (Decimal("0.00"), Decimal("0.00")))
            if entry.entry_type == "debit":
                dr += Decimal(entry.amount)
            else:
                cr += Decimal(entry.amount)
            by_currency[entry.currency] = (dr, cr)
        for cur, (dr, cr) in by_currency.items():
            assert dr == cr, f"Unbalanced LedgerTransaction {txn.id} ({cur}): Dr={dr} != Cr={cr}"
    return txns


def assert_all_posted_ledger_balanced(db_session: Session, txns: List[LedgerTransaction]) -> None:
    """Assert every provided posted transaction balances per currency."""
    for txn in txns:
        assert txn.is_posted is True
        entries = list(
            db_session.scalars(
                select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)
            ).all()
        )
        assert len(entries) >= 2
        by_cur: Dict[str, Tuple[Decimal, Decimal]] = {}
        for entry in entries:
            dr, cr = by_cur.get(entry.currency, (Decimal("0.00"), Decimal("0.00")))
            if entry.entry_type == "debit":
                dr += Decimal(entry.amount)
            else:
                cr += Decimal(entry.amount)
            by_cur[entry.currency] = (dr, cr)
        for cur, (dr, cr) in by_cur.items():
            assert dr == cr, f"LedgerTransaction {txn.id} ({cur}) unbalanced: Dr={dr} != Cr={cr}"


def as_utc(dt: datetime) -> datetime:
    """Normalize naive SQLite datetimes or aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def freeze_wave2_clock(monkeypatch, frozen_dt: datetime) -> datetime:
    """Deterministically freeze datetime.now / utcnow across eligibility and domain services."""
    target_utc = as_utc(frozen_dt)

    class _FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return target_utc.replace(tzinfo=None)
            return target_utc.astimezone(tz)

        @classmethod
        def utcnow(cls):
            return target_utc.replace(tzinfo=None)

    for module_path in (
        "backend.app.modules.professionals.eligibility",
        "backend.app.modules.professionals.service",
        "backend.app.modules.bookings.service",
        "backend.app.modules.marketplace.author_service",
        "backend.app.modules.finance.subscription_service",
        "backend.app.modules.finance.service",
    ):
        monkeypatch.setattr(f"{module_path}.datetime", _FrozenDateTime)
    return target_utc


def get_ledger_entry_tuples_for_source(
    db_session: Session,
    source_document_type: str,
    source_document_id: UUID,
) -> List[Tuple[str, str, Decimal]]:
    """Return balanced (account_code, entry_type, Decimal(amount)) tuples for a source document."""
    txns = assert_ledger_balanced_for_source(db_session, source_document_type, source_document_id)
    code_by_id = {
        acc.id: acc.account_code
        for acc in db_session.scalars(select(LedgerAccount)).all()
    }
    tuples: List[Tuple[str, str, Decimal]] = []
    for txn in txns:
        for entry in db_session.scalars(
            select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)
        ).all():
            tuples.append((code_by_id[entry.account_id], entry.entry_type, Decimal(entry.amount)))
    return tuples
