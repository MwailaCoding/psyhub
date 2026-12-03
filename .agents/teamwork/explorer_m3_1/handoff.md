# Technical Investigation & Handoff Report: Support Ticket Lifecycle, SLAs & Notes Isolation (Features 16–18)

**Author:** `explorer_m3_1`  
**Date / Timestamp:** 2026-11-12T10:35:00Z  
**Target Milestone:** Milestone M3 (Support, Complaints & Safeguarding Case Management — Features 16–18)  
**Parent Orchestrator:** `orchestrator_group_f_gen4` (`f8d17b95-e523-4124-aaaf-28f3dadb4ffe`)  

---

## 1. Observation

Direct code and specification evidence gathered across the repository:

1. **Database Schema & Model Registration**:
   - `psychhub_db/models/administration/__init__.py` lines 201–321:
     - `SupportTicket` model:
       - Table: `support_tickets`
       - Primary Key: `id: Mapped[uuid.UUID]` (default `uuid.uuid4`)
       - Columns: `ticket_reference` (String(32), unique=True), `reporter_user_id` (UUID, FK `users.id`), `category` (String(64)), `priority` (String(16), default `"medium"`), `subject` (String(256)), `description` (Text), `status` (String(32), default `"open"`), `resolution_notes` (Optional[str], Text), `created_at` (DateTime(tz)), `updated_at` (DateTime(tz)), `resolved_at` (Optional[DateTime(tz)])
       - Check Constraints:
         * `ck_ticket_priority`: `priority IN ('low', 'medium', 'high', 'urgent')`
         * `ck_ticket_status`: `status IN ('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')`
       - Indexes: `ix_tickets_reporter_status` (`reporter_user_id`, `status`), `ix_tickets_status_priority` (`status`, `priority`)
       - Relationships: `messages` (`TicketMessage`), `assignments` (`TicketAssignment`)
     - `TicketMessage` model:
       - Table: `ticket_messages`
       - Columns: `id` (UUID), `ticket_id` (UUID, FK `support_tickets.id` ondelete="CASCADE"), `sender_user_id` (UUID, FK `users.id`), `message_body` (Text), `is_internal_note` (Boolean, default False), `created_at` (DateTime(tz))
       - Relationship: `ticket` (`SupportTicket`)
     - `TicketAssignment` model:
       - Table: `ticket_assignments`
       - Columns: `id` (UUID), `ticket_id` (UUID, FK `support_tickets.id` ondelete="CASCADE"), `agent_user_id` (UUID, FK `users.id`), `assigned_by_user_id` (UUID, FK `users.id`), `is_active` (Boolean, default True), `assigned_at` (DateTime(tz))
       - Relationship: `ticket` (`SupportTicket`)
   - `database/alembic/versions/031e6e8c762e_initial_schema.py` lines 605–625 and 915–933:
     - All three tables (`support_tickets`, `ticket_messages`, `ticket_assignments`) are already present in the initial database migration. No additional database schema migrations are necessary for Features 16–18.

2. **Specifications for Support Tickets & SLAs**:
   - `docs/specifications/wave1_group_f/05_Support_and_Complaints_Lifecycle.md`:
     - §1.1: Unique reference code generation format: `TICK-YYYYMMDD-XXXX` (cryptographically secure alphanumeric excluding ambiguous glyphs `0`, `O`, `I`, `1`).
     - §1.2: Priority tiers check constraint: `IN ('low', 'medium', 'high', 'urgent')`.
     - §1.3: Assignment load balancing via `ticket_assignments`, enforcing deactivation of prior assignments (`is_active = FALSE`).
     - §2.1 & §2.2: State machine transitions: `open -> in_progress -> awaiting_user -> resolved -> closed` (with reopening to `open` permitted within 72 hours). Transition to `resolved` strictly mandates non-empty `resolution_notes`.
     - §3.1: Privacy isolation model:
       ```
       If caller is NOT a staff member (Role != 'support_agent', 'platform_admin', etc.):
         WHERE ticket_messages.is_internal_note = FALSE
       ```
     - Non-staff attempt to create `is_internal_note = True` message must be rejected with HTTP 403 Forbidden.
   - `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md` §3.3:
     - `POST /api/v1/support/tickets` (201 Created)
     - `POST /api/v1/support/tickets/{ticket_id}/messages` (201 Created)
     - `POST /api/v1/support/tickets/{ticket_id}/escalate-to-safeguarding` (Bridge to Feature 24)
   - `docs/specifications/wave1_group_f/14_Authorization_Matrix.md`:
     - Permission `support:tickets:read`: `support_agent` (✓), `complaints_officer` (✓), `platform_admin` (via admin governance).
     - Permission `support:tickets:update`: `support_agent` (✓).
     - Permission `support:tickets:internal_notes`: `support_agent` (✓), `complaints_officer` (✓), `platform_admin` (✓).

