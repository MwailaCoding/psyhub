"""
PsychHub Core Authentication & Authorization Package.

Submodules:
- password: Argon2id password hashing, constant-time verification, timing attack defense
- permissions: Canonical system roles (11 roles), ROLE_PERMISSIONS_MAP, permission resolution
- dependencies: AuthenticatedPrincipal, get_current_principal, require_roles, require_permissions
"""

from __future__ import annotations

from backend.app.core.auth.dependencies import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    get_current_principal,
    get_optional_principal,
    require_authenticated_user,
    require_permissions,
    require_roles,
)
from backend.app.core.auth.password import (
    ARGON2_HASH_LEN,
    ARGON2_MEMORY_COST_KIB,
    ARGON2_PARALLELISM,
    ARGON2_SALT_LEN,
    ARGON2_TIME_COST,
    DUMMY_ARGON2_HASH,
    calculate_dummy_hash,
    hash_password,
    needs_rehash,
    verify_password,
)
from backend.app.core.auth.permissions import (
    CANONICAL_ROLES,
    ROLE_PERMISSIONS_MAP,
    SystemRole,
    has_permission,
    has_role,
    resolve_permissions_for_roles,
)

__all__ = [
    # Dependencies & Identity
    "AccountStatusEnum",
    "AuthenticatedPrincipal",
    "get_current_principal",
    "get_optional_principal",
    "require_authenticated_user",
    "require_roles",
    "require_permissions",
    # Password & Hashing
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
    # Permissions & Roles
    "SystemRole",
    "CANONICAL_ROLES",
    "ROLE_PERMISSIONS_MAP",
    "resolve_permissions_for_roles",
    "has_role",
    "has_permission",
]
