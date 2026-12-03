"""Live Telehealth Sessions, Jitsi Meet Provisioning & Cloudflare R2 Recording Orchestration.

Governing Specification: BE-WS09 (PSYCHHUB-SPEC-BE-WS09-LIVE-SESSIONS-01)
Phase: 6 Governance Activation (PH-P6-GOV-ACT-001 / APP-04)

Capabilities:
1. Deterministic room creation with crypto entropy (secrets.token_hex).
2. Role-gated Jitsi JWT minting (moderator for therapist, participant for client).
3. 4-Tier explicit dual affirmative consent enforcement before recording start.
4. Fail-closed recording authorization.
5. Cloudflare R2 presigned streaming/download URLs with sensitive access auditing.
"""
from __future__ import annotations

import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import success_response
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.v1.api import StandardResponse
from backend.app.core.exceptions import (
    NotFoundError,
    PermissionDeniedError,
    SensitiveAccessDeniedError,
    SessionRecordingProhibitedError,
    ValidationError,
)
from backend.app.modules.engagements.audit import (
    record_sensitive_access,
    verify_live_telehealth_authorized,
    verify_recording_dual_consent,
)
from psychhub_db.models.bookings import (
    Booking,
    MeetingParticipant,
    RecordingConsent,
    RecordingMetadata,
    SessionModel,
    VideoMeeting,
)
from psychhub_db.models.engagements import ConsentRecord, ConsentType, ConsentVersion
from psychhub_db.models.identity import User

logger = logging.getLogger(__name__)

from backend.app.core.config import AppEnvironment, get_settings

# JWT Configuration Defaults
JITSI_ISSUER = "psychhub-api-auth"
JITSI_AUDIENCE = "psychhub-jitsi-cluster"
JITSI_DOMAIN = "meet.psychhub.co.ke"
JWT_ALGORITHM = "HS256"
JWT_SECRET = "psychhub-dev-telehealth-jwt-secret-key-32chars"
TOKEN_VALIDITY_SECONDS = 5400  # 90 minutes


def _resolve_jitsi_config():
    settings = get_settings()
    th = getattr(settings, "telehealth", None)
    issuer = getattr(th, "jitsi_issuer", JITSI_ISSUER)
    audience = getattr(th, "jitsi_audience", JITSI_AUDIENCE)
    domain = getattr(th, "jitsi_domain", JITSI_DOMAIN)
    validity = getattr(th, "token_validity_seconds", TOKEN_VALIDITY_SECONDS)
    secret_obj = getattr(th, "jitsi_jwt_secret", None)
    secret = secret_obj.get_secret_value() if secret_obj else JWT_SECRET
    if settings.app_env in (AppEnvironment.STAGING, AppEnvironment.PRODUCTION) and (
        not secret or secret == JWT_SECRET or len(secret) < 32
    ):
        raise PermissionDeniedError(
            "Live telehealth JWT secret is not securely configured for staging/production."
        )
    return issuer, audience, domain, secret, validity


# =============================================================================
# DATA TRANSFER OBJECTS (SCHEMAS)
# =============================================================================

class JoinTokenResponseDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: UUID
    room_name: str
    jitsi_domain: str
    jwt_token: str
    expires_at: datetime
    participant_role: str
    join_window_closes_at: datetime


class SessionDetailResponseDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: UUID
    booking_id: UUID
    professional_user_id: UUID
    client_user_id: UUID
    session_status: str
    meeting_id: Optional[UUID] = None
    room_name: Optional[str] = None
    meeting_status: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class RecordingConsentRequestDTO(BaseModel):
    decision: str = Field(..., description="'granted' or 'denied'")


class RecordingConsentStatusDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: UUID
    client_consent: str
    professional_consent: str
    dual_consent_granted: bool
    recording_permitted: bool


class RecordingStartResponseDTO(BaseModel):
    session_id: UUID
    recording_status: str
    message: str


class RecordingMetadataDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    storage_ref: str
    file_size_bytes: int
    duration_seconds: int
    mime_type: str
    sha256_checksum: str
    recording_status: str
    created_at: datetime


class RecordingDownloadUrlDTO(BaseModel):
    session_id: UUID
    download_url: str
    expires_in_seconds: int
    expires_at: datetime


class RecordingWorkerWebhookDTO(BaseModel):
    event_type: str
    room_name: str
    session_id: Optional[UUID] = None
    recording_consent_id: Optional[UUID] = None
    storage_ref: Optional[str] = None
    file_size_bytes: Optional[int] = None
    duration_seconds: Optional[int] = None
    sha256_checksum: Optional[str] = None
    mime_type: Optional[str] = "video/mp4"


# =============================================================================
# DOMAIN SERVICE
# =============================================================================

class LiveSessionService:
    """Manages Jitsi Meet rooms, cryptographic JWT tokens, and fail-closed recording consent."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_session_or_404(self, session_id: UUID) -> SessionModel:
        session_obj = self.db.scalars(
            select(SessionModel).where(SessionModel.id == session_id)
        ).first()
        if not session_obj:
            raise NotFoundError(f"Clinical session {session_id} not found.")
        return session_obj

    def get_or_create_meeting(self, session_obj: SessionModel) -> VideoMeeting:
        meeting = self.db.scalars(
            select(VideoMeeting).where(VideoMeeting.session_id == session_obj.id)
        ).first()
        if not meeting:
            entropy = secrets.token_hex(12)
            room_name = f"psychhub-session-{session_obj.id}-{entropy}"
            meeting = VideoMeeting(
                session_id=session_obj.id,
                room_name=room_name,
                meeting_provider="jitsi",
                meeting_status="created",
                created_at=datetime.now(timezone.utc),
            )
            self.db.add(meeting)
            self.db.flush()
        return meeting

    def generate_join_token(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> JoinTokenResponseDTO:
        """Mints an authenticated Jitsi JWT token for authorized session participants."""
        session_obj = self.get_session_or_404(session_id)
        verify_live_telehealth_authorized(session_obj, principal.id)

        meeting = self.get_or_create_meeting(session_obj)

        is_moderator = (principal.id == session_obj.professional_user_id)
        participant_role = "host" if is_moderator else "participant"

        issuer, audience, domain, secret, validity = _resolve_jitsi_config()
        now = datetime.now(timezone.utc)
        iat = int(now.timestamp())
        nbf = iat - 60
        exp = iat + validity
        expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)

        # Record participant telemetry
        participant = MeetingParticipant(
            video_meeting_id=meeting.id,
            user_id=principal.id,
            participant_role=participant_role,
            joined_at=now,
        )
        self.db.add(participant)

        if meeting.meeting_status == "created":
            meeting.meeting_status = "in_progress"
            meeting.started_at = now
        if session_obj.session_status == "scheduled":
            session_obj.session_status = "active"
            session_obj.actual_start = now

        self.db.flush()

        # Construct Jitsi JWT Claims per BE-WS09 §4.2
        claims = {
            "iss": issuer,
            "aud": audience,
            "sub": domain,
            "room": meeting.room_name,
            "iat": iat,
            "nbf": nbf,
            "exp": exp,
            "context": {
                "user": {
                    "id": f"u-{principal.id}",
                    "name": getattr(principal, "email", "Participant"),
                    "email": getattr(principal, "email", "participant@psychhub.ke"),
                },
                "features": {
                    "recording": False,
                    "livestreaming": False,
                    "screen-sharing": True,
                    "transcription": False,
                },
            },
            "moderator": is_moderator,
        }

        token = jwt.encode(claims, secret, algorithm=JWT_ALGORITHM)

        return JoinTokenResponseDTO(
            session_id=session_obj.id,
            room_name=meeting.room_name,
            jitsi_domain=domain,
            jwt_token=token,
            expires_at=expires_at,
            participant_role=participant_role,
            join_window_closes_at=now + timedelta(minutes=45),
        )

    def get_session_details(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> SessionDetailResponseDTO:
        session_obj = self.get_session_or_404(session_id)
        verify_live_telehealth_authorized(session_obj, principal.id)

        meeting = self.db.scalars(
            select(VideoMeeting).where(VideoMeeting.session_id == session_obj.id)
        ).first()

        return SessionDetailResponseDTO(
            session_id=session_obj.id,
            booking_id=session_obj.booking_id,
            professional_user_id=session_obj.professional_user_id,
            client_user_id=session_obj.client_user_id,
            session_status=session_obj.session_status,
            meeting_id=meeting.id if meeting else None,
            room_name=meeting.room_name if meeting else None,
            meeting_status=meeting.meeting_status if meeting else None,
            started_at=meeting.started_at if meeting else None,
            ended_at=meeting.ended_at if meeting else None,
        )

    def submit_recording_consent(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
        decision: str,
        ip_address: Optional[str] = "127.0.0.1",
    ) -> RecordingConsentStatusDTO:
        """Session recording is strictly prohibited under approved partner requirements."""
        logger.warning("Attempted recording consent submission for session %s: recording is prohibited.", session_id)
        raise SessionRecordingProhibitedError()

    def get_recording_consent_status(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RecordingConsentStatusDTO:
        session_obj = self.get_session_or_404(session_id)
        verify_live_telehealth_authorized(session_obj, principal.id)
        return RecordingConsentStatusDTO(
            session_id=session_id,
            client_consent="prohibited",
            professional_consent="prohibited",
            dual_consent_granted=False,
            recording_permitted=False,
        )

    def start_recording(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RecordingStartResponseDTO:
        """Starts video recording. FAILS CLOSED: Session recording is strictly prohibited."""
        logger.warning("Attempted recording start for session %s by %s: recording is prohibited.", session_id, principal.id)
        raise SessionRecordingProhibitedError()

    def stop_recording(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RecordingStartResponseDTO:
        """Halts recording. FAILS CLOSED: Session recording is strictly prohibited."""
        raise SessionRecordingProhibitedError("No recording active; session recording is prohibited.")

    def revoke_recording_consent(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RecordingConsentStatusDTO:
        """Revokes consent. FAILS CLOSED: Session recording is strictly prohibited."""
        raise SessionRecordingProhibitedError()

    def get_recording_metadata(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RecordingMetadataDTO:
        raise SessionRecordingProhibitedError("Session recordings are not stored or maintained; recording is prohibited.")

    def generate_recording_download_url(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
        justification: Optional[str] = None,
    ) -> RecordingDownloadUrlDTO:
        logger.warning("Attempted recording download URL generation for session %s: recording is prohibited.", session_id)
        raise SessionRecordingProhibitedError()

    def process_recording_worker_webhook(
        self,
        payload: RecordingWorkerWebhookDTO,
    ) -> Dict[str, Any]:
        """Ingests recorder worker callback. FAILS CLOSED: Recording is prohibited."""
        logger.warning("Recording worker webhook rejected: session recording is prohibited on PsychHub.")
        raise SessionRecordingProhibitedError("Recording worker processing rejected: session recording is prohibited on PsychHub.")


# =============================================================================
# ROUTER DEFINITION
# =============================================================================

live_sessions_router = APIRouter(tags=["Live Telehealth Sessions & Recording"])
recorder_internal_router = APIRouter(prefix="/internal/recording-worker", tags=["Recording Worker Webhook"])


@live_sessions_router.post(
    "/sessions/{id}/join-token",
    response_model=StandardResponse[JoinTokenResponseDTO],
    summary="Mint cryptographically signed Jitsi JWT token for clinical room admission",
)
def mint_join_token(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    token_dto = service.generate_join_token(session_id=id, principal=principal)
    return success_response(data=token_dto)


@live_sessions_router.get(
    "/sessions/{id}",
    response_model=StandardResponse[SessionDetailResponseDTO],
    summary="Retrieve session metadata, room status, and participant telemetry",
)
def get_session_telemetry(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    detail_dto = service.get_session_details(session_id=id, principal=principal)
    return success_response(data=detail_dto)


@live_sessions_router.post(
    "/sessions/{id}/recording/consent",
    response_model=StandardResponse[RecordingConsentStatusDTO],
    summary="Capture affirmative or negative recording consent decision",
)
def capture_recording_consent(
    id: UUID,
    payload: RecordingConsentRequestDTO,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    client_ip = request.client.host if request.client else "127.0.0.1"
    status_dto = service.submit_recording_consent(
        session_id=id,
        principal=principal,
        decision=payload.decision,
        ip_address=client_ip,
    )
    return success_response(data=status_dto)


@live_sessions_router.get(
    "/sessions/{id}/recording/consent-status",
    response_model=StandardResponse[RecordingConsentStatusDTO],
    summary="Query dual consent fulfillment state before recording start",
)
def check_recording_consent_status(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    status_dto = service.get_recording_consent_status(session_id=id, principal=principal)
    return success_response(data=status_dto)


@live_sessions_router.post(
    "/sessions/{id}/recording/start",
    response_model=StandardResponse[RecordingStartResponseDTO],
    summary="Dispatch recording allocation command after verifying dual consent",
)
def start_session_recording(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    result = service.start_recording(session_id=id, principal=principal)
    return success_response(data=result)


@live_sessions_router.post(
    "/sessions/{id}/recording/stop",
    response_model=StandardResponse[RecordingStartResponseDTO],
    summary="Halt active recording and trigger direct R2 upload pipeline",
)
def stop_session_recording(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    result = service.stop_recording(session_id=id, principal=principal)
    return success_response(data=result)


@live_sessions_router.delete(
    "/sessions/{id}/recording/consent",
    response_model=StandardResponse[RecordingConsentStatusDTO],
    summary="Immediately revoke consent and abort any active recording",
)
def revoke_recording_consent(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    status_dto = service.revoke_recording_consent(session_id=id, principal=principal)
    return success_response(data=status_dto)


@live_sessions_router.get(
    "/sessions/{id}/recording",
    response_model=StandardResponse[RecordingMetadataDTO],
    summary="Retrieve scalar metadata for completed recording",
)
def get_recording_metadata(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    meta = service.get_recording_metadata(session_id=id, principal=principal)
    return success_response(data=meta)


@live_sessions_router.post(
    "/sessions/{id}/recording/download-url",
    response_model=StandardResponse[RecordingDownloadUrlDTO],
    summary="Generate 15-minute presigned GET URL with mandatory audit logging",
)
def generate_download_url(
    id: UUID,
    justification: Optional[str] = Query(None, description="Clinical justification for access"),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    url_dto = service.generate_recording_download_url(
        session_id=id,
        principal=principal,
        justification=justification,
    )
    return success_response(data=url_dto)


@recorder_internal_router.post(
    "/webhook",
    response_model=StandardResponse[Dict[str, Any]],
    summary="Ingest recorder worker lifecycle events and upload confirmations",
)
def ingest_recording_worker_event(
    payload: RecordingWorkerWebhookDTO,
    db: Session = Depends(get_db),
):
    service = LiveSessionService(db)
    res = service.process_recording_worker_webhook(payload)
    return success_response(data=res)


__all__ = [
    "LiveSessionService",
    "live_sessions_router",
    "recorder_internal_router",
    "JoinTokenResponseDTO",
    "SessionDetailResponseDTO",
    "RecordingConsentRequestDTO",
    "RecordingConsentStatusDTO",
    "RecordingStartResponseDTO",
    "RecordingMetadataDTO",
    "RecordingDownloadUrlDTO",
    "RecordingWorkerWebhookDTO",
]