3. **Existing Tests & Verification Invariants**:
   - `backend/tests/e2e/test_group_f_e2e.py` lines 566–657:
     - Line 601: `assert ticket.ticket_reference.startswith("TICK-")`
     - Lines 642–648: Client query must filter internal note (`is_internal_note == False`), while staff query retrieves all messages (`is_internal_note` unfiltered).
   - `backend/tests/unit/test_adversarial_security_g01_g06.py` lines 271–273:
     - Endpoints recorded in missing defect catalog:
       * `/api/v1/support/tickets`
       * `/api/v1/support/tickets/{ticket_id}/messages`
       * `/api/v1/support/tickets/{ticket_id}/escalate-to-safeguarding`
   - Test suite execution:
     - Command: `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_f01_admin_rbac.py -k "test_f01"`
     - Result: `34 passed in 26.78s`.

---

## 2. Logic Chain

1. **Schema Reusability**:
   - Observation 1 establishes that `support_tickets`, `ticket_messages`, and `ticket_assignments` are already fully defined in SQLAlchemy models and generated by Alembic migration `031e6e8c762e_initial_schema.py`.
   - Therefore, zero schema migrations or DDL mutations are required. The entire technical implementation for Features 16–18 resides in the Pydantic schema layer, service layer, and FastAPI router layer.

2. **Reference Code Reconciling**:
   - DISPATCH.md specifies `TCK-YYYYMMDD-XXXXXX`.
   - Doc 05 and Doc 16 specify `TICK-YYYYMMDD-XXXX`.
   - `test_group_f_e2e.py` line 601 asserts `assert ticket.ticket_reference.startswith("TICK-")`.
   - In PostgreSQL, the column is `VARCHAR(32)` with unique constraint `uq_support_tickets_ticket_reference`.
   - Reasoning: By designing the reference generator function as `generate_ticket_reference(db: Session, prefix: str = "TICK")`, the system can produce either `TICK-YYYYMMDD-XXXXXX` (default, satisfying existing tests) or `TCK-YYYYMMDD-XXXXXX`. The generator must loop up to 10 attempts checking for database collision before committing.

3. **Dynamic SLA Derivation**:
   - The database table `support_tickets` contains `created_at` and `priority`, but no static SLA columns.
   - Per DISPATCH.md and Doc 05:
     * `urgent`: 4h resolution SLA, 1h target first response
     * `high`: 8h resolution SLA, 4h target first response
     * `medium`: 24h resolution SLA, 12h target first response
     * `low`: 48h resolution SLA, 24h target first response
   - Reasoning: Deadlines are computed dynamically:
     * `resolution_due_at = ticket.created_at + timedelta(hours=SLA_HOURS[priority])`
     * `first_response_due_at = ticket.created_at + timedelta(hours=FIRST_RESPONSE_HOURS[priority])`
     * `is_sla_breached = (status not in ('resolved', 'closed')) and (datetime.now(timezone.utc) > resolution_due_at)`
     * `sla_status = 'breached' if is_sla_breached else ('approaching_breach' if elapsed_pct >= 80.0 else 'within_sla')`
   - This keeps database records normalized, prevents drift, and enables instant recalculation across time zones.

4. **State Machine Invariants & Assignment**:
   - Valid status transitions:
     * `open -> in_progress` (on assignment or agent response)
     * `in_progress -> awaiting_user` (on agent public message)
     * `awaiting_user -> in_progress` (on user public reply)
     * `open | in_progress | awaiting_user -> resolved` (mandates non-empty `resolution_notes`, sets `resolved_at = now()`)
     * `resolved -> open` (reopened by user)
     * `resolved | open | in_progress -> closed` (ticket finalized, locking thread)
   - Assignee must hold role `support_agent` or `platform_admin`. Assigning to an ordinary `client` or `professional` is rejected with HTTP 422/400.
   - Active assignment uniqueness: Reassignment deactivates prior assignment (`is_active = False`) before inserting the new active assignment record.

