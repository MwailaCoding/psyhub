# PsychHub Phase 6 Wave 1 Group A: Group B–F Downstream Dependency & Integration Guide

**Document Identifier:** `SPEC-BE-WS01-DEL-11`  
**Document Version:** `1.0.0`  
**Classification:** Technical Integration & Developer Guide  
**Governing Workstreams:** BE-WS01 (Foundation Architecture), BE-WS13 (Communication, Security & Shared Services)  
**Authoring Agents:** Agent A06 (Independent Technical Review), Agent A00 (Group Lead / Chief Foundation Architect)  
**Target Consumers:** Group B (Identity & Access), Group C (Marketplace & Learning), Group D (Engagements & Bookings), Group E (Finance & Payments), Group F (Administration, Operations & Governance)  
**Status:** Approved Engineering Baseline (G1 Contract Freeze)  
**Date:** 10 November 2026  

---

## Executive Summary & Downstream Architecture

This guide serves as the canonical integration manual for engineering teams building domain capabilities in Groups B, C, D, E, and F during Wave 2. Group A provides the shared architectural foundation: database session lifecycles, PostgreSQL Row-Level Security (RLS) context propagation, Cloudflare R2 object storage, background job processing, structured logging, audit trails, and API conventions.

To prevent circular dependencies, merge blockades, and architectural drift, all downstream groups consume shared capabilities exclusively through the **Shared Contract Catalogue (`app.core.contracts.v1`)**.

```mermaid
graph TD
    subgraph Foundation_Group_A["Group A: Foundation Infrastructure"]
        DB["contracts.database.session.v1<br/>(get_db_session, transactional)"]
        Auth["contracts.auth.principal.v1<br/>(AuthenticatedPrincipal, require_roles)"]
        API["contracts.api.response_conventions.v1<br/>(APIResponse, PaginatedResponse, APIError)"]
        Storage["contracts.storage.provider.v1<br/>(IStorageService, StorageTier)"]
        Audit["contracts.events.audit.v1<br/>(IAuditLogger, AuditEvent)"]
        Domain["contracts.events.domain.v1<br/>(IDomainEventEmitter, Outbox)"]
        Jobs["contracts.jobs.background.v1<br/>(IJobQueue, RetryPolicy)"]
        Config["contracts.config.access.v1<br/>(get_settings, Settings)"]
    end

    subgraph Downstream_Wave_2_Groups["Downstream Domain Implementations (Wave 2)"]
        GroupB["Group B: Identity, Auth & Profiles<br/>(BE-WS02, BE-WS03, BE-WS04)"]
        GroupC["Group C: Marketplace & Learning<br/>(BE-WS05, BE-WS06)"]
        GroupD["Group D: Bookings & Consultations<br/>(BE-WS07, BE-WS08, BE-WS09)"]
        GroupE["Group E: Payments & Financial Ledger<br/>(BE-WS10, BE-WS11)"]
        GroupF["Group F: Admin, Safety & Notifications<br/>(BE-WS12, BE-WS13, BE-WS14)"]
    end

    Foundation_Group_A --> GroupB
    Foundation_Group_A --> GroupC
    Foundation_Group_A --> GroupD
    Foundation_Group_A --> GroupE
    Foundation_Group_A --> GroupF
```

---

## Submodule 1: Downstream Dependency Matrix & Contract Mapping

### 1. Objective
Provide a unified matrix mapping every Wave 2 engineering group (B through F) to the specific Group A shared contracts, database models, configuration keys, and background queues they consume.

### 2. Scope
Covers all 5 downstream groups across all 14 backend workstreams. Out of scope: domain-internal schemas internal to downstream modules.

### 3. Architecture
The dependency relationship is strictly one-way: Downstream domain modules depend upon `app.core` and `psychhub_db`. Group A foundational modules never import from downstream domain modules.

