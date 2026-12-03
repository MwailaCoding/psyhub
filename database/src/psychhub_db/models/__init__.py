"""Master models package exporting all domain entities for PsychHub database."""

# Domain 1: Identity & Access
from psychhub_db.models.identity import (
    User,
    UserProfile,
    Role,
    UserRole,
    AuthSession,
    EmailVerification,
    AccountStatusHistory,
    SecurityEvent,
)

# Domain 2: Professionals & Verification
from psychhub_db.models.professionals import (
    ProfessionalCategory,
    ProfessionalProfile,
    ProfessionalApplication,
    ApplicationReview,
    ProfessionalCredential,
    CredentialDocument,
    CredentialVerification,
    ProfessionalAuthorization,
    ProfessionalService,
)

# Domain 3: Marketplace & Programmes
from psychhub_db.models.marketplace import (
    Programme,
    Module,
    Lesson,
    Resource,
    ResourceAttachment,
    PriceHistory,
    PublicationHistory,
    Enrolment,
)

# Domain 3 (cont): Learning Progress
from psychhub_db.models.learning import (
    ProgrammeProgress,
    ModuleProgress,
    LessonProgress,
)

# Domain 4: Therapist-Client Engagements & Intake
from psychhub_db.models.engagements import (
    ClientProfessionalRelationship,
    IntakeForm,
    IntakeQuestion,
    IntakeSubmission,
    IntakeResponse,
    ConsentType,
    ConsentVersion,
    ConsentRecord,
    EngagementObjective,
    EngagementSessionSummary,
    EngagementFollowUpActivity,
    EngagementSharedResource,
)

# Domain 4 (cont): Bookings, Sessions & Video Conferencing
from psychhub_db.models.bookings import (
    SlotReservation,
    Booking,
    SessionModel,
    VideoMeeting,
    MeetingParticipant,
    RecordingConsent,
    RecordingMetadata,
    AvailabilityRule,
    IdempotencyRecord,
)

# Domain 5: Payments, Subscriptions & Earnings
from psychhub_db.models.payments import (
    PaymentProvider,
    Payment,
    ProviderEvent,
    FinancialObligation,
    PaymentAllocation,
    Refund,
    SubscriptionPlan,
    ProfessionalSubscription,
    SubscriptionEvent,
    CommissionRule,
    ProfessionalEarning,
)

# Domain 5 (cont): Double-Entry Financial Ledger & Payouts
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerTransaction,
    LedgerEntry,
    Payout,
    PayoutItem,
    ReconciliationRecord,
)

# Domain 6: Administration & Isolated Safeguarding
from psychhub_db.models.administration import (
    SafeguardingCase,
    SafeguardingAssignment,
    SafeguardingEvidence,
    SafeguardingEvent,
    SupportTicket,
    TicketMessage,
    TicketAssignment,
    Complaint,
    ComplaintReview,
    ModerationCase,
    ModerationAction,
    NotificationTemplate,
    NotificationTemplateVersion,
    Notification,
    NotificationDelivery,
    NotificationPreference,
    PlatformSetting,
    Announcement,
    AdministrativeAction,
)

# Domain 7: Audit, Privacy & Governance
from psychhub_db.models.audit import (
    AuditEvent,
    SensitiveAccessEvent,
    PrivacyNoticeVersion,
    PrivacyAcknowledgement,
    DataRetentionHold,
    DataSubjectRequest,
    DataSubjectRequestEvent,
    DataLifecycleEvent,
)

# Domain: Messaging & Outbox
from psychhub_db.models.events import OutboxEvent

__all__ = [
    # Domain 1
    "User",
    "UserProfile",
    "Role",
    "UserRole",
    "AuthSession",
    "EmailVerification",
    "AccountStatusHistory",
    "SecurityEvent",
    # Domain 2
    "ProfessionalCategory",
    "ProfessionalProfile",
    "ProfessionalApplication",
    "ApplicationReview",
    "ProfessionalCredential",
    "CredentialDocument",
    "CredentialVerification",
    "ProfessionalAuthorization",
    "ProfessionalService",
    # Domain 3
    "Programme",
    "Module",
    "Lesson",
    "Resource",
    "ResourceAttachment",
    "PriceHistory",
    "PublicationHistory",
    "Enrolment",
    # Domain 3 (cont)
    "ProgrammeProgress",
    "ModuleProgress",
    "LessonProgress",
    # Domain 4
    "ClientProfessionalRelationship",
    "IntakeForm",
    "IntakeQuestion",
    "IntakeSubmission",
    "IntakeResponse",
    "ConsentType",
    "ConsentVersion",
    "ConsentRecord",
    "EngagementObjective",
    "EngagementSessionSummary",
    "EngagementFollowUpActivity",
    "EngagementSharedResource",
    # Domain 4 (cont)
    "SlotReservation",
    "Booking",
    "SessionModel",
    "VideoMeeting",
    "MeetingParticipant",
    "RecordingConsent",
    "RecordingMetadata",
    "AvailabilityRule",
    "IdempotencyRecord",
    # Domain 5
    "PaymentProvider",
    "Payment",
    "ProviderEvent",
    "FinancialObligation",
    "PaymentAllocation",
    "Refund",
    "SubscriptionPlan",
    "ProfessionalSubscription",
    "SubscriptionEvent",
    "CommissionRule",
    "ProfessionalEarning",
    # Domain 5 (cont)
    "LedgerAccount",
    "LedgerTransaction",
    "LedgerEntry",
    "Payout",
    "PayoutItem",
    "ReconciliationRecord",
    # Domain 6
    "SafeguardingCase",
    "SafeguardingAssignment",
    "SafeguardingEvidence",
    "SafeguardingEvent",
    "SupportTicket",
    "TicketMessage",
    "TicketAssignment",
    "Complaint",
    "ComplaintReview",
    "ModerationCase",
    "ModerationAction",
    "NotificationTemplate",
    "NotificationTemplateVersion",
    "Notification",
    "NotificationDelivery",
    "NotificationPreference",
    "PlatformSetting",
    "Announcement",
    "AdministrativeAction",
    # Domain 7
    "AuditEvent",
    "SensitiveAccessEvent",
    "PrivacyNoticeVersion",
    "PrivacyAcknowledgement",
    "DataRetentionHold",
    "DataSubjectRequest",
    "DataSubjectRequestEvent",
    "DataLifecycleEvent",
    # Outbox
    "OutboxEvent",
]