5. **Internal Staff Notes Isolation (Security & Privacy Guard)**:
   - Message model column: `is_internal_note: bool = False`.
   - Dual-layer server-side isolation:
     * Layer 1 (SQL Query Filter): If caller is not staff (`support_agent`, `platform_admin`), queries for messages or ticket details MUST include `filter(TicketMessage.is_internal_note.is_(False))`.
     * Layer 2 (Serialization Sanitization): `SupportTicketDetailDTO` strips internal notes before sending responses to non-staff users.
     * Layer 3 (Submission Guard): When `is_internal_note == True` is passed to `POST /messages`, caller must have `support_agent` or `platform_admin`. If not, raise `HTTP 403 Forbidden` (`ERR_INTERNAL_NOTE_FORBIDDEN`).
   - IDOR Protection: Non-staff users querying `/tickets/{ticket_id}` or listing tickets are strictly restricted to `SupportTicket.reporter_user_id == principal.id`.

---

## 3. Caveats

1. **Safeguarding Blind Escalation (Feature 24 Boundary)**:
   - Feature 16–18 covers the support ticket side of blind escalation (updating ticket status to `resolved` or `closed`, sanitizing description, and locking the ticket). The air-gapped creation of `safeguarding_cases` and `data_retention_holds` is handled by `SafeguardingService` (Feature 21–25). The support router must expose `POST /api/v1/support/tickets/{ticket_id}/escalate-to-safeguarding` which orchestrates this transition without leaking the resulting `case_reference`.
2. **Notification Event Emission**:
   - Domain events (e.g. `support.ticket.created`, `support.ticket.assigned`, `support.ticket.replied`, `support.ticket.resolved`) should be emitted through Group A's outbox or logged to `administrative_actions`. M4 will consume these events for email/in-app notifications.

---

## 4. Conclusion & Technical Implementation Blueprint

The technical investigation confirms that all foundational requirements for Features 16–18 are established in database schema and project architectural standards. The following specifications provide the concrete implementation blueprint for the worker.

### 4.1 Required Pydantic Schemas (`schemas.py`)

The worker should add the following schemas to `backend/app/modules/administration/schemas.py`:

```python
# =============================================================================
# Milestone M3: Support Ticket Schemas (Features 16–18)
# =============================================================================

class SupportTicketCreateRequest(BaseModel):
    """Payload for submitting a new support inquiry."""
    category: str = Field(
        ..., min_length=3, max_length=64,
        description="Inquiry category: technical_telehealth, billing, booking, account, course, general"
    )
    priority: Literal["low", "medium", "high", "urgent"] = Field(
        default="medium", description="Operational priority level"
    )
    subject: str = Field(
        ..., min_length=5, max_length=256, description="Concise inquiry subject"
    )
    description: str = Field(
        ..., min_length=10, max_length=5000, description="Comprehensive description of the issue"
    )
    booking_id: Optional[UUID] = Field(
        default=None, description="Optional linked booking UUID for session/consultation inquiries"
    )


class TicketMessageCreateRequest(BaseModel):
    """Payload for appending a threaded response or internal annotation."""
    message_body: str = Field(
        ..., min_length=1, max_length=10000, description="Message content"
    )
    is_internal_note: bool = Field(
        default=False, description="Set True for confidential staff-only annotations (Staff only)"
    )


class TicketAssignmentRequest(BaseModel):
    """Payload for assigning a ticket to a support staff member."""
    agent_user_id: UUID = Field(
        ..., description="Target staff user UUID (must have support_agent or platform_admin role)"
    )


class TicketStatusUpdateRequest(BaseModel):
    """Payload for transitioning ticket lifecycle status."""
    status: Literal["open", "in_progress", "awaiting_user", "resolved", "closed"] = Field(
        ..., description="Target status"
    )
    resolution_notes: Optional[str] = Field(
        default=None, min_length=5, max_length=2000,
        description="Mandatory resolution findings when transitioning to resolved status"
    )


class TicketMessageDTO(BaseModel):
    """Thread message representation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    sender_user_id: UUID
    sender_name: Optional[str] = None
    sender_role: Optional[str] = None
    message_body: str
    is_internal_note: bool
    created_at: datetime


class TicketAssignmentDTO(BaseModel):
    """Ticket assignment audit record."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    agent_user_id: UUID
    agent_name: Optional[str] = None
    assigned_by_user_id: UUID
    is_active: bool
    assigned_at: datetime


class SupportTicketDTO(BaseModel):
    """Support ticket summary with dynamically computed SLAs."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_reference: str
    reporter_user_id: UUID
    category: str
    priority: str
    subject: str
    description: str
    status: str
    resolution_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None

    # Dynamic SLA metrics
    sla_target_hours: int = 24
    first_response_due_at: datetime
    resolution_due_at: datetime
    is_sla_breached: bool = False
    sla_status: str = "within_sla"  # "within_sla", "approaching_breach", "breached"
    time_remaining_seconds: int = 0


class SupportTicketDetailDTO(SupportTicketDTO):
    """Comprehensive ticket detail including message thread and active assignment."""
    messages: List[TicketMessageDTO] = Field(default_factory=list)
    active_assignment: Optional[TicketAssignmentDTO] = None
    assignment_history: List[TicketAssignmentDTO] = Field(default_factory=list)
```

