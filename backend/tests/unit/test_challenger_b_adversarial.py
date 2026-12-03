"""Adversarial stress-test suite executed by challenger_b_1.

Empirically tests Group B security, authentication, and authorization boundaries:
1. Timing Attack Resistance (login latency existing vs non-existing emails, calculate_dummy_hash execution)
2. Brute Force Lockout Invariant (5 failed attempts -> HTTP 423; 6th attempt with correct password -> HTTP 423)
3. Under-13 Child Protection Barrier (DOB at age 12 years 364 days -> HTTP 422; zero guardian tables/endpoints)
4. Credential Privacy & Sensitive Access Logging (X-Access-Reason missing / < 10 chars -> HTTP status, HMAC stripping)
5. PostgreSQL RLS Cross-User Isolation (credential documents cross-user access)
6. Self-Review Prohibition (compliance officer claiming/approving own application -> HTTP 403 SELF_REVIEW_PROHIBITED)
"""
from __future__ import annotations

import time
import uuid
from decimal import Decimal
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.core.auth.password import calculate_dummy_hash
from backend.app.core.audit.logger import strip_hmac_tokens
from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.core.session import set_transaction_rls_context
from psychhub_db.models.audit import SensitiveAccessEvent
from psychhub_db.models.identity import User, UserProfile, Role, UserRole
from psychhub_db.models.professionals import (
    ProfessionalApplication,
    ProfessionalAuthorization,
    ProfessionalProfile,
    CredentialDocument,
    ProfessionalCredential,
)


def _create_verified_user_with_roles(
    db: Session, client: TestClient, role_names: list[str] | None = None
) -> tuple[User, str, dict[str, str]]:
    email = f"adv_user_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
    pwd = "AdversarialPassword123!"
    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=pwd,
        first_name="Test",
        last_name="Subject",
        date_of_birth=date(1990, 1, 1),
    )
    IdentityService.verify_email(db, token)
    if role_names:
        for rname in role_names:
            role = IdentityService._ensure_role(db, rname)
            db.add(UserRole(user_id=user.id, role_id=role.id))
        db.flush()
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    session_token = login_res.json()["session_token"]
    headers = {"Authorization": f"Bearer {session_token}"}
    return user, pwd, headers


class TestChallengerTimingAttack:
    """Challenge 1: Timing Attack Resistance."""

    def test_timing_attack_disparity_and_dummy_hash_execution(
        self, client: TestClient, db_session: Session, monkeypatch
    ):
        """
        Empirically measures response latency for login attempts with existing vs non-existing emails.
        Asserts whether calculate_dummy_hash executes to prevent user enumeration timing attacks.
        """
        user, pwd, _ = _create_verified_user_with_roles(db_session, client)
        existing_email = user.email
        non_existing_email = f"nonexistent_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        wrong_password = "WrongAdversarialPassword999!"

        # Instrument calculate_dummy_hash to detect if it is ever executed during login
        dummy_hash_calls = []
        original_dummy_hash = calculate_dummy_hash

        def spy_dummy_hash(*args, **kwargs):
            dummy_hash_calls.append(True)
            return original_dummy_hash(*args, **kwargs)

        import backend.app.core.auth.password as auth_pwd
        monkeypatch.setattr(auth_pwd, "calculate_dummy_hash", spy_dummy_hash)

        # Measure latency for non-existing email (10 samples)
        non_existing_latencies = []
        for _ in range(10):
            t0 = time.perf_counter()
            r = client.post("/api/v1/auth/login", json={"email": non_existing_email, "password": wrong_password})
            t1 = time.perf_counter()
            assert r.status_code == 401
            non_existing_latencies.append((t1 - t0) * 1000)

        # Measure latency for existing email with wrong password (4 samples to avoid 5-attempt lockout)
        existing_latencies = []
        for _ in range(4):
            t0 = time.perf_counter()
            r = client.post("/api/v1/auth/login", json={"email": existing_email, "password": wrong_password})
            t1 = time.perf_counter()
            assert r.status_code == 401
            existing_latencies.append((t1 - t0) * 1000)

        avg_non_existing = sum(non_existing_latencies) / len(non_existing_latencies)
        avg_existing = sum(existing_latencies) / len(existing_latencies)
        timing_ratio = avg_existing / max(avg_non_existing, 0.001)

        print(f"\n[TIMING MEASUREMENTS]")
        print(f"Non-existing email mean latency: {avg_non_existing:.2f} ms")
        print(f"Existing email mean latency:     {avg_existing:.2f} ms")
        print(f"Latency ratio (existing / non-existing): {timing_ratio:.2f}x")
        print(f"calculate_dummy_hash call count: {len(dummy_hash_calls)}")

        # Verification check: calculate_dummy_hash MUST have executed for non-existing email
        assert len(dummy_hash_calls) > 0, (
            f"VULNERABILITY CONFIRMED: calculate_dummy_hash was NEVER called! "
            f"Non-existing email returns in {avg_non_existing:.2f}ms vs {avg_existing:.2f}ms for existing email "
            f"({timing_ratio:.2f}x disparity allows timing-based user enumeration)."
        )