```mermaid
graph LR
    subgraph Core_Contracts["app.core.contracts.v1"]
        C1["C1: DB Session"]
        C2["C2: Auth Principal"]
        C3["C3: API Envelope"]
        C4["C4: Storage R2"]
        C5["C5: Audit Events"]
        C6["C6: Domain Events"]
        C7["C7: Background Jobs"]
        C8["C8: Configuration"]
    end

    subgraph Consumer_Groups["Consumer Groups"]
        B["Group B (Identity)"]
        C["Group C (Marketplace)"]
        D["Group D (Bookings)"]
        E["Group E (Finance)"]
        F["Group F (Operations)"]
    end

    B --> C1 & C2 & C3 & C4 & C5 & C8
    C --> C1 & C2 & C3 & C4 & C5 & C6 & C7 & C8
    D --> C1 & C2 & C3 & C4 & C5 & C6 & C7 & C8
    E --> C1 & C2 & C3 & C5 & C6 & C7 & C8
    F --> C1 & C2 & C3 & C4 & C5 & C6 & C7 & C8
```

### 4. Components
- **Consolidated Matrix Table**: Defines exact contract consumption, required configurations, and database dependencies per group.

| Consumer Group | Primary Workstreams | Consumed Shared Contracts | Database Model Domain (`psychhub_db`) | Primary Background Jobs |
| :--- | :--- | :--- | :--- | :--- |
| **Group B** (Identity, Profiles) | BE-WS02, BE-WS03, BE-WS04 | C1 (DB), C2 (Auth), C3 (API), C4 (Storage), C5 (Audit), C8 (Config) | `core.users`, `core.credentials`, `profiles.therapist_profiles` | Verification email dispatch, credential verification |
| **Group C** (Marketplace, Learning) | BE-WS05, BE-WS06 | C1 (DB), C2 (Auth), C3 (API), C4 (Storage), C5 (Audit), C6 (Events), C7 (Jobs), C8 (Config) | `programmes.programmes`, `programmes.modules`, `learning.enrolments` | Video transcoding hook, certificate generation |
| **Group D** (Bookings, Clinical) | BE-WS07, BE-WS08, BE-WS09 | C1 (DB), C2 (Auth), C3 (API), C4 (Storage), C5 (Audit), C6 (Events), C7 (Jobs), C8 (Config) | `engagements.slots`, `engagements.bookings`, `clinical.notes` | Slot reservation expiry reaper, session reminder dispatch |
| **Group E** (Payments, Ledger) | BE-WS10, BE-WS11 | C1 (DB), C2 (Auth), C3 (API), C5 (Audit), C6 (Events), C7 (Jobs), C8 (Config) | `billing.invoices`, `payments.mpesa_transactions`, `finance.double_entry_ledger` | Payment reconciliation worker, M-Pesa webhook processor |
| **Group F** (Admin, Governance) | BE-WS12, BE-WS13, BE-WS14 | C1 (DB), C2 (Auth), C3 (API), C4 (Storage), C5 (Audit), C6 (Events), C7 (Jobs), C8 (Config) | `governance.safeguarding_cases`, `audit.security_logs` | Safeguarding escalation triggers, virus scanner worker |

### 5. Interfaces
Shared contract imports are standardized at:
```python
from app.core.contracts.v1 import (
    # Database
    get_db_session,
    transactional,
    # Authentication & Principals
    AuthenticatedPrincipal,
    get_current_principal,
    require_roles,
    # Response Conventions
    APIResponse,
    PaginatedResponse,
    APIError,
    # Storage
    IStorageService,
    StorageTier,
    get_storage_service,
    # Audit & Domain Events
    IAuditLogger,
    get_audit_logger,
    AuditEvent,
    IDomainEventEmitter,
    get_domain_event_emitter,
    # Background Processing
    IJobQueue,
    get_job_queue,
    # Configuration
    get_settings,
    Settings,
)
```

### 6. Dependencies
- `app.core.contracts.v1` package exports.
- `psychhub_db` installed package.
- `fastapi` dependency injection runtime.

### 7. Security
Downstream groups cannot bypass security dependencies. Attempting to access database sessions without transaction management or circumventing RLS GUC injection is flagged by automated CI linters.

### 8. Failure Handling
Missing configuration parameters or uninitialized services fail fast during FastAPI startup validation before any routes can accept traffic.

### 9. Testing
Contract test harness (`tests/contracts/test_downstream_compliance.py`) verifies all 5 group interfaces adhere strictly to contract schemas.

### 10. Acceptance Criteria
- [ ] Complete mapping of all 5 downstream groups across all 8 foundation contracts.
- [ ] Zero circular imports between `app.core` and downstream feature packages.
- [ ] All shared contracts versioned at `v1.0.0`.

