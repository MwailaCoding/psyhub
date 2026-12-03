# Comprehensive Technical Investigation Report: Platform Configuration Settings, Platform Announcements & Administrative Actions Logging

**Document Identifier**: `PH-P6-B2-M1-SETTINGS-ANNOUNCEMENTS-INVESTIGATION`  
**Milestone**: M1 (Features 8, 9, 10) of PsychHub Phase 6 Batch 2 — Wave 8 (Group F)  
**Target Subsystems**:
1. Feature 8: Platform Configuration Settings (`platform_settings`)
2. Feature 9: Platform Announcements Engine (`announcements`)
3. Feature 10: Administrative Actions Logging (`administrative_actions`)  
**Investigating Agent**: `explorer_m1_settings_announcements` (Teamwork Explorer)  
**Date / Timestamp**: 2026-11-11T17:25:00Z  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_settings_announcements\`  
**Governing Documents & Baselines**:
- `PH-P6-B2-MASTER-001_Approved.pdf` (Master Governing Blueprint)
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (Authoritative User Request)
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen1\PROJECT.md` (Group F Architecture)
- `docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md` (§3.7, §3.8, §3.9, §5.1, §5.2)
- `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md`
- `docs/specifications/wave1_group_f/14_Authorization_Matrix.md`
- `psychhub_db.models.administration` (`PlatformSetting`, `Announcement`, `AdministrativeAction`)

---

## 1. Executive Summary & Verification Matrix

An in-depth, read-only architectural and implementation investigation was performed on the database models, type casting/validation rules, secret masking policies, audience segmentation algorithms, and audit logging invariants for Features 8, 9, and 10 of Milestone M1.

### 1.1 Key Architecture Findings Matrix
| Subsystem / Feature | Database Entity & Constraints | Core Service Logic Required | Security & Masking Rules | API & RBAC Invariants |
|---|---|---|---|---|
| **Feature 8: Platform Configuration Settings** | `platform_settings`<br>PK: `id` (UUID)<br>UQ: `setting_key`<br>`ck_setting_type`: `('string', 'integer', 'boolean', 'json')`<br>`is_sensitive`: Boolean | `AdministrationService.get_setting()`<br>`AdministrationService.set_setting()`<br>Type casting: `string`, `int`, `bool`, `json.loads` | When `is_sensitive=True`, `setting_value` redacted to `"********"` in unprivileged responses.<br>Secrets NEVER logged in cleartext. | Read: `platform_admin`, `compliance_officer`<br>Write: `platform_admin` strictly.<br>Mutation automatically records in `administrative_actions`. |
| **Feature 9: Platform Announcements Engine** | `announcements`<br>PK: `id` (UUID)<br>`ck_announcement_type`: `('info', 'warning', 'maintenance', 'feature')`<br>`ck_announcement_audience`: `('all', 'professionals', 'clients', 'staff')` | `AdministrationService.create_announcement()`<br>`AdministrationService.update_announcement()`<br>`AdministrationService.list_active_announcements()` | Active filtering:<br>`is_active = True`<br>`starts_at <= now() <= ends_at`<br>`target_audience IN ('all', cohort)` | Public/Clients/Pros can view active announcements.<br>Administrative CRUD restricted to `platform_admin`.<br>Mutations logged in `administrative_actions`. |
| **Feature 10: Administrative Actions Logging** | `administrative_actions`<br>PK: `id` (UUID)<br>IX: `(admin_user_id)`, `(target_type, target_id)`<br>Fields: `action_type`, `target_type`, `target_id`, `description`, `metadata_json`, `performed_at` | `AdministrationService.record_administrative_action()`<br>`AdministrationService.query_administrative_actions()` | Append-only invariant: zero UPDATE or DELETE allowed.<br>Contextual state diffs serialized to JSON.<br>Auto-sanitization of HMAC/passwords. | Read: `platform_admin`, `compliance_officer`.<br>System-wide synchronous insertion on staff status, role, lockout, settings, and announcements mutations. |

---

## 2. Deep Dive: Feature 8 — Platform Configuration Settings

### 2.1 Database Model Verification (`psychhub_db.models.administration.PlatformSetting`)
Direct source inspection of `database/src/psychhub_db/models/administration/__init__.py` lines 658–698 confirms the physical model:
```python
class PlatformSetting(Base):
    __tablename__ = "platform_settings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    setting_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    setting_value: Mapped[str] = mapped_column(Text, nullable=False)
    setting_type: Mapped[str] = mapped_column(String(16), default="string", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("setting_type IN ('string', 'integer', 'boolean', 'json')", name="ck_setting_type"),
    )
```

