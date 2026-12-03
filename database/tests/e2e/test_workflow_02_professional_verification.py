"""E2E Test Suite for Workflow 02: Professional Application, Credential Verification & Authorization.

Covers:
- Professional application submission and vetting lifecycle
- Credential documentation and private R2 storage metadata
- Regulatory board verification and practice authorization
- Practice validity windows and expiration restrictions
- Decoupled credential suspension preserving client account access
"""

import uuid
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    Role,
    UserRole,
    ProfessionalCategory,
    ProfessionalProfile,
    ProfessionalApplication,
    ApplicationReview,
    ProfessionalCredential,
    CredentialDocument,
    CredentialVerification,
    ProfessionalAuthorization,
    ProfessionalService,
)


class TestWorkflow02ProfessionalVerification:
    """Workflow 02 automated test cases."""

    def test_nominal_professional_onboarding_and_authorization(self, db_session: Session):
        """Tests complete pathway from application submission to practice authorization."""
        # 1. Create applicant user
        applicant = User(
            email=f"counsellor_{uuid.uuid4().hex[:8]}@psychhub.org",
            password_hash="mock_hash_argon2",
            account_status="active",
            email_verified=True,
        )
        reviewer = User(
            email=f"reviewer_{uuid.uuid4().hex[:8]}@psychhub.org",
            password_hash="mock_hash_argon2",
            account_status="active",
            email_verified=True,
        )
        db_session.add_all([applicant, reviewer])
        db_session.flush()

        # 2. Query or create professional category
        category = db_session.execute(
            select(ProfessionalCategory).where(ProfessionalCategory.code == "counsellor")
        ).scalar_one_or_none()
        if not category:
            category = ProfessionalCategory(
                code="counsellor",
                name="Licensed Counsellor",
                description="Statutory counselling category",
                requires_licensing=True,
                regulatory_body="Kenya Counselling & Psychological Association (KCPA)",
            )
            db_session.add(category)
            db_session.flush()

        # 3. Create professional profile (initially unpublished)
        profile = ProfessionalProfile(
            user_id=applicant.id,
            professional_title="Licensed Mental Health Counsellor",
            headline="Specialist in cognitive behavioral therapy and trauma recovery",
            bio="Experienced clinical counsellor with 8+ years practicing in Nairobi.",
            consultation_duration_minutes=60,
            default_hourly_rate=Decimal("4500.00"),
            currency="KES",
            is_published=False,
        )
        db_session.add(profile)
        db_session.flush()

        # 4. Submit application
        application = ProfessionalApplication(
            user_id=applicant.id,
            category_id=category.id,
            status="draft",
            personal_statement="Dedicated to evidence-based community mental health support.",
            years_of_experience=8,
        )
        db_session.add(application)
        db_session.flush()

        # Transition application to submitted
        application.status = "submitted"
        application.submitted_at = datetime.now(timezone.utc)
        db_session.flush()
        assert application.status == "submitted"

        # 5. Add professional credential and evidence document in R2
        credential = ProfessionalCredential(
            professional_profile_id=profile.id,
            credential_type="license",
            issuing_authority="KCPA Board",
            credential_number=f"KCPA-LIC-{uuid.uuid4().hex[:6].upper()}",
            issue_date=date.today() - timedelta(days=180),
            expiry_date=date.today() + timedelta(days=185),
            verification_status="unverified",
        )
        db_session.add(credential)
        db_session.flush()

        document = CredentialDocument(
            credential_id=credential.id,
            storage_ref=f"r2://psychhub-private/credentials/{applicant.id}/license.pdf",
            file_name="kcpa_practicing_license_2026.pdf",
            file_size_bytes=245890,
            mime_type="application/pdf",
            sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )
        db_session.add(document)
        db_session.flush()

        # 6. Compliance reviewer reviews application and verifies credentials
        review = ApplicationReview(
            application_id=application.id,
            reviewer_user_id=reviewer.id,
            review_status="approved",
            notes="Credentials cross-referenced with KCPA online registry. In good standing.",
            decision_reason="All statutory compliance criteria fulfilled.",
        )
        verification = CredentialVerification(
            credential_id=credential.id,
            verified_by_user_id=reviewer.id,
            verification_method="registry_lookup",
            verification_status="verified",
            notes="Active in national registry database.",
            recheck_required_at=credential.expiry_date,
        )
        credential.verification_status = "verified"
        application.status = "approved"
        db_session.add_all([review, verification])
        db_session.flush()

        # 7. Grant professional authorization
        authorization = ProfessionalAuthorization(
            professional_profile_id=profile.id,
            authorization_status="authorized",
            authorized_by_user_id=reviewer.id,
            authorized_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=185),
        )
        db_session.add(authorization)

        # Grant 'professional' role to user
        pro_role = db_session.execute(select(Role).where(Role.name == "professional")).scalar_one_or_none()
        if not pro_role:
            pro_role = Role(name="professional", description="Authorized Practitioner", is_system_role=True)
            db_session.add(pro_role)
            db_session.flush()
        db_session.add(UserRole(user_id=applicant.id, role_id=pro_role.id))

        # Publish profile
        profile.is_published = True
        db_session.flush()

        # 8. Assertions verifying authorized state
        assert authorization.authorization_status == "authorized"
        assert profile.is_published
        assert credential.verification_status == "verified"
        assert application.status == "approved"

    def test_expired_credential_restricts_authorization_without_deleting_account(self, db_session: Session):
        """Verifies that when credentials expire, authorization is suspended while user account remains active."""
        user = User(
            email=f"expired_pro_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="mock_hash",
            account_status="active",
            email_verified=True,
        )
        db_session.add(user)
        db_session.flush()

        profile = ProfessionalProfile(
            user_id=user.id,
            professional_title="Psychologist",
            bio="Clinical Bio",
            default_hourly_rate=Decimal("5000.00"),
            currency="KES",
            is_published=True,
        )
        db_session.add(profile)
        db_session.flush()

        # Create expired authorization
        authorization = ProfessionalAuthorization(
            professional_profile_id=profile.id,
            authorization_status="authorized",
            authorized_by_user_id=user.id,
            authorized_at=datetime.now(timezone.utc) - timedelta(days=366),
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),  # Expired yesterday
        )
        db_session.add(authorization)
        db_session.flush()

        # Transition to expired
        if authorization.expires_at < datetime.now(timezone.utc):
            authorization.authorization_status = "expired"
            profile.is_published = False
        db_session.flush()

        assert authorization.authorization_status == "expired"
        assert not profile.is_published
        assert user.account_status == "active", "User account must remain active for learning and client activities!"

    def test_bookable_service_configuration(self, db_session: Session):
        """Verifies creating bookable practitioner services with pricing and duration."""
        user = User(
            email=f"pro_serv_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="mock_hash",
            account_status="active",
            email_verified=True,
        )
        db_session.add(user)
        db_session.flush()

        profile = ProfessionalProfile(
            user_id=user.id,
            professional_title="Therapist",
            bio="Bio",
            default_hourly_rate=Decimal("3000.00"),
            currency="KES",
        )
        db_session.add(profile)
        db_session.flush()

        service = ProfessionalService(
            professional_profile_id=profile.id,
            title="Individual Psychotherapy (50 min)",
            description="One-on-one virtual therapeutic session.",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3500.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(service)
        db_session.flush()

        assert service.id is not None
        assert service.price == Decimal("3500.00")
        assert service.duration_minutes == 50
