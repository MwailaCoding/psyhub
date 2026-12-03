# PsychHub Database Integration & Session Access Guide
**Target Audience**: Backend Engineers in Domain Groups B (Identity/Professionals), C (Marketplace/Learning), D (Engagements/Bookings), E (Payments/Finance), and F (Operations/Admin)  
**Governing Standard**: `contracts.database.session.v1` / `B1-CON-08`  
**Owner**: Specialist Agent A03 — Database Integration Specialist (Group A)  
**Status**: Accepted Architecture Baseline  
**Date**: November 2026  

---

## 1. Core Architectural Invariants

Every domain engineer implementing services and route handlers in PsychHub must adhere to three foundational rules:

1. **Zero ORM Model Duplication**:
   - The authoritative ORM models live exclusively in `psychhub_db.models.*`.
   - Never declare duplicate `DeclarativeBase` models, secondary `__tablename__` classes, or secondary Alembic migrations.
   - Example:
     ```python
     from psychhub_db.models.identity import User, AuthSession
     from psychhub_db.models.professionals import ProfessionalProfile
     from psychhub_db.models.marketplace import Programme, Module, Lesson
     from psychhub_db.models.payments import PaymentIntent, Transaction
     ```

2. **Out-of-Band Migrations Only**:
   - Database schema changes are owned exclusively by `database/alembic/` executed under the `db_migrator` role.
   - The backend runs as `db_app` (DML only, `NOBYPASSRLS`). The backend never executes `Base.metadata.create_all()` or runtime migrations.

3. **Synchronous Route Handlers with AnyIO Offloading**:
   - Route handlers performing database queries should be declared as standard synchronous `def` functions (e.g. `def my_endpoint(db: Session = Depends(get_db)): ...`).
   - FastAPI automatically executes standard `def` endpoints in thread pool workers (`anyio.to_thread.run_sync`), preventing event-loop blocking while avoiding greenlet/async lazy-loading exceptions.

---

## 2. Dependency Injection Quick Reference

Import session dependencies from `backend.app.api.dependencies.database` (or `backend.app.core.database`):

| Dependency | Scope & Behavior | Use Case |
|---|---|---|
| `db: Session = Depends(get_db)` | Request-scoped plain session. Rolls back on error, closes cleanly in `finally:`. | Unauthenticated endpoints (login, registration, public health checks). |
| `db: Session = Depends(get_rls_db)` | Transaction-scoped session. Injects RLS claims, commits on clean return, rolls back on error. | Authenticated endpoints where RLS policies must isolate tenant/user data. |
| `db: Session = Depends(get_read_only_db)` | Transaction-scoped read-only session (`SET TRANSACTION READ ONLY;`). Rejects writes with 403. | Read queries, searches, analytics reports. |
| `db: Session = Depends(get_authenticated_rls_db)` | Automatically extracts `AuthenticatedPrincipal` via A05 auth headers and injects RLS GUCs into transaction. | High-security clinical or user-owned route operations. |
| `db: AsyncSession = Depends(get_async_db)` | Async session generator for asynchronous streaming endpoints. | Async streaming or non-blocking async jobs. |

---

## 3. Usage Recipes & Patterns

### 3.1 Standard Route Handler with `get_db`
```python
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from psychhub_db.models.identity import User
from backend.app.api.dependencies.database import get_db

router = APIRouter(prefix="/users", tags=["Users"])

@router.get("/{user_id}")
def get_user(user_id: str, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"id": str(user.id), "email": user.email}
```

### 3.2 Programmatic Unit of Work (`transaction_context`)
Use `transaction_context` in service layers or background jobs:
```python
from backend.app.core.database import transaction_context
from psychhub_db.models.identity import User

def register_user_service(user_data: dict) -> User:
    # Opens transaction, commits on clean exit, rolls back on exception, closes session
    with transaction_context() as session:
        user = User(**user_data)
        session.add(user)
        session.flush()
        return user
```

