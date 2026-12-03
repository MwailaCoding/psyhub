"""Administration Domain Service (M1).

Implements core administrative business logic, RBAC role management,
staff lifecycles, platform configuration settings, announcement banners,
and immutable administrative audit action logging.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from typing import Any, Dict, List, Optional, Tuple
import uuid
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    PsychHubAPIException,
    ValidationError,
)
from backend.app.core.security import hash_password
from backend.app.modules.administration.interfaces import IAdministrationDomainService
from backend.app.modules.administration.moderation_service import moderation_service
from backend.app.modules.administration.schemas import (
    AdministrativeActionDTO,
    AnnouncementCreateRequest,
    AnnouncementDTO,
    ComplaintCreateRequest,
    ComplaintDetailDTO,
    ComplaintDTO,
    ComplaintPracticeSuspensionRequest,
    ComplaintRefundRecommendationRequest,
    ComplaintReviewCreateRequest,
    ComplaintReviewDTO,
    ComplaintStatusUpdateRequest,
    PlatformSettingDTO,
    PlatformSettingUpdateRequest,
    ProfessionalPracticeStatusResponseDTO,
    RefundRecommendedSignal,
    StaffCreateRequest,
    StaffDetailDTO,
    StaffMemberDTO,
    StaffRoleAssignmentDTO,
    StaffRoleItemDTO,
    StaffRoleRevocationDTO,
    StaffStatusHistoryItemDTO,
    StaffStatusUpdateRequest,
    StaffStatusUpdateResponseDTO,
    SupportTicketCreateRequest,
    SupportTicketDetailDTO,
    SupportTicketDTO,
    TicketAssignmentDTO,
    TicketAssignmentRequest,
    TicketMessageCreateRequest,
    TicketMessageDTO,
    TicketStatusUpdateRequest,
    UserUnlockRequest,
    UserUnlockResponseDTO,
)
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import (
    AdministrativeAction,
    Announcement,
    Complaint,
    ComplaintReview,
    PlatformSetting,
    SupportTicket,
    TicketAssignment,
    TicketMessage,
)
from psychhub_db.models.audit import DataRetentionHold
from psychhub_db.models.identity import (
    AccountStatusHistory,
    AuthSession,
    Role,
    User,
    UserProfile,
    UserRole,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
)


OPERATIONAL_STAFF_ROLES = {
    "platform_admin",
    "compliance_officer",
    "credential_verifier",
    "content_moderator",
    "support_agent",
    "complaints_officer",
    "safeguarding_lead",
    "safeguarding_officer",
    "financial_controller",
    "finance_manager",
    "operations_director",
    "communications_specialist",
}


def validate_and_serialize_setting_value(value: Any, setting_type: str) -> str:
    """Validates raw value against setting_type and serializes for database storage."""
    setting_type = setting_type.lower().strip()
    if setting_type == "string":
        if not isinstance(value, str):
            value = str(value)
        return value

    elif setting_type == "integer":
        if isinstance(value, float):
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_SETTING_TYPE_MISMATCH",
                message=f"Floating point value '{value}' cannot be stored as integer setting.",
            )
        try:
            val_str = str(value).strip()
            # If string contains decimal point, reject
            if "." in val_str:
                raise ValueError("Decimal point in integer")
            int_val = int(val_str)
            return str(int_val)
        except (ValueError, TypeError) as exc:
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_SETTING_TYPE_MISMATCH",
                message=f"Value '{value}' is not a valid integer: {str(exc)}",
            )

    elif setting_type == "boolean":
        if isinstance(value, bool):
            return "true" if value else "false"
        norm = str(value).strip().lower()
        if norm in ("true", "1", "yes", "t"):
            return "true"
        elif norm in ("false", "0", "no", "f"):
            return "false"
        raise PsychHubAPIException(
            status_code=400,
            code="ERR_SETTING_TYPE_MISMATCH",
            message=f"Value '{value}' is not a permissible boolean literal (true, false, 1, 0, yes, no).",
        )

    elif setting_type == "json":
        try:
            if isinstance(value, (dict, list)):
                return json.dumps(value, separators=(",", ":"))
            parsed = json.loads(str(value))
            return json.dumps(parsed, separators=(",", ":"))
        except (json.JSONDecodeError, TypeError) as exc:
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_SETTING_TYPE_MISMATCH",
                message=f"Value is not valid JSON: {str(exc)}",
            )

    else:
        raise PsychHubAPIException(
            status_code=400,
            code="ERR_SETTING_TYPE_MISMATCH",
            message=f"Unsupported setting type '{setting_type}'. Must be one of: string, integer, boolean, json.",
        )


class AdministrationService(IAdministrationDomainService):
    """Domain service for platform operations, staff management, settings, announcements, and audit logging."""

    # -------------------------------------------------------------------------
    # IAdministrationDomainService Implementation
    # -------------------------------------------------------------------------

    def get_setting(self, db: Session, setting_key: str, default: Optional[str] = None) -> Optional[str]:
        """Retrieve a platform setting value by key."""
        setting = db.execute(
            select(PlatformSetting).where(PlatformSetting.setting_key == setting_key)
        ).scalar_one_or_none()
        if setting is None:
            return default
        return setting.setting_value

    def is_setting_enabled(self, db: Session, setting_key: str, default: bool = False) -> bool:
        """Check if a boolean platform setting is enabled."""
        val = self.get_setting(db, setting_key)
        if val is None:
            return default
        return val.strip().lower() in ("true", "1", "yes", "t")

    def record_administrative_action(
        self,
        db: Session,
        admin_user_id: UUID,
        action_type: str,
        target_type: str,
        target_id: str,
        description: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AdministrativeAction:
        """Record an immutable administrative action audit log entry."""
        meta_str = json.dumps(metadata) if metadata is not None else None
        action = AdministrativeAction(
            admin_user_id=admin_user_id,
            action_type=action_type,
            target_type=target_type,
            target_id=target_id,
            description=description,
            metadata_json=meta_str,
            performed_at=datetime.now(timezone.utc),
        )
        db.add(action)
        db.flush()
        return action

    def is_user_staff(self, db: Session, user_id: UUID) -> bool:
        """Determine whether a user possesses at least one operational staff role."""
        staff_role_exists = db.execute(
            select(func.count(UserRole.id))
            .join(Role, UserRole.role_id == Role.id)
            .where(
                UserRole.user_id == user_id,
                Role.name.in_(OPERATIONAL_STAFF_ROLES),
            )
        ).scalar_one()
        return staff_role_exists > 0

    def has_active_retention_hold(self, db: Session, user_id: UUID) -> bool:
        """Check whether an active legal or safeguarding retention hold exists for user."""
        hold_exists = db.execute(
            select(func.count(DataRetentionHold.id)).where(
                DataRetentionHold.target_entity_id == user_id,
                DataRetentionHold.is_active.is_(True),
            )
        ).scalar_one()
        return hold_exists > 0

    # -------------------------------------------------------------------------
    # Staff Management & RBAC Operations
    # -------------------------------------------------------------------------

    def list_staff(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        role: Optional[str] = None,
        account_status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[StaffMemberDTO], int]:
        """Retrieve paginated list of staff members with filtering."""
        # Base query: user IDs having at least one staff role
        base_stmt = (
            select(User.id)
            .join(UserRole, User.id == UserRole.user_id)
            .join(Role, UserRole.role_id == Role.id)
            .outerjoin(UserProfile, User.id == UserProfile.user_id)
            .where(Role.name.in_(OPERATIONAL_STAFF_ROLES))
        )

        if role:
            base_stmt = base_stmt.where(Role.name == role.strip().lower())

        if account_status:
            base_stmt = base_stmt.where(User.account_status == account_status.strip().lower())

        if search:
            # Safely escape SQL wildcards
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            base_stmt = base_stmt.where(
                or_(
                    User.email.ilike(pattern),
                    UserProfile.first_name.ilike(pattern),
                    UserProfile.last_name.ilike(pattern),
                    UserProfile.display_name.ilike(pattern),
                )
            )

        # Count total distinct users
        subquery = base_stmt.distinct().subquery()
        count_stmt = select(func.count()).select_from(subquery)
        total_items = db.execute(count_stmt).scalar_one()

        # Query distinct users ordered by created_at desc
        users_stmt = (
            select(User)
            .where(User.id.in_(select(subquery.c.id)))
            .order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        users = db.execute(users_stmt).scalars().all()

        staff_items: List[StaffMemberDTO] = []
        for user in users:
            # Query roles for this user
            roles_stmt = (
                select(Role.name)
                .join(UserRole, Role.id == UserRole.role_id)
                .where(UserRole.user_id == user.id)
            )
            roles = list(db.execute(roles_stmt).scalars().all())

            first_name = user.profile.first_name if user.profile else ""
            last_name = user.profile.last_name if user.profile else ""
            display_name = user.profile.display_name if user.profile else None

            staff_items.append(
                StaffMemberDTO(
                    user_id=user.id,
                    email=user.email,
                    first_name=first_name,
                    last_name=last_name,
                    display_name=display_name,
                    account_status=user.account_status,
                    email_verified=user.email_verified,
                    phone_number=user.phone_number,
                    phone_verified=user.phone_verified,
                    roles=roles,
                    failed_login_attempts=user.failed_login_attempts,
                    locked_until=user.locked_until,
                    created_at=user.created_at,
                    updated_at=user.updated_at,
                )
            )

        return staff_items, total_items

    def create_staff(
        self,
        db: Session,
        payload: StaffCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> StaffMemberDTO:
        """Onboard a new operational staff member with assigned role(s)."""
        lower_email = payload.email.strip().lower()

        # 1. Email collision check
        existing_user = db.execute(
            select(User).where(func.lower(User.email) == lower_email)
        ).scalar_one_or_none()
        if existing_user is not None:
            raise ConflictError(
                code="EMAIL_ALREADY_EXISTS",
                message=f"An account with email '{payload.email}' already exists.",
            )

        # 2. Roles validation & super_admin deprecation check
        verified_roles: List[Role] = []
        for role_name in payload.roles:
            r_norm = role_name.strip().lower()
            if r_norm == "super_admin":
                raise PsychHubAPIException(
                    status_code=400,
                    code="ERR_DEPRECATED_ROLE",
                    message="The monolithic 'super_admin' role has been permanently deprecated under least-privilege governance.",
                )
            if r_norm in ("safeguarding_lead", "safeguarding_officer"):
                raise PsychHubAPIException(
                    status_code=403,
                    code="ERR_SAFEGUARDING_ISOLATION_VIOLATION",
                    message="Safeguarding roles require independent clinical governance ratification.",
                )
            role_obj = db.execute(
                select(Role).where(Role.name == r_norm)
            ).scalar_one_or_none()
            if role_obj is None:
                raise PsychHubAPIException(
                    status_code=400,
                    code="ROLE_NOT_FOUND",
                    message=f"Role '{role_name}' does not exist.",
                )
            verified_roles.append(role_obj)

        # 3. Create user
        now = datetime.now(timezone.utc)
        pwd_hash = hash_password(payload.password)
        new_user = User(
            email=lower_email,
            password_hash=pwd_hash,
            account_status=payload.account_status or "active",
            email_verified=True,
            phone_number=payload.phone_number,
            phone_verified=bool(payload.phone_number),
            failed_login_attempts=0,
            locked_until=None,
            created_at=now,
            updated_at=now,
        )
        db.add(new_user)
        db.flush()

        # 4. Create user profile
        first_name = payload.first_name.strip()
        last_name = payload.last_name.strip()
        display_name = f"{first_name} {last_name[:1]}." if last_name else first_name
        profile = UserProfile(
            user_id=new_user.id,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            timezone="Africa/Nairobi",
            locale="en",
            created_at=now,
            updated_at=now,
        )
        db.add(profile)
        db.flush()

        # 5. Assign roles
        assigned_names: List[str] = []
        for role_obj in verified_roles:
            ur = UserRole(
                user_id=new_user.id,
                role_id=role_obj.id,
                assigned_by_user_id=principal.id,
                assigned_at=now,
            )
            db.add(ur)
            assigned_names.append(role_obj.name)
        db.flush()

        # 6. Record in administrative_actions
        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="create_staff_user",
            target_type="user",
            target_id=str(new_user.id),
            description="Direct administrative onboarding of staff member",
            metadata={"roles": assigned_names, "status": new_user.account_status},
        )

        return StaffMemberDTO(
            user_id=new_user.id,
            email=new_user.email,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            account_status=new_user.account_status,
            email_verified=new_user.email_verified,
            phone_number=new_user.phone_number,
            phone_verified=new_user.phone_verified,
            roles=assigned_names,
            failed_login_attempts=0,
            locked_until=None,
            created_at=new_user.created_at,
            updated_at=new_user.updated_at,
        )

    def get_staff_detail(self, db: Session, user_id: UUID) -> StaffDetailDTO:
        """Retrieve complete staff profile, assigned roles, and status history."""
        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user is None:
            raise NotFoundError(code="USER_NOT_FOUND", message=f"User '{user_id}' was not found.")

        # Roles
        roles_stmt = (
            select(Role, UserRole.assigned_at)
            .join(UserRole, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user.id)
            .order_by(Role.name.asc())
        )
        roles_rows = db.execute(roles_stmt).all()
        role_items = [
            StaffRoleItemDTO(
                role_name=r[0].name,
                description=r[0].description,
                assigned_at=r[1],
            )
            for r in roles_rows
        ]

        # Active sessions count
        now = datetime.now(timezone.utc)
        active_sessions_count = db.execute(
            select(func.count(AuthSession.id)).where(
                AuthSession.user_id == user.id,
                AuthSession.is_revoked.is_(False),
                AuthSession.expires_at > now,
            )
        ).scalar_one()

        # Status history
        history_rows = db.execute(
            select(AccountStatusHistory)
            .where(AccountStatusHistory.user_id == user.id)
            .order_by(AccountStatusHistory.changed_at.desc())
        ).scalars().all()
        history_items = [
            StaffStatusHistoryItemDTO(
                old_status=h.old_status,
                new_status=h.new_status,
                reason=h.reason,
                changed_at=h.changed_at,
                changed_by_user_id=h.changed_by_user_id,
            )
            for h in history_rows
        ]

        first_name = user.profile.first_name if user.profile else ""
        last_name = user.profile.last_name if user.profile else ""
        display_name = user.profile.display_name if user.profile else None
        phone_number = user.phone_number

        return StaffDetailDTO(
            user_id=user.id,
            email=user.email,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            phone_number=phone_number,
            account_status=user.account_status,
            email_verified=user.email_verified,
            phone_verified=user.phone_verified,
            failed_login_attempts=user.failed_login_attempts,
            locked_until=user.locked_until,
            roles=role_items,
            active_sessions_count=active_sessions_count,
            status_history=history_items,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def update_staff_status(
        self,
        db: Session,
        user_id: UUID,
        payload: StaffStatusUpdateRequest,
        principal: AuthenticatedPrincipal,
    ) -> StaffStatusUpdateResponseDTO:
        """Mutate user account status with anti-self-modification, legal hold, and session killswitch guards."""
        # 1. Anti-Self-Modification Guard
        if str(user_id) == str(principal.id):
            raise AuthorizationError(
                code="ERR_SELF_MODIFICATION_PROHIBITED",
                message="Staff members cannot modify their own account status.",
            )

        # 2. Query target user
        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user is None:
            raise NotFoundError(code="USER_NOT_FOUND", message=f"User '{user_id}' was not found.")

        # 3. Absolute Legal Hold Block on Deactivation
        if payload.status == "deactivated":
            if self.has_active_retention_hold(db, user_id):
                raise ConflictError(
                    code="ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION",
                    message="Account deactivation is legally blocked by active retention hold pursuant to Kenya DPA Section 40 and Children Act.",
                )

        # 4. Last Platform Admin Protection
        if payload.status in ("suspended", "deactivated"):
            # Check if target user has platform_admin
            has_admin = db.execute(
                select(func.count(UserRole.id))
                .join(Role, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user_id, Role.name == "platform_admin")
            ).scalar_one() > 0
            if has_admin and user.account_status == "active":
                active_admins_count = db.execute(
                    select(func.count(func.distinct(User.id)))
                    .join(UserRole, User.id == UserRole.user_id)
                    .join(Role, UserRole.role_id == Role.id)
                    .where(Role.name == "platform_admin", User.account_status == "active")
                ).scalar_one()
                if active_admins_count <= 1:
                    raise PsychHubAPIException(
                        status_code=400,
                        code="ERR_LAST_ADMIN_REVOCATION_PROHIBITED",
                        message="Cannot suspend or deactivate the sole remaining active platform administrator.",
                    )

        now = datetime.now(timezone.utc)
        prev_status = user.account_status

        # 5. Mutate account_status
        user.account_status = payload.status
        user.updated_at = now

        # 6. Record status history
        hist = AccountStatusHistory(
            user_id=user.id,
            old_status=prev_status,
            new_status=payload.status,
            reason=payload.reason,
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(hist)

        # 7. Session Invalidation Killswitch
        sessions_revoked = 0
        if payload.status in ("suspended", "deactivated") or payload.revoke_all_sessions:
            sessions_revoked = IdentityService.revoke_all_user_sessions(
                db=db,
                user_id=user.id,
                reason=f"Administrative account {payload.status}: {payload.reason}",
            )

        db.flush()

        # 8. Record in administrative_actions
        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="update_staff_status",
            target_type="user",
            target_id=str(user.id),
            description=payload.reason,
            metadata={
                "previous_status": prev_status,
                "new_status": payload.status,
                "sessions_revoked": sessions_revoked,
            },
        )

        return StaffStatusUpdateResponseDTO(
            user_id=user.id,
            previous_status=prev_status,
            current_status=payload.status,
            sessions_revoked=sessions_revoked,
            reason=payload.reason,
            updated_at=now,
        )

    def assign_role(
        self,
        db: Session,
        user_id: UUID,
        role_name: str,
        principal: AuthenticatedPrincipal,
    ) -> StaffRoleAssignmentDTO:
        """Grant an operational role to a user with anti-self-elevation and superadmin deprecation enforcement."""
        # 1. Anti-Self-Elevation Guard
        if str(user_id) == str(principal.id):
            raise AuthorizationError(
                code="ERR_SELF_ROLE_ELEVATION_PROHIBITED",
                message="Self-role assignment or elevation is strictly prohibited by administrative separation of duties.",
            )

        role_norm = role_name.strip().lower()

        # 2. Superadmin Deprecation Guard
        if role_norm == "super_admin":
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_DEPRECATED_ROLE",
                message="The monolithic 'super_admin' role has been permanently deprecated under least-privilege governance.",
            )

        # 3. Safeguarding Isolation Guard
        if role_norm in ("safeguarding_lead", "safeguarding_officer"):
            raise AuthorizationError(
                code="ERR_SAFEGUARDING_ISOLATION_VIOLATION",
                message="Safeguarding roles require independent clinical governance ratification and cannot be assigned via standard administration.",
            )

        # 4. Target User Lookup
        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user is None:
            raise NotFoundError(code="USER_NOT_FOUND", message=f"User '{user_id}' was not found.")

        # 5. Role Lookup
        role_obj = db.execute(select(Role).where(Role.name == role_norm)).scalar_one_or_none()
        if role_obj is None:
            raise PsychHubAPIException(
                status_code=400,
                code="ROLE_NOT_FOUND",
                message=f"Role '{role_name}' does not exist.",
            )

        # 6. Duplicate Assignment Guard
        existing = db.execute(
            select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == role_obj.id)
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(
                code="DUPLICATE_ROLE_ASSIGNMENT",
                message=f"Target user already holds role '{role_name}'.",
            )

        # 7. Insert UserRole
        now = datetime.now(timezone.utc)
        ur = UserRole(
            user_id=user_id,
            role_id=role_obj.id,
            assigned_by_user_id=principal.id,
            assigned_at=now,
        )
        db.add(ur)
        db.flush()

        # 8. Query all roles held by user
        all_roles_stmt = (
            select(Role.name)
            .join(UserRole, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.name.asc())
        )
        all_roles = list(db.execute(all_roles_stmt).scalars().all())

        # 9. Record in administrative_actions
        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="assign_role",
            target_type="user",
            target_id=str(user_id),
            description=f"Assigned role '{role_norm}' to user",
            metadata={"role_name": role_norm, "role_id": str(role_obj.id)},
        )

        return StaffRoleAssignmentDTO(
            user_id=user_id,
            assigned_role=role_norm,
            assigned_at=now,
            assigned_by_user_id=principal.id,
            all_roles=all_roles,
        )

    def revoke_role(
        self,
        db: Session,
        user_id: UUID,
        role_name: str,
        principal: AuthenticatedPrincipal,
    ) -> StaffRoleRevocationDTO:
        """Revoke an operational role from a staff member with last-admin protection."""
        # 1. Anti-Self-Revocation Guard
        if str(user_id) == str(principal.id):
            raise AuthorizationError(
                code="ERR_SELF_ROLE_ELEVATION_PROHIBITED",
                message="Staff members cannot modify or revoke their own roles.",
            )

        role_norm = role_name.strip().lower()

        # 2. Target User Lookup
        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user is None:
            raise NotFoundError(code="USER_NOT_FOUND", message=f"User '{user_id}' was not found.")

        # 3. Role Lookup
        role_obj = db.execute(select(Role).where(Role.name == role_norm)).scalar_one_or_none()
        if role_obj is None:
            raise NotFoundError(code="ROLE_NOT_FOUND", message=f"Role '{role_name}' does not exist.")

        # 4. Last Admin Protection
        if role_norm == "platform_admin" and user.account_status == "active":
            admin_count = db.execute(
                select(func.count(func.distinct(User.id)))
                .join(UserRole, User.id == UserRole.user_id)
                .join(Role, UserRole.role_id == Role.id)
                .where(Role.name == "platform_admin", User.account_status == "active")
            ).scalar_one()
            if admin_count <= 1:
                raise PsychHubAPIException(
                    status_code=400,
                    code="ERR_LAST_ADMIN_REVOCATION_PROHIBITED",
                    message="Cannot revoke role from the sole remaining active platform administrator.",
                )

        # 5. UserRole Existence
        ur = db.execute(
            select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == role_obj.id)
        ).scalar_one_or_none()
        if ur is None:
            raise NotFoundError(
                code="ROLE_NOT_ASSIGNED",
                message=f"Role '{role_name}' is not assigned to target user.",
            )

        # 6. Delete UserRole
        db.delete(ur)
        db.flush()

        # 7. Remaining roles
        all_roles_stmt = (
            select(Role.name)
            .join(UserRole, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.name.asc())
        )
        remaining_roles = list(db.execute(all_roles_stmt).scalars().all())

        # 8. Record in administrative_actions
        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="revoke_role",
            target_type="user",
            target_id=str(user_id),
            description=f"Revoked role '{role_norm}' from staff member",
            metadata={"revoked_role": role_norm},
        )

        return StaffRoleRevocationDTO(
            user_id=user_id,
            revoked_role=role_norm,
            remaining_roles=remaining_roles,
            message="Role successfully revoked.",
        )

    # -------------------------------------------------------------------------
    # Account Lockout Reset
    # -------------------------------------------------------------------------

    def unlock_user(
        self,
        db: Session,
        user_id: UUID,
        payload: UserUnlockRequest,
        principal: AuthenticatedPrincipal,
    ) -> UserUnlockResponseDTO:
        """Administrative brute-force lockout reset following out-of-band identity verification."""
        # 1. Anti-Self-Unlock Guard
        if str(user_id) == str(principal.id):
            raise AuthorizationError(
                code="ERR_SELF_UNLOCK_PROHIBITED",
                message="Staff members cannot self-unlock their own account.",
            )

        # 2. Target User Lookup
        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user is None:
            raise NotFoundError(code="USER_NOT_FOUND", message=f"User '{user_id}' was not found.")

        # 3. Reset failed login attempts and unlock
        now = datetime.now(timezone.utc)
        user.failed_login_attempts = 0
        user.locked_until = None
        user.updated_at = now
        db.flush()

        # 4. Record in administrative_actions
        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="unlock_user_account",
            target_type="user",
            target_id=str(user_id),
            description=payload.reason or "Administrative lockout reset following identity verification",
            metadata={
                "verification_method": payload.verification_method,
                "verification_reference": payload.verification_reference,
            },
        )

        return UserUnlockResponseDTO(
            user_id=user_id,
            failed_login_attempts=0,
            locked_until=None,
            account_unlocked=True,
            message="User account successfully unlocked.",
        )

    # -------------------------------------------------------------------------
    # Platform Configuration Settings
    # -------------------------------------------------------------------------

    def list_settings(
        self,
        db: Session,
        setting_type: Optional[str] = None,
        prefix: Optional[str] = None,
        include_sensitive: bool = False,
    ) -> List[PlatformSettingDTO]:
        """List platform settings with automatic secret masking."""
        stmt = select(PlatformSetting).order_by(PlatformSetting.setting_key.asc())

        if setting_type:
            stmt = stmt.where(PlatformSetting.setting_type == setting_type.strip().lower())

        if prefix:
            stmt = stmt.where(PlatformSetting.setting_key.startswith(prefix.strip()))

        settings = db.execute(stmt).scalars().all()

        results: List[PlatformSettingDTO] = []
        for s in settings:
            val = s.setting_value
            if s.is_sensitive and not include_sensitive:
                val = "********"

            results.append(
                PlatformSettingDTO(
                    id=s.id,
                    setting_key=s.setting_key,
                    setting_value=val,
                    setting_type=s.setting_type,
                    description=s.description,
                    is_sensitive=s.is_sensitive,
                    updated_by_user_id=s.updated_by_user_id,
                    created_at=s.created_at,
                    updated_at=s.updated_at,
                )
            )

        return results

    def update_setting(
        self,
        db: Session,
        setting_key: str,
        payload: PlatformSettingUpdateRequest,
        principal: AuthenticatedPrincipal,
    ) -> PlatformSettingDTO:
        """Create or update a typed platform setting with secret mask preservation and audit logging."""
        # 1. Type validation and serialization
        # Check if updating sensitive setting with mask literal "********"
        existing = db.execute(
            select(PlatformSetting).where(PlatformSetting.setting_key == setting_key)
        ).scalar_one_or_none()

        final_value: str
        if existing is not None and existing.is_sensitive and payload.setting_value == "********":
            # Preserve existing secret
            final_value = existing.setting_value
        else:
            final_value = validate_and_serialize_setting_value(payload.setting_value, payload.setting_type)

        now = datetime.now(timezone.utc)
        if existing is not None:
            existing.setting_value = final_value
            existing.setting_type = payload.setting_type
            if payload.description is not None:
                existing.description = payload.description
            existing.is_sensitive = payload.is_sensitive
            existing.updated_by_user_id = principal.id
            existing.updated_at = now
            setting_obj = existing
        else:
            setting_obj = PlatformSetting(
                setting_key=setting_key,
                setting_value=final_value,
                setting_type=payload.setting_type,
                description=payload.description,
                is_sensitive=payload.is_sensitive,
                updated_by_user_id=principal.id,
                created_at=now,
                updated_at=now,
            )
            db.add(setting_obj)

        db.flush()

        # 2. Record administrative action without leaking secrets
        if payload.is_sensitive:
            checksum = hashlib.sha256(final_value.encode()).hexdigest()
            meta = {
                "is_sensitive": True,
                "checksum": checksum,
                "setting_type": payload.setting_type,
            }
        else:
            meta = {
                "new_value": final_value,
                "setting_type": payload.setting_type,
            }

        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="update_platform_setting",
            target_type="platform_setting",
            target_id=setting_key,
            description=f"Updated platform setting '{setting_key}'",
            metadata=meta,
        )

        # 3. Response masks value if sensitive
        resp_value = "********" if setting_obj.is_sensitive else setting_obj.setting_value
        return PlatformSettingDTO(
            id=setting_obj.id,
            setting_key=setting_obj.setting_key,
            setting_value=resp_value,
            setting_type=setting_obj.setting_type,
            description=setting_obj.description,
            is_sensitive=setting_obj.is_sensitive,
            updated_by_user_id=setting_obj.updated_by_user_id,
            created_at=setting_obj.created_at,
            updated_at=setting_obj.updated_at,
        )

    # -------------------------------------------------------------------------
    # Platform Announcements
    # -------------------------------------------------------------------------

    def list_announcements(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        announcement_type: Optional[str] = None,
        target_audience: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Tuple[List[AnnouncementDTO], int]:
        """Administrative announcement directory query."""
        stmt = select(Announcement)

        if announcement_type:
            stmt = stmt.where(Announcement.announcement_type == announcement_type.strip().lower())

        if target_audience:
            stmt = stmt.where(Announcement.target_audience == target_audience.strip().lower())

        if is_active is not None:
            stmt = stmt.where(Announcement.is_active == is_active)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_items = db.execute(count_stmt).scalar_one()

        items_stmt = (
            stmt.order_by(Announcement.starts_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        announcements = db.execute(items_stmt).scalars().all()

        results = [
            AnnouncementDTO(
                id=a.id,
                title=a.title,
                body=a.body,
                announcement_type=a.announcement_type,
                target_audience=a.target_audience,
                is_active=a.is_active,
                starts_at=a.starts_at,
                ends_at=a.ends_at,
                created_by_user_id=a.created_by_user_id,
                created_at=a.created_at,
            )
            for a in announcements
        ]
        return results, total_items

    def list_active_announcements(
        self,
        db: Session,
        user_cohort: str = "all",
    ) -> List[AnnouncementDTO]:
        """Query active announcements filtered by temporal validity and user cohort."""
        now = datetime.now(timezone.utc)
        stmt = (
            select(Announcement)
            .where(
                Announcement.is_active.is_(True),
                Announcement.starts_at <= now,
                or_(Announcement.ends_at.is_(None), Announcement.ends_at > now),
            )
        )

        if user_cohort == "all":
            stmt = stmt.where(Announcement.target_audience == "all")
        else:
            stmt = stmt.where(Announcement.target_audience.in_(["all", user_cohort]))

        announcements = db.execute(stmt.order_by(Announcement.starts_at.desc())).scalars().all()

        return [
            AnnouncementDTO(
                id=a.id,
                title=a.title,
                body=a.body,
                announcement_type=a.announcement_type,
                target_audience=a.target_audience,
                is_active=a.is_active,
                starts_at=a.starts_at,
                ends_at=a.ends_at,
                created_by_user_id=a.created_by_user_id,
                created_at=a.created_at,
            )
            for a in announcements
        ]

    def create_announcement(
        self,
        db: Session,
        payload: AnnouncementCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> AnnouncementDTO:
        """Create and publish a system announcement with audience segmentation."""
        # 1. Time range check
        if payload.ends_at is not None and payload.ends_at <= payload.starts_at:
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_INVALID_TIME_RANGE",
                message="ends_at must be strictly greater than starts_at.",
            )

        now = datetime.now(timezone.utc)
        ann = Announcement(
            title=payload.title.strip(),
            body=payload.body.strip(),
            announcement_type=payload.announcement_type,
            target_audience=payload.target_audience,
            is_active=payload.is_active,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            created_by_user_id=principal.id,
            created_at=now,
        )
        db.add(ann)
        db.flush()

        # 2. Record administrative action
        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="create_announcement",
            target_type="announcement",
            target_id=str(ann.id),
            description=f"Created {payload.announcement_type} announcement for audience {payload.target_audience}",
            metadata={
                "title": payload.title,
                "type": payload.announcement_type,
                "audience": payload.target_audience,
            },
        )

        return AnnouncementDTO(
            id=ann.id,
            title=ann.title,
            body=ann.body,
            announcement_type=ann.announcement_type,
            target_audience=ann.target_audience,
            is_active=ann.is_active,
            starts_at=ann.starts_at,
            ends_at=ann.ends_at,
            created_by_user_id=ann.created_by_user_id,
            created_at=ann.created_at,
        )

    # -------------------------------------------------------------------------
    # Administrative Actions Log
    # -------------------------------------------------------------------------

    def list_administrative_actions(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        admin_user_id: Optional[UUID] = None,
        action_type: Optional[str] = None,
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> Tuple[List[AdministrativeActionDTO], int]:
        """Query immutable administrative action audit log with index-backed filters."""
        stmt = select(AdministrativeAction)

        if admin_user_id:
            stmt = stmt.where(AdministrativeAction.admin_user_id == admin_user_id)

        if action_type:
            stmt = stmt.where(AdministrativeAction.action_type == action_type.strip())

        if target_type:
            stmt = stmt.where(AdministrativeAction.target_type == target_type.strip())

        if target_id:
            stmt = stmt.where(AdministrativeAction.target_id == target_id.strip())

        if from_date:
            stmt = stmt.where(AdministrativeAction.performed_at >= from_date)

        if to_date:
            stmt = stmt.where(AdministrativeAction.performed_at <= to_date)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_items = db.execute(count_stmt).scalar_one()

        items_stmt = (
            stmt.order_by(AdministrativeAction.performed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        actions = db.execute(items_stmt).scalars().all()

        results = [
            AdministrativeActionDTO(
                id=a.id,
                admin_user_id=a.admin_user_id,
                action_type=a.action_type,
                target_type=a.target_type,
                target_id=a.target_id,
                description=a.description,
                metadata_json=a.metadata_json,
                performed_at=a.performed_at,
            )
            for a in actions
        ]
        return results, total_items

    # =========================================================================
    # Milestone M3: Support Ticket Lifecycle & Dynamic SLAs (Features 16–18)
    # =========================================================================

    SLA_CONFIG = {
        "urgent": {"resolution_hours": 4, "first_response_hours": 1},
        "high": {"resolution_hours": 8, "first_response_hours": 4},
        "medium": {"resolution_hours": 24, "first_response_hours": 12},
        "low": {"resolution_hours": 48, "first_response_hours": 24},
    }

    VALID_TICKET_STATUS_TRANSITIONS = {
        "open": {"in_progress", "resolved", "closed"},
        "in_progress": {"awaiting_user", "resolved", "closed"},
        "awaiting_user": {"in_progress", "resolved", "closed"},
        "resolved": {"open", "closed"},
        "closed": set(),
    }

    def generate_ticket_reference(self, db: Session, prefix: str = "TICK") -> str:
        """Generates collision-resistant unique reference (e.g. TICK-YYYYMMDD-XXXXXX)."""
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        for _ in range(10):
            suffix = secrets.token_hex(3).upper()
            ref = f"{prefix}-{date_str}-{suffix}"
            exists = db.execute(
                select(SupportTicket.id).where(SupportTicket.ticket_reference == ref)
            ).scalar_one_or_none()
            if not exists:
                return ref
        return f"{prefix}-{date_str}-{uuid.uuid4().hex[:6].upper()}"

    def calculate_ticket_sla_metrics(self, ticket: SupportTicket) -> Dict[str, Any]:
        """Dynamically computes SLA target deadlines, breach indicators, and time remaining."""
        prio = ticket.priority.lower() if ticket.priority else "medium"
        cfg = self.SLA_CONFIG.get(prio, self.SLA_CONFIG["medium"])
        created = ticket.created_at if ticket.created_at.tzinfo else ticket.created_at.replace(tzinfo=timezone.utc)
        res_due = created + timedelta(hours=cfg["resolution_hours"])
        resp_due = created + timedelta(hours=cfg["first_response_hours"])
        now = datetime.now(timezone.utc)

        is_breached = (ticket.status not in ("resolved", "closed")) and (now > res_due)
        remaining = max(0, int((res_due - now).total_seconds())) if not is_breached else 0

        total_sec = timedelta(hours=cfg["resolution_hours"]).total_seconds()
        elapsed_sec = (now - created).total_seconds()
        elapsed_pct = (elapsed_sec / total_sec) * 100.0 if total_sec > 0 else 0.0

        if is_breached:
            sla_status = "breached"
        elif elapsed_pct >= 80.0 and ticket.status not in ("resolved", "closed"):
            sla_status = "approaching_breach"
        else:
            sla_status = "within_sla"

        return {
            "sla_target_hours": cfg["resolution_hours"],
            "first_response_due_at": resp_due,
            "resolution_due_at": res_due,
            "is_sla_breached": is_breached,
            "sla_status": sla_status,
            "time_remaining_seconds": remaining,
        }

    def _ticket_to_dto(self, ticket: SupportTicket) -> SupportTicketDTO:
        sla = self.calculate_ticket_sla_metrics(ticket)
        return SupportTicketDTO(
            id=ticket.id,
            ticket_reference=ticket.ticket_reference,
            reporter_user_id=ticket.reporter_user_id,
            category=ticket.category,
            priority=ticket.priority,
            subject=ticket.subject,
            description=ticket.description,
            status=ticket.status,
            resolution_notes=ticket.resolution_notes,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
            resolved_at=ticket.resolved_at,
            sla_target_hours=sla["sla_target_hours"],
            first_response_due_at=sla["first_response_due_at"],
            resolution_due_at=sla["resolution_due_at"],
            is_sla_breached=sla["is_sla_breached"],
            sla_status=sla["sla_status"],
            time_remaining_seconds=sla["time_remaining_seconds"],
        )

    def create_ticket(
        self, db: Session, payload: SupportTicketCreateRequest, reporter_id: UUID
    ) -> SupportTicketDTO:
        """Ingests a new support ticket and sets initial status to open."""
        ref = self.generate_ticket_reference(db, prefix="TICK")
        now = datetime.now(timezone.utc)
        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference=ref,
            reporter_user_id=reporter_id,
            category=payload.category,
            priority=payload.priority,
            subject=payload.subject,
            description=payload.description,
            status="open",
            created_at=now,
            updated_at=now,
        )
        db.add(ticket)
        db.flush()
        return self._ticket_to_dto(ticket)

    def list_tickets(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        assigned_agent_id: Optional[UUID] = None,
    ) -> Tuple[List[SupportTicketDTO], int]:
        """Lists tickets with role-based scoping (clients/pros see only own tickets; staff see all)."""
        stmt = select(SupportTicket)
        is_staff = (
            principal.has_role("support_agent")
            or principal.has_role("platform_admin")
            or principal.has_role("complaints_officer")
        )

        if not is_staff:
            stmt = stmt.where(SupportTicket.reporter_user_id == principal.id)

        if status:
            stmt = stmt.where(SupportTicket.status == status)
        if priority:
            stmt = stmt.where(SupportTicket.priority == priority)
        if category:
            stmt = stmt.where(SupportTicket.category == category)
        if assigned_agent_id:
            stmt = stmt.join(TicketAssignment).where(
                TicketAssignment.agent_user_id == assigned_agent_id,
                TicketAssignment.is_active.is_(True),
            )

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.execute(count_stmt).scalar_one()

        tickets = (
            db.execute(
                stmt.order_by(SupportTicket.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [self._ticket_to_dto(t) for t in tickets], total

    def get_ticket_detail(
        self, db: Session, ticket_id: UUID, principal: AuthenticatedPrincipal
    ) -> SupportTicketDetailDTO:
        """Retrieves ticket detail with strict internal notes isolation."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        is_staff = (
            principal.has_role("support_agent")
            or principal.has_role("platform_admin")
            or principal.has_role("complaints_officer")
        )

        if not is_staff and ticket.reporter_user_id != principal.id:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        msg_stmt = select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
        if not is_staff:
            msg_stmt = msg_stmt.where(TicketMessage.is_internal_note.is_(False))
        messages = db.execute(msg_stmt.order_by(TicketMessage.created_at.asc())).scalars().all()

        assignments = (
            db.execute(
                select(TicketAssignment)
                .where(TicketAssignment.ticket_id == ticket.id)
                .order_by(TicketAssignment.assigned_at.desc())
            )
            .scalars()
            .all()
        )
        active_assign = next((a for a in assignments if a.is_active), None)

        sla = self.calculate_ticket_sla_metrics(ticket)
        return SupportTicketDetailDTO(
            id=ticket.id,
            ticket_reference=ticket.ticket_reference,
            reporter_user_id=ticket.reporter_user_id,
            category=ticket.category,
            priority=ticket.priority,
            subject=ticket.subject,
            description=ticket.description,
            status=ticket.status,
            resolution_notes=ticket.resolution_notes,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
            resolved_at=ticket.resolved_at,
            sla_target_hours=sla["sla_target_hours"],
            first_response_due_at=sla["first_response_due_at"],
            resolution_due_at=sla["resolution_due_at"],
            is_sla_breached=sla["is_sla_breached"],
            sla_status=sla["sla_status"],
            time_remaining_seconds=sla["time_remaining_seconds"],
            messages=[
                TicketMessageDTO(
                    id=m.id,
                    ticket_id=m.ticket_id,
                    sender_user_id=m.sender_user_id,
                    message_body=m.message_body,
                    is_internal_note=m.is_internal_note,
                    created_at=m.created_at,
                )
                for m in messages
            ],
            active_assignment=(
                TicketAssignmentDTO(
                    id=active_assign.id,
                    ticket_id=active_assign.ticket_id,
                    agent_user_id=active_assign.agent_user_id,
                    assigned_by_user_id=active_assign.assigned_by_user_id,
                    is_active=active_assign.is_active,
                    assigned_at=active_assign.assigned_at,
                )
                if active_assign
                else None
            ),
            assignment_history=[
                TicketAssignmentDTO(
                    id=a.id,
                    ticket_id=a.ticket_id,
                    agent_user_id=a.agent_user_id,
                    assigned_by_user_id=a.assigned_by_user_id,
                    is_active=a.is_active,
                    assigned_at=a.assigned_at,
                )
                for a in assignments
            ],
        )

    def update_ticket_status(
        self,
        db: Session,
        ticket_id: UUID,
        payload: TicketStatusUpdateRequest,
        principal: AuthenticatedPrincipal,
    ) -> SupportTicketDTO:
        """Updates lifecycle status enforcing valid state machine and resolution notes requirement."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        if ticket.status == "closed":
            raise ConflictError(
                code="ERR_TICKET_CLOSED", message="Ticket is permanently closed and cannot be modified."
            )

        allowed = self.VALID_TICKET_STATUS_TRANSITIONS.get(ticket.status, set())
        if payload.status not in allowed:
            raise ConflictError(
                code="ERR_INVALID_TRANSITION",
                message=f"Transition from '{ticket.status}' to '{payload.status}' is not permitted.",
            )

        if payload.status == "resolved":
            if not payload.resolution_notes or len(payload.resolution_notes.strip()) < 5:
                raise ValidationError(
                    code="ERR_RESOLUTION_NOTES_REQUIRED",
                    message="Resolution notes are mandatory and must be at least 5 characters when resolving a ticket.",
                )
            ticket.resolution_notes = payload.resolution_notes.strip()
            ticket.resolved_at = datetime.now(timezone.utc)
        elif payload.status == "open":
            ticket.resolved_at = None

        ticket.status = payload.status
        ticket.updated_at = datetime.now(timezone.utc)
        db.flush()
        return self._ticket_to_dto(ticket)

    def assign_ticket(
        self,
        db: Session,
        ticket_id: UUID,
        agent_user_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> TicketAssignmentDTO:
        """Assigns ticket to support staff, validating operational role and deactivating prior assignments."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        target_user = db.get(User, agent_user_id)
        if not target_user:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND", message=f"Target agent '{agent_user_id}' not found."
            )

        target_roles = (
            db.execute(
                select(Role.name)
                .join(UserRole, Role.id == UserRole.role_id)
                .where(UserRole.user_id == agent_user_id)
            )
            .scalars()
            .all()
        )

        if not any(r in ("support_agent", "platform_admin") for r in target_roles):
            raise ValidationError(
                code="ERR_INVALID_ASSIGNEE_ROLE",
                message="Ticket assignee must hold either 'support_agent' or 'platform_admin' role.",
            )

        db.execute(
            update(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket.id, TicketAssignment.is_active.is_(True))
            .values(is_active=False)
        )

        new_assignment = TicketAssignment(
            id=uuid.uuid4(),
            ticket_id=ticket.id,
            agent_user_id=agent_user_id,
            assigned_by_user_id=principal.id,
            is_active=True,
            assigned_at=datetime.now(timezone.utc),
        )
        db.add(new_assignment)

        if ticket.status == "open":
            ticket.status = "in_progress"
            ticket.updated_at = datetime.now(timezone.utc)

        db.flush()
        return TicketAssignmentDTO(
            id=new_assignment.id,
            ticket_id=new_assignment.ticket_id,
            agent_user_id=new_assignment.agent_user_id,
            assigned_by_user_id=new_assignment.assigned_by_user_id,
            is_active=new_assignment.is_active,
            assigned_at=new_assignment.assigned_at,
        )

    def claim_ticket(
        self, db: Session, ticket_id: UUID, principal: AuthenticatedPrincipal
    ) -> TicketAssignmentDTO:
        """Assigns ticket directly to the calling staff member."""
        return self.assign_ticket(
            db=db, ticket_id=ticket_id, agent_user_id=principal.id, principal=principal
        )

    def append_ticket_message(
        self,
        db: Session,
        ticket_id: UUID,
        payload: TicketMessageCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> TicketMessageDTO:
        """Appends threaded message with strict internal note authorization check."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        if ticket.status == "closed":
            raise ConflictError(
                code="ERR_TICKET_CLOSED", message="Cannot post messages to a closed ticket."
            )

        is_staff = (
            principal.has_role("support_agent")
            or principal.has_role("platform_admin")
            or principal.has_role("complaints_officer")
        )

        if not is_staff and ticket.reporter_user_id != principal.id:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        if payload.is_internal_note and not is_staff:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Internal staff notes can only be created by support staff or platform administrators.",
            )

        now = datetime.now(timezone.utc)
        msg = TicketMessage(
            id=uuid.uuid4(),
            ticket_id=ticket.id,
            sender_user_id=principal.id,
            message_body=payload.message_body,
            is_internal_note=payload.is_internal_note,
            created_at=now,
        )
        db.add(msg)

        if not payload.is_internal_note:
            if is_staff and ticket.status in ("open", "in_progress"):
                ticket.status = "awaiting_user"
                ticket.updated_at = now
            elif not is_staff and ticket.status == "awaiting_user":
                ticket.status = "in_progress"
                ticket.updated_at = now

        db.flush()
        return TicketMessageDTO(
            id=msg.id,
            ticket_id=msg.ticket_id,
            sender_user_id=msg.sender_user_id,
            message_body=msg.message_body,
            is_internal_note=msg.is_internal_note,
            created_at=msg.created_at,
        )

    def reopen_ticket(
        self, db: Session, ticket_id: UUID, principal: AuthenticatedPrincipal
    ) -> SupportTicketDTO:
        """Reopens a resolved ticket within allowed window."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        is_staff = (
            principal.has_role("support_agent")
            or principal.has_role("platform_admin")
            or principal.has_role("complaints_officer")
        )
        if not is_staff and ticket.reporter_user_id != principal.id:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND", message=f"SupportTicket '{ticket_id}' not found."
            )

        if ticket.status != "resolved":
            raise ConflictError(
                code="ERR_CANNOT_REOPEN", message=f"Only resolved tickets can be reopened (current: '{ticket.status}')."
            )

        ticket.status = "open"
        ticket.resolved_at = None
        ticket.updated_at = datetime.now(timezone.utc)
        db.flush()
        return self._ticket_to_dto(ticket)

    # =========================================================================
    # Milestone M3: Formal Complaints & Disciplinary Sanctions (Features 19–20)
    # =========================================================================

    def generate_complaint_reference(self, db: Session, prefix: str = "CMP") -> str:
        """Generates collision-resistant unique reference (e.g. CMP-YYYYMMDD-XXXXXX)."""
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        for _ in range(10):
            suffix = secrets.token_hex(3).upper()
            ref = f"{prefix}-{date_str}-{suffix}"
            exists = db.execute(
                select(Complaint.id).where(Complaint.complaint_reference == ref)
            ).scalar_one_or_none()
            if not exists:
                return ref
        return f"{prefix}-{date_str}-{uuid.uuid4().hex[:6].upper()}"

    def _complaint_to_dto(self, complaint: Complaint) -> ComplaintDTO:
        return ComplaintDTO(
            id=complaint.id,
            complaint_reference=complaint.complaint_reference,
            complainant_user_id=complaint.complainant_user_id,
            respondent_user_id=complaint.respondent_user_id,
            complaint_category=complaint.complaint_category,
            description=complaint.description,
            status=complaint.status,
            resolution_notes=complaint.resolution_notes,
            created_at=complaint.created_at,
            updated_at=complaint.updated_at,
            resolved_at=complaint.resolved_at,
        )

    def create_complaint(
        self,
        db: Session,
        payload: ComplaintCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> ComplaintDTO:
        """Ingests a formal grievance against a platform participant."""
        is_staff = (
            principal.has_role("platform_admin")
            or principal.has_role("complaints_officer")
            or principal.has_role("compliance_officer")
            or principal.has_role("support_agent")
        )
        if payload.complainant_user_id and payload.complainant_user_id != principal.id and not is_staff:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Non-staff callers cannot file complaints on behalf of another user.",
            )
        complainant_id = payload.complainant_user_id or principal.id
        if complainant_id == payload.respondent_user_id:
            raise ValidationError(
                code="ERR_SELF_COMPLAINT",
                message="Complainant and respondent cannot be the same user.",
            )

        respondent = db.get(User, payload.respondent_user_id)
        if not respondent:
            raise NotFoundError(
                code="ERR_RESPONDENT_NOT_FOUND",
                message=f"Respondent user '{payload.respondent_user_id}' does not exist.",
            )

        description_text = payload.description
        if payload.evidence_attachments:
            attachments_str = "\n".join(f"- {att}" for att in payload.evidence_attachments)
            description_text += f"\n\nEvidence Attachments:\n{attachments_str}"

        ref = self.generate_complaint_reference(db, prefix="CMP")
        now = datetime.now(timezone.utc)
        complaint = Complaint(
            id=uuid.uuid4(),
            complaint_reference=ref,
            complainant_user_id=complainant_id,
            respondent_user_id=payload.respondent_user_id,
            complaint_category=payload.complaint_category,
            description=description_text,
            status="submitted",
            created_at=now,
            updated_at=now,
        )
        db.add(complaint)
        db.flush()

        self.record_administrative_action(
            db=db,
            admin_user_id=complainant_id,
            action_type="complaint_submitted",
            target_type="complaint",
            target_id=str(complaint.id),
            description=f"Complaint {ref} submitted against respondent {payload.respondent_user_id}.",
            metadata={"complaint_reference": ref, "complaint_category": payload.complaint_category},
        )

        return self._complaint_to_dto(complaint)

    def list_complaints(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        complaint_category: Optional[str] = None,
        respondent_user_id: Optional[UUID] = None,
        complainant_user_id: Optional[UUID] = None,
    ) -> Tuple[List[ComplaintDTO], int]:
        """Lists complaints with role-based scoping (staff view all; users view their own)."""
        stmt = select(Complaint)
        is_staff = (
            principal.has_role("complaints_officer")
            or principal.has_role("compliance_officer")
            or principal.has_role("platform_admin")
        )

        if not is_staff:
            stmt = stmt.where(
                or_(
                    Complaint.complainant_user_id == principal.id,
                    Complaint.respondent_user_id == principal.id,
                )
            )

        if status:
            mapped_status = (
                "under_review"
                if status == "under_investigation"
                else ("escalated" if status == "action_proposed" else status)
            )
            stmt = stmt.where(Complaint.status == mapped_status)
        if complaint_category:
            stmt = stmt.where(Complaint.complaint_category == complaint_category)
        if respondent_user_id:
            stmt = stmt.where(Complaint.respondent_user_id == respondent_user_id)
        if complainant_user_id:
            stmt = stmt.where(Complaint.complainant_user_id == complainant_user_id)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.execute(count_stmt).scalar_one()

        items = (
            db.execute(
                stmt.order_by(Complaint.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [self._complaint_to_dto(c) for c in items], total

    def get_complaint_detail(
        self, db: Session, complaint_id: UUID, principal: AuthenticatedPrincipal
    ) -> ComplaintDetailDTO:
        """Retrieves complaint detail including full review history."""
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            raise NotFoundError(
                code="ERR_COMPLAINT_NOT_FOUND",
                message=f"Complaint '{complaint_id}' not found.",
            )

        is_staff = (
            principal.has_role("complaints_officer")
            or principal.has_role("compliance_officer")
            or principal.has_role("platform_admin")
        )
        is_party = (
            complaint.complainant_user_id == principal.id
            or complaint.respondent_user_id == principal.id
        )

        if not is_staff and not is_party:
            raise NotFoundError(
                code="ERR_COMPLAINT_NOT_FOUND",
                message=f"Complaint '{complaint_id}' not found.",
            )

        reviews = (
            db.execute(
                select(ComplaintReview)
                .where(ComplaintReview.complaint_id == complaint.id)
                .order_by(ComplaintReview.reviewed_at.asc())
            )
            .scalars()
            .all()
        )

        return ComplaintDetailDTO(
            id=complaint.id,
            complaint_reference=complaint.complaint_reference,
            complainant_user_id=complaint.complainant_user_id,
            respondent_user_id=complaint.respondent_user_id,
            complaint_category=complaint.complaint_category,
            description=complaint.description,
            status=complaint.status,
            resolution_notes=complaint.resolution_notes,
            created_at=complaint.created_at,
            updated_at=complaint.updated_at,
            resolved_at=complaint.resolved_at,
            reviews=[
                ComplaintReviewDTO(
                    id=r.id,
                    complaint_id=r.complaint_id,
                    reviewer_user_id=r.reviewer_user_id,
                    action_taken=r.action_taken,
                    notes=r.notes,
                    reviewed_at=r.reviewed_at,
                )
                for r in reviews
            ],
        )

    def update_complaint_status(
        self,
        db: Session,
        complaint_id: UUID,
        payload: ComplaintStatusUpdateRequest,
        principal: AuthenticatedPrincipal,
    ) -> ComplaintDTO:
        """Mutates complaint lifecycle status with check constraint reconciliation."""
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            raise NotFoundError(
                code="ERR_COMPLAINT_NOT_FOUND",
                message=f"Complaint '{complaint_id}' not found.",
            )

        if principal.id in (complaint.complainant_user_id, complaint.respondent_user_id):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Conflict of interest: Cannot review or alter status of a complaint you are party to.",
            )

        target_status = (
            "under_review"
            if payload.status == "under_investigation"
            else ("escalated" if payload.status == "action_proposed" else payload.status)
        )

        valid_statuses = {"submitted", "under_review", "escalated", "resolved", "dismissed"}
        if target_status not in valid_statuses:
            raise ValidationError(
                code="ERR_INVALID_STATUS",
                message=f"Status '{payload.status}' is not valid. Must be one of {valid_statuses}.",
            )

        if target_status in ("resolved", "dismissed"):
            if not payload.resolution_notes or len(payload.resolution_notes.strip()) < 5:
                raise ValidationError(
                    code="ERR_RESOLUTION_NOTES_REQUIRED",
                    message="Resolution notes (at least 5 characters) are required when resolving or dismissing a complaint.",
                )
            complaint.resolution_notes = payload.resolution_notes.strip()
            complaint.resolved_at = datetime.now(timezone.utc)
        elif target_status in ("submitted", "under_review"):
            complaint.resolved_at = None

        complaint.status = target_status
        complaint.updated_at = datetime.now(timezone.utc)
        db.flush()
        return self._complaint_to_dto(complaint)

    def record_complaint_review(
        self,
        db: Session,
        complaint_id: UUID,
        payload: ComplaintReviewCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> ComplaintReviewDTO:
        """Appends review findings or disciplinary sanction to complaint."""
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            raise NotFoundError(
                code="ERR_COMPLAINT_NOT_FOUND",
                message=f"Complaint '{complaint_id}' not found.",
            )

        if principal.id in (complaint.complainant_user_id, complaint.respondent_user_id):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Conflict of interest: Cannot review a complaint you are party to.",
            )

        now = datetime.now(timezone.utc)
        review = ComplaintReview(
            id=uuid.uuid4(),
            complaint_id=complaint.id,
            reviewer_user_id=principal.id,
            action_taken=payload.action_taken,
            notes=payload.notes,
            reviewed_at=now,
        )
        db.add(review)

        # Disciplinary sanction handling
        if payload.action_taken in ("practice_suspension_referral", "practice_suspended"):
            prof_profile = db.execute(
                select(ProfessionalProfile).where(
                    ProfessionalProfile.user_id == complaint.respondent_user_id
                )
            ).scalar_one_or_none()
            if prof_profile:
                moderation_service.suspend_professional_practice(
                    db=db,
                    profile_id=prof_profile.id,
                    admin_user_id=principal.id,
                    reason=f"Disciplinary referral from complaint {complaint.complaint_reference}: {payload.notes}",
                    disciplinary_reference=complaint.complaint_reference,
                )

        elif payload.action_taken in ("refund_recommendation", "refund_recommended_signal"):
            self.record_administrative_action(
                db=db,
                admin_user_id=principal.id,
                action_type="refund_recommended_signal_emitted",
                target_type="complaint",
                target_id=str(complaint.id),
                description=f"Refund recommendation emitted for complaint {complaint.complaint_reference}: {payload.notes}",
                metadata={
                    "complaint_reference": complaint.complaint_reference,
                    "client_user_id": str(complaint.complainant_user_id),
                },
            )
        else:
            self.record_administrative_action(
                db=db,
                admin_user_id=principal.id,
                action_type=f"complaint_review_{payload.action_taken}",
                target_type="complaint",
                target_id=str(complaint.id),
                description=f"Complaint review recorded ({payload.action_taken}): {payload.notes[:200]}",
                metadata={
                    "complaint_reference": complaint.complaint_reference,
                    "action_taken": payload.action_taken,
                },
            )

        db.flush()
        return ComplaintReviewDTO(
            id=review.id,
            complaint_id=review.complaint_id,
            reviewer_user_id=review.reviewer_user_id,
            action_taken=review.action_taken,
            notes=review.notes,
            reviewed_at=review.reviewed_at,
        )

    def emit_complaint_refund_recommendation(
        self,
        db: Session,
        complaint_id: UUID,
        payload: ComplaintRefundRecommendationRequest,
        principal: AuthenticatedPrincipal,
    ) -> RefundRecommendedSignal:
        """Emits financial refund recommendation signal to Group E (APP-02 compliance)."""
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            raise NotFoundError(
                code="ERR_COMPLAINT_NOT_FOUND",
                message=f"Complaint '{complaint_id}' not found.",
            )

        signal = RefundRecommendedSignal(
            signal_id=uuid.uuid4(),
            source_domain="administration",
            complaint_id=complaint.id,
            booking_id=payload.booking_id,
            client_user_id=complaint.complainant_user_id,
            amount=payload.amount,
            currency=payload.currency,
            reason=payload.reason,
            recommended_by_user_id=principal.id,
            timestamp=datetime.now(timezone.utc),
        )

        self.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="refund_recommended_signal_emitted",
            target_type="complaint",
            target_id=str(complaint.id),
            description=f"Refund recommendation of {payload.amount} {payload.currency} emitted for complaint {complaint.complaint_reference}.",
            metadata={
                "complaint_reference": complaint.complaint_reference,
                "amount": str(payload.amount),
                "currency": payload.currency,
                "reason": payload.reason,
            },
        )
        return signal

    def refer_complaint_practice_suspension(
        self,
        db: Session,
        complaint_id: UUID,
        payload: ComplaintPracticeSuspensionRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProfessionalPracticeStatusResponseDTO:
        """Executes professional practice suspension referral preserving user account (APP-01)."""
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            raise NotFoundError(
                code="ERR_COMPLAINT_NOT_FOUND",
                message=f"Complaint '{complaint_id}' not found.",
            )

        prof_profile = db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == complaint.respondent_user_id
            )
        ).scalar_one_or_none()
        if not prof_profile:
            raise NotFoundError(
                code="ERR_PROFILE_NOT_FOUND",
                message=f"Respondent user '{complaint.respondent_user_id}' does not have an active professional profile.",
            )

        profile, auth = moderation_service.suspend_professional_practice(
            db=db,
            profile_id=prof_profile.id,
            admin_user_id=principal.id,
            reason=payload.reason,
            disciplinary_reference=complaint.complaint_reference,
        )
        user = db.get(User, profile.user_id)
        return ProfessionalPracticeStatusResponseDTO(
            profile_id=profile.id,
            user_id=profile.user_id,
            professional_title=profile.professional_title,
            is_published=profile.is_published,
            authorization_status=auth.authorization_status if auth else "suspended",
            user_account_status=user.account_status if user else "active",
            user_access_preserved={"learner_courses_active": True, "personal_therapy_active": True},
            action_timestamp=datetime.now(timezone.utc),
            message="Professional practice suspended via disciplinary complaint review. Learner and personal accounts preserved.",
        )


# Domain service singleton
administration_service = AdministrationService()