---

## Submodule 2: Group B Integration Recipe (Identity, Auth & Profiles)

### 1. Objective
Specify concrete integration patterns for Group B (BE-WS02 Identity, BE-WS03 Professional Profiles, BE-WS04 Client Profiles), focusing on password hashing, session management, credential document storage, and audit logging.

### 2. Scope
Covers authentication endpoint construction, user registration, therapist onboarding, professional license document upload via R2, and security audit event emission. Out of scope: specific OAuth2 identity provider protocols.

### 3. Architecture
Group B implements authentication logic while consuming Group A's database session management, rate-limiting interfaces, R2 storage abstraction for credential PDFs, and audit logger.

```mermaid
sequenceDiagram
    autonumber
    actor Therapist as Professional Applicant
    participant Router as Group B Onboarding Router
    participant DB as Group A Database Session (C1)
    participant Storage as Group A Storage Provider (C4)
    participant Audit as Group A Audit Logger (C5)

    Therapist->>Router: POST /api/v1/professionals/credentials/upload-url (license.pdf)
    Router->>Storage: generate_presigned_upload_url(tier=PROTECTED_RESOURCES, key, mime)
    Storage-->>Router: PresignedUploadResponse (upload_url, object_id)
    Router->>DB: INSERT professional_credentials (status=PENDING_UPLOAD, storage_ref)
    Router->>Audit: log(CREDENTIAL_UPLOAD_INITIATED)
    Router-->>Therapist: 201 Created (upload_url, credential_id)
```

### 4. Components
- `app.modules.identity.router`: FastAPI route handlers for login/registration.
- `app.modules.professionals.service`: Business service handling profile verification and credential uploads.

### 5. Interfaces & Implementation Recipe
```python
"""Example: Group B Credential Upload Route Handler"""
from fastapi import APIRouter, Depends, status
from app.core.contracts.v1 import (
    get_db_session,
    transactional,
    AuthenticatedPrincipal,
    get_current_principal,
    require_roles,
    IStorageService,
    get_storage_service,
    StorageTier,
    IAuditLogger,
    get_audit_logger,
    AuditEvent,
    APIResponse,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session

router = APIRouter(prefix="/professionals", tags=["Professional Credentials"])

class CredentialUploadRequest(BaseModel):
    document_title: str
    filename: str
    content_type: str
    file_size_bytes: int

@router.post("/credentials/upload-intent", status_code=status.HTTP_201_CREATED)
@transactional()
async def request_credential_upload(
    payload: CredentialUploadRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["THERAPIST", "PSYCHIATRIST"])),
    storage: IStorageService = Depends(get_storage_service),
    audit: IAuditLogger = Depends(get_audit_logger),
    db: Session = Depends(get_db_session),
) -> APIResponse[dict]:
    # 1. Generate presigned upload URL via Group A Storage Provider (Contract C4)
    object_key = f"credentials/{principal.user_id}/{payload.filename}"
    upload_res = await storage.generate_presigned_upload_url(
        bucket_tier=StorageTier.PROTECTED_RESOURCES,
        object_key=object_key,
        content_type=payload.content_type,
        max_size_bytes=payload.file_size_bytes,
        expires_in_seconds=900,
    )
    
    # 2. Record credential metadata in PostgreSQL (Contract C1)
    db.execute(
        """
        INSERT INTO core.credentials (user_id, document_title, storage_ref, status)
        VALUES (:user_id, :title, :ref, 'PENDING_UPLOAD')
        """,
        {"user_id": principal.user_id, "title": payload.document_title, "ref": object_key}
    )
    
    # 3. Emit immutable audit event (Contract C5)
    await audit.log(AuditEvent(
        event_type="CREDENTIAL_UPLOAD_REQUESTED",
        actor_id=principal.user_id,
        resource_id=object_key,
        metadata={"filename": payload.filename, "size": payload.file_size_bytes}
    ))
    
    return APIResponse(data={
        "upload_url": upload_res.upload_url,
        "object_key": upload_res.object_key,
        "expires_at": upload_res.expires_at,
    })
```

### 6. Dependencies
- Group A Contracts C1, C2, C4, C5, C8.
- PostgreSQL tables `core.users`, `core.credentials`.