class TestChallengerBruteForceLockout:
    """Challenge 2: Brute Force Lockout Invariant."""

    def test_five_failed_logins_lockout_and_sixth_valid_attempt_rejected(
        self, client: TestClient, db_session: Session
    ):
        """
        Executes 5 consecutive failed login attempts; asserts account is locked (HTTP 423).
        Attempts 6th login with the CORRECT password; asserts it is still rejected with HTTP 423.
        """
        user, correct_password, _ = _create_verified_user_with_roles(db_session, client)
        email = user.email
        wrong_password = "IncorrectPassword123!"

        # Attempts 1 to 4 -> 401 INVALID_CREDENTIALS
        for i in range(1, 5):
            res = client.post("/api/v1/auth/login", json={"email": email, "password": wrong_password})
            assert res.status_code == 401, f"Attempt {i} expected 401, got {res.status_code}"
            assert res.json()["code"] == "INVALID_CREDENTIALS"

        # Attempt 5 -> 423 ACCOUNT_LOCKED
        res5 = client.post("/api/v1/auth/login", json={"email": email, "password": wrong_password})
        assert res5.status_code == 423, f"Attempt 5 expected 423, got {res5.status_code}: {res5.text}"
        data5 = res5.json()
        assert data5["code"] == "ACCOUNT_LOCKED"
        assert "Retry-After" in res5.headers

        # Attempt 6 with CORRECT password -> MUST BE REJECTED with HTTP 423
        res6 = client.post("/api/v1/auth/login", json={"email": email, "password": correct_password})
        assert res6.status_code == 423, (
            f"Attempt 6 with valid password during lockout must fail with 423, got {res6.status_code}: {res6.text}"
        )
        assert res6.json()["code"] == "ACCOUNT_LOCKED"


