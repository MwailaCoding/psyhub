"""
OWASP-Compliant Argon2id Password Hashing and Verification Module.

Contract: contracts.auth.password.v1
Security Requirements:
- OWASP parameter profile: m=65536 KiB (64 MiB), t=3 iterations, p=4 threads, salt=16 bytes, hash=32 bytes.
- Algorithm: Argon2id (resistant against both GPU side-channel and tradeoff attacks).
- Constant-time verification protecting against timing attacks.
- Dummy Argon2id hash evaluation for non-existent users during login flow.
"""

from __future__ import annotations

import logging
from argon2 import PasswordHasher, Type, exceptions as argon2_exceptions

logger = logging.getLogger(__name__)

# OWASP Recommended Parameter Profile for Argon2id
ARGON2_MEMORY_COST_KIB = 65536  # 64 MiB
ARGON2_TIME_COST = 3           # 3 iterations
ARGON2_PARALLELISM = 4         # 4 concurrent threads
ARGON2_SALT_LEN = 16           # 16-byte random salt
ARGON2_HASH_LEN = 32           # 32-byte derived key output

# Singleton PasswordHasher instance configured with authoritative OWASP parameters
_hasher = PasswordHasher(
    time_cost=ARGON2_TIME_COST,
    memory_cost=ARGON2_MEMORY_COST_KIB,
    parallelism=ARGON2_PARALLELISM,
    hash_len=ARGON2_HASH_LEN,
    salt_len=ARGON2_SALT_LEN,
    type=Type.ID,
)

# Pre-computed valid Argon2id hash with m=65536, t=3, p=4 for constant-time dummy verification
# Used to defend against account enumeration via authentication timing attacks
DUMMY_ARGON2_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQxNmJ5dGVz$NAVLQRoZYDSdPzvlUnysnedBAmmgPsLSOeyR/bIt9HY"
)


def hash_password(plain_password: str) -> str:
    """
    Compute an OWASP-compliant Argon2id hash for the given plaintext password.

    Args:
        plain_password: The user's plaintext password.

    Returns:
        Encoded Argon2id hash string ($argon2id$v=19$m=65536,t=3,p=4$...).
    """
    if not plain_password:
        raise ValueError("Password cannot be empty.")
    return _hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against an Argon2id hash in constant time.

    Args:
        plain_password: The plaintext candidate password.
        hashed_password: The stored Argon2id hash.

    Returns:
        True if password matches; False otherwise.
    """
    if not plain_password or not hashed_password:
        return False
    try:
        return _hasher.verify(hashed_password, plain_password)
    except (
        argon2_exceptions.VerifyMismatchError,
        argon2_exceptions.VerificationError,
        argon2_exceptions.InvalidHashError,
    ):
        return False


def calculate_dummy_hash(plain_password: str = "dummy_password_timing_defense") -> bool:
    """
    Execute an Argon2id verification cycle against a fixed dummy hash.

    This function is invoked when an email is not found during login attempts, ensuring
    the response time for non-existent users is indistinguishable from valid users with
    wrong passwords, entirely neutralizing timing-based user enumeration.

    Returns:
        Always returns False.
    """
    try:
        _hasher.verify(DUMMY_ARGON2_HASH, plain_password)
        return False
    except Exception:
        return False


def needs_rehash(hashed_password: str) -> bool:
    """
    Determine whether a stored password hash was computed with older or non-standard parameters.

    Args:
        hashed_password: The stored hash to inspect.

    Returns:
        True if the password should be rehashed upon next successful login.
    """
    try:
        return _hasher.check_needs_rehash(hashed_password)
    except Exception:
        return True


__all__ = [
    "ARGON2_MEMORY_COST_KIB",
    "ARGON2_TIME_COST",
    "ARGON2_PARALLELISM",
    "ARGON2_SALT_LEN",
    "ARGON2_HASH_LEN",
    "DUMMY_ARGON2_HASH",
    "hash_password",
    "verify_password",
    "calculate_dummy_hash",
    "needs_rehash",
]