### 2.2 Setting Types & Validation / Casting Rules
The check constraint `ck_setting_type` restricts `setting_type` strictly to 4 options:
1. `string`: Any text payload up to maximum allowed length. No casting necessary, validates `isinstance(val, str)`.
2. `integer`: Must parse via `int(str(val))`. Must reject floating point numbers (e.g., `"12.4"`), hex strings, or non-numeric literals.
3. `boolean`: Accepts standard boolean literals:
   - Truthy: `True`, `"true"`, `"1"`, `"yes"`, `"t"`
   - Falsy: `False`, `"false"`, `"0"`, `"no"`, `"f"`
   - Stored in database as canonical `"true"` or `"false"` (or `"1"` / `"0"`), but returned typed as Python `bool`.
   - Rejects ambiguous values (e.g., `"maybe"`, `"null"`, `"2"`).
4. `json`: Must parse cleanly via `json.loads(str(val))` if string, or `json.dumps(val)` if dict/list. Stored as valid compact JSON string. Rejects malformed JSON syntax with HTTP 400 Bad Request.

#### Type Casting & Validation Matrix:
```python
def validate_and_serialize_setting_value(value: Any, setting_type: str) -> str:
    """Validates raw value against setting_type and serializes for database storage."""
    setting_type = setting_type.lower().strip()
    if setting_type == "string":
        if not isinstance(value, str):
            value = str(value)
        return value
    elif setting_type == "integer":
        try:
            # Reject floats represented as strings like "12.5"
            if isinstance(value, float):
                raise ValueError("Floating point values cannot be stored as integer setting")
            int_val = int(str(value).strip())
            return str(int_val)
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Value '{value}' is not a valid integer: {str(exc)}"
            )
    elif setting_type == "boolean":
        if isinstance(value, bool):
            return "true" if value else "false"
        norm = str(value).strip().lower()
        if norm in ("true", "1", "yes", "t"):
            return "true"
        elif norm in ("false", "0", "no", "f"):
            return "false"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Value '{value}' is not a valid boolean literal."
        )
    elif setting_type == "json":
        try:
            if isinstance(value, (dict, list)):
                return json.dumps(value, separators=(",", ":"))
            # If string passed, verify it parses as valid JSON
            parsed = json.loads(str(value))
            return json.dumps(parsed, separators=(",", ":"))
        except (json.JSONDecodeError, TypeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Value is not valid JSON: {str(exc)}"
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported setting type '{setting_type}'. Must be one of: string, integer, boolean, json."
        )


def cast_setting_value(raw_value: str, setting_type: str) -> Any:
    """Parses raw serialized database string into Python typed object."""
    setting_type = setting_type.lower().strip()
    if setting_type == "string":
        return raw_value
    elif setting_type == "integer":
        return int(raw_value)
    elif setting_type == "boolean":
        return raw_value.strip().lower() in ("true", "1", "yes", "t")
    elif setting_type == "json":
        return json.loads(raw_value)
    return raw_value
```

### 2.3 Sensitivity Flag & Secret Masking Rules
`is_sensitive: bool`:
1. **API Masking Invariant**: In `GET /api/v1/administration/settings` and `GET /api/v1/administration/settings/{key}`, if `is_sensitive == True`, the `setting_value` field MUST be masked to `"********"`.
2. **Secret Non-Overwrite Invariant**: In `PUT /api/v1/administration/settings/{key}`, if the caller passes `"********"` as `setting_value` (e.g., when saving other metadata like description), the service must NOT overwrite the secret with asterisks. It retains the existing secret value.
3. **Audit Redaction Invariant**: When recording setting mutations in `administrative_actions`, the cleartext secret must NEVER be written to `metadata_json`. Instead:
   - For sensitive settings:
     ```json
     {
       "setting_key": "integrations.sms.api_key",
       "setting_type": "string",
       "is_sensitive": true,
       "old_value": "********",
       "new_value": "********",
       "sha256_checksum": "<sha256(new_val)>"
     }
     ```
   - For non-sensitive settings:
     ```json
     {
       "setting_key": "support.sla.urgent_response_hours",
       "setting_type": "integer",
       "is_sensitive": false,
       "old_value": 2,
       "new_value": 4
     }
     ```

---

## 3. Deep Dive: Feature 9 — Platform Announcements Engine

### 3.1 Database Model Verification (`psychhub_db.models.administration.Announcement`)
Inspected in `database/src/psychhub_db/models/administration/__init__.py` lines 700–742:
```python
class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    announcement_type: Mapped[str] = mapped_column(String(32), default="info", nullable=False)
    target_audience: Mapped[str] = mapped_column(String(32), default="all", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("announcement_type IN ('info', 'warning', 'maintenance', 'feature')", name="ck_announcement_type"),
        CheckConstraint("target_audience IN ('all', 'professionals', 'clients', 'staff')", name="ck_announcement_audience"),
    )
```

### 3.2 Announcement Types & Audience Segmentation
1. **Announcement Types (`ck_announcement_type`)**:
   - `info`: General informational notices (e.g., upcoming holiday hours).
   - `warning`: Degradation notices (e.g., degraded provider latency).
   - `maintenance`: Planned system maintenance windows.
   - `feature`: New platform release updates.
