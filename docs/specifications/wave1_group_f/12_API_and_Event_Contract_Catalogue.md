# BE-WS13 & BE-WS12: Group F API and Event Contract Catalogue

**Document Reference**: `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations) & BE-WS13 (Communication, Security & Operational Shared Services)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Platform Administration, Moderation, Support & Safeguarding)  
**Author**: Specialist Communications & Contract Architect (Agent F04 / Agent F_WORKER_M2)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T17:00:00Z  
**Governing Baselines**: OpenAPI 3.1.0, JSON Schema 2020-12, Phase 5 Database Engineering Baseline (`psychhub_db`), Group A Shared Foundation Contracts (`shared_contract_catalogue.md`).

---

## 1. Executive Summary & Interface Standards

### 1.1 Scope
This document specifies the complete, binding API and Event contracts exposed and consumed by Group F across platform administration, content and professional moderation, support ticketing, complaints, confidential safeguarding, communications, unified audit, sensitive access logging, and data privacy operations.

### 1.2 Protocol & Architecture Standards
1. **REST / HTTP Guidelines**: RESTful endpoints exposed via FastAPI. All requests require `Authorization: Bearer <JWT>` containing verified user ID and role claims, plus `X-Correlation-ID: <UUID>` for distributed tracing.
2. **Payload Standards**: Request and response payloads are formatted strictly as JSON (`Content-Type: application/json; charset=utf-8`). Dates and timestamps use ISO 8601 (`YYYY-MM-DDTHH:MM:SS.sssZ`). UUIDs follow RFC 4122 v4.
3. **HTTP Status Code Conventions**:
   - `200 OK`: Successful resource retrieval, update, or synchronous execution.
   - `201 Created`: Successful entity creation (e.g., ticket, safeguarding case, hold).
   - `202 Accepted`: Asynchronous operation queued (e.g., notification dispatch, bulk export).
   - `204 No Content`: Successful execution with empty body (e.g., lockout reset, preference toggle).
   - `400 Bad Request`: Schema validation failure or check constraint violation.
   - `401 Unauthorized`: Missing, expired, or invalid JWT authentication token.
   - `403 Forbidden`: Authenticated user lacks required RBAC permission or fails PostgreSQL RLS policy.
   - `404 Not Found`: Resource does not exist (or concealed via security policy).
   - `409 Conflict`: Unique constraint violation or conflicting state (e.g., active legal hold blocking erasure).
   - `422 Unprocessable Entity`: Semantic validation failure (e.g., invalid email, invalid checksum).
   - `500 Internal Server Error`: Unhandled server exception.

---

## 2. Shared Domain Event Envelope Specification

Group F adopts the standardized CloudEvents-compliant domain event envelope specified by Group A (`shared_contract_catalogue.md`):

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "required": [
    "event_id",
    "event_type",
    "aggregate_type",
    "aggregate_id",
    "timestamp",
    "version",
    "correlation_id",
    "producer",
    "payload"
  ],
  "properties": {
    "event_id": { "type": "string", "format": "uuid" },
    "event_type": { "type": "string", "pattern": "^[a-z0-9_]+\\.[a-z0-9_]+\\.[a-z0-9_]+$" },
    "aggregate_type": { "type": "string" },
    "aggregate_id": { "type": "string", "format": "uuid" },
    "timestamp": { "type": "string", "format": "date-time" },
    "version": { "type": "string", "example": "1.0.0" },
    "correlation_id": { "type": "string", "format": "uuid" },
    "producer": { "type": "string", "example": "psychhub-backend-group-f" },
    "actor": {
      "type": "object",
      "properties": {
        "user_id": { "type": "string", "format": "uuid" },
        "role": { "type": "string" },
        "ip_address": { "type": "string" }
      }
    },
    "payload": { "type": "object" }
  }
}
```

---

## 3. Operational REST API Endpoints Catalogue

### 3.1 Administration & Staff Management (BE-WS12)