### 7. Security
- Route enforces `require_roles(["THERAPIST", "PSYCHIATRIST"])`.
- Storage tier enforces `PROTECTED_RESOURCES` with a 15-minute presigned upload TTL.

### 8. Failure Handling
- If storage provider raises `StorageServiceError`, the transaction automatically rolls back, preventing orphaned credential database records.

### 9. Testing
- Mock `IStorageService` and `IAuditLogger` in pytest fixtures to test route responses and database side effects in isolation.

### 10. Acceptance Criteria
- [ ] Group B correctly utilizes `get_db_session` and `@transactional()`.
- [ ] Credential documents uploaded exclusively to `PROTECTED_RESOURCES` tier.
- [ ] Every authentication and credential lifecycle action emits an audit event.

---

## Submodule 3: Group C Integration Recipe (Marketplace & Learning)

### 1. Objective
Specify integration patterns for Group C (BE-WS05 Marketplace & Content, BE-WS06 Learning & Enrolments), focusing on multimedia programme resource storage, domain events for course publishing, and background jobs for video processing.

### 2. Scope
Covers programme creation, module ordering, video resource upload via R2, publishing event emission via the Transactional Outbox, and learner progress tracking. Out of scope: video player UI components.

### 3. Architecture
Group C manages course hierarchy and enrolments. When an instructor uploads a programme video or PDF resource, Group C uses Group A's storage contract. When a programme is published, Group C writes an event to the transactional outbox (`contracts.events.domain.v1`).

```mermaid
graph TD
    Instructor["Instructor"] --> PublishRoute["POST /programmes/{id}/publish"]
    PublishRoute --> DBTx["SQLAlchemy Session (Contract C1)"]
    DBTx --> UpdateProg["Update Programme Status = PUBLISHED"]
    DBTx --> OutboxInsert["Insert DomainEvent into core.outbox_events (Contract C6)"]
    PublishRoute --> WorkerQueue["Enqueue Video Processing Job (Contract C7)"]
```

### 4. Components
- `app.modules.programmes.router`: Programme management endpoints.
- `app.modules.learning.service`: Progress tracking and enrolment verification.

### 5. Interfaces & Implementation Recipe
```python
"""Example: Group C Programme Publishing and Outbox Event Emission"""
from fastapi import APIRouter, Depends, status
from app.core.contracts.v1 import (
    get_db_session,
    transactional,
    AuthenticatedPrincipal,
    require_roles,
    IDomainEventEmitter,
    get_domain_event_emitter,
    IJobQueue,
    get_job_queue,
    APIResponse,
)
from sqlalchemy.orm import Session
from uuid import UUID

router = APIRouter(prefix="/programmes", tags=["Marketplace Programmes"])

@router.post("/{programme_id}/publish", status_code=status.HTTP_200_OK)
@transactional()
async def publish_programme(
    programme_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["THERAPIST", "INSTRUCTOR"])),
    db: Session = Depends(get_db_session),
    events: IDomainEventEmitter = Depends(get_domain_event_emitter),
    jobs: IJobQueue = Depends(get_job_queue),
) -> APIResponse[dict]:
    # 1. Update programme state in PostgreSQL
    db.execute(
        """
        UPDATE programmes.programmes
        SET status = 'PUBLISHED', published_at = clock_timestamp()
        WHERE id = :id AND author_user_id = :author_id
        """,
        {"id": programme_id, "author_id": principal.user_id}
    )
    
    # 2. Emit Domain Event via Transactional Outbox (Contract C6)
    # This guarantees atomicity: event is written in the exact same DB transaction!
    await events.emit_in_transaction(
        db=db,
        event_name="programme.published",
        aggregate_type="programme",
        aggregate_id=str(programme_id),
        payload={"author_id": str(principal.user_id), "programme_id": str(programme_id)},
    )
    
    # 3. Enqueue asynchronous search index refresh (Contract C7)
    await jobs.enqueue("refresh_catalogue_search_index", programme_id=str(programme_id))
    
    return APIResponse(data={"programme_id": programme_id, "status": "PUBLISHED"})
```

### 6. Dependencies
- Group A Contracts C1, C2, C3, C6, C7.
- Tables `programmes.programmes`, `core.outbox_events`.

### 7. Security
- Only authors or admin roles can publish programmes.
- Resources marked private can only be accessed via short-lived presigned GET URLs generated on-the-fly for verified enrolled learners.