### 3.3 Nested Transactions & Savepoints (`savepoint`)
When an inner failure should not abort the surrounding transaction (e.g. attempting a fallback payment provider or provisional slot reservation):
```python
from backend.app.core.database import transaction_context, savepoint

with transaction_context() as session:
    # Outer operation
    session.add(order)
    session.flush()

    try:
        with savepoint(session):  # Creates PostgreSQL SAVEPOINT
            process_provisional_reservation(session)
    except SlotConflictError:
        logger.warning("Provisional slot failed; proceeding with fallback.")
        # Outer order transaction remains healthy and can still commit!
```

### 3.4 Declarative Service Decorator (`@transactional`)
```python
from backend.app.core.database import transactional
from sqlalchemy.orm import Session

@transactional()
def process_course_enrolment(user_id: str, course_id: str, db: Session | None = None):
    # 'db' session is automatically injected if not passed, wrapped in a transaction,
    # and committed upon clean exit.
    enrolment = Enrolment(user_id=user_id, course_id=course_id)
    db.add(enrolment)
    return enrolment
```

---

## 4. Row-Level Security (RLS) Coordination (with A05)

PostgreSQL enforces `FORCE ROW LEVEL SECURITY` on sensitive clinical tables (`safeguarding_cases`, `intake_responses`, `credential_documents`, `consent_records`).

### Transaction-Local GUC Invariants:
1. GUCs are set using parameterized queries:
   - `SELECT set_config('app.current_user_id', :uid, true)`
   - `SELECT set_config('app.current_role', :role, true)`
   - `SELECT set_config('app.current_tenant_id', :tid, true)`
2. Because `is_local=true` is used, PostgreSQL automatically reverts all GUCs upon `COMMIT` or `ROLLBACK`.
3. In addition, when connections return to the SQLAlchemy connection pool, the `on_checkin` pool listener executes autocommit `RESET ALL` and clears custom GUCs, destroying the connection if sanitization fails.

---

## 5. PostgreSQL Constraint & Error Code Translation

When interacting with PsychHub database triggers and constraints, catch or translate database exceptions into standard RFC 7807 problem details:

| PostgreSQL Condition | SQLSTATE / Trigger | Translated DomainException | HTTP Status |
|---|---|---|---|
| Overlapping booking slot reservation | `23P01` (`ex_slot_reservations_no_overlap`) | `SlotUnavailableConflictError` | `409 Conflict` |
| Duplicate email, payment webhook, or unique key | `23505` (`uq_*`) | `DuplicateResourceConflictError` | `409 Conflict` |
| Foreign key reference not found | `23503` | `ReferenceIntegrityError` | `422 Unprocessable` |
| Check constraint violated | `23514` | `DatabaseCheckConstraintError` | `422 Unprocessable` |
| Read-only transaction mutation attempt | `25006` | `ReadOnlyTransactionError` | `403 Forbidden` |
| Deadlock / Serialization failure | `40001` / `40P01` | `ConcurrentModificationError` | `409 Conflict` |
| Unbalanced ledger debits != credits | `P0001` (`trg_ledger_transaction_balance`) | `LedgerImbalanceError` | `422 Unprocessable` |
| Modifying posted ledger entry | `P0001` (`trg_ledger_entry_immutable`) | `ImmutableEntityModificationError` | `403 Forbidden` |
| Session recording without consent | `P0001` (`trg_check_recording_consent`) | `ConsentRequiredError` | `403 Forbidden` |
| Connection pool exhausted beyond timeout | `TimeoutError` | `DatabasePoolExhaustedError` | `503 Service Unavailable` |

Use the `translate_db_exception` helper or `db_error_boundary()` context manager:
```python
from backend.app.core.database import db_error_boundary

@router.post("/reservations")
def create_reservation(data: ReservationCreate, db: Session = Depends(get_db)):
    with db_error_boundary():
        # Any 23P01 exclusion violation is automatically mapped to 409 SlotUnavailableConflictError
        service.reserve_slot(db, data)
```