#### 1. Mutate User Account Status
- **Endpoint**: `PATCH /api/v1/admin/users/{user_id}/status`
- **RBAC Permission**: `admin:users:status_update` (`platform_admin`, `compliance_officer`)
- **Headers**: `Authorization: Bearer <JWT>`, `X-Correlation-ID: <UUID>`
- **Request Body**:
  ```json
  {
    "status": "suspended",
    "reason": "Suspected unauthorized account access flagged by automated fraud rule.",
    "revoke_all_sessions": true
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
      "previous_status": "active",
      "current_status": "suspended",
      "updated_at": "2026-11-10T17:01:00Z",
      "sessions_revoked": 3
    }
    ```
  - `400 Bad Request`: Invalid status transition.
  - `403 Forbidden`: Caller lacks required administrative permission.
  - `404 Not Found`: Target user does not exist.

#### 2. Reset Brute-Force Account Lockout
- **Endpoint**: `POST /api/v1/admin/users/{user_id}/reset-lockout`
- **RBAC Permission**: `admin:users:lockout_reset` (`platform_admin`, `support_agent`)
- **Headers**: `Authorization: Bearer <JWT>`, `X-Correlation-ID: <UUID>`
- **Request Body**:
  ```json
  {
    "verification_method": "phone_callback_verified",
    "verification_reference": "CB-88491"
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
      "failed_login_attempts": 0,
      "locked_until": null,
      "account_unlocked": true
    }
    ```
  - `403 Forbidden`: Unauthorized role.
  - `404 Not Found`: User not found.

---

### 3.2 Professional & Programme Moderation (BE-WS12)

#### 3. Review Professional Credential Application
- **Endpoint**: `POST /api/v1/admin/professionals/applications/{application_id}/decision`
- **RBAC Permission**: `admin:professionals:vet` (`credential_verifier`, `compliance_officer`)
- **Request Body**:
  ```json
  {
    "decision": "approved",
    "board_registry_verified": true,
    "statutory_board": "KMPDC",
    "license_number": "A.4892",
    "license_expiry_date": "2027-12-31",
    "notes": "Verified against KMPDC 2026 Active Practitioners Register."
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "application_id": "5c9b1a2e-4f3d-4e8a-9c1b-2d3e4f5a6b7c",
      "professional_profile_id": "7b8e1a2f-3d4c-4e8a-9c1b-2d3e4f5a6b7c",
      "verification_status": "verified",
      "practice_authorization_valid_until": "2027-12-31T23:59:59Z",
      "directory_listed": true
    }
    ```
  - `400 Bad Request`: License expiry date in past or missing board registration.
  - `409 Conflict`: Duplicate license number across active profiles.

#### 4. Programme Moderation Takedown
- **Endpoint**: `POST /api/v1/admin/moderation/programmes/{programme_id}/takedown`
- **RBAC Permission**: `admin:programmes:moderate` (`content_moderator`, `compliance_officer`)
- **Request Body**:
  ```json
  {
    "action": "unpublish",
    "reason_category": "unsubstantiated_clinical_claims",
    "moderator_notes": "Module 3 Lesson 2 promotes unverified detox therapy contrary to KPA clinical guidelines.",
    "allow_existing_learners_access": true
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "programme_id": "3d4e5f6a-7b8c-9d0e-1f2a-3b4c5d6e7f8a",
      "previous_status": "published",
      "current_status": "moderation_suspended",
      "hierarchy_preserved": true,
      "modules_count": 4,
      "lessons_count": 18,
      "takedown_timestamp": "2026-11-10T17:05:00Z"
    }
    ```

---

### 3.3 Support & Complaints Lifecycle (BE-WS12)

#### 5. Ingest Support Ticket
- **Endpoint**: `POST /api/v1/support/tickets`
- **RBAC Permission**: Authenticated user (`client`, `professional`, `support_agent`)
- **Request Body**:
  ```json
  {
    "subject": "Booking session disconnected unexpectedly",
    "category": "technical_telehealth",
    "priority": "high",
    "description": "Video session DISCON-994 dropped at 14:20 and could not reconnect.",
    "booking_id": "1f2e3d4c-5b6a-7f8e-9d0c-1b2a3f4e5d6c"
  }
  ```