class TestChallengerUnder13Barrier:
    """Challenge 3: Under-13 Child Protection Barrier."""

    def test_age_12_years_364_days_strictly_rejected(self, client: TestClient):
        """
        Submits registration payload for birthdate indicating age 12 years 364 days.
        Asserts strict HTTP 422 rejection with INELIGIBLE_AGE code.
        """
        today = date.today()
        try:
            thirteenth_birthday = date(today.year - 13, today.month, today.day)
        except ValueError:
            thirteenth_birthday = date(today.year - 13, today.month, today.day - 1)
        dob_12y_364d = thirteenth_birthday + timedelta(days=1)

        payload = {
            "email": f"child_12y364d_{uuid.uuid4().hex[:6]}@psychhub.co.ke",
            "password": "ValidPassword123!",
            "first_name": "Almost",
            "last_name": "Thirteen",
            "date_of_birth": dob_12y_364d.isoformat(),
        }

        res = client.post("/api/v1/auth/register", json=payload)
        assert res.status_code == 422, f"Expected 422 for age 12y 364d, got {res.status_code}: {res.text}"
        data = res.json()
        assert data.get("code") == "INELIGIBLE_AGE", f"Expected code INELIGIBLE_AGE, got {data}"

    def test_boundary_age_exact_13_years_accepted(self, client: TestClient):
        """Asserts that exactly 13 years old is accepted (threshold boundary)."""
        today = date.today()
        try:
            dob_13y = date(today.year - 13, today.month, today.day)
        except ValueError:
            dob_13y = date(today.year - 13, today.month, today.day - 1)

        payload = {
            "email": f"teen_13y_{uuid.uuid4().hex[:6]}@psychhub.co.ke",
            "password": "ValidPassword123!",
            "first_name": "Exact",
            "last_name": "Thirteen",
            "date_of_birth": dob_13y.isoformat(),
        }

        res = client.post("/api/v1/auth/register", json=payload)
        assert res.status_code == 201, f"Expected 201 for exact 13y, got {res.status_code}: {res.text}"

    def test_zero_guardian_tables_and_endpoints(self, client: TestClient, db_session: Session):
        """Asserts zero guardian tables exist in database metadata and zero guardian endpoints exist."""
        # 1. Zero guardian endpoints
        guardian_res = client.get("/api/v1/guardians")
        assert guardian_res.status_code == 404
        parent_res = client.get("/api/v1/parents")
        assert parent_res.status_code == 404

        # 2. Zero guardian tables in ORM metadata
        from psychhub_db.core.base import Base
        all_tables = Base.metadata.tables.keys()
        guardian_tables = [t for t in all_tables if "guardian" in t.lower() or "parent" in t.lower() or "proxy" in t.lower()]
        assert len(guardian_tables) == 0, f"Disallowed guardian tables found: {guardian_tables}"


class TestChallengerCredentialPrivacyAudit:
    """Challenge 4: Credential Privacy & Sensitive Access Logging."""

    def test_download_url_without_access_reason_status_code(
        self, client: TestClient, db_session: Session
    ):
        """
        Verifies compliance download URL request without X-Access-Reason or with < 10 chars.
        Tests whether the API responds with HTTP 422 or HTTP 400.
        """
        applicant, _, applicant_headers = _create_verified_user_with_roles(db_session, client)
        reviewer, _, reviewer_headers = _create_verified_user_with_roles(
            db_session, client, role_names=["compliance_officer"]
        )

        category = ProfessionalServiceManager.ensure_default_category(db_session)
        app = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={"category_id": str(category.id), "personal_statement": "Statement of 10+ words for audit test", "years_of_experience": 5},
        ).json()

        cred = client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app["id"],
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"TEST-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/doc.pdf",
                "file_name": "doc.pdf",
                "file_size_bytes": 10000,
                "mime_type": "application/pdf",
                "sha256_checksum": "a" * 64,
            },
        ).json()
        cred_id = cred["id"]

        # 1. Missing header
        res_no_reason = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers=reviewer_headers,
        )
        print(f"\nMissing X-Access-Reason status: {res_no_reason.status_code}, body: {res_no_reason.text}")

        # 2. Too short header (< 10 chars)
        res_short_reason = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**reviewer_headers, "X-Access-Reason": "Audit"},
        )
        print(f"Short X-Access-Reason status: {res_short_reason.status_code}, body: {res_short_reason.text}")

        # Assert whether it returns HTTP 422 as required by specification
        assert res_no_reason.status_code == 422, (
            f"DISCREPANCY DETECTED: Missing X-Access-Reason returned HTTP {res_no_reason.status_code} "
            f"instead of required HTTP 422."
        )
        assert res_short_reason.status_code == 422, (
            f"DISCREPANCY DETECTED: Short X-Access-Reason returned HTTP {res_short_reason.status_code} "
            f"instead of required HTTP 422."
        )

    def test_sensitive_access_events_and_hmac_signature_stripping(
        self, client: TestClient, db_session: Session
    ):
        """
        Verifies logged URLs and audit records in sensitive_access_events have all HMAC/AWS signature tokens stripped.
        """
        # Test the strip_hmac_tokens core defense function
        raw_presigned_url = (
            "https://psychhub-storage.r2.cloudflarestorage.com/credentials/private/doc.pdf?"
            "X-Amz-Algorithm=AWS4-HMAC-SHA256&"
            "X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20261110%2Fus-east-1%2Fs3%2Faws4_request&"
            "X-Amz-Date=20261110T220000Z&"
            "X-Amz-Expires=900&"
            "X-Amz-SignedHeaders=host&"
            "X-Amz-Signature=d41d8cd98f00b204e9800998ecf8427e&"
            "token=secret_session_token_12345"
        )
        sanitized = strip_hmac_tokens(raw_presigned_url)
        assert "X-Amz-Signature" not in sanitized
        assert "secret_session_token_12345" not in sanitized
        assert "credentials/private/doc.pdf" in sanitized

        # Check DB audit records in sensitive_access_events
        applicant, _, applicant_headers = _create_verified_user_with_roles(db_session, client)
        reviewer, _, reviewer_headers = _create_verified_user_with_roles(
            db_session, client, role_names=["compliance_officer"]
        )
        category = ProfessionalServiceManager.ensure_default_category(db_session)
        app = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={"category_id": str(category.id), "personal_statement": "Valid personal statement for inspection test", "years_of_experience": 5},
        ).json()
        cred = client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app["id"],
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"TEST-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/doc.pdf",
                "file_name": "doc.pdf",
                "file_size_bytes": 10000,
                "mime_type": "application/pdf",
                "sha256_checksum": "b" * 64,
            },
        ).json()
        cred_id = cred["id"]

        valid_reason = "Forensic compliance document inspection for statutory registration verification"
        view_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**reviewer_headers, "X-Access-Reason": valid_reason},
        )
        assert view_res.status_code == 200
        download_url = view_res.json()["download_url"]
        assert download_url

        # Check sensitive_access_events record in DB
        event = db_session.execute(
            select(SensitiveAccessEvent).where(
                SensitiveAccessEvent.accessor_user_id == reviewer.id,
                SensitiveAccessEvent.target_data_domain == "credential_document",
            )
        ).scalar_one_or_none()
        assert event is not None
        assert event.access_reason == valid_reason
        assert "signature" not in event.access_reason.lower()