2. **Target Audience Segments (`ck_announcement_audience`)**:
   - `all`: Broadcast to every user (public landing, client portal, professional dashboard, staff console).
   - `professionals`: Visible only to authenticated users with `professional` role.
   - `clients`: Visible only to authenticated users with `client` role.
   - `staff`: Visible only to authenticated operational staff (`platform_admin`, `support_agent`, `moderator`, `compliance_officer`, `credential_verifier`, `safeguarding_lead`, `safeguarding_officer`, `financial_controller`).

### 3.3 Active Window & Audience Filtering Predicate
When querying active announcements for a client request at timestamp $T_{\text{now}}$:
```python
def build_active_announcements_query(user_cohort: str = "all", now_dt: Optional[datetime] = None):
    if now_dt is None:
        now_dt = datetime.now(timezone.utc)
    
    # Base active temporal validity interval
    stmt = (
        select(Announcement)
        .where(
            Announcement.is_active.is_(True),
            Announcement.starts_at <= now_dt,
            or_(Announcement.ends_at.is_(None), Announcement.ends_at > now_dt),
        )
    )
    
    # Audience filtering
    if user_cohort == "all":
        stmt = stmt.where(Announcement.target_audience == "all")
    else:
        stmt = stmt.where(Announcement.target_audience.in_(["all", user_cohort]))
        
    return stmt.order_by(Announcement.starts_at.desc())
```

### 3.4 Public vs Administrative Listing Separation
1. **Public / Authenticated Feed (`GET /api/v1/administration/announcements/active`)**:
   - Accessible to all callers (unauthenticated visitors, clients, professionals, staff).
   - Resolves caller's cohort dynamically via `get_optional_principal`:
     - If unauthenticated -> cohort is `"all"`.
     - If authenticated -> maps user roles to audience (`"staff"`, `"professionals"`, `"clients"`).
   - Returns ONLY active, valid-in-time announcements (`is_active=True`, within `[starts_at, ends_at]`).
2. **Administrative Management Listing (`GET /api/v1/administration/announcements`)**:
   - Requires `platform_admin` or `compliance_officer`.
   - Supports administrative filtering:
     - `announcement_type`: filter by type
     - `target_audience`: filter by audience
     - `is_active`: filter active vs inactive
     - Pagination (`page`, `page_size`)
   - Returns full metadata including `created_by_user_id` and inactive/future/expired records.

---

## 4. Deep Dive: Feature 10 — Administrative Actions Logging

### 4.1 Database Model Verification (`psychhub_db.models.administration.AdministrativeAction`)
Inspected in `database/src/psychhub_db/models/administration/__init__.py` lines 744–772:
```python
class AdministrativeAction(Base):
    __tablename__ = "administrative_actions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    admin_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        Index("ix_admin_actions_admin", "admin_user_id"),
        Index("ix_admin_actions_target", "target_type", "target_id"),
    )
```

### 4.2 Invariants & Immutability Guarantees
1. **Append-Only Invariant**: Once created, an `AdministrativeAction` record must NEVER be updated or deleted. There are NO HTTP `PUT`, `PATCH`, or `DELETE` endpoints for administrative actions.
2. **Attribution Guarantee**: `admin_user_id` is derived server-side from `principal.id`. It cannot be spoofed or overridden by request payloads.
3. **Structured Context Diffing**: Every administrative change writes a structured diff to `metadata_json`:
   - Staff lifecycle change: `{"old_status": "active", "new_status": "suspended", "reason": "Terms breach", "sessions_revoked": 2}`
   - Role assignment: `{"role_name": "support_agent", "action": "assign"}`
   - Lockout reset: `{"verification_method": "phone_callback", "verification_reference": "CB-1234", "attempts_reset_from": 5}`
   - Platform setting mutation: `{"setting_key": "...", "old_value": "...", "new_value": "..."}`
   - Announcement creation: `{"title": "...", "announcement_type": "maintenance", "audience": "all"}`
4. **Secret Scrubbing**: Any passwords, JWT session tokens, or API secrets present in diffs must be scrubbed using `sanitize_audit_metadata()` before writing to `metadata_json`.

### 4.3 Querying & Filtering Engine
The administrative actions query endpoint (`GET /api/v1/administration/actions`):
- Accessible to: `platform_admin`, `compliance_officer`.
- Filter parameters:
  - `admin_user_id: Optional[UUID]`: actions performed by a specific staff member.
  - `action_type: Optional[str]`: e.g. `staff.status_update`, `platform_setting.update`.
  - `target_type: Optional[str]`: e.g. `user`, `platform_setting`, `announcement`.
  - `target_id: Optional[str]`: target entity primary key / key string.
  - `from_date: Optional[datetime]`: start of time window.
  - `to_date: Optional[datetime]`: end of time window.
  - Pagination: `page` (default 1), `page_size` (default 20, max 100).
- Ordered strictly by `performed_at.desc()`.

---

## 5. Concrete Pydantic Schemas Design

