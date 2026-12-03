"""Pydantic Schemas for Communication & Notification Infrastructure (Milestone M4, Features 26–31).

Covers:
- Feature 26: Event-Driven Notification Ingestion
- Feature 27: 21-Event Production Catalogue
- Feature 28: Hardened Jinja2 Sandboxing
- Feature 29: Multi-Channel Delivery State Machine
- Feature 30: Exponential Backoff with Full Jitter & DLQ Routing
- Feature 31: Strict Notification Data Minimization
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class NotificationChannelEnum(str, Enum):
    IN_APP = "in_app"
    EMAIL = "email"
    SMS = "sms"
    PUSH = "push"


class DeliveryStatusEnum(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    BOUNCED = "bounced"


class NotificationPriorityTier(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NotificationDeliveryDTO(BaseModel):
    id: UUID
    notification_id: UUID
    channel: str
    delivery_status: str
    provider_reference: Optional[str] = None
    error_details: Optional[str] = None
    attempted_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NotificationDTO(BaseModel):
    id: UUID
    user_id: UUID
    template_id: Optional[UUID] = None
    notification_type: str
    title: str
    body: str
    action_url: Optional[str] = None
    is_read: bool = False
    read_at: Optional[datetime] = None
    created_at: datetime
    deliveries: List[NotificationDeliveryDTO] = []

    model_config = ConfigDict(from_attributes=True)


class NotificationTemplateVersionDTO(BaseModel):
    id: UUID
    template_id: UUID
    version_number: int
    subject_template: str
    body_template: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NotificationTemplateDTO(BaseModel):
    id: UUID
    template_code: str
    name: str
    category: str
    subject_template: str
    body_template: str
    default_channels: str
    is_active: bool = True
    created_at: datetime
    current_version: Optional[int] = 1

    model_config = ConfigDict(from_attributes=True)


class NotificationTemplateCreateRequest(BaseModel):
    template_code: str = Field(..., max_length=64, description="Canonical catalogue code e.g. SEC_ACCOUNT_LOCKED")
    name: str = Field(..., max_length=128)
    category: str = Field(..., max_length=32, description="security, clinical, financial, administrative, operational, marketing")
    subject_template: str = Field(..., max_length=256)
    body_template: str = Field(..., min_length=1)
    default_channels: str = Field(default="in_app,email", max_length=128)
    is_active: bool = True


class NotificationTemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=128)
    category: Optional[str] = Field(None, max_length=32)
    subject_template: Optional[str] = Field(None, max_length=256)
    body_template: Optional[str] = Field(None, min_length=1)
    default_channels: Optional[str] = Field(None, max_length=128)
    is_active: Optional[bool] = None


class TemplateRenderPreviewRequest(BaseModel):
    subject_template: str
    body_template: str
    context: Dict[str, Any] = Field(default_factory=dict)


class TemplateRenderPreviewResponse(BaseModel):
    rendered_subject: str
    rendered_body: str
    sanitized: bool = True
    warnings: List[str] = []


class NotificationDispatchRequest(BaseModel):
    user_id: UUID
    template_code: str
    context: Dict[str, Any] = Field(default_factory=dict)
    channels_override: Optional[List[str]] = None
    priority_tier: Optional[NotificationPriorityTier] = None


class NotificationPreferenceUpdate(BaseModel):
    category: str
    channels: Dict[str, bool] = Field(
        ...,
        description="Channel toggles e.g. {'email': true, 'sms': false, 'push': true}"
    )


class UnreadNotificationCountDTO(BaseModel):
    unread_count: int
    total_count: int
