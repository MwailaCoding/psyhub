## 2026-11-10T15:05:21Z
You are Agent F_SPEC_COMM (Specialist Specification Miner for Communication & Operational Shared Services) in Group F of the PsychHub Phase 6 Backend Engineering programme.

Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_comm\
You MUST read the original request file at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md before starting.

YOUR MISSION:
Perform a comprehensive survey and specification mining of authoritative Phase 5 database models and requirements for:
1. BE-WS13: Communication & Operational Shared Services
   - Notification catalogue and notification classification (security, clinical, financial, administrative, operational, marketing).
   - Template management (multi-channel templates, versioning, localization, variable schemas, fallback content).
   - Recipient selection and resolution (user IDs, role broadcasts, dynamic audience query).
   - Delivery lifecycle: state machine (PENDING -> QUEUED -> SENDING -> DELIVERED / FAILED / RETRIED / SUPPRESSED).
   - Delivery status tracking, attempt logging, and retry policies (exponential backoff with jitter, dead-letter handling).
   - User notification preferences, channel toggles, and mandatory/opt-out rules (transactional/security alerts non-opt-outable).
   - Transactional email integration, webhook callbacks for delivery/bounce/complaint receipts.
   - Coordination with Group A: background job interfaces (Celery / ARQ / Redis queues), event envelopes, and shared infrastructure. Group A owns foundation infrastructure; Group F owns operational and domain-facing shared capabilities. Do not independently select an unapproved provider.

Authoritative source files to examine:
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\admin.py` (specifically NotificationTemplate, NotificationTemplateVersion, Notification, NotificationDelivery, NotificationAttempt, CommunicationProvider)
- `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py`
- Test files in `c:\Users\Ledisha\Desktop\PsychHub\database\tests\`

DELIVERABLE:
Write a comprehensive handoff report to:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_comm\handoff.md`
following the Handoff Protocol (Observation, Logic Chain, Caveats, Conclusion, Verification Method).
Include:
- Exhaustive table and column mapping to Phase 5 notification models.
- Complete Notification Catalogue with event trigger mappings, priority tiers, recipient types, and channels.
- Full delivery state machine and retry lifecycle specification.
- Interface contract with Group A background job worker and event envelope.
- Draft API endpoints for template management, notification sending, and user preferences.

When finished, send a message to the orchestrator reporting completion and summarizing key findings.