The following schemas should be created in `backend/app/modules/administration/schemas.py`:

```python
"""Pydantic schemas for Administration, Platform Settings, Announcements and Audit."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ==============================================================================
# PLATFORM SETTINGS SCHEMAS
# ==============================================================================

class SettingTypeEnum(str, Enum):
    STRING = "string"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    JSON = "json"


class PlatformSettingCreateRequest(BaseModel):
    setting_key: str = Field(..., min_length=3, max_length=128, pattern=r"^[a-zA-Z0-9_\.]+$")
    setting_value: Any
    setting_type: SettingTypeEnum = SettingTypeEnum.STRING
    description: Optional[str] = None
    is_sensitive: bool = False


class PlatformSettingUpdateRequest(BaseModel):
    setting_value: Optional[Any] = None
    setting_type: Optional[SettingTypeEnum] = None
    description: Optional[str] = None
    is_sensitive: Optional[bool] = None


class PlatformSettingResponse(BaseModel):
    id: UUID
    setting_key: str
    setting_value: str
    setting_type: str
    description: Optional[str] = None
    is_sensitive: bool
    updated_by_user_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PlatformSettingTypedResponse(BaseModel):
    id: UUID
    setting_key: str
    typed_value: Any
    setting_type: str
    description: Optional[str] = None
    is_sensitive: bool
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# ANNOUNCEMENTS SCHEMAS
# ==============================================================================

class AnnouncementTypeEnum(str, Enum):
    INFO = "info"
    WARNING = "warning"
    MAINTENANCE = "maintenance"
    FEATURE = "feature"


class AnnouncementAudienceEnum(str, Enum):
    ALL = "all"
    PROFESSIONALS = "professionals"
    CLIENTS = "clients"
    STAFF = "staff"


class AnnouncementCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=256)
    body: str = Field(..., min_length=5)
    announcement_type: AnnouncementTypeEnum = AnnouncementTypeEnum.INFO
    target_audience: AnnouncementAudienceEnum = AnnouncementAudienceEnum.ALL
    is_active: bool = True
    starts_at: datetime
    ends_at: Optional[datetime] = None

    @field_validator("ends_at")
    @classmethod
    def validate_date_interval(cls, v: Optional[datetime], info) -> Optional[datetime]:
        starts_at = info.data.get("starts_at")
        if v and starts_at and v <= starts_at:
            raise ValueError("ends_at must be strictly after starts_at")
        return v


class AnnouncementUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=256)
    body: Optional[str] = Field(None, min_length=5)
    announcement_type: Optional[AnnouncementTypeEnum] = None
    target_audience: Optional[AnnouncementAudienceEnum] = None
    is_active: Optional[bool] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class AnnouncementResponse(BaseModel):
    id: UUID
    title: str
    body: str
    announcement_type: str
    target_audience: str
    is_active: bool
    starts_at: datetime
    ends_at: Optional[datetime] = None
    created_by_user_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AnnouncementListResponse(BaseModel):
    items: List[AnnouncementResponse]
    total: int
    page: int
    page_size: int


# ==============================================================================
# ADMINISTRATIVE ACTIONS SCHEMAS
# ==============================================================================

class AdministrativeActionResponse(BaseModel):
    id: UUID
    admin_user_id: UUID
    action_type: str
    target_type: str
    target_id: str
    description: str
    metadata_json: Optional[Dict[str, Any]] = None
    performed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AdministrativeActionListResponse(BaseModel):
    items: List[AdministrativeActionResponse]
    total: int
    page: int
    page_size: int
```

---

## 6. Service Implementation Architecture (`AdministrationService`)

To be implemented in `backend/app/modules/administration/service.py`:

