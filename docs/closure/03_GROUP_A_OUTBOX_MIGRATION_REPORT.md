# PsychHub Phase 6 — Batch 1 Closure
# Deliverable C: Group A Outbox Migration Report

**Agent:** B1-CLOSE-00  
**Domain:** Transactional Outbox Pattern, Schema Migration, and Event Persistence  
**Governing Blueprint:** `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf`  
**Date:** 2026-11-11  
**Status:** FULLY MIGRATED & VERIFIED  

---

## 1. Executive Summary

In the initial Batch 1 Consolidation, the `outbox_events` table was missing from the physical schema, causing the transactional outbox pattern to operate solely via a buffered in-memory fallback.

Under Workstream 2, we have:
1. Created the canonical SQLAlchemy ORM model `OutboxEvent` in `psychhub_db.models.events`.
2. Exported `OutboxEvent` in the authoritative top-level database package `psychhub_db.models`.
3. Created an authoritative Alembic migration revision `e1a06b1e7c00_add_outbox_events_table.py` chaining directly from `031e6e8c762e`.
4. Verified linear migration history (`alembic heads` resolves unambiguously to `e1a06b1e7c00 (head)`).
5. Enhanced the transactional outbox service to detect physical table existence safely without disrupting active database transactions, persist events transactionally with business logic, and support full event lifecycle transitions (`pending` -> `published` / `failed`).

---

## 2. Canonical Database Model & Schema Specification

The canonical entity is defined in `database/src/psychhub_db/models/events/__init__.py`:

```python
class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    correlation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("status IN ('pending', 'processing', 'published', 'failed')", name="ck_outbox_events_status"),
        Index("ix_outbox_events_status_scheduled", "status", "scheduled_for"),
    )
```

### Table Properties:
- **Primary Key:** UUID (v4)
- **Status Lifecycle:** `pending` -> `processing` -> `published` / `failed` (enforced via CHECK constraint `ck_outbox_events_status`).
- **Composite Index:** `(status, scheduled_for)` for high-throughput polling sweeps without table scans.
- **Audit Columns:** `retry_count`, `processed_at`, `error_message`, `created_at`.

---

## 3. Alembic Migration Chain Integrity

The migration file is located at `database/alembic/versions/e1a06b1e7c00_add_outbox_events_table.py`.

```
Revision ID: e1a06b1e7c00
Revises: 031e6e8c762e
Create Date: 2026-11-11
```

Verification command:
```powershell
database\venv\Scripts\python.exe -m alembic heads
```
Output:
```
e1a06b1e7c00 (head)
```

No branch forks, split heads, or orphaned revisions exist in the migration tree.

---

## 4. Transactional Persistence & Rollback Guarantees

The outbox service (`FallbackTransactionalOutboxService`) adheres strictly to transaction atomicity:
1. **Co-transactional Write:** The `OutboxEvent` row is inserted using the exact same SQLAlchemy `Session` that mutates the domain entity (e.g., `Payment`, `Booking`, or `Enrolment`).
2. **Atomic Rollback:** If the business operation encounters an error or rolls back, the outbox event is rolled back simultaneously. No phantom domain events can ever be published.
3. **Safe Schema Detection:** Schema readiness is checked via cached connection inspection without issuing uncommitted transaction resets in SQLite or PostgreSQL.
4. **Resilient In-Memory Fallback:** If the table is not present in legacy or partial test environments, events are safely buffered in `session.info['outbox_events']` and logged with explicit warnings.

---

## 5. Verification Evidence

All 7 outbox interface, migration, and runtime tests pass:

```powershell
tests/events/test_outbox_interface.py::test_outbox_schema_gap_detection_without_creating_unapproved_table PASSED
tests/events/test_outbox_interface.py::test_outbox_transactional_persistence_when_table_present PASSED
tests/events/test_outbox_migration_and_runtime.py::test_outbox_model_registered_in_metadata PASSED
tests/events/test_outbox_migration_and_runtime.py::test_outbox_table_detected_when_created PASSED
tests/events/test_outbox_migration_and_runtime.py::test_transactional_event_persistence_and_commit PASSED
tests/events/test_outbox_migration_and_runtime.py::test_transactional_event_rollback PASSED
tests/events/test_outbox_migration_and_runtime.py::test_outbox_status_lifecycle_and_retries PASSED
```

**Verdict:** GROUP A OUTBOX MIGRATION COMPLETE AND ACCEPTED.