---

### 4.2 Service Methods & Algorithm Design (`support_service.py` or `service.py`)

The support ticketing service should implement the following methods:

```python
SLA_CONFIG = {
    "urgent": {"resolution_hours": 4, "first_response_hours": 1},
    "high": {"resolution_hours": 8, "first_response_hours": 4},
    "medium": {"resolution_hours": 24, "first_response_hours": 12},
    "low": {"resolution_hours": 48, "first_response_hours": 24},
}

VALID_STATUS_TRANSITIONS = {
    "open": {"in_progress", "resolved", "closed"},
    "in_progress": {"awaiting_user", "resolved", "closed"},
    "awaiting_user": {"in_progress", "resolved", "closed"},
    "resolved": {"open", "closed"},
    "closed": set(),  # Terminal state
}

class SupportService:

    def generate_ticket_reference(self, db: Session, prefix: str = "TICK") -> str:
        """Generates collision-resistant unique reference (e.g. TICK-YYYYMMDD-XXXXXX)."""
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        for _ in range(10):
            suffix = uuid.uuid4().hex[:6].upper()
            ref = f"{prefix}-{date_str}-{suffix}"
            exists = db.execute(
                select(SupportTicket.id).where(SupportTicket.ticket_reference == ref)
            ).scalar_one_or_none()
            if not exists:
                return ref
        raise PsychHubAPIException(
            status_code=500,
            code="ERR_REF_GEN_FAILED",
            message="Failed to generate unique ticket reference after maximum attempts."
        )

    def calculate_sla_metrics(self, ticket: SupportTicket) -> Dict[str, Any]:
        """Dynamically computes SLA target deadlines and breach indicators."""
        cfg = SLA_CONFIG.get(ticket.priority, SLA_CONFIG["medium"])
        res_due = ticket.created_at + timedelta(hours=cfg["resolution_hours"])
        resp_due = ticket.created_at + timedelta(hours=cfg["first_response_hours"])
        now = datetime.now(timezone.utc)

        is_breached = (ticket.status not in ("resolved", "closed")) and (now > res_due)
        remaining = max(0, int((res_due - now).total_seconds())) if not is_breached else 0

        # 80% SLA threshold
        total_sec = timedelta(hours=cfg["resolution_hours"]).total_seconds()
        elapsed_sec = (now - ticket.created_at).total_seconds()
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
        return self._to_dto(ticket)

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
        """Lists tickets with role-based scoping (clients see only own tickets; staff see all)."""
        stmt = select(SupportTicket)
        is_staff = principal.has_role("support_agent") or principal.has_role("platform_admin") or principal.has_role("complaints_officer")

        if not is_staff:
            # Non-staff can ONLY view their own tickets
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
                TicketAssignment.is_active == True,
            )

        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        tickets = db.execute(
            stmt.order_by(SupportTicket.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()

        return [self._to_dto(t) for t in tickets], total

    def get_ticket_detail(
        self, db: Session, ticket_id: UUID, principal: AuthenticatedPrincipal
    ) -> SupportTicketDetailDTO:
        """Retrieves ticket detail with strict internal notes isolation."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(code="ERR_TICKET_NOT_FOUND", message=f"Ticket {ticket_id} not found.")

        is_staff = principal.has_role("support_agent") or principal.has_role("platform_admin") or principal.has_role("complaints_officer")

        # IDOR check
        if not is_staff and ticket.reporter_user_id != principal.id:
            raise NotFoundError(code="ERR_TICKET_NOT_FOUND", message=f"Ticket {ticket_id} not found.")

        # Query messages with server-side internal note filtering
        msg_stmt = select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
        if not is_staff:
            msg_stmt = msg_stmt.where(TicketMessage.is_internal_note == False)
        messages = db.execute(msg_stmt.order_by(TicketMessage.created_at.asc())).scalars().all()

        # Query assignments
        assignments = db.execute(
            select(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket.id)
            .order_by(TicketAssignment.assigned_at.desc())
        ).scalars().all()
        active_assign = next((a for a in assignments if a.is_active), None)

        dto = self._to_detail_dto(
            ticket=ticket,
            messages=messages,
            active_assignment=active_assign,
            all_assignments=assignments,
        )
        return dto

    def update_ticket_status(
        self, db: Session, ticket_id: UUID, payload: TicketStatusUpdateRequest, principal: AuthenticatedPrincipal
    ) -> SupportTicketDTO:
        """Updates lifecycle status enforcing valid state machine and resolution notes requirement."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(code="ERR_TICKET_NOT_FOUND", message=f"Ticket {ticket_id} not found.")

        if ticket.status == "closed":
            raise ConflictError(code="ERR_TICKET_CLOSED", message="Ticket is permanently closed and cannot be modified.")

        allowed = VALID_STATUS_TRANSITIONS.get(ticket.status, set())
        if payload.status not in allowed:
            raise ConflictError(
                code="ERR_INVALID_TRANSITION",
                message=f"Transition from '{ticket.status}' to '{payload.status}' is not permitted."
            )

        if payload.status == "resolved":
            if not payload.resolution_notes or len(payload.resolution_notes.strip()) < 5:
                raise ValidationError(
                    code="ERR_RESOLUTION_NOTES_REQUIRED",
                    message="Resolution notes are mandatory and must be at least 5 characters when resolving a ticket."
                )
            ticket.resolution_notes = payload.resolution_notes.strip()
            ticket.resolved_at = datetime.now(timezone.utc)
        elif payload.status == "open":
            ticket.resolved_at = None

        ticket.status = payload.status
        ticket.updated_at = datetime.now(timezone.utc)
        db.flush()
        return self._to_dto(ticket)

    def assign_ticket(
        self, db: Session, ticket_id: UUID, agent_user_id: UUID, principal: AuthenticatedPrincipal
    ) -> TicketAssignmentDTO:
        """Assigns ticket to support staff, validating operational role and deactivating prior assignments."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(code="ERR_TICKET_NOT_FOUND", message=f"Ticket {ticket_id} not found.")

        # Verify target agent
        target_user = db.get(User, agent_user_id)
        if not target_user:
            raise NotFoundError(code="ERR_USER_NOT_FOUND", message=f"Target agent {agent_user_id} not found.")

        target_roles = db.execute(
            select(Role.name).join(UserRole, Role.id == UserRole.role_id).where(UserRole.user_id == agent_user_id)
        ).scalars().all()

        if not any(r in ("support_agent", "platform_admin") for r in target_roles):
            raise ValidationError(
                code="ERR_INVALID_ASSIGNEE_ROLE",
                message="Ticket assignee must hold either 'support_agent' or 'platform_admin' role."
            )

        # Deactivate prior assignments
        db.execute(
            update(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket.id, TicketAssignment.is_active == True)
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

        # Advance status if open
        if ticket.status == "open":
            ticket.status = "in_progress"
            ticket.updated_at = datetime.now(timezone.utc)

        db.flush()
        return self._to_assignment_dto(new_assignment)

    def append_message(
        self, db: Session, ticket_id: UUID, payload: TicketMessageCreateRequest, principal: AuthenticatedPrincipal
    ) -> TicketMessageDTO:
        """Appends threaded message with strict internal note authorization check."""
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(code="ERR_TICKET_NOT_FOUND", message=f"Ticket {ticket_id} not found.")

        if ticket.status == "closed":
            raise ConflictError(code="ERR_TICKET_CLOSED", message="Cannot post messages to a closed ticket.")

        is_staff = principal.has_role("support_agent") or principal.has_role("platform_admin") or principal.has_role("complaints_officer")

        # Authorization: caller must be ticket reporter or staff
        if not is_staff and ticket.reporter_user_id != principal.id:
            raise NotFoundError(code="ERR_TICKET_NOT_FOUND", message=f"Ticket {ticket_id} not found.")

        # Guard: Internal notes are strictly staff-only
        if payload.is_internal_note and not is_staff:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Internal staff notes can only be created by support agents or platform administrators."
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

        # Automatic status transitions on conversation flow:
        if not payload.is_internal_note:
            if is_staff and ticket.status in ("open", "in_progress"):
                ticket.status = "awaiting_user"
                ticket.updated_at = now
            elif not is_staff and ticket.status == "awaiting_user":
                ticket.status = "in_progress"
                ticket.updated_at = now

        db.flush()
        return self._to_message_dto(msg)
```

