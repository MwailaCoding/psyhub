"""Shared Foundation Contracts v1.0.0.

Publishes canonical interfaces for downstream groups:
- B1-CON-01 / contracts.auth.principal.v1
- B1-CON-08 / contracts.storage.provider.v1
- B1-CON-08 / contracts.events.audit.v1
- B1-CON-08 / contracts.jobs.background.v1
"""

from app.core.audit.hooks import (
    audit_sensitive_access_context,
    audit_sensitive_operation,
    get_audit_service,
    set_audit_service,
)
from app.core.audit.service import (
    AuditEventEnvelope,
    AuditOutcomeEnum,
    AuditServiceProtocol,
    DatabaseAuditService,
    InMemoryAuditService,
    SensitiveAccessEventEnvelope,
    SensitiveActionTypeEnum,
    SensitiveDataDomainEnum,
    sanitize_audit_metadata,
)
from app.core.database.dependencies import (
    get_db,
    get_rls_db,
    transactional_rls_context,
)
from app.core.database.rls import (
    GUC_ROLE,
    GUC_TENANT_ID,
    GUC_USER_ID,
    clear_session_rls_context,
    get_current_rls_gucs,
    set_session_rls_context,
)
from app.core.events.outbox import (
    OUTBOX_TABLE_NAME,
    FallbackTransactionalOutboxService,
    OutboxEventRecord,
    OutboxEventStatusEnum,
    TransactionalOutboxProtocol,
    check_outbox_table_exists,
)
from app.core.security.auth import (
    MockPrincipalProvider,
    SecurityContextMiddleware,
    get_current_principal,
    require_active_principal,
    require_permissions,
    require_resource_ownership,
    require_roles,
)
from app.core.security.context import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    clear_security_context,
    get_security_context,
    require_security_context,
    reset_security_context,
    scoped_security_context,
    set_security_context,
)
from app.core.storage import (
    ALLOWED_CONTENT_TYPES,
    STORAGE_TTL_MAPPING,
    CloudflareR2StorageService,
    IStorageService,
    MockStorageService,
    ObjectMetadataDTO,
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageClassificationEnum,
    StorageObjectNotFoundError,
    StorageSettings,
    StorageValidationError,
    get_storage_service,
    get_storage_settings,
    set_storage_service,
)
from app.core.worker import (
    TASK_REGISTRY,
    ARQBackgroundJobService,
    BackgroundJobServiceProtocol,
    InMemoryBackgroundJobService,
    JobExecutionStatus,
    JobPriorityEnum,
    JobRetryPolicy,
    JobStatusEnum,
    JobSubmission,
    WorkerConfig,
    WorkerSettings,
    get_job_service,
    get_worker_config,
    register_task,
    set_job_service,
)
