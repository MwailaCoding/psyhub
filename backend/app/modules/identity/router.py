"""Identity & Authentication API Router."""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import get_current_principal, require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.config import AppEnvironment, get_settings
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.modules.identity.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    RevokeAllSessionsResponse,
    UserMeResponse,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.identity import UserProfile

router = APIRouter(prefix="/auth", tags=["Identity & Authentication"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new central user account",
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")

    user, profile, token = IdentityService.register_user(
        db=db,
        email=payload.email,
        password=payload.password,
        first_name=payload.first_name,
        last_name=payload.last_name,
        phone_number=payload.phone_number,
        account_intent=payload.account_intent,
        date_of_birth=payload.date_of_birth,
        timezone_str=payload.timezone,
        locale_str=payload.locale,
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    settings = get_settings()
    debug_token = (
        token
        if settings.app_env in (AppEnvironment.DEVELOPMENT, AppEnvironment.TESTING)
        else None
    )

    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        account_status=user.account_status,
        email_verified=user.email_verified,
        message="Registration successful. Please verify your email.",
        verification_token_debug=debug_token,
    )


@router.post(
    "/verify-email",
    response_model=VerifyEmailResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify user email address using single-use token",
)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")

    user = IdentityService.verify_email(
        db=db,
        raw_token=payload.token,
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    return VerifyEmailResponse(
        status=user.account_status,
        email_verified=user.email_verified,
        message="Email verified successfully.",
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and issue session",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")
    settings = get_settings()

    IdentityService.check_login_rate_limit(
        email=payload.email,
        ip_address=ip_addr,
        limit_per_minute=settings.security.rate_limit_login_per_minute,
    )

    user, session, token, roles = IdentityService.authenticate_user(
        db=db,
        email=payload.email,
        password=payload.password,
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    # Set session cookie bound to AppSettings security flags
    response.set_cookie(
        key=settings.security.session_cookie_name,
        value=token,
        max_age=settings.security.session_duration_days * 24 * 3600,
        httponly=settings.security.session_cookie_httponly,
        secure=settings.security.session_cookie_secure,
        samesite=settings.security.session_cookie_samesite,
        path="/",
    )

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()

    return LoginResponse(
        user_id=user.id,
        email=user.email,
        roles=roles,
        account_status=user.account_status,
        session_token=token,
        first_name=profile.first_name if profile else None,
        last_name=profile.last_name if profile else None,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Terminate active session and clear cookie",
)
def logout(
    request: Request,
    response: Response,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")

    if principal.current_session_id:
        IdentityService.revoke_session(
            db=db,
            session_id=principal.current_session_id,
            reason="logout",
            ip_address=ip_addr,
            user_agent=user_agent,
        )

    sec = get_settings().security
    response.delete_cookie(
        key=sec.session_cookie_name,
        path="/",
        httponly=sec.session_cookie_httponly,
        secure=sec.session_cookie_secure,
        samesite=sec.session_cookie_samesite,
    )

    return MessageResponse(message="Logged out successfully.")


@router.post(
    "/sessions/revoke-all",
    response_model=RevokeAllSessionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke all active sessions for the current user and clear cookie",
)
def revoke_all_sessions(
    request: Request,
    response: Response,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")

    count = IdentityService.revoke_all_user_sessions(
        db=db,
        user_id=principal.id,
        reason="user_revoked_all",
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    sec = get_settings().security
    response.delete_cookie(
        key=sec.session_cookie_name,
        path="/",
        httponly=sec.session_cookie_httponly,
        secure=sec.session_cookie_secure,
        samesite=sec.session_cookie_samesite,
    )

    return RevokeAllSessionsResponse(
        message="All active sessions revoked successfully.",
        revoked_count=count,
    )


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Re-issue email verification token for pending accounts",
)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")
    IdentityService.resend_verification(
        db=db,
        email=payload.email,
        ip_address=ip_addr,
        user_agent=user_agent,
    )
    return MessageResponse(
        message="If an unverified account exists with that email, a verification link has been dispatched."
    )


@router.post(
    "/change-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change password for the currently authenticated active user",
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")
    IdentityService.change_password(
        db=db,
        user_id=principal.id,
        current_password=payload.current_password,
        new_password=payload.new_password,
        ip_address=ip_addr,
        user_agent=user_agent,
    )
    return MessageResponse(message="Password changed successfully.")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Initiate password recovery",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")

    IdentityService.forgot_password(
        db=db,
        email=payload.email,
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    return MessageResponse(
        message="If an account exists with that email, a password reset link has been dispatched."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Consume password reset token and update password",
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent")

    IdentityService.reset_password(
        db=db,
        raw_token=payload.token,
        new_password=payload.new_password,
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    return MessageResponse(
        message="Password updated successfully. Please log in with your new password."
    )


@router.get(
    "/me",
    response_model=UserMeResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve authenticated caller profile",
)
def get_me(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    profile = db.query(UserProfile).filter(UserProfile.user_id == principal.id).first()

    return UserMeResponse(
        user_id=principal.id,
        email=principal.email,
        account_status=principal.account_status.value,
        roles=principal.roles,
        permissions=sorted(list(principal.permissions)),
        email_verified=principal.is_email_verified,
        phone_verified=principal.is_phone_verified,
        first_name=profile.first_name if profile else None,
        last_name=profile.last_name if profile else None,
        timezone=profile.timezone if profile else None,
        locale=profile.locale if profile else None,
    )