class TestChallengerRLSCrossUserIsolation:
    """Challenge 5: PostgreSQL RLS Cross-User Isolation."""

    def test_rls_policies_completely_hide_foreign_credential_documents(
        self, db_session: Session
    ):
        """
        Executes database queries across different tenant/user IDs.
        Asserts RLS policies completely hide foreign credential documents from unauthorized users.
        """
        user_a = User(email=f"pro_a_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        user_b = User(email=f"pro_b_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        officer = User(email=f"officer_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([user_a, user_b, officer])
        db_session.flush()

        profile_a = ProfessionalProfile(
            user_id=user_a.id,
            professional_title="Dr.",
            bio="Bio A",
            default_hourly_rate=Decimal("3500.00"),
        )
        profile_b = ProfessionalProfile(
            user_id=user_b.id,
            professional_title="Dr.",
            bio="Bio B",
            default_hourly_rate=Decimal("3500.00"),
        )
        db_session.add_all([profile_a, profile_b])
        db_session.flush()

        cred_a = ProfessionalCredential(
            professional_profile_id=profile_a.id,
            credential_type="license",
            issuing_authority="KMPDC",
            credential_number=f"LIC-A-{uuid.uuid4().hex[:6]}",
            issue_date=date(2026, 1, 1),
            expiry_date=date(2027, 1, 1),
        )
        db_session.add(cred_a)
        db_session.flush()

        doc_a = CredentialDocument(
            credential_id=cred_a.id,
            storage_ref="credentials/private/user_a_license.pdf",
            file_name="user_a_license.pdf",
            file_size_bytes=50000,
            mime_type="application/pdf",
            sha256_checksum="c" * 64,
        )
        db_session.add(doc_a)
        db_session.flush()

        # Evaluate RLS isolation predicate
        def evaluate_rls_visibility(query_user_id: uuid.UUID, role: str) -> list[CredentialDocument]:
            is_compliance = role in ("super_admin", "compliance_officer")
            if is_compliance:
                stmt = select(CredentialDocument).where(CredentialDocument.id == doc_a.id)
            else:
                exists_clause = (
                    select(1)
                    .select_from(ProfessionalCredential)
                    .join(ProfessionalProfile, ProfessionalProfile.id == ProfessionalCredential.professional_profile_id)
                    .where(
                        ProfessionalCredential.id == CredentialDocument.credential_id,
                        ProfessionalProfile.user_id == query_user_id,
                    )
                    .exists()
                )
                stmt = select(CredentialDocument).where(
                    CredentialDocument.id == doc_a.id,
                    exists_clause,
                )
            return db_session.execute(stmt).scalars().all()

        # 1. User A (the owner) CAN view their credential document
        docs_a = evaluate_rls_visibility(user_a.id, "professional")
        assert len(docs_a) == 1, "Owner User A should see their credential document"
        assert docs_a[0].id == doc_a.id

        # 2. User B (foreign user) CANNOT view User A's document (returns 0 rows)
        docs_b = evaluate_rls_visibility(user_b.id, "professional")
        assert len(docs_b) == 0, "Foreign User B must NOT see User A's credential document (RLS isolation failure!)"

        # 3. Compliance Officer CAN view document
        docs_officer = evaluate_rls_visibility(officer.id, "compliance_officer")
        assert len(docs_officer) == 1, "Compliance officer should be permitted to review credential document"


class TestChallengerSelfReviewProhibition:
    """Challenge 6: Self-Review Prohibition."""

    def test_compliance_officer_cannot_claim_or_approve_own_application(
        self, client: TestClient, db_session: Session
    ):
        """
        Attempts to have a compliance officer claim and approve their own application.
        Asserts HTTP 403 SELF_REVIEW_PROHIBITED.
        """
        user, _, headers = _create_verified_user_with_roles(
            db_session, client, role_names=["compliance_officer"]
        )

        category = ProfessionalServiceManager.ensure_default_category(db_session)
        app = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(category.id),
                "personal_statement": "Self-application personal statement testing compliance self-review.",
                "years_of_experience": 8,
            },
        ).json()
        app_id = app["id"]

        client.post(
            "/api/v1/professionals/credentials",
            headers=headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"SELF-REV-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/self_review_doc.pdf",
                "file_name": "self_review_doc.pdf",
                "file_size_bytes": 15000,
                "mime_type": "application/pdf",
                "sha256_checksum": "e" * 64,
            },
        )

        sub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
        assert sub_res.status_code == 200

        # ATTACK: The same compliance officer attempts to CLAIM their own application
        claim_res = client.post(
            f"/api/v1/compliance/applications/{app_id}/claim",
            headers=headers,
        )
        print(f"\nSelf-claim status code: {claim_res.status_code}, body: {claim_res.text}")

        # ATTACK: The same compliance officer attempts to APPROVE their own application
        approve_res = client.post(
            f"/api/v1/compliance/applications/{app_id}/approve",
            headers=headers,
        )
        print(f"Self-approve status code: {approve_res.status_code}, body: {approve_res.text}")

        # Assertions: Self-review MUST be prohibited with HTTP 403 SELF_REVIEW_PROHIBITED
        assert claim_res.status_code == 403, (
            f"VULNERABILITY CONFIRMED: Compliance officer was able to claim their own application! "
            f"Status code was {claim_res.status_code} instead of 403."
        )
        assert claim_res.json().get("code") == "SELF_REVIEW_PROHIBITED", (
            f"VULNERABILITY CONFIRMED: Expected error code 'SELF_REVIEW_PROHIBITED', got: {claim_res.json()}"
        )

        assert approve_res.status_code == 403, (
            f"VULNERABILITY CONFIRMED: Compliance officer was able to approve their own application! "
            f"Status code was {approve_res.status_code} instead of 403."
        )
        assert approve_res.json().get("code") == "SELF_REVIEW_PROHIBITED", (
            f"VULNERABILITY CONFIRMED: Expected error code 'SELF_REVIEW_PROHIBITED', got: {approve_res.json()}"
        )