### 8. Failure Handling
- If the database commit fails, the transactional outbox event is rolled back simultaneously, preventing phantom events.

### 9. Testing
- Test suite verifies that calling publish writes a row to `core.outbox_events` and enqueues the search index background task.

### 10. Acceptance Criteria
- [ ] Programme resources leverage Group A `IStorageService` exclusively.
- [ ] Publishing operations emit events using `emit_in_transaction`.
- [ ] Enrolment progress updates conform to API response conventions.

---

## Submodule 4: Group D Integration Recipe (Engagements, Slots & Bookings)

### 1. Objective
Specify integration patterns for Group D (BE-WS07 Professional Availability, BE-WS08 Teleconsultations & Bookings, BE-WS09 Clinical Notes), focusing on concurrency-safe slot reservations, RLS context injection for clinical notes, and session recording storage.

### 2. Scope
Covers slot availability management, booking creation with GiST exclusion constraint safety, clinical intake note encryption and RLS scoping, and video consultation recording URLs. Out of scope: WebRTC media server signaling.

### 3. Architecture
Group D relies on Group A's database session with PostgreSQL transaction-local GUCs (`app.current_user_id`, `app.current_role`) to activate RLS policies on `clinical.notes`. Concurrency conflicts on double-booking are caught via PostgreSQL `ex_slot_reservations_no_overlap` exclusion constraints.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Patient / Client
    participant Router as Group D Booking Router
    participant DB as Group A Database Session (C1)
    participant Outbox as Group A Outbox (C6)

    Client->>Router: POST /api/v1/bookings/reserve (slot_id)
    Router->>DB: BEGIN TRANSACTION + set_config('app.current_user_id', client_id, true)
    Router->>DB: INSERT INTO engagements.slot_reservations (slot_id, client_id, period)
    Note over DB: PostgreSQL GiST constraint enforces no time overlap
    DB-->>Router: Reservation Created (200 OK)
    Router->>Outbox: emit_in_transaction(booking.reserved)
    Router->>DB: COMMIT (Auto-resets GUCs)
    Router-->>Client: 201 Created (reservation_id, payment_window_expiry)
```

### 4. Components
- `app.modules.bookings.router`: Reservation and booking lifecycle endpoints.
- `app.modules.clinical.service`: Clinical notes and intake assessment management.

### 5. Interfaces & Implementation Recipe
```python
"""Example: Group D Slot Reservation with Exclusion Constraint Handling"""
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.contracts.v1 import (
    get_db_session,
    transactional,
    AuthenticatedPrincipal,
    require_roles,
    APIResponse,
    APIError,
)
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from uuid import UUID
from datetime import datetime

router = APIRouter(prefix="/bookings", tags=["Bookings & Engagements"])

@router.post("/reserve-slot", status_code=status.HTTP_201_CREATED)
@transactional()
async def reserve_consultation_slot(
    therapist_id: UUID,
    start_time: datetime,
    end_time: datetime,
    principal: AuthenticatedPrincipal = Depends(require_roles(["CLIENT"])),
    db: Session = Depends(get_db_session),
) -> APIResponse[dict]:
    try:
        # PostgreSQL GiST exclusion constraint prevents any overlapping slot reservation
        result = db.execute(
            """
            INSERT INTO engagements.slot_reservations (
                therapist_id, client_id, reservation_window, status, expires_at
            )
            VALUES (
                :therapist_id, :client_id, tstzrange(:start, :end, '[)'), 'HELD', clock_timestamp() + interval '15 minutes'
            )
            RETURNING id, expires_at
            """,
            {
                "therapist_id": therapist_id,
                "client_id": principal.user_id,
                "start": start_time,
                "end": end_time,
            }
        ).mappings().first()
        
        return APIResponse(data={
            "reservation_id": result["id"],
            "expires_at": result["expires_at"],
            "status": "HELD",
        })
    except IntegrityError as exc:
        # Concurrency collision: another client reserved the overlapping slot in parallel
        if "ex_slot_reservations_no_overlap" in str(exc):
            raise APIError.conflict(
                message="The selected appointment time is no longer available. Please select another slot.",
                code="SLOT_ALREADY_RESERVED"
            )
        raise
