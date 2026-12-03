"""Professional Management Domain Services (B03, B04, B05, B06)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.audit.logger import strip_hmac_tokens
from backend.app.core.contracts.audit import log_audit_event, log_sensitive_access_event
from backend.app.core.contracts.storage import (
    PresignedDownloadRequest,
    PresignedUploadRequest,
    StorageClassificationEnum,
    StorageProviderProtocol,
)
from backend.app.core.exceptions import (
    DomainException,
    PermissionDeniedError,
    ResourceNotFoundError,
    SensitiveAccessDeniedError,
)
from backend.app.modules.professionals.eligibility import (
    active_subscription_exists_clause,
    get_eligible_subscription,
    require_active_therapist_subscription,
    require_eligible_therapist,
)
from psychhub_db.models.identity import Role, User, UserProfile, UserRole
from psychhub_db.models.professionals import (
    ApplicationReview,
    CredentialDocument,
    CredentialVerification,
    ProfessionalApplication,
    ProfessionalAuthorization,
    ProfessionalCategory,
    ProfessionalCredential,
    ProfessionalProfile,
    ProfessionalService,
)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class ProfessionalServiceManager:
    """Implements application lifecycle, credential verification, profile publication, and service catalogue."""

    @classmethod
    def get_or_create_profile(cls, db: Session, user_id: UUID) -> ProfessionalProfile:
        """Retrieves or creates the 1:1 professional profile for a user."""
        stmt = select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id)
        profile = db.execute(stmt).scalar_one_or_none()
        if not profile:
            user = db.get(User, user_id)
            user_prof = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
            first_name = user_prof.first_name if user_prof else "Practitioner"
            last_name = user_prof.last_name if user_prof else "User"

            profile = ProfessionalProfile(
                user_id=user_id,
                professional_title=f"Dr. {first_name} {last_name}",
                headline="Mental Health Professional",
                bio="Clinical practitioner bio pending.",
                consultation_duration_minutes=50,
                default_hourly_rate=Decimal("5000.00"),
                currency="KES",
                is_published=False,
            )
            db.add(profile)
            db.flush()
        return profile

    @classmethod
    def ensure_default_category(cls, db: Session) -> ProfessionalCategory:
        """Ensures at least one default category exists for testing and onboarding."""
        stmt = select(ProfessionalCategory).where(ProfessionalCategory.code == "clinical_psychologist")
        cat = db.execute(stmt).scalar_one_or_none()
        if not cat:
            cat = ProfessionalCategory(
                code="clinical_psychologist",
                name="Clinical Psychologist",
                description="Licensed mental health diagnosis and psychotherapy specialist.",
                requires_licensing=True,
                is_active=True,
            )
            db.add(cat)
            db.flush()
        return cat

    # =========================================================================
    # B03: APPLICATION & CREDENTIAL EVIDENCE LIFECYCLE
    # =========================================================================

    @classmethod
    def create_or_update_application(
        cls,
        db: Session,
        user_id: UUID,
        category_id: UUID,
        personal_statement: Optional[str] = None,
        years_of_experience: int = 0,
    ) -> ProfessionalApplication:
        """Initializes or updates draft professional onboarding application."""
        stmt = (
            select(ProfessionalApplication)
            .where(
                ProfessionalApplication.user_id == user_id,
                ProfessionalApplication.status.in_(["submitted", "under_review"]),
            )
        )
        active_app = db.execute(stmt).scalar_one_or_none()
        if active_app:
            raise DomainException(
                status_code=409,
                code="ACTIVE_APPLICATION_EXISTS",
                message="User already has an application under review.",
            )

        # Check for existing draft or information_requested application
        draft_stmt = (
            select(ProfessionalApplication)
            .where(
                ProfessionalApplication.user_id == user_id,
                ProfessionalApplication.status.in_(["draft", "information_requested", "changes_requested"]),
            )
        )
        app = db.execute(draft_stmt).scalar_one_or_none()

        if app:
            app.category_id = category_id
            if personal_statement:
                app.personal_statement = personal_statement
            app.years_of_experience = years_of_experience
        else:
            app = ProfessionalApplication(
                user_id=user_id,
                category_id=category_id,
                status="draft",
                personal_statement=personal_statement,
                years_of_experience=years_of_experience,
            )
            db.add(app)

        db.flush()
        return app

    @classmethod
    async def generate_credential_upload_url(
        cls,
        storage: StorageProviderProtocol,
        user_id: UUID,
        file_name: str,
        content_type: str,
        file_size_bytes: int,
        sha256_checksum: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generates 15-minute presigned PUT URL for direct storage binary upload."""
        if file_size_bytes > 20_971_520:
            raise DomainException(
                status_code=422,
                code="FILE_TOO_LARGE",
                message="Credential document exceeds maximum 20MB limit.",
            )
        if content_type not in ("application/pdf", "image/png", "image/jpeg"):
            raise DomainException(
                status_code=422,
                code="INVALID_MIME_TYPE",
                message="Allowed document types are PDF, PNG, and JPEG.",
            )

        checksum = (sha256_checksum or ("0" * 64)).strip().lower()
        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name=file_name,
            content_type=content_type,
            file_size_bytes=file_size_bytes,
            sha256_checksum=checksum,
            owner_user_id=user_id,
        )
        res = await storage.generate_presigned_upload(req)
        return {
            "upload_url": res.upload_url,
            "storage_ref": res.storage_ref,
            "expires_in_seconds": 900,
            "required_headers": res.required_headers,
        }

    @classmethod
    async def generate_avatar_upload_url(
        cls,
        storage: StorageProviderProtocol,
        user_id: UUID,
        file_name: str,
        mime_type: str,
        file_size_bytes: int,
        sha256_checksum: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generates 15-minute presigned PUT URL for practitioner avatar upload via configured StorageProviderProtocol.
        Validates image MIME type (image/jpeg, image/png, image/webp) and size <= 5MB.
        """
        if file_size_bytes > 5_242_880 or file_size_bytes <= 0:
            raise DomainException(
                status_code=422,
                code="FILE_TOO_LARGE",
                message="Avatar image exceeds maximum 5MB limit (5,242,880 bytes).",
            )
        allowed_mimes = ("image/jpeg", "image/png", "image/webp")
        if mime_type.lower() not in allowed_mimes:
            raise DomainException(
                status_code=422,
                code="INVALID_MIME_TYPE",
                message=f"Allowed avatar image types are image/jpeg, image/png, and image/webp. Received '{mime_type}'.",
            )

        checksum = (sha256_checksum or ("0" * 64)).strip().lower()
        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.PUBLIC_RESOURCE,
            file_name=file_name,
            content_type=mime_type.lower(),
            file_size_bytes=file_size_bytes,
            sha256_checksum=checksum,
            owner_user_id=user_id,
        )
        res = await storage.generate_presigned_upload(req)

        return {
            "upload_url": res.upload_url,
            "storage_ref": res.storage_ref,
            "expires_in_seconds": 900,
            "required_headers": res.required_headers,
        }

    @classmethod
    def register_credential(
        cls,
        db: Session,
        user_id: UUID,
        credential_type: str,
        issuing_authority: str,
        credential_number: str,
        issue_date: date,
        expiry_date: date,
        storage_ref: str,
        file_name: str,
        file_size_bytes: int,
        mime_type: str,
        sha256_checksum: str,
    ) -> Tuple[ProfessionalCredential, CredentialDocument]:
        """Registers verified credential metadata and document object reference."""
        profile = cls.get_or_create_profile(db, user_id)

        credential = ProfessionalCredential(
            professional_profile_id=profile.id,
            credential_type=credential_type,
            issuing_authority=issuing_authority,
            credential_number=credential_number,
            issue_date=issue_date,
            expiry_date=expiry_date,
            verification_status="pending",
        )
        db.add(credential)
        db.flush()

        doc = CredentialDocument(
            credential_id=credential.id,
            storage_ref=storage_ref,
            file_name=file_name,
            file_size_bytes=file_size_bytes,
            mime_type=mime_type,
            sha256_checksum=sha256_checksum,
        )
        db.add(doc)
        db.flush()
        return credential, doc

    @classmethod
    def submit_application(cls, db: Session, application_id: UUID, user_id: UUID) -> ProfessionalApplication:
        """Formally submits application for compliance vetting; locks draft editing."""
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))
        if app.user_id != user_id:
            raise PermissionDeniedError("Cannot submit application owned by another user.")
        if app.status not in ("draft", "information_requested", "changes_requested"):
            raise DomainException(
                status_code=409,
                code="INVALID_STATE_TRANSITION",
                message=f"Application cannot be submitted from status '{app.status}'.",
            )

        # Enforce at least 1 credential document
        profile = cls.get_or_create_profile(db, user_id)
        cred_stmt = (
            select(func.count(ProfessionalCredential.id))
            .where(ProfessionalCredential.professional_profile_id == profile.id)
        )
        count = db.execute(cred_stmt).scalar() or 0
        if count == 0:
            raise DomainException(
                status_code=422,
                code="MISSING_MANDATORY_CREDENTIALS",
                message="At least one statutory practicing license or certificate must be uploaded prior to submission.",
            )

        app.status = "submitted"
        app.submitted_at = datetime.now(timezone.utc)
        db.flush()
        return app

    @classmethod
    def withdraw_application(
        cls,
        db: Session,
        application_id: UUID,
        user_id: UUID,
        actor_role: str = "client",
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> ProfessionalApplication:
        """
        Voluntarily withdraws a professional onboarding application (F16).
        Allowed from ('draft', 'submitted', 'under_review', 'resubmission_requested', 'changes_requested', 'information_requested').
        If already approved or rejected, raises HTTP 400.
        """
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))

        if app.user_id != user_id:
            raise PermissionDeniedError("Cannot withdraw application owned by another user.")

        allowed_statuses = (
            "draft",
            "submitted",
            "under_review",
            "resubmission_requested",
            "changes_requested",
            "information_requested",
        )
        if app.status not in allowed_statuses:
            raise DomainException(
                status_code=400,
                code="INVALID_APPLICATION_STATUS",
                message=f"Application in status '{app.status}' cannot be withdrawn. Only applications under review or draft can be voluntarily withdrawn.",
            )

        prev_status = app.status
        app.status = "withdrawn"
        app.updated_at = datetime.now(timezone.utc)

        log_audit_event(
            db=db,
            event_type="application.withdrawn",
            actor_user_id=user_id,
            actor_role=actor_role,
            action="withdraw_application",
            resource_type="professional_applications",
            resource_id=str(app.id),
            outcome="success",
            ip_address=ip_address,
            user_agent=user_agent,
            metadata_json={"previous_status": prev_status},
        )

        db.flush()
        return app

    @classmethod
    async def view_credential_document(
        cls,
        db: Session,
        storage: StorageProviderProtocol,
        credential_id: UUID,
        reviewer_user_id: UUID,
        reviewer_role: str,
        access_reason: str,
        ip_address: str = "127.0.0.1",
    ) -> Dict[str, Any]:
        """
        Generates 15-minute presigned GET URL for credential inspection.
        Mandatory justification >= 10 chars logged into sensitive_access_events.
        """
        if not access_reason or len(access_reason.strip()) < 10:
            raise SensitiveAccessDeniedError(
                "Sensitive credential document access requires a valid justification of at least 10 characters."
            )

        stmt = select(CredentialDocument).where(CredentialDocument.credential_id == credential_id)
        doc = db.execute(stmt).scalar_one_or_none()
        if not doc:
            raise ResourceNotFoundError("CredentialDocument", str(credential_id))

        # Synchronously write immutable sensitive access log
        log_sensitive_access_event(
            db=db,
            accessor_user_id=reviewer_user_id,
            accessor_role=reviewer_role,
            target_data_domain="credential_document",
            target_record_id=doc.id,
            access_reason=access_reason.strip(),
            ip_address=ip_address,
            action_type="read",
        )
        db.flush()

        # Generate download URL
        req = PresignedDownloadRequest(
            storage_ref=doc.storage_ref,
            requester_user_id=reviewer_user_id,
            purpose_reason=access_reason,
        )
        res = await storage.generate_presigned_download(req)
        return {
            "download_url": res.download_url,
            "expires_in_seconds": 900,
            "file_name": doc.file_name,
            "mime_type": doc.mime_type,
        }

    # =========================================================================
    # B04: VERIFICATION & DECOUPLED AUTHORIZATION
    # =========================================================================

    @classmethod
    def claim_application(
        cls,
        db: Session,
        application_id: UUID,
        reviewer_user_id: UUID,
        notes: str = "Claimed for compliance vetting",
    ) -> ProfessionalApplication:
        """Compliance officer claims an application from review queue."""
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))
        if app.user_id == reviewer_user_id:
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot claim or review their own professional application.",
            )
        if app.status not in ("submitted", "under_review"):
            raise DomainException(
                status_code=409,
                code="INVALID_STATE_TRANSITION",
                message=f"Application cannot be claimed from status '{app.status}'.",
            )

        app.status = "under_review"

        review = ApplicationReview(
            application_id=app.id,
            reviewer_user_id=reviewer_user_id,
            review_status="under_review",
            notes=notes,
            reviewed_at=datetime.now(timezone.utc),
        )
        db.add(review)
        db.flush()
        return app

    @classmethod
    def approve_application(
        cls,
        db: Session,
        application_id: UUID,
        reviewer_user_id: UUID,
        notes: str = "Credentials verified and approved.",
    ) -> Tuple[ProfessionalApplication, ProfessionalAuthorization]:
        """
        Approves application, grants 1-year ProfessionalAuthorization(status='authorized'),
        and assigns 'professional' role to user in user_roles.
        """
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))
        if app.user_id == reviewer_user_id:
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot approve their own professional application.",
            )

        app.status = "approved"

        # Record review decision
        review = ApplicationReview(
            application_id=app.id,
            reviewer_user_id=reviewer_user_id,
            review_status="approved",
            notes=notes,
            decision_reason="All statutory licenses and certificates verified via primary-source workflow.",
            reviewed_at=datetime.now(timezone.utc),
        )
        db.add(review)

        profile = cls.get_or_create_profile(db, app.user_id)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=365)

        # Create or update ProfessionalAuthorization
        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        if auth:
            auth.authorization_status = "authorized"
            auth.authorized_by_user_id = reviewer_user_id
            auth.authorized_at = now
            auth.expires_at = expires_at
        else:
            auth = ProfessionalAuthorization(
                professional_profile_id=profile.id,
                authorization_status="authorized",
                authorized_by_user_id=reviewer_user_id,
                authorized_at=now,
                expires_at=expires_at,
            )
            db.add(auth)

        # Mark all pending credentials as verified
        cred_stmt = select(ProfessionalCredential).where(
            ProfessionalCredential.professional_profile_id == profile.id
        )
        credentials = db.execute(cred_stmt).scalars().all()
        for c in credentials:
            c.verification_status = "verified"

        # Assign 'professional' role to user in user_roles
        prof_role = cls._ensure_role(db, "professional")
        ur_stmt = select(UserRole).where(
            UserRole.user_id == app.user_id,
            UserRole.role_id == prof_role.id,
        )
        existing_ur = db.execute(ur_stmt).scalar_one_or_none()
        if not existing_ur:
            new_ur = UserRole(user_id=app.user_id, role_id=prof_role.id)
            db.add(new_ur)

        db.flush()
        return app, auth

    @classmethod
    def reject_application(
        cls,
        db: Session,
        application_id: UUID,
        reviewer_user_id: UUID,
        notes: str,
        reason: str,
    ) -> ProfessionalApplication:
        """Rejects professional application."""
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))
        if app.user_id == reviewer_user_id:
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot reject their own professional application.",
            )

        app.status = "rejected"
        review = ApplicationReview(
            application_id=app.id,
            reviewer_user_id=reviewer_user_id,
            review_status="rejected",
            notes=notes,
            decision_reason=reason,
            reviewed_at=datetime.now(timezone.utc),
        )
        db.add(review)
        db.flush()
        return app

    @classmethod
    def request_information_application(
        cls,
        db: Session,
        application_id: UUID,
        reviewer_user_id: UUID,
        notes: str,
    ) -> ProfessionalApplication:
        """Requests additional information or clarifications from applicant."""
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))

        app.status = "information_requested"
        review = ApplicationReview(
            application_id=app.id,
            reviewer_user_id=reviewer_user_id,
            review_status="information_requested",
            notes=notes,
            decision_reason="Additional documentation or clarification requested.",
            reviewed_at=datetime.now(timezone.utc),
        )
        db.add(review)
        db.flush()
        return app

    @classmethod
    def suspend_authorization(
        cls,
        db: Session,
        profile_id: UUID,
        reviewer_user_id: UUID,
        reason: str,
    ) -> ProfessionalAuthorization:
        """
        Suspends practitioner's clinical authorization.
        INVARIANT: Does NOT deactivate users.account_status! Ordinary user access remains intact.
        """
        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile_id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        if not auth:
            raise ResourceNotFoundError("ProfessionalAuthorization", str(profile_id))

        auth.authorization_status = "suspended"

        # Also unpublish directory profile
        profile = db.get(ProfessionalProfile, profile_id)
        if profile:
            profile.is_published = False

        db.flush()
        return auth

    @classmethod
    def revoke_authorization(
        cls,
        db: Session,
        profile_id: UUID,
        reviewer_user_id: UUID,
        reason: str,
    ) -> ProfessionalAuthorization:
        """
        Revokes practitioner's clinical authorization.
        INVARIANT: Does NOT deactivate users.account_status!
        """
        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile_id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        if not auth:
            raise ResourceNotFoundError("ProfessionalAuthorization", str(profile_id))

        auth.authorization_status = "revoked"

        profile = db.get(ProfessionalProfile, profile_id)
        if profile:
            profile.is_published = False

        db.flush()
        return auth

    # =========================================================================
    # B05: PROFESSIONAL PROFILES & DIRECTORY DISCOVERY (3-FACTOR CONJUNCTION)
    # =========================================================================

    @classmethod
    def publish_profile(cls, db: Session, user_id: UUID) -> ProfessionalProfile:
        """
        Toggles profile publication.
        Enforces 4-Factor Visibility Conjunction:
        (user.account_status == 'active' AND authorization_status == 'authorized' AND expires_at > now() AND active_services >= 1 AND active subscription)
        """
        profile = cls.get_or_create_profile(db, user_id)

        user = db.get(User, profile.user_id)
        if not user or user.account_status != "active":
            raise DomainException(
                status_code=403,
                code="ACCOUNT_NOT_ACTIVE",
                message="Practitioner account must be active.",
            )

        # Check 1 & 2: Active authorization and non-expired
        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        now = datetime.now(timezone.utc)

        if not auth or auth.authorization_status != "authorized" or auth.expires_at is None or _ensure_utc(auth.expires_at) <= now:
            raise DomainException(
                status_code=403,
                code="AUTHORIZATION_REQUIRED",
                message="Profile cannot be published without active clinical authorization.",
            )

        # Check 3: At least 1 active service
        svc_stmt = (
            select(func.count(ProfessionalService.id))
            .where(
                ProfessionalService.professional_profile_id == profile.id,
                ProfessionalService.is_active.is_(True),
            )
        )
        active_services_count = db.execute(svc_stmt).scalar() or 0
        if active_services_count < 1:
            raise DomainException(
                status_code=422,
                code="NO_ACTIVE_SERVICES",
                message="At least one active service must be defined prior to publishing.",
            )

        # Check 4: Active, unexpired annual therapist subscription (Wave 2 Batch B)
        require_active_therapist_subscription(
            db,
            profile.id,
            now=now,
            for_share=True,
            action_description="publish your practitioner profile",
        )

        profile.is_published = True
        db.flush()
        return profile

    @classmethod
    def unpublish_profile(cls, db: Session, user_id: UUID) -> ProfessionalProfile:
        """Unpublishes profile from public directory."""
        profile = cls.get_or_create_profile(db, user_id)
        profile.is_published = False
        db.flush()
        return profile

    @classmethod
    def search_public_professionals(
        cls,
        db: Session,
        query: Optional[str] = None,
        category: Optional[str] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
        currency: str = "KES",
        page: int = 1,
        limit: int = 20,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Searches the public directory.
        Strictly enforces the 3-Factor Visibility Conjunction:
        - authorization_status == 'authorized'
        - expires_at > now()
        - is_published == True
        - active_services >= 1
        Zero internal credentials or client data exposed.
        """
        now = datetime.now(timezone.utc)

        # Subquery for active services count
        active_svc_subquery = (
            select(
                ProfessionalService.professional_profile_id,
                func.count(ProfessionalService.id).label("svc_count"),
            )
            .where(ProfessionalService.is_active.is_(True))
            .group_by(ProfessionalService.professional_profile_id)
            .subquery()
        )

        # Subquery for approved category per user
        approved_cat_subquery = (
            select(
                ProfessionalApplication.user_id,
                ProfessionalCategory.code.label("category_code"),
                ProfessionalCategory.name.label("category_name"),
            )
            .join(
                ProfessionalCategory,
                ProfessionalCategory.id == ProfessionalApplication.category_id,
            )
            .where(ProfessionalApplication.status == "approved")
            .distinct(ProfessionalApplication.user_id)
            .subquery()
        )

        base_query = (
            select(
                ProfessionalProfile,
                active_svc_subquery.c.svc_count,
                approved_cat_subquery.c.category_name,
            )
            .join(User, User.id == ProfessionalProfile.user_id)
            .join(
                ProfessionalAuthorization,
                ProfessionalAuthorization.professional_profile_id == ProfessionalProfile.id,
            )
            .join(
                active_svc_subquery,
                active_svc_subquery.c.professional_profile_id == ProfessionalProfile.id,
            )
            .outerjoin(
                approved_cat_subquery,
                approved_cat_subquery.c.user_id == ProfessionalProfile.user_id,
            )
            .where(
                User.account_status == "active",
                ProfessionalProfile.is_published.is_(True),
                ProfessionalAuthorization.authorization_status == "authorized",
                ProfessionalAuthorization.expires_at > now,
                active_svc_subquery.c.svc_count >= 1,
                active_subscription_exists_clause(ProfessionalProfile.id, now),
            )
        )

        if query:
            q_like = f"%{query.strip()}%"
            base_query = base_query.where(
                or_(
                    ProfessionalProfile.professional_title.ilike(q_like),
                    ProfessionalProfile.headline.ilike(q_like),
                    ProfessionalProfile.bio.ilike(q_like),
                )
            )

        if category:
            c_clean = category.strip()
            base_query = base_query.where(
                or_(
                    func.lower(approved_cat_subquery.c.category_code) == c_clean.lower(),
                    approved_cat_subquery.c.category_name.ilike(f"%{c_clean}%"),
                )
            )

        if currency:
            base_query = base_query.where(
                func.upper(ProfessionalProfile.currency) == currency.strip().upper()
            )

        if min_price is not None:
            base_query = base_query.where(ProfessionalProfile.default_hourly_rate >= min_price)
        if max_price is not None:
            base_query = base_query.where(ProfessionalProfile.default_hourly_rate <= max_price)

        # Total count
        count_stmt = select(func.count()).select_from(base_query.subquery())
        total = db.execute(count_stmt).scalar() or 0

        # Pagination
        offset = (page - 1) * limit
        rows = db.execute(
            base_query.order_by(ProfessionalProfile.created_at.desc()).offset(offset).limit(limit)
        ).all()

        results = []
        for prof, svc_count, cat_name in rows:
            results.append({
                "id": prof.id,
                "slug": getattr(prof, "slug", None),
                "professional_title": prof.professional_title,
                "headline": prof.headline,
                "bio": prof.bio,
                "avatar_url": getattr(prof, "avatar_url", None),
                "consultation_duration_minutes": prof.consultation_duration_minutes,
                "default_hourly_rate": prof.default_hourly_rate,
                "currency": prof.currency,
                "category_name": cat_name or "Mental Health Specialist",
                "active_services_count": svc_count or 0,
            })

        return results, total

    @classmethod
    def get_public_professional_detail(
        cls, db: Session, identifier: str
    ) -> Dict[str, Any]:
        """
        Retrieves single public profile if it satisfies the 3-Factor Visibility Conjunction.
        """
        now = datetime.now(timezone.utc)

        try:
            prof_id = UUID(identifier)
            stmt = select(ProfessionalProfile).where(ProfessionalProfile.id == prof_id)
            profile = db.execute(stmt).scalar_one_or_none()
        except ValueError:
            # Prefer exact slug match, falling back to title ILIKE on eligible profiles
            eligible_base = (
                select(ProfessionalProfile)
                .join(User, User.id == ProfessionalProfile.user_id)
                .join(
                    ProfessionalAuthorization,
                    ProfessionalAuthorization.professional_profile_id == ProfessionalProfile.id,
                )
                .where(
                    User.account_status == "active",
                    ProfessionalProfile.is_published.is_(True),
                    ProfessionalAuthorization.authorization_status == "authorized",
                    ProfessionalAuthorization.expires_at > now,
                    exists(
                        select(ProfessionalService.id).where(
                            ProfessionalService.professional_profile_id == ProfessionalProfile.id,
                            ProfessionalService.is_active.is_(True),
                        )
                    ),
                    active_subscription_exists_clause(ProfessionalProfile.id, now),
                )
            )
            profile = db.execute(
                eligible_base.where(func.lower(ProfessionalProfile.slug) == identifier.strip().lower())
            ).scalars().first()
            if not profile:
                profile = db.execute(
                    eligible_base.where(ProfessionalProfile.professional_title.ilike(f"%{identifier}%"))
                    .order_by(ProfessionalProfile.created_at.desc())
                ).scalars().first()

        if not profile:
            raise ResourceNotFoundError("ProfessionalProfile", identifier)

        user = db.get(User, profile.user_id)
        if not user or user.account_status != "active":
            raise ResourceNotFoundError("ProfessionalProfile", identifier)

        # Enforce 4-factor visibility (Authorization + Published + Active Sub + Services)
        auth_stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
        auth = db.execute(auth_stmt).scalar_one_or_none()
        if (
            not auth
            or auth.authorization_status != "authorized"
            or auth.expires_at is None
            or _ensure_utc(auth.expires_at) <= now
            or not profile.is_published
            or get_eligible_subscription(db, profile.id, now=now) is None
        ):
            raise ResourceNotFoundError("ProfessionalProfile", identifier)

        # Fetch active services
        svc_stmt = (
            select(ProfessionalService)
            .where(
                ProfessionalService.professional_profile_id == profile.id,
                ProfessionalService.is_active.is_(True),
            )
        )
        services = db.execute(svc_stmt).scalars().all()
        if not services:
            raise ResourceNotFoundError("ProfessionalProfile", identifier)

        cat_name = db.execute(
            select(ProfessionalCategory.name)
            .join(ProfessionalApplication, ProfessionalApplication.category_id == ProfessionalCategory.id)
            .where(
                ProfessionalApplication.user_id == profile.user_id,
                ProfessionalApplication.status == "approved",
            )
            .limit(1)
        ).scalar_one_or_none()

        return {
            "id": profile.id,
            "slug": getattr(profile, "slug", None),
            "professional_title": profile.professional_title,
            "headline": profile.headline,
            "bio": profile.bio,
            "avatar_url": getattr(profile, "avatar_url", None),
            "consultation_duration_minutes": profile.consultation_duration_minutes,
            "default_hourly_rate": profile.default_hourly_rate,
            "currency": profile.currency,
            "category_name": cat_name or "Mental Health Specialist",
            "active_services_count": len(services),
            "services": [
                {
                    "id": s.id,
                    "professional_profile_id": s.professional_profile_id,
                    "title": s.title,
                    "description": s.description,
                    "service_type": s.service_type,
                    "duration_minutes": s.duration_minutes,
                    "price": s.price,
                    "currency": s.currency,
                    "is_active": s.is_active,
                    "created_at": s.created_at,
                    "updated_at": s.updated_at,
                }
                for s in services
            ],
        }

    # =========================================================================
    # B06: SERVICES & PRICING CATALOGUE
    # =========================================================================

    @classmethod
    def create_service(
        cls,
        db: Session,
        user_id: UUID,
        title: str,
        description: str,
        service_type: str,
        duration_minutes: int,
        price: Decimal,
        currency: str = "KES",
        is_active: bool = True,
    ) -> ProfessionalService:
        """Creates a service offering in practitioner's catalogue."""
        if duration_minutes <= 0:
            raise DomainException(422, "INVALID_DURATION", "Service duration must be positive.")
        if price < 0:
            raise DomainException(422, "INVALID_PRICE", "Service price cannot be negative.")

        profile, _, _ = require_eligible_therapist(
            db,
            user_id=user_id,
            for_share=True,
            action_description="create commercial clinical services",
        )

        service = ProfessionalService(
            professional_profile_id=profile.id,
            title=title.strip(),
            description=description.strip(),
            service_type=service_type,
            duration_minutes=duration_minutes,
            price=price,
            currency=currency,
            is_active=is_active,
        )
        db.add(service)
        db.flush()
        return service

    @classmethod
    def list_services(cls, db: Session, user_id: UUID) -> List[ProfessionalService]:
        """Lists all services for practitioner."""
        profile = cls.get_or_create_profile(db, user_id)
        stmt = (
            select(ProfessionalService)
            .where(ProfessionalService.professional_profile_id == profile.id)
            .order_by(ProfessionalService.created_at.desc())
        )
        return list(db.execute(stmt).scalars().all())

    @classmethod
    def update_service(
        cls,
        db: Session,
        service_id: UUID,
        user_id: UUID,
        title: Optional[str] = None,
        description: Optional[str] = None,
        duration_minutes: Optional[int] = None,
        price: Optional[Decimal] = None,
        is_active: Optional[bool] = None,
    ) -> ProfessionalService:
        """Updates an existing service owned by the practitioner."""
        profile = cls.get_or_create_profile(db, user_id)
        svc = db.get(ProfessionalService, service_id)
        if not svc:
            raise ResourceNotFoundError("ProfessionalService", str(service_id))
        if svc.professional_profile_id != profile.id:
            raise PermissionDeniedError("Cannot modify service owned by another professional.")

        is_pure_deactivation = (
            is_active is False
            and title is None
            and description is None
            and duration_minutes is None
            and price is None
        )
        if not is_pure_deactivation:
            require_eligible_therapist(
                db,
                professional_profile_id=profile.id,
                for_share=True,
                action_description="update or activate commercial clinical services",
            )

        if title is not None:
            svc.title = title.strip()
        if description is not None:
            svc.description = description.strip()
        if duration_minutes is not None:
            if duration_minutes <= 0:
                raise DomainException(422, "INVALID_DURATION", "Service duration must be positive.")
            svc.duration_minutes = duration_minutes
        if price is not None:
            if price < 0:
                raise DomainException(422, "INVALID_PRICE", "Service price cannot be negative.")
            svc.price = price
        if is_active is not None:
            svc.is_active = is_active

        db.flush()
        return svc

    @classmethod
    def deactivate_service(cls, db: Session, service_id: UUID, user_id: UUID) -> ProfessionalService:
        """Soft-deactivates a professional service."""
        return cls.update_service(db, service_id, user_id, is_active=False)

    @classmethod
    def get_dashboard_summary(cls, db: Session, user_id: UUID) -> Dict[str, Any]:
        """Aggregates real SQL metrics for the practitioner dashboard."""
        from psychhub_db.models.bookings import Booking
        from psychhub_db.models.payments import ProfessionalEarning

        profile = cls.get_or_create_profile(db, user_id)

        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
        auth = db.execute(stmt).scalar_one_or_none()

        svc_stmt = (
            select(func.count(ProfessionalService.id))
            .where(
                ProfessionalService.professional_profile_id == profile.id,
                ProfessionalService.is_active.is_(True),
            )
        )
        active_svc_count = db.execute(svc_stmt).scalar() or 0

        completed_bookings = (
            db.execute(
                select(func.count(Booking.id)).where(
                    Booking.professional_profile_id == profile.id,
                    Booking.status == "completed",
                )
            ).scalar()
            or 0
        )

        net_earnings_raw = db.execute(
            select(func.coalesce(func.sum(ProfessionalEarning.net_earning), 0)).where(
                ProfessionalEarning.professional_profile_id == profile.id
            )
        ).scalar()
        estimated_net_earnings = Decimal(str(net_earnings_raw or "0.00")).quantize(Decimal("0.01"))

        now = datetime.now(timezone.utc)
        auth_status = auth.authorization_status if auth else "pending"
        expires_at = _ensure_utc(auth.expires_at) if auth else None
        renewal_required = (expires_at - now).days < 30 if expires_at else False

        return {
            "profile_completion_percentage": 100 if profile.is_published else 75,
            "verification_banner": {
                "status": auth_status,
                "expires_at": expires_at.isoformat() if expires_at else None,
                "renewal_required": renewal_required,
            },
            "active_services_count": active_svc_count,
            "total_bookings_completed": int(completed_bookings),
            "estimated_net_earnings": estimated_net_earnings,
            "currency": profile.currency,
        }

    @staticmethod
    def _ensure_role(db: Session, role_name: str) -> Role:
        stmt = select(Role).where(Role.name == role_name)
        role = db.execute(stmt).scalar_one_or_none()
        if not role:
            role = Role(
                name=role_name,
                description=f"System role: {role_name}",
                is_system_role=True,
            )
            db.add(role)
            db.flush()
        return role