```python
"""Administration Service implementing business logic for staff, settings, announcements, and actions."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.audit.logger import sanitize_audit_metadata
from psychhub_db.models.administration import (
    AdministrativeAction,
    Announcement,
    PlatformSetting,
)

logger = logging.getLogger(__name__)


class AdministrationService:
    """Core administrative service providing settings, announcements, and audit action operations."""

    # --------------------------------------------------------------------------
    # Administrative Actions Logging
    # --------------------------------------------------------------------------
    @staticmethod
    def record_administrative_action(
        db: Session,
        admin_user_id: UUID,
        action_type: str,
        target_type: str,
        target_id: str,
        description: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AdministrativeAction:
        """
        Appends an immutable administrative action log entry.
        Sanitizes sensitive values from metadata before serializing.
        """
        sanitized_meta = sanitize_audit_metadata(metadata) if metadata else None
        meta_str = json.dumps(sanitized_meta) if sanitized_meta else None

        action = AdministrativeAction(
            admin_user_id=admin_user_id,
            action_type=action_type[:64],
            target_type=target_type[:64],
            target_id=str(target_id)[:128],
            description=description,
            metadata_json=meta_str,
            performed_at=datetime.now(timezone.utc),
        )
        db.add(action)
        db.flush()
        return action

    @staticmethod
    def query_administrative_actions(
        db: Session,
        admin_user_id: Optional[UUID] = None,
        action_type: Optional[str] = None,
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[AdministrativeAction], int]:
        """Queries administrative actions with filters and pagination."""
        stmt = select(AdministrativeAction)
        count_stmt = select(func.count(AdministrativeAction.id))

        if admin_user_id:
            stmt = stmt.where(AdministrativeAction.admin_user_id == admin_user_id)
            count_stmt = count_stmt.where(AdministrativeAction.admin_user_id == admin_user_id)
        if action_type:
            stmt = stmt.where(AdministrativeAction.action_type == action_type)
            count_stmt = count_stmt.where(AdministrativeAction.action_type == action_type)
        if target_type:
            stmt = stmt.where(AdministrativeAction.target_type == target_type)
            count_stmt = count_stmt.where(AdministrativeAction.target_type == target_type)
        if target_id:
            stmt = stmt.where(AdministrativeAction.target_id == target_id)
            count_stmt = count_stmt.where(AdministrativeAction.target_id == target_id)
        if from_date:
            stmt = stmt.where(AdministrativeAction.performed_at >= from_date)
            count_stmt = count_stmt.where(AdministrativeAction.performed_at >= from_date)
        if to_date:
            stmt = stmt.where(AdministrativeAction.performed_at <= to_date)
            count_stmt = count_stmt.where(AdministrativeAction.performed_at <= to_date)

        total = db.execute(count_stmt).scalar() or 0
        items = (
            db.execute(
                stmt.order_by(AdministrativeAction.performed_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(items), total

    # --------------------------------------------------------------------------
    # Platform Configuration Settings
    # --------------------------------------------------------------------------
    @classmethod
    def get_setting(cls, db: Session, key: str) -> Optional[PlatformSetting]:
        """Finds setting by key."""
        stmt = select(PlatformSetting).where(PlatformSetting.setting_key == key)
        return db.execute(stmt).scalar_one_or_none()

    @classmethod
    def get_typed_setting_value(cls, db: Session, key: str, default: Any = None) -> Any:
        """Retrieves and casts a setting directly for internal runtime callers."""
        setting = cls.get_setting(db, key)
        if not setting:
            return default
        return cast_setting_value(setting.setting_value, setting.setting_type)

    @classmethod
    def list_settings(cls, db: Session, search: Optional[str] = None) -> List[PlatformSetting]:
        """Lists platform settings ordered by key."""
        stmt = select(PlatformSetting)
        if search:
            stmt = stmt.where(PlatformSetting.setting_key.ilike(f"%{search}%"))
        return list(db.execute(stmt.order_by(PlatformSetting.setting_key.asc())).scalars().all())

    @classmethod
    def create_setting(
        cls,
        db: Session,
        admin_user_id: UUID,
        key: str,
        value: Any,
        setting_type: str = "string",
        description: Optional[str] = None,
        is_sensitive: bool = False,
    ) -> PlatformSetting:
        """Creates a new platform setting with type validation and audit logging."""
        existing = cls.get_setting(db, key)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Platform setting with key '{key}' already exists."
            )

        serialized_val = validate_and_serialize_setting_value(value, setting_type)
        now = datetime.now(timezone.utc)

        setting = PlatformSetting(
            setting_key=key,
            setting_value=serialized_val,
            setting_type=setting_type,
            description=description,
            is_sensitive=is_sensitive,
            updated_by_user_id=admin_user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(setting)
        db.flush()

        # Audit mutation
        meta = {
            "setting_key": key,
            "setting_type": setting_type,
            "is_sensitive": is_sensitive,
            "new_value": "********" if is_sensitive else serialized_val,
        }
        if is_sensitive:
            meta["sha256_checksum"] = hashlib.sha256(serialized_val.encode()).hexdigest()

        cls.record_administrative_action(
            db=db,
            admin_user_id=admin_user_id,
            action_type="platform_setting.create",
            target_type="platform_setting",
            target_id=key,
            description=f"Created platform setting '{key}'",
            metadata=meta,
        )
        return setting

    @classmethod
    def update_setting(
        cls,
        db: Session,
        admin_user_id: UUID,
        key: str,
        value: Optional[Any] = None,
        setting_type: Optional[str] = None,
        description: Optional[str] = None,
        is_sensitive: Optional[bool] = None,
    ) -> PlatformSetting:
        """Updates an existing setting. Handles secret masking and audits changes."""
        setting = cls.get_setting(db, key)
        if not setting:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Platform setting '{key}' not found."
            )

        old_val = setting.setting_value
        target_type = setting_type or setting.setting_type

        # Secret non-overwrite logic: if caller passed "********" for sensitive setting, keep current value
        if value is not None and not (setting.is_sensitive and value == "********"):
            setting.setting_value = validate_and_serialize_setting_value(value, target_type)

        if setting_type is not None:
            setting.setting_type = setting_type
        if description is not None:
            setting.description = description
        if is_sensitive is not None:
            setting.is_sensitive = is_sensitive

        setting.updated_by_user_id = admin_user_id
        setting.updated_at = datetime.now(timezone.utc)
        db.flush()

        # Audit diff
        meta = {
            "setting_key": key,
            "setting_type": setting.setting_type,
            "is_sensitive": setting.is_sensitive,
            "old_value": "********" if setting.is_sensitive else old_val,
            "new_value": "********" if setting.is_sensitive else setting.setting_value,
        }
        if setting.is_sensitive:
            meta["sha256_checksum"] = hashlib.sha256(setting.setting_value.encode()).hexdigest()

        cls.record_administrative_action(
            db=db,
            admin_user_id=admin_user_id,
            action_type="platform_setting.update",
            target_type="platform_setting",
            target_id=key,
            description=f"Updated platform setting '{key}'",
            metadata=meta,
        )
        return setting

    # --------------------------------------------------------------------------
    # Platform Announcements Engine
    # --------------------------------------------------------------------------
    @classmethod
    def create_announcement(
        cls,
        db: Session,
        admin_user_id: UUID,
        title: str,
        body: str,
        announcement_type: str = "info",
        target_audience: str = "all",
        is_active: bool = True,
        starts_at: Optional[datetime] = None,
        ends_at: Optional[datetime] = None,
    ) -> Announcement:
        """Creates a scheduled announcement with audience targeting and audit recording."""
        now = datetime.now(timezone.utc)
        start_dt = starts_at or now
        if ends_at and ends_at <= start_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Announcement 'ends_at' must be strictly after 'starts_at'."
            )

        announcement = Announcement(
            title=title,
            body=body,
            announcement_type=announcement_type,
            target_audience=target_audience,
            is_active=is_active,
            starts_at=start_dt,
            ends_at=ends_at,
            created_by_user_id=admin_user_id,
            created_at=now,
        )
        db.add(announcement)
        db.flush()

        cls.record_administrative_action(
            db=db,
            admin_user_id=admin_user_id,
            action_type="announcement.create",
            target_type="announcement",
            target_id=str(announcement.id),
            description=f"Created announcement '{title}' for audience '{target_audience}'",
            metadata={
                "announcement_id": str(announcement.id),
                "type": announcement_type,
                "audience": target_audience,
                "is_active": is_active,
            },
        )
        return announcement

    @classmethod
    def update_announcement(
        cls,
        db: Session,
        admin_user_id: UUID,
        announcement_id: UUID,
        title: Optional[str] = None,
        body: Optional[str] = None,
        announcement_type: Optional[str] = None,
        target_audience: Optional[str] = None,
        is_active: Optional[bool] = None,
        starts_at: Optional[datetime] = None,
        ends_at: Optional[datetime] = None,
    ) -> Announcement:
        """Updates announcement and records audit action."""
        announcement = db.get(Announcement, announcement_id)
        if not announcement:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Announcement '{announcement_id}' not found."
            )

        if title is not None:
            announcement.title = title
        if body is not None:
            announcement.body = body
        if announcement_type is not None:
            announcement.announcement_type = announcement_type
        if target_audience is not None:
            announcement.target_audience = target_audience
        if is_active is not None:
            announcement.is_active = is_active
        if starts_at is not None:
            announcement.starts_at = starts_at
        if ends_at is not None:
            announcement.ends_at = ends_at

        if announcement.ends_at and announcement.ends_at <= announcement.starts_at:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Announcement 'ends_at' must be strictly after 'starts_at'."
            )

        db.flush()

        cls.record_administrative_action(
            db=db,
            admin_user_id=admin_user_id,
            action_type="announcement.update",
            target_type="announcement",
            target_id=str(announcement.id),
            description=f"Updated announcement '{announcement.title}'",
            metadata={
                "announcement_id": str(announcement.id),
                "is_active": announcement.is_active,
                "audience": announcement.target_audience,
            },
        )
        return announcement

    @classmethod
    def list_active_announcements(
        cls,
        db: Session,
        user_cohort: str = "all",
        now_dt: Optional[datetime] = None,
    ) -> List[Announcement]:
        """Lists currently active, valid announcements matching audience cohort."""
        if now_dt is None:
            now_dt = datetime.now(timezone.utc)

        stmt = select(Announcement).where(
            Announcement.is_active.is_(True),
            Announcement.starts_at <= now_dt,
            or_(Announcement.ends_at.is_(None), Announcement.ends_at > now_dt),
        )

        if user_cohort == "all":
            stmt = stmt.where(Announcement.target_audience == "all")
        else:
            stmt = stmt.where(Announcement.target_audience.in_(["all", user_cohort]))

        return list(db.execute(stmt.order_by(Announcement.starts_at.desc())).scalars().all())

    @classmethod
    def list_all_announcements(
        cls,
        db: Session,
        announcement_type: Optional[str] = None,
        target_audience: Optional[str] = None,
        is_active: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Announcement], int]:
        """Administrative query for all announcements."""
        stmt = select(Announcement)
        count_stmt = select(func.count(Announcement.id))

        if announcement_type:
            stmt = stmt.where(Announcement.announcement_type == announcement_type)
            count_stmt = count_stmt.where(Announcement.announcement_type == announcement_type)
        if target_audience:
            stmt = stmt.where(Announcement.target_audience == target_audience)
            count_stmt = count_stmt.where(Announcement.target_audience == target_audience)
        if is_active is not None:
            stmt = stmt.where(Announcement.is_active == is_active)
            count_stmt = count_stmt.where(Announcement.is_active == is_active)

        total = db.execute(count_stmt).scalar() or 0
        items = (
            db.execute(
                stmt.order_by(Announcement.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(items), total
```

