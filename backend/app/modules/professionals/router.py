"""Professional Management API Routers (B03, B04, B05, B06)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import (
    get_current_principal,
    require_active_principal,
    require_roles,
)
from backend.app.api.dependencies.database import get_db
from backend.app.api.dependencies.storage import get_storage_provider
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.response import (
    PaginatedResponse,
    PaginationMeta,
    ResponseMeta,
)
from backend.app.core.contracts.storage import StorageProviderProtocol
from backend.app.modules.professionals.schemas import (
    ApplicationCreateRequest,
    ApplicationResponse,
    AuthorizationDecisionResponse,
    AvatarPresignedUploadRequest,
    AvatarPresignedUploadResponse,
    CredentialCreateRequest,
    CredentialResponse,
    CredentialUploadUrlRequest,
    DocumentViewResponse,
    PresignedUploadResponseDTO,
    ProfessionalDashboardResponse,
    ProfessionalProfileDTO,
    ProfessionalProfileUpdateRequest,
    ProfessionalServiceCreateRequest,
    ProfessionalServiceDTO,
    ProfessionalServiceUpdateRequest,
    ProfilePublishResponse,
    PublicProfessionalDetailDTO,
    PublicProfessionalItemDTO,
)
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.professionals import (
    ProfessionalApplication,
    ProfessionalAuthorization,
    ProfessionalService,
)

# 1. Practitioner Router (/api/v1/professionals)
professionals_router = APIRouter(prefix="/professionals", tags=["Professional Onboarding & Practice"])

# 2. Compliance Router (/api/v1/compliance)
compliance_router = APIRouter(prefix="/compliance", tags=["Compliance & Credential Verification"])

# 3. Public Directory Router (/api/v1/public/professionals)
public_professionals_router = APIRouter(prefix="/public/professionals", tags=["Public Practitioner Directory"])


# =============================================================================
# B03: APPLICATIONS & CREDENTIAL EVIDENCE
# =============================================================================

@professionals_router.post(
    "/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or update draft professional onboarding application",
)
def create_or_update_application(
    payload: ApplicationCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    app = ProfessionalServiceManager.create_or_update_application(
        db=db,
        user_id=principal.id,
        category_id=payload.category_id,
        personal_statement=payload.personal_statement,
        years_of_experience=payload.years_of_experience,
    )
    return ApplicationResponse(
        id=app.id,
        user_id=app.user_id,
        category_id=app.category_id,
        status=app.status,
        personal_statement=app.personal_statement,
        years_of_experience=app.years_of_experience,
        submitted_at=app.submitted_at,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@professionals_router.post(
    "/credentials/upload-url",
    response_model=PresignedUploadResponseDTO,
    status_code=status.HTTP_200_OK,
    summary="Generate 15-minute presigned R2 upload URL for credential evidence",
)
async def get_credential_upload_url(
    payload: CredentialUploadUrlRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
):
    res = await ProfessionalServiceManager.generate_credential_upload_url(
        storage=storage,
        user_id=principal.id,
        file_name=payload.file_name,
        content_type=payload.mime_type,
        file_size_bytes=payload.file_size_bytes,
        sha256_checksum=payload.sha256_checksum,
    )
    return PresignedUploadResponseDTO(**res)


@professionals_router.post(
    "/credentials",
    response_model=CredentialResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register uploaded credential document metadata",
)
def register_credential(
    payload: CredentialCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    cred, doc = ProfessionalServiceManager.register_credential(
        db=db,
        user_id=principal.id,
        credential_type=payload.credential_type,
        issuing_authority=payload.issuing_authority,
        credential_number=payload.credential_number,
        issue_date=payload.issue_date,
        expiry_date=payload.expiry_date,
        storage_ref=payload.storage_ref,
        file_name=payload.file_name,
        file_size_bytes=payload.file_size_bytes,
        mime_type=payload.mime_type,
        sha256_checksum=payload.sha256_checksum,
    )
    return CredentialResponse(
        id=cred.id,
        professional_profile_id=cred.professional_profile_id,
        credential_type=cred.credential_type,
        issuing_authority=cred.issuing_authority,
        credential_number=cred.credential_number,
        issue_date=cred.issue_date,
        expiry_date=cred.expiry_date,
        verification_status=cred.verification_status,
        storage_ref=doc.storage_ref,
        file_name=doc.file_name,
        file_size_bytes=doc.file_size_bytes,
        mime_type=doc.mime_type,
        uploaded_at=doc.uploaded_at,
    )


@professionals_router.post(
    "/applications/{application_id}/submit",
    response_model=ApplicationResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit professional application for compliance review",
)
def submit_application(
    application_id: UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    app = ProfessionalServiceManager.submit_application(
        db=db,
        application_id=application_id,
        user_id=principal.id,
    )
    return ApplicationResponse(
        id=app.id,
        user_id=app.user_id,
        category_id=app.category_id,
        status=app.status,
        personal_statement=app.personal_statement,
        years_of_experience=app.years_of_experience,
        submitted_at=app.submitted_at,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@professionals_router.post(
    "/applications/{application_id}/withdraw",
    response_model=ApplicationResponse,
    status_code=status.HTTP_200_OK,
    summary="Voluntarily withdraw a professional application",
)
def withdraw_application(
    application_id: UUID,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")
    actor_role = principal.roles[0] if principal.roles else "client"

    app = ProfessionalServiceManager.withdraw_application(
        db=db,
        application_id=application_id,
        user_id=principal.id,
        actor_role=actor_role,
        ip_address=ip_addr,
        user_agent=user_agent,
    )
    return ApplicationResponse(
        id=app.id,
        user_id=app.user_id,
        category_id=app.category_id,
        status=app.status,
        personal_statement=app.personal_statement,
        years_of_experience=app.years_of_experience,
        submitted_at=app.submitted_at,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@professionals_router.get(
    "/applications/me",
    response_model=List[ApplicationResponse],
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's professional applications",
)
def list_my_applications(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    stmt = (
        select(ProfessionalApplication)
        .where(ProfessionalApplication.user_id == principal.id)
        .order_by(ProfessionalApplication.created_at.desc())
    )
    apps = db.execute(stmt).scalars().all()
    return [
        ApplicationResponse(
            id=a.id,
            user_id=a.user_id,
            category_id=a.category_id,
            status=a.status,
            personal_statement=a.personal_statement,
            years_of_experience=a.years_of_experience,
            submitted_at=a.submitted_at,
            created_at=a.created_at,
            updated_at=a.updated_at,
        )
        for a in apps
    ]


# =============================================================================
# B04: COMPLIANCE & CREDENTIAL VERIFICATION
# =============================================================================

@compliance_router.post(
    "/applications/{application_id}/claim",
    response_model=ApplicationResponse,
    status_code=status.HTTP_200_OK,
    summary="Compliance verifier claims application from queue",
)
def claim_application(
    application_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "credential_verifier", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    app = ProfessionalServiceManager.claim_application(
        db=db,
        application_id=application_id,
        reviewer_user_id=principal.id,
    )
    return ApplicationResponse(
        id=app.id,
        user_id=app.user_id,
        category_id=app.category_id,
        status=app.status,
        personal_statement=app.personal_statement,
        years_of_experience=app.years_of_experience,
        submitted_at=app.submitted_at,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@compliance_router.get(
    "/credentials/{credential_id}/document-view",
    response_model=DocumentViewResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate 15-minute presigned URL to inspect credential document (requires X-Access-Reason)",
)
async def view_credential_document(
    credential_id: UUID,
    request: Request,
    x_access_reason: Optional[str] = Header(None, alias="X-Access-Reason"),
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "credential_verifier", "clinical_director"])
    ),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    reviewer_role = principal.roles[0] if principal.roles else "compliance_officer"

    res = await ProfessionalServiceManager.view_credential_document(
        db=db,
        storage=storage,
        credential_id=credential_id,
        reviewer_user_id=principal.id,
        reviewer_role=reviewer_role,
        access_reason=x_access_reason or "",
        ip_address=ip_addr,
    )
    return DocumentViewResponse(**res)


@compliance_router.post(
    "/applications/{application_id}/approve",
    response_model=AuthorizationDecisionResponse,
    status_code=status.HTTP_200_OK,
    summary="Approve application and grant practice authorization",
)
def approve_application(
    application_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    app, auth = ProfessionalServiceManager.approve_application(
        db=db,
        application_id=application_id,
        reviewer_user_id=principal.id,
    )
    return AuthorizationDecisionResponse(
        application_id=app.id,
        status=app.status,
        authorization_id=auth.id,
        authorization_status=auth.authorization_status,
        message="Application approved and clinical practice authorization granted.",
    )


@compliance_router.post(
    "/applications/{application_id}/reject",
    response_model=AuthorizationDecisionResponse,
    status_code=status.HTTP_200_OK,
    summary="Reject professional application",
)
def reject_application(
    application_id: UUID,
    reason: str = Query("Credentials did not meet statutory verification standards."),
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    app = ProfessionalServiceManager.reject_application(
        db=db,
        application_id=application_id,
        reviewer_user_id=principal.id,
        notes="Application rejected after compliance review.",
        reason=reason,
    )
    return AuthorizationDecisionResponse(
        application_id=app.id,
        status=app.status,
        message="Application rejected.",
    )


@compliance_router.post(
    "/applications/{application_id}/request-info",
    response_model=AuthorizationDecisionResponse,
    status_code=status.HTTP_200_OK,
    summary="Request additional information on a professional application",
)
def request_information_application(
    application_id: UUID,
    notes: str = Query("Additional credential clarification required."),
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "credential_verifier", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    app = ProfessionalServiceManager.request_information_application(
        db=db,
        application_id=application_id,
        reviewer_user_id=principal.id,
        notes=notes,
    )
    return AuthorizationDecisionResponse(
        application_id=app.id,
        status=app.status,
        message="Information requested from applicant.",
    )


@compliance_router.post(
    "/applications/{application_id}/request-changes",
    response_model=AuthorizationDecisionResponse,
    status_code=status.HTTP_200_OK,
    summary="Request changes on a professional application (alias for request-info)",
)
def request_changes_application(
    application_id: UUID,
    notes: str = Query("Additional credential clarification required."),
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "credential_verifier", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    return request_information_application(
        application_id=application_id,
        notes=notes,
        principal=principal,
        db=db,
    )


@compliance_router.post(
    "/authorizations/{profile_id}/suspend",
    status_code=status.HTTP_200_OK,
    summary="Suspend professional practice authorization without deactivating user account",
)
def suspend_authorization(
    profile_id: UUID,
    reason: str = Query("Compliance review suspension"),
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    auth = ProfessionalServiceManager.suspend_authorization(
        db=db,
        profile_id=profile_id,
        reviewer_user_id=principal.id,
        reason=reason,
    )
    return {
        "authorization_id": auth.id,
        "professional_profile_id": auth.professional_profile_id,
        "authorization_status": auth.authorization_status,
        "message": "Practice authorization suspended. User account remains active.",
    }


@compliance_router.post(
    "/authorizations/{profile_id}/revoke",
    status_code=status.HTTP_200_OK,
    summary="Revoke professional practice authorization without deactivating user account",
)
def revoke_authorization(
    profile_id: UUID,
    reason: str = Query("Statutory license revocation"),
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["compliance_officer", "clinical_director"])
    ),
    db: Session = Depends(get_db),
):
    auth = ProfessionalServiceManager.revoke_authorization(
        db=db,
        profile_id=profile_id,
        reviewer_user_id=principal.id,
        reason=reason,
    )
    return {
        "authorization_id": auth.id,
        "professional_profile_id": auth.professional_profile_id,
        "authorization_status": auth.authorization_status,
        "message": "Practice authorization revoked. User account remains active.",
    }


# =============================================================================
# B05 & B06: PRACTITIONER PROFILE & SERVICES MANAGEMENT
# =============================================================================

def _build_profile_dto(db: Session, profile) -> ProfessionalProfileDTO:
    auth = db.execute(
        select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
    ).scalar_one_or_none()

    svc_count = db.execute(
        select(func.count(ProfessionalService.id)).where(
            ProfessionalService.professional_profile_id == profile.id,
            ProfessionalService.is_active.is_(True),
        )
    ).scalar() or 0

    return ProfessionalProfileDTO(
        id=profile.id,
        user_id=profile.user_id,
        slug=getattr(profile, "slug", None),
        professional_title=profile.professional_title,
        headline=profile.headline,
        bio=profile.bio,
        avatar_url=getattr(profile, "avatar_url", None),
        consultation_duration_minutes=profile.consultation_duration_minutes,
        default_hourly_rate=profile.default_hourly_rate,
        currency=profile.currency,
        is_published=profile.is_published,
        authorization_status=auth.authorization_status if auth else "pending",
        authorization_expires_at=auth.expires_at if auth else None,
        active_services_count=svc_count,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


@professionals_router.get(
    "/me/profile",
    response_model=ProfessionalProfileDTO,
    status_code=status.HTTP_200_OK,
    summary="Retrieve authenticated practitioner profile",
)
def get_my_profile(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    profile = ProfessionalServiceManager.get_or_create_profile(db, principal.id)
    return _build_profile_dto(db, profile)


@professionals_router.put(
    "/me/profile",
    response_model=ProfessionalProfileDTO,
    status_code=status.HTTP_200_OK,
    summary="Update practitioner profile details",
)
def update_my_profile(
    payload: ProfessionalProfileUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    profile = ProfessionalServiceManager.get_or_create_profile(db, principal.id)
    if payload.slug is not None:
        profile.slug = payload.slug
    if payload.professional_title is not None:
        profile.professional_title = payload.professional_title
    if payload.headline is not None:
        profile.headline = payload.headline
    if payload.bio is not None:
        profile.bio = payload.bio
    if payload.avatar_url is not None:
        profile.avatar_url = payload.avatar_url
    if payload.consultation_duration_minutes is not None:
        profile.consultation_duration_minutes = payload.consultation_duration_minutes
    if payload.default_hourly_rate is not None:
        profile.default_hourly_rate = payload.default_hourly_rate
    if payload.currency is not None:
        profile.currency = payload.currency

    db.flush()
    return _build_profile_dto(db, profile)


@professionals_router.post(
    "/me/profile/avatar/presigned-upload",
    response_model=AvatarPresignedUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate 15-minute presigned R2 upload URL for practitioner avatar in public bucket",
)
async def get_avatar_presigned_upload(
    payload: AvatarPresignedUploadRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
):
    res = await ProfessionalServiceManager.generate_avatar_upload_url(
        storage=storage,
        user_id=principal.id,
        file_name=payload.file_name,
        mime_type=payload.mime_type,
        file_size_bytes=payload.file_size_bytes,
        sha256_checksum=payload.sha256_checksum,
    )
    return AvatarPresignedUploadResponse(**res)


@professionals_router.post(
    "/me/profile/publish",
    response_model=ProfilePublishResponse,
    status_code=status.HTTP_200_OK,
    summary="Publish practitioner profile (enforces 3-Factor Visibility Conjunction)",
)
def publish_my_profile(
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    profile = ProfessionalServiceManager.publish_profile(db, principal.id)
    return ProfilePublishResponse(
        is_published=profile.is_published,
        public_url=f"/p/{profile.id}",
        message="Profile published to public directory.",
    )


@professionals_router.post(
    "/me/profile/unpublish",
    response_model=ProfilePublishResponse,
    status_code=status.HTTP_200_OK,
    summary="Unpublish practitioner profile from public directory",
)
def unpublish_my_profile(
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    profile = ProfessionalServiceManager.unpublish_profile(db, principal.id)
    return ProfilePublishResponse(
        is_published=profile.is_published,
        public_url=f"/p/{profile.id}",
        message="Profile unpublished from public directory.",
    )


@professionals_router.post(
    "/me/services",
    response_model=ProfessionalServiceDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new clinical service in catalogue",
)
def create_my_service(
    payload: ProfessionalServiceCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    svc = ProfessionalServiceManager.create_service(
        db=db,
        user_id=principal.id,
        title=payload.title,
        description=payload.description,
        service_type=payload.service_type,
        duration_minutes=payload.duration_minutes,
        price=payload.price,
        currency=payload.currency,
        is_active=payload.is_active,
    )
    return ProfessionalServiceDTO(
        id=svc.id,
        professional_profile_id=svc.professional_profile_id,
        title=svc.title,
        description=svc.description,
        service_type=svc.service_type,
        duration_minutes=svc.duration_minutes,
        price=svc.price,
        currency=svc.currency,
        is_active=svc.is_active,
        created_at=svc.created_at,
        updated_at=svc.updated_at,
    )


@professionals_router.get(
    "/me/services",
    response_model=List[ProfessionalServiceDTO],
    status_code=status.HTTP_200_OK,
    summary="List practitioner services",
)
def list_my_services(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    services = ProfessionalServiceManager.list_services(db, principal.id)
    return [
        ProfessionalServiceDTO(
            id=s.id,
            professional_profile_id=s.professional_profile_id,
            title=s.title,
            description=s.description,
            service_type=s.service_type,
            duration_minutes=s.duration_minutes,
            price=s.price,
            currency=s.currency,
            is_active=s.is_active,
            created_at=s.created_at,
            updated_at=s.updated_at,
        )
        for s in services
    ]


@professionals_router.put(
    "/me/services/{service_id}",
    response_model=ProfessionalServiceDTO,
    status_code=status.HTTP_200_OK,
    summary="Update an existing practitioner service",
)
def update_my_service(
    service_id: UUID,
    payload: ProfessionalServiceUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    svc = ProfessionalServiceManager.update_service(
        db=db,
        service_id=service_id,
        user_id=principal.id,
        title=payload.title,
        description=payload.description,
        duration_minutes=payload.duration_minutes,
        price=payload.price,
        is_active=payload.is_active,
    )
    return ProfessionalServiceDTO(
        id=svc.id,
        professional_profile_id=svc.professional_profile_id,
        title=svc.title,
        description=svc.description,
        service_type=svc.service_type,
        duration_minutes=svc.duration_minutes,
        price=svc.price,
        currency=svc.currency,
        is_active=svc.is_active,
        created_at=svc.created_at,
        updated_at=svc.updated_at,
    )


@professionals_router.delete(
    "/me/services/{service_id}",
    response_model=ProfessionalServiceDTO,
    status_code=status.HTTP_200_OK,
    summary="Soft-deactivate a practitioner service",
)
def deactivate_my_service(
    service_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    svc = ProfessionalServiceManager.deactivate_service(
        db=db,
        service_id=service_id,
        user_id=principal.id,
    )
    return ProfessionalServiceDTO(
        id=svc.id,
        professional_profile_id=svc.professional_profile_id,
        title=svc.title,
        description=svc.description,
        service_type=svc.service_type,
        duration_minutes=svc.duration_minutes,
        price=svc.price,
        currency=svc.currency,
        is_active=svc.is_active,
        created_at=svc.created_at,
        updated_at=svc.updated_at,
    )


@professionals_router.get(
    "/me/dashboard",
    response_model=ProfessionalDashboardResponse,
    status_code=status.HTTP_200_OK,
    summary="Get practitioner dashboard metrics",
)
def get_my_dashboard(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    summary = ProfessionalServiceManager.get_dashboard_summary(db, principal.id)
    return ProfessionalDashboardResponse(**summary)


# =============================================================================
# B05: PUBLIC DIRECTORY & DISCOVERY
# =============================================================================

@public_professionals_router.get(
    "",
    response_model=PaginatedResponse[PublicProfessionalItemDTO],
    status_code=status.HTTP_200_OK,
    summary="Public directory search enforcing 3-Factor Visibility Conjunction",
)
def list_public_professionals(
    query: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    min_price: Optional[Decimal] = Query(None, ge=0),
    max_price: Optional[Decimal] = Query(None, ge=0),
    currency: str = Query("KES"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = ProfessionalServiceManager.search_public_professionals(
        db=db,
        query=query,
        category=category,
        min_price=min_price,
        max_price=max_price,
        currency=currency,
        page=page,
        limit=limit,
    )

    total_pages = (total + limit - 1) // limit if total > 0 else 0

    return PaginatedResponse(
        meta=ResponseMeta(status_code=200),
        pagination=PaginationMeta(
            page=page,
            page_size=limit,
            total_items=total,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
        ),
        items=[PublicProfessionalItemDTO(**item) for item in items],
    )


@public_professionals_router.get(
    "/{slug_or_id}",
    response_model=PublicProfessionalDetailDTO,
    status_code=status.HTTP_200_OK,
    summary="Public practitioner detail page with active services",
)
def get_public_professional_detail(
    slug_or_id: str,
    db: Session = Depends(get_db),
):
    detail = ProfessionalServiceManager.get_public_professional_detail(db, slug_or_id)
    return PublicProfessionalDetailDTO(**detail)