- **Responses**:
  - `201 Created`:
    ```json
    {
      "id": "2a3b4c5d-6e7f-8a9b-0c1d-2e3f4a5b6c7d",
      "ticket_reference": "TICK-20261110-8F4A",
      "status": "open",
      "priority": "high",
      "first_response_due_at": "2026-11-10T21:05:00Z",
      "resolution_due_at": "2026-11-11T17:05:00Z"
    }
    ```

#### 6. Append Threaded Ticket Message
- **Endpoint**: `POST /api/v1/support/tickets/{ticket_id}/messages`
- **RBAC Permission**: Ticket Owner or `support_agent`
- **Request Body**:
  ```json
  {
    "message_body": "Investigated WebRTC signaling logs; customer encountered local network timeout.",
    "is_internal_note": true
  }
  ```
- **Responses**:
  - `201 Created`: Returns message object. Note that when `is_internal_note = true`, non-staff users receive 403 or filtered views.

---

### 3.4 Confidential Safeguarding Operations (BE-WS12)

#### 7. Blind Escalation from Support Ticket
- **Endpoint**: `POST /api/v1/support/tickets/{ticket_id}/escalate-to-safeguarding`
- **RBAC Permission**: `support_agent`, `complaints_officer`
- **Request Body**:
  ```json
  {
    "risk_level": "immediate_harm",
    "incident_category": "suicidal_ideation",
    "escalation_notes": "User expressed active suicide intent in ticket chat."
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "escalation_successful": true,
      "ticket_id": "2a3b4c5d-6e7f-8a9b-0c1d-2e3f4a5b6c7d",
      "ticket_status": "escalated_to_safeguarding",
      "message": "Ticket contents sanitized and transferred to Safeguarding Unit. Local ticket access terminated."
    }
    ```
  - Note: Does **not** return the generated safeguarding case ID or reference code to ordinary support agents.

#### 8. Retrieve Safeguarding Case (Restricted RLS)
- **Endpoint**: `GET /api/v1/safeguarding/cases/{case_id}`
- **RBAC Permission**: `safeguarding_lead` or actively assigned `safeguarding_officer`
- **Responses**:
  - `200 OK`: Full confidential case payload, evidence list, and event history.
  - `403 Forbidden`: Non-safeguarding staff or unassigned officer.

---

### 3.5 Communications & Notifications (BE-WS13)

#### 9. Query In-App Notification Inbox
- **Endpoint**: `GET /api/v1/notifications/inbox`
- **RBAC Permission**: Authenticated User (Owner)
- **Query Params**: `unread_only=true`, `page=1`, `limit=20`
- **Responses**:
  - `200 OK`:
    ```json
    {
      "total_unread": 2,
      "items": [
        {
          "id": "7d8e9f0a-1b2c-3d4e-5f6a-7b8c9d0e1f2a",
          "event_code": "CLIN_SESSION_REMINDER_1H",
          "title": "Upcoming Therapy Session in 1 Hour",
          "body": "Your video consultation with Dr. Jane Doe starts at 18:00 UTC.",
          "priority": "HIGH",
          "is_read": false,
          "created_at": "2026-11-10T17:00:00Z",
          "action_url": "https://app.psychhub.co.ke/sessions/1f2e3d4c"
        }
      ]
    }
    ```

#### 10. Update User Notification Preferences
- **Endpoint**: `PUT /api/v1/notifications/preferences`
- **RBAC Permission**: Authenticated User (Owner)
- **Request Body**:
  ```json
  {
    "preferences": [
      {
        "category": "marketing",
        "channel_email": false,
        "channel_sms": false,
        "channel_push": true
      },
      {
        "category": "security",
        "channel_email": false
      }
    ]
  }
  ```
- **Responses**:
  - `400 Bad Request`: If user attempts to opt out of mandatory `security` or `financial` alerts under Kenya DPA 2019:
    ```json
    {
      "error_code": "MANDATORY_ALERT_OPT_OUT_PROHIBITED",
      "message": "Security and financial notifications cannot be disabled pursuant to statutory compliance requirements."
    }
    ```

---

### 3.6 Data Privacy, Legal Holds & Audit (BE-WS13)