---

## 7. API Router & Endpoint Specifications

Mounted under `/api/v1/administration` in `backend/app/modules/administration/router.py`:

### 7.1 Platform Configuration Endpoints
1. **`GET /api/v1/administration/settings`**:
   - Guard: `require_roles("platform_admin", "compliance_officer")` (Permission `admin:settings:read`)
   - Query: `search: Optional[str]`
   - Output: `List[PlatformSettingResponse]`
   - Behavior: If `is_sensitive == True`, `setting_value` is masked to `"********"`.
2. **`GET /api/v1/administration/settings/{setting_key}`**:
   - Guard: `require_roles("platform_admin", "compliance_officer")`
   - Output: `PlatformSettingResponse`
   - Behavior: If `is_sensitive == True`, masked to `"********"`.
3. **`POST /api/v1/administration/settings`**:
   - Guard: `require_roles("platform_admin")` (Permission `admin:settings:write`)
   - Status: `201 Created`
   - Body: `PlatformSettingCreateRequest`
   - Output: `PlatformSettingResponse`
   - Behavior: Validates type casting, persists, logs in `administrative_actions`.
4. **`PUT /api/v1/administration/settings/{setting_key}`**:
   - Guard: `require_roles("platform_admin")`
   - Status: `200 OK`
   - Body: `PlatformSettingUpdateRequest`
   - Output: `PlatformSettingResponse`
   - Behavior: Preserves masked secrets if `"********"` submitted, updates, logs diff in `administrative_actions`.