```

### 6. Dependencies
- Group A Contracts C1, C2, C3, C6.
- PostgreSQL tables `engagements.slots`, `engagements.slot_reservations`, `clinical.notes`.
- PostgreSQL extension `btree_gist`.

### 7. Security
- Clinical notes strictly enforce `FORCE ROW LEVEL SECURITY`.
- `app.current_user_id` and `app.current_role` must be active for any query on `clinical.notes`.

### 8. Failure Handling
- Double-booking collisions trigger HTTP 409 Conflict with code `SLOT_ALREADY_RESERVED`.
- Reservation expiry handled by Group A background reaper task.

### 9. Testing
- Concurrent booking tests using `asyncio.gather` testing parallel requests for the same slot to confirm exactly one succeeds and the other receives HTTP 409.

### 10. Acceptance Criteria
- [ ] Slot reservation relies on PostgreSQL GiST exclusion constraints.
- [ ] Clinical note queries enforce transaction-local RLS GUC propagation.
- [ ] Session recordings use `CONFIDENTIAL_SAFEGUARDING` storage tier.

---

## Submodule 5: Group E Integration Recipe (Finance, Invoices & Payments)

### 1. Objective
Specify integration patterns for Group E (BE-WS10 Payments & M-Pesa, BE-WS11 Billing & Ledger), focusing on idempotent payment webhooks, double-entry balanced ledger triggers, and financial audit logs.

### 2. Scope
Covers M-Pesa Daraja payment callbacks, payment allocations, double-entry ledger entry insertion, and financial transaction reconciliation. Out of scope: external banking APIs.

### 3. Architecture
Group E processes payment events and enforces the zero-sum double-entry ledger invariant. The database engine enforces balancing via `trg_ledger_transaction_balance` and immutability via `trg_ledger_entry_immutable`. Group E utilizes Group A's database session and audit logging contracts.

```mermaid
sequenceDiagram
    autonumber
    actor Safaricom as M-Pesa Gateway
    participant Router as Group E Webhook Router
    participant DB as Group A Database Session (C1)
    participant Ledger as PostgreSQL Ledger Triggers
    participant Events as Group A Domain Events (C6)

    Safaricom->>Router: POST /api/v1/payments/mpesa/callback (TransactionDetails)
    Router->>DB: Check idempotency_key (receipt_number)
    alt Already Processed
        DB-->>Router: Existing Record Found
        Router-->>Safaricom: 200 OK (Acknowledge Duplicate)
    else New Payment
        Router->>DB: INSERT INTO payments.transactions (...)
        Router->>DB: INSERT INTO finance.ledger_entries (DEBIT Cash, CREDIT Client Receivable)
        Note over DB, Ledger: trg_ledger_transaction_balance verifies DEBITS == CREDITS
        Router->>Events: emit_in_transaction(payment.confirmed)
        Router->>DB: COMMIT
        Router-->>Safaricom: 200 OK (Accepted)
    end