---

### 4.3 Router Endpoints & Authorization Matrix

Router should be mounted in `backend/app/api/v1/api_router.py` with prefix `/api/v1/support`:

| Method | Endpoint | Allowed Roles | Description |
|---|---|---|---|
| `POST` | `/api/v1/support/tickets` | `client`, `professional`, `support_agent`, `platform_admin` | Ingest new ticket (Feature 16) |
| `GET` | `/api/v1/support/tickets` | Any authenticated user | List tickets (scoped to reporter for clients/pros; all for staff) |
| `GET` | `/api/v1/support/tickets/{ticket_id}` | Reporter or Staff | Get ticket detail with messages (internal notes filtered for non-staff) |
| `PATCH` | `/api/v1/support/tickets/{ticket_id}/status` | `support_agent`, `platform_admin` | Transition ticket lifecycle status (Feature 17) |
| `POST` | `/api/v1/support/tickets/{ticket_id}/assign` | `support_agent`, `platform_admin` | Assign ticket to staff member (Feature 17) |
| `POST` | `/api/v1/support/tickets/{ticket_id}/claim` | `support_agent`, `platform_admin` | Self-claim ticket |
| `POST` | `/api/v1/support/tickets/{ticket_id}/messages` | Reporter or Staff | Append threaded message (Feature 17/18) |
| `GET` | `/api/v1/support/tickets/{ticket_id}/messages` | Reporter or Staff | Get message thread history (Feature 18) |
| `POST` | `/api/v1/support/tickets/{ticket_id}/reopen` | Reporter | Reopen resolved ticket within 72 hours |