### 7.2 Platform Announcements Endpoints
1. **`GET /api/v1/administration/announcements/active`**:
   - Guard: Public / Optional Auth via `get_optional_principal`
   - Query: None
   - Output: `List[AnnouncementResponse]`
   - Behavior:
     - If unauthenticated -> audience cohort = `"all"`.
     - If authenticated:
       - If principal has operational staff role -> cohort = `"staff"`
       - Else if principal has `professional` role -> cohort = `"professionals"`
       - Else -> cohort = `"clients"`
     - Filters: `is_active=True`, `starts_at <= now() <= ends_at`, `target_audience IN ('all', cohort)`.
2. **`GET /api/v1/administration/announcements`**:
   - Guard: `require_roles("platform_admin", "compliance_officer")`
   - Query: `announcement_type: Optional[str]`, `target_audience: Optional[str]`, `is_active: Optional[bool]`, `page: int = 1`, `page_size: int = 20`
   - Output: `AnnouncementListResponse`
3. **`POST /api/v1/administration/announcements`**:
   - Guard: `require_roles("platform_admin")` (Permission `admin:announcements:manage`)
   - Status: `201 Created`
   - Body: `AnnouncementCreateRequest`
   - Output: `AnnouncementResponse`
   - Behavior: Validates interval `ends_at > starts_at`, sets `created_by_user_id = principal.id`, logs in `administrative_actions`.
4. **`PUT /api/v1/administration/announcements/{announcement_id}`**:
   - Guard: `require_roles("platform_admin")`
   - Status: `200 OK`
   - Body: `AnnouncementUpdateRequest`
   - Output: `AnnouncementResponse`
   - Behavior: Updates announcement, logs in `administrative_actions`.
5. **`DELETE /api/v1/administration/announcements/{announcement_id}`**:
   - Guard: `require_roles("platform_admin")`
   - Status: `200 OK` or `204 No Content`
   - Behavior: Sets `is_active = False` (soft killswitch) or deletes, logs in `administrative_actions`.

### 7.3 Administrative Actions Query Endpoint
1. **`GET /api/v1/administration/actions`**:
   - Guard: `require_roles("platform_admin", "compliance_officer")` (Permission `audit:logs:query`)
   - Query: `admin_user_id: Optional[UUID]`, `action_type: Optional[str]`, `target_type: Optional[str]`, `target_id: Optional[str]`, `from_date: Optional[datetime]`, `to_date: Optional[datetime]`, `page: int = 1`, `page_size: int = 20`
   - Output: `AdministrativeActionListResponse`
   - Ordering: `performed_at DESC`.

---

## 8. Test Strategy & Verification Plan