```

### 4. Components
- `app.modules.payments.router`: Webhook and checkout endpoints.
- `app.modules.finance.service`: Ledger posting and double-entry balance verification.

### 5. Interfaces & Implementation Recipe
```python
"""Example: Group E Idempotent Payment Callback & Double-Entry Ledger Posting"""
from fastapi import APIRouter, Depends, Header, status
from app.core.contracts.v1 import (
    get_db_session,
    transactional,
    IAuditLogger,
    get_audit_logger,
    AuditEvent,
    IDomainEventEmitter,
    get_domain_event_emitter,
    APIResponse,
    APIError,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session
from decimal import Decimal
import uuid

router = APIRouter(prefix="/payments", tags=["Payments & Ledger"])

class MpesaCallbackPayload(BaseModel):
    transaction_id: str
    amount: Decimal
    phone_number: str
    bill_reference_number: str

@router.post("/mpesa/callback", status_code=status.HTTP_200_OK)
@transactional()
async def process_mpesa_callback(
    payload: MpesaCallbackPayload,
    db: Session = Depends(get_db_session),
    audit: IAuditLogger = Depends(get_audit_logger),
    events: IDomainEventEmitter = Depends(get_domain_event_emitter),
) -> APIResponse[dict]:
    # 1. Idempotency Check
    existing = db.execute(
        "SELECT id FROM payments.mpesa_transactions WHERE receipt_number = :receipt",
        {"receipt": payload.transaction_id}
    ).first()
    if existing:
        return APIResponse(data={"status": "ALREADY_PROCESSED", "receipt": payload.transaction_id})

    # 2. Record Payment Transaction
    payment_id = uuid.uuid4()
    db.execute(
        """
        INSERT INTO payments.mpesa_transactions (id, receipt_number, amount, phone_number, status)
        VALUES (:id, :receipt, :amount, :phone, 'COMPLETED')
        """,
        {
            "id": payment_id,
            "receipt": payload.transaction_id,
            "amount": payload.amount,
            "phone": payload.phone_number,
        }
    )

    # 3. Post Balanced Double-Entry Ledger Entries
    # Database trigger trg_ledger_transaction_balance strictly verifies SUM(amount) == 0
    ledger_tx_id = uuid.uuid4()
    db.execute(
        """
        INSERT INTO finance.ledger_transactions (id, reference_type, reference_id, description)
        VALUES (:id, 'MPESA_PAYMENT', :ref_id, 'M-Pesa payment received')
        """,
        {"id": ledger_tx_id, "ref_id": str(payment_id)}
    )

    # Entry 1: DEBIT Asset: Cash / M-Pesa (+amount)
    db.execute(
        """
        INSERT INTO finance.ledger_entries (transaction_id, account_code, amount, entry_type)
        VALUES (:tx_id, '1010-CASH-MPESA', :amount, 'DEBIT')
        """,
        {"tx_id": ledger_tx_id, "amount": payload.amount}
    )

    # Entry 2: CREDIT Liability: Unearned Revenue (-amount)
    db.execute(
        """
        INSERT INTO finance.ledger_entries (transaction_id, account_code, amount, entry_type)
        VALUES (:tx_id, '2010-UNEARNED-REVENUE', :amount, 'CREDIT')
        """,
        {"tx_id": ledger_tx_id, "amount": payload.amount}
    )

    # 4. Emit Payment Confirmed Event (triggers booking confirmation or programme enrolment)
    await events.emit_in_transaction(
        db=db,
        event_name="payment.confirmed",
        aggregate_type="payment",
        aggregate_id=str(payment_id),
        payload={"amount": str(payload.amount), "receipt": payload.transaction_id},
    )

    return APIResponse(data={"status": "CONFIRMED", "payment_id": payment_id})
```

### 6. Dependencies
- Group A Contracts C1, C3, C5, C6.
- Database tables `payments.mpesa_transactions`, `finance.ledger_transactions`, `finance.ledger_entries`.
- PostgreSQL triggers `trg_ledger_transaction_balance` and `trg_ledger_entry_immutable`.

### 7. Security
- Webhook signature verification and IP whitelisting enforced at route dependency layer.
- Ledger entries are strictly immutable; attempts to update or delete rows raise an uncatchable PostgreSQL trigger exception.

### 8. Failure Handling
- Unbalanced ledger transactions (e.g., DEBITS != CREDITS) trigger immediate database rollback and return HTTP 500.

### 9. Testing
- Test suite validating that unbalanced ledger postings fail with database trigger errors.
- Idempotency test verifying identical webhooks return 200 without creating duplicate ledger records.

### 10. Acceptance Criteria
- [ ] Strict idempotency on all financial transaction callbacks.
- [ ] Double-entry ledger postings comply with zero-sum balancing triggers.
- [ ] Transactional outbox pattern used to notify downstream domains of payment confirmation.

---

## Submodule 6: Group F Integration Recipe (Admin, Safety & Governance)

### 1. Objective
Specify integration patterns for Group F (BE-WS12 Platform Administration, BE-WS13 Communications & Security, BE-WS14 Safeguarding & Auditing), focusing on safeguarding evidence storage, restricted RLS access, and security incident alerts.

### 2. Scope
Covers safeguarding case creation, confidential evidence upload/download via R2, restricted role enforcement (`SAFEGUARDING_LEAD`), and high-priority background notifications. Out of scope: off-platform police reporting integrations.

### 3. Architecture
Group F enforces the strictest data security on the platform. Safeguarding cases and clinical evidence are stored in the `CONFIDENTIAL_SAFEGUARDING` storage tier (5-minute presigned URL TTL) and access is protected by PostgreSQL RESTRICTIVE RLS policies.

```mermaid
graph TD
    SafeLead["Safeguarding Lead"] --> IncidentRoute["POST /safeguarding/cases/{id}/evidence"]
    IncidentRoute --> CheckRole["Verify Role == SAFEGUARDING_LEAD"]
    CheckRole --> R2Storage["IStorageService (Tier: CONFIDENTIAL_SAFEGUARDING)"]
    R2Storage --> ShortTTL["Generate 300s Presigned URL"]
    IncidentRoute --> Audit["Emit Critical Security Audit Event"]
    IncidentRoute --> HighPriorityQueue["Enqueue Urgent Background Notification"]
```

### 4. Components
- `app.modules.safeguarding.router`: Safeguarding and incident management.
- `app.modules.governance.service`: Compliance, audit trail inspection, and regulatory reporting.

### 5. Interfaces & Implementation Recipe
```python
"""Example: Group F Safeguarding Evidence Access Route"""
from fastapi import APIRouter, Depends, status
from app.core.contracts.v1 import (
    get_db_session,
    transactional,
    AuthenticatedPrincipal,
    require_roles,
    IStorageService,
    get_storage_service,
    StorageTier,
    IAuditLogger,
    get_audit_logger,
    AuditEvent,
    APIResponse,
    APIError,
)
from sqlalchemy.orm import Session
from uuid import UUID

router = APIRouter(prefix="/safeguarding", tags=["Safeguarding & Governance"])

@router.get("/cases/{case_id}/evidence/{evidence_id}/download-url", status_code=status.HTTP_200_OK)
@transactional()
async def get_safeguarding_evidence_download_url(
    case_id: UUID,
    evidence_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["SAFEGUARDING_LEAD", "CLINICAL_DIRECTOR"])),
    db: Session = Depends(get_db_session),
    storage: IStorageService = Depends(get_storage_service),
    audit: IAuditLogger = Depends(get_audit_logger),
) -> APIResponse[dict]:
    # 1. Query evidence record in PostgreSQL (Enforces RLS)
    evidence = db.execute(
        """
        SELECT storage_ref, filename, status
        FROM governance.safeguarding_evidence
        WHERE id = :id AND case_id = :case_id
        """,
        {"id": evidence_id, "case_id": case_id}
    ).mappings().first()
    
    if not evidence or evidence["status"] != "AVAILABLE":
        raise APIError.not_found("Evidence file not found or pending security scan")

    # 2. Generate short-lived presigned download URL (Strict 300s TTL for confidential evidence)
    download_url = await storage.generate_presigned_download_url(
        bucket_tier=StorageTier.CONFIDENTIAL_SAFEGUARDING,
        object_key=evidence["storage_ref"],
        expires_in_seconds=300,
        download_filename=evidence["filename"],
    )

    # 3. Log critical audit access record
    await audit.log(AuditEvent(
        event_type="SAFEGUARDING_EVIDENCE_ACCESSED",
        actor_id=principal.user_id,
        resource_id=str(evidence_id),
        metadata={"case_id": str(case_id), "ttl_seconds": 300}
    ))

    return APIResponse(data={
        "download_url": download_url,
        "expires_in_seconds": 300,
    })
```

### 6. Dependencies
- Group A Contracts C1, C2, C3, C4, C5, C7.
- PostgreSQL tables `governance.safeguarding_cases`, `governance.safeguarding_evidence`.

### 7. Security
- Strict role requirement: Only `SAFEGUARDING_LEAD` and `CLINICAL_DIRECTOR` can access confidential evidence.
- Presigned download URL expires in 300 seconds (5 minutes) and is bound to the requesting IP address where supported.

### 8. Failure Handling
- Unauthorized attempts to view evidence emit immediate security intrusion alerts via the audit logger.

### 9. Testing
- Role-based security tests confirming that users with roles `CLIENT`, `THERAPIST`, or `ADMIN` receive HTTP 403 Forbidden.

### 10. Acceptance Criteria
- [ ] Safeguarding evidence restricted strictly to `CONFIDENTIAL_SAFEGUARDING` storage tier.
- [ ] Evidence downloads limited to 300-second ephemeral URLs.
- [ ] All evidence inspection operations emit immutable audit log entries.