#### 11. Submit Data Subject Request (DSR)
- **Endpoint**: `POST /api/v1/privacy/dsr`
- **RBAC Permission**: Authenticated User (Data Subject)
- **Request Body**:
  ```json
  {
    "request_type": "erasure",
    "reason": "Exercising Right to be Forgotten under Kenya DPA Section 40."
  }
  ```
- **Responses**:
  - `201 Created`:
    ```json
    {
      "dsr_id": "9a8b7c6d-5e4f-3a2b-1c0d-9e8f7a6b5c4d",
      "request_type": "erasure",
      "status": "received",
      "statutory_deadline": "2026-12-10T17:00:00Z"
    }
    ```

#### 12. Apply Legal Retention Hold
- **Endpoint**: `POST /api/v1/compliance/holds`
- **RBAC Permission**: `compliance_officer`, `safeguarding_lead`
- **Request Body**:
  ```json
  {
    "user_id": "8b9e4a1c-3d2f-4e5a-9c7b-1a2b3c4d5e6f",
    "hold_type": "legal_dispute",
    "reason": "Civil litigation suit High Court Case No. 441 of 2026.",
    "metadata_json": { "court_reference": "HC/441/2026" }
  }
  ```
- **Responses**:
  - `201 Created`: Returns hold details with `is_active = true`.

---

## 4. Cross-Group Domain Event Catalogue

### 4.1 Events Emitted by Group F
| Event Type | Aggregate Type | Trigger Condition | Consuming Groups |
|---|---|---|---|
| `admin.user.status_updated` | `User` | User account suspended, activated, or deactivated. | Group B (Session Revocation) |
| `moderation.programme.unpublished` | `Programme` | Content moderator suspends programme publication. | Group C (Curriculum Catalog) |
| `safeguarding.hold.triggered` | `SafeguardingCase` | Severe safeguarding case applies retention hold. | Group F (Privacy Engine) |
| `communication.notification.dispatched` | `Notification` | Background worker successfully routes message. | Group A (Metrics / Telemetry) |
| `privacy.dsr.erasure_completed` | `DataSubjectRequest` | Non-statutory user data purged. | Group B, C, D (Account Sync) |

### 4.2 Events Consumed by Group F
| Event Type | Producer Group | Action Taken by Group F |
|---|---|---|
| `identity.user.registered` | Group B | Dispatch welcome email & verify privacy notices acknowledged. |
| `identity.auth.brute_force_locked` | Group B | Route `SEC_ACCOUNT_LOCKED` notification to affected user. |
| `curriculum.programme.submitted_review` | Group C | Ingest into `content_moderator` review queue. |
| `clinical.session.disputed` | Group D | Ingest formal complaint and evaluate clinical hold. |
| `clinical.session.urgent_flag` | Group D | Ingest into safeguarding triage (`risk_level = 'high_risk'`). |
| `payment.invoice.paid` | Group E | Route `FIN_PAYMENT_SUCCESS` transactional notification. |
| `payment.charge.disputed` | Group E | Ingest support ticket & apply `tax_investigation` hold. |

---

## 5. Third-Party Provider Webhook Ingestion Contracts

### 5.1 Inbound Email Telemetry Contract (SendGrid / Postmark)
- **Endpoint**: `POST /api/v1/webhooks/communications/email`
- **Security**: Webhook HMAC Signature verification (`X-Webhook-Signature: <HMAC-SHA256>`).
- **Normalized Ingestion Payload**:
  ```json
  {
    "event_type": "bounced",
    "provider_message_id": "sg_msg_984128491",
    "recipient_email": "client@example.co.ke",
    "bounce_type": "hard_bounce",
    "diagnostic_code": "550 5.1.1 User unknown",
    "timestamp": "2026-11-10T17:15:00Z"
  }
  ```
- **System Action**: Updates `notifications.status = 'bounced'`, updates `users.email_deliverable = false`, logs audit trail.

---

## 6. Verification & Sign-Offs

- **Group A Infrastructure Alignment**: Confirmed compatibility with FastAPI factory, Celery broker envelopes, and PostgreSQL connection pool.
- **Group F QA Sign-Off**: Formally reviewed and signed off by Agent F07 (Independent Security & Operations QA).
