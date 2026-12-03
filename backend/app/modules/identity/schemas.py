"""Identity & Authentication Pydantic Schemas."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=12, max_length=128)
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    phone_number: Optional[str] = Field(None, max_length=32)
    account_intent: str = Field("client", pattern="^(client|professional)$")
    date_of_birth: date = Field(
        ...,
        description="Mandatory user date of birth in ISO 8601 YYYY-MM-DD format. Minimum platform age is 13 years old. Users aged 13-17 are assigned adolescent status with direct self-consent; users aged 18+ are assigned adult status.",
        examples=["1995-06-15", "2008-11-24"],
    )
    timezone: str = Field("Africa/Nairobi", max_length=64)
    locale: str = Field("en-KE", max_length=10)

    @field_validator("date_of_birth")
    @classmethod
    def validate_date_of_birth(cls, v: Optional[date]) -> date:
        if v is None:
            raise ValueError("Date of birth is mandatory.")
        today = date.today()
        if v > today:
            raise ValueError("Date of birth cannot be in the future.")
        if v < date(1900, 1, 1):
            raise ValueError("Date of birth must be on or after 1900-01-01.")
        return v


class RegisterResponse(BaseModel):
    user_id: UUID
    email: str
    account_status: str
    email_verified: bool
    message: str
    verification_token_debug: Optional[str] = None


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=1)


class VerifyEmailResponse(BaseModel):
    status: str
    email_verified: bool
    message: str


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    user_id: UUID
    email: str
    roles: List[str]
    account_status: str
    session_token: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=12, max_length=128)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=12, max_length=128)


class MessageResponse(BaseModel):
    message: str


class UserMeResponse(BaseModel):
    user_id: UUID
    email: str
    account_status: str
    roles: List[str]
    permissions: List[str]
    email_verified: bool
    phone_verified: bool
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    timezone: Optional[str] = None
    locale: Optional[str] = None


class RevokeAllSessionsResponse(BaseModel):
    message: str = "All active sessions revoked successfully."
    revoked_count: int