### 8.1 Unit & Integration Test Targets (`backend/tests/unit/test_f01_admin_rbac.py`)
The M1 test suite must include the following test cases for Features 8–10:

1. **`test_platform_setting_type_casting_and_validation`**:
   - Create setting with `setting_type="integer"`, value `"42"` -> parsed integer is `42`.
   - Update with invalid integer `"not_an_int"` -> raises HTTP 400.
   - Create setting with `setting_type="boolean"`, value `"true"` -> parsed boolean is `True`.
   - Update with invalid boolean `"maybe"` -> raises HTTP 400.
   - Create setting with `setting_type="json"`, value `{"feature_x": True, "limit": 10}` -> valid json parsing.
   - Update with malformed json `"invalid_json{"` -> raises HTTP 400.
2. **`test_platform_setting_sensitive_masking`**:
   - Create sensitive setting (`is_sensitive=True`, `setting_value="super_secret_webhook_key"`).
   - `GET /api/v1/administration/settings` returns `"********"`.
   - `GET /api/v1/administration/settings/{key}` returns `"********"`.
   - Update setting with `description="new description"` and `setting_value="********"`.
   - Verify setting value in database remains `"super_secret_webhook_key"`, NOT overwritten with asterisks.
3. **`test_platform_setting_administrative_action_logged`**:
   - Creating/updating setting records an entry in `administrative_actions`.
   - Verify `metadata_json` contains diff, but masks sensitive value to `"********"`.
4. **`test_announcement_audience_segmentation_and_active_filtering`**:
   - Create announcement A: `target_audience="all"`, active.
   - Create announcement B: `target_audience="professionals"`, active.
   - Create announcement C: `target_audience="clients"`, active.
   - Create announcement D: `target_audience="staff"`, active.
   - Create announcement E: `target_audience="all"`, inactive (`is_active=False`).
   - Create announcement F: `target_audience="all"`, future (`starts_at = now + 1 day`).
   - Create announcement G: `target_audience="all"`, expired (`ends_at = now - 1 day`).
   - Unauthenticated caller queries `/announcements/active`: sees only A.
   - Professional caller queries `/announcements/active`: sees A and B.
   - Client caller queries `/announcements/active`: sees A and C.
   - Staff caller queries `/announcements/active`: sees A and D.
   - Inactive, future, and expired announcements (E, F, G) are hidden from all active queries.
5. **`test_announcement_crud_and_audit_logging`**:
   - `platform_admin` creates announcement -> status 201, action logged in `administrative_actions`.
   - `support_agent` attempts `POST /api/v1/administration/announcements` -> HTTP 403 Forbidden.
   - `ends_at <= starts_at` -> HTTP 400 Bad Request.
6. **`test_administrative_actions_query_and_immutability`**:
   - Multiple admin actions executed (staff status update, setting update, announcement create).
   - `compliance_officer` queries `/api/v1/administration/actions`: returns all actions with deserialized `metadata_json`.
   - Filtering by `action_type="platform_setting.update"` returns only setting mutations.
   - Filtering by `admin_user_id` returns actions for that actor.
   - Non-admin/non-compliance (`client`, `support_agent`) query -> HTTP 403 Forbidden.
   - Verification that no HTTP method exists to mutate or delete from `administrative_actions`.

---

## 9. Implementation Roadmap & Concrete File Blueprint for Milestone M1

The M1 implementation worker should create/modify the following disjoint files:

| File Path | Action | Description |
|---|---|---|
| `backend/app/modules/administration/schemas.py` | CREATE | Pydantic request/response schemas for M1 (staff, settings, announcements, audit) |
| `backend/app/modules/administration/service.py` | CREATE | Administration domain service implementing M1 logic (settings casting/masking, announcements filtering, action logging, staff RBAC) |
| `backend/app/modules/administration/router.py` | MODIFY | FastApi route handlers for `/administration/settings`, `/administration/announcements`, `/administration/actions`, and staff endpoints |
| `backend/app/modules/administration/__init__.py` | MODIFY | Export router, schemas, and AdministrationService |
| `backend/app/api/v1/api_router.py` | MODIFY | Mount `administration_router` under `/api/v1/administration` |
| `backend/tests/unit/test_f01_admin_rbac.py` | CREATE | Comprehensive unit and integration test suite covering Features 1–10 |

---

## 10. Conclusion & Recommendations

Features 8, 9, and 10 have fully defined physical tables (`platform_settings`, `announcements`, `administrative_actions`) in `psychhub_db.models.administration` with existing check constraints and indexes. No Alembic schema migrations are needed.

The implementation team should immediately follow the concrete schemas, service algorithms, and route specifications documented in this report:
1. Enforce strict type validation and casting in `AdministrationService`.
2. Redact sensitive settings to `"********"` in API responses and audit logs, preventing secret overwrites.
3. Enforce active window (`starts_at <= now() <= ends_at`) and cohort audience segmentation on announcements.
4. Guarantee append-only immutability for `administrative_actions` and log every operational mutation.
