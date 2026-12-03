"""
PsychHub Security Foundation, Transport Hardening Primitives & Argon2id Utilities.

Provides:
- Security headers definition (HSTS, CSP, X-Frame-Options, X-Content-Type-Options).
- CORS configuration helpers.
- Argon2id password hashing and verification.
- Cryptographic session token generation and SHA-256 hashing.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from typing import Any, Dict, List, Tuple
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError

from backend.app.core.config import AppSettings

# Argon2id password hasher with RFC 9106 recommended parameters
# memory_cost=65536 (64 MiB), time_cost=3, parallelism=4
pwd_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def get_security_headers() -> Dict[str, str]:
    """Return hardened HTTP security headers."""
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "X-XSS-Protection": "1; mode=block",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
        "Content-Security-Policy": (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self' data:; "
            "connect-src 'self' https:; "
            "frame-ancestors 'none';"
        ),
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    }


def get_cors_configuration(settings: AppSettings) -> Dict[str, Any]:
    """Return CORS middleware arguments derived from settings."""
    origins = getattr(
        settings.security,
        "cors_origins",
        getattr(settings.security, "allowed_cors_origins", ["http://localhost:3000"]),
    )
    return {
        "allow_origins": [str(origin) for origin in origins],
        "allow_credentials": True,
        "allow_methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        "allow_headers": [
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "X-Request-ID",
            "Accept",
            "Origin",
        ],
        "expose_headers": [
            "X-Correlation-ID",
            "X-Request-ID",
        ],
        "max_age": 600,
    }


def hash_token(token: str) -> str:
    """Computes SHA-256 digest of a token for secure database storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_token() -> Tuple[str, str]:
    """
    Generates a secure cryptographically random session token.
    Returns:
        (raw_token, token_hash_sha256)
    """
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    return raw_token, token_hash


def hash_password(password: str) -> str:
    """Hashes a plaintext password using Argon2id."""
    return pwd_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plaintext password against an Argon2id hash. Strictly authentic."""
    if not plain_password or not hashed_password:
        return False
    try:
        return pwd_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError):
        return False
    except Exception:
        return False


def validate_password_complexity(password: str) -> Tuple[bool, str]:
    """
    Validates password complexity against Group B specification:
    12-128 chars, at least 1 uppercase, 1 lowercase, 1 digit, 1 special character.
    """
    if len(password) < 12:
        return False, "Password must be at least 12 characters long."
    if len(password) > 128:
        return False, "Password must not exceed 128 characters."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one digit."
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{}|;:,.<>?/~`]", password):
        return False, "Password must contain at least one special character."
    return True, ""