Canonical aliases should also be mounted on `/api/v1/administration/tickets` and `/api/v1/admin/tickets` for specification compliance.

---

## 5. Verification Method

### 5.1 Automated Test Execution Command

The test suite must be executed using the project Python environment:
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_f01_admin_rbac.py backend/tests/unit/test_f02_moderation.py -v
```

When M3 is implemented, run:
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_f03_support_safeguarding.py -v
```

### 5.2 Specific Test Cases for Feature 16–18 in `test_f03_support_safeguarding.py`

1. **Test F16 Ingestion & Reference Format**:
   - Create ticket with priority `urgent`.
   - Assert `ticket_reference` matches `^TICK-\d{8}-[A-Z0-9]{4,6}$`.
   - Assert `status == "open"`.
   - Assert `sla_target_hours == 4` and `resolution_due_at == created_at + 4h`.
2. **Test F16 Collision Resistance**:
   - Dispatch 100 concurrent/sequential ticket reference generations; verify zero duplicates.
3. **Test F17 Status State Machine**:
   - `open -> in_progress` on assignment.
   - `in_progress -> awaiting_user` when staff replies.
   - `awaiting_user -> in_progress` when user replies.
   - Transition to `resolved` without `resolution_notes` fails with HTTP 422.
   - Transition to `resolved` with notes succeeds and sets `resolved_at`.
   - Cannot post message or reopen when ticket is `closed`.
4. **Test F17 Assignment Validation**:
   - Assigning to a user without `support_agent` or `platform_admin` role raises HTTP 422.
   - Assigning to active `support_agent` succeeds; prior assignment has `is_active == False`.
5. **Test F18 Internal Notes Isolation**:
   - Non-staff user attempting `POST /messages` with `is_internal_note=True` returns HTTP 403.
   - Non-staff user querying `GET /tickets/{id}` receives only `is_internal_note=False` messages.
   - Staff member querying `GET /tickets/{id}` receives both public and internal notes.
   - Non-staff user querying another user's ticket ID returns HTTP 404 (IDOR protection).

### 5.3 Invalidation Conditions
- Returning an internal note (`is_internal_note == True`) in any response to a user who is not `support_agent` or `platform_admin`.
- Allowing a non-staff user to set `is_internal_note = True`.
- Resolving a ticket without non-empty `resolution_notes`.
- Ticket reference code collisions or references that do not start with `TICK-` / `TCK-`.
