"""Identity & Authentication API Router."""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import get_current_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.modules.identity.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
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

    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        account_status=user.account_status,
        email_verified=user.email_verified,
        message="Registration successful. Please verify your email.",
        verification_token_debug=token,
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

    user, session, token, roles = IdentityService.authenticate_user(
        db=db,
        email=payload.email,
        password=payload.password,
        ip_address=ip_addr,
        user_agent=user_agent,
    )

    # Set secure HttpOnly cookie
    response.set_cookie(
        key="psychhub_session",
        value=token,
        max_age=7 * 24 * 3600,
        httponly=True,
        secure=True,
        samesite="lax",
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

    response.delete_cookie(
        key="psychhub_session",
        path="/",
        httponly=True,
        secure=True,
        samesite="lax",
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

    response.delete_cookie(
        key="psychhub_session",
        path="/",
        httponly=True,
        secure=True,
        samesite="lax",
    )

    return RevokeAllSessionsResponse(
        message="All active sessions revoked successfully.",
        revoked_count=count,
    )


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
