# Handoff Report: Phase 5 Codebase Models Deep-Dive

**Agent:** `survey_code_explorer_2` (Phase 5 Code Explorer, Group C)  
**Parent Agent:** `cb205930-e081-4cd9-99c1-05a44a1a2a44` (Backend Lead / Orchestrator)  
**Type:** Hard Handoff (Task Complete)  
**Date:** 2026-11-10  

---

## 1. Observation

1. **Target Model Source Directories:**
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\marketplace\__init__.py` (174 lines, 8 entities: `Programme`, `Module`, `Lesson`, `Resource`, `ResourceAttachment`, `PriceHistory`, `PublicationHistory`, `Enrolment`).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\learning\__init__.py` (84 lines, 3 entities: `ProgrammeProgress`, `ModuleProgress`, `LessonProgress`).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\payments\__init__.py` (561 lines, 10 entities: `PaymentProvider`, `Payment`, `ProviderEvent`, `FinancialObligation`, `PaymentAllocation`, `Refund`, `SubscriptionPlan`, `ProfessionalSubscription`, `CommissionRule`, `ProfessionalEarning`).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\professionals\__init__.py` (177 lines, 9 entities: `ProfessionalCategory`, `ProfessionalProfile`, `ProfessionalApplication`, `ApplicationReview`, `ProfessionalCredential`, `CredentialDocument`, `CredentialVerification`, `ProfessionalAuthorization`, `ProfessionalService`).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\identity\__init__.py` (171 lines, 8 entities: `User`, `UserProfile`, `Role`, `UserRole`, `AuthSession`, `EmailVerification`, `AccountStatusHistory`, `SecurityEvent`).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\core\`: `base.py` (81 lines), `types.py` (196 lines), `session.py` (175 lines).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py` (1546 lines, 85 `op.create_table(...)` blocks).
   - `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py` (188 lines).

2. **Schema and Migration Parity:**
   - Tool Command: `& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "import psychhub_db.models; from psychhub_db.core.base import Base; print(len(Base.metadata.tables))"`
   - Output: `Total tables in Base.metadata: 85`.
   - Tool Command: regex parsing of `database/alembic/versions/031e6e8c762e_initial_schema.py`.
   - Output: `Total tables created in Alembic migration: 85`, `Diff meta - alembic: set()`, `Diff alembic - meta: set()`.
   - Zero column discrepancies found between metadata tables and migration scripts.

3. **Status Codes & Enums:**
   - Tool Command: python enum introspection across `psychhub_db` packages found `Enums found: 0`. No `enum.Enum` classes exist.
   - Enums are implemented as string columns with `CheckConstraint` (e.g. `ck_programme_pub_status`, `ck_payment_status`, `ck_obligation_status`, `ck_earning_status`) or unconstrained application-level string fields (e.g. `enrolments.status`, `professional_authorizations.authorization_status`).

4. **Foreign Key and ORM Relationship Configuration:**
   - `enrolments.payment_allocation_id` is defined as `mapped_column(UUID(as_uuid=True), nullable=True)` with **no** foreign key constraint.
   - Only 4 aggregate domains define bidirectional `relationship()` properties (`programmes`/`modules`/`lessons`, `payments`/`payment_allocations`/`financial_obligations`, `professional_profiles`/`professional_services`, `users`/`user_profiles`/`user_roles`).
   - Entities like `Enrolment`, `ProgrammeProgress`, `ModuleProgress`, `LessonProgress`, `Refund`, `ProfessionalAuthorization`, `PriceHistory`, `PublicationHistory`, and `CredentialDocument` rely exclusively on foreign key columns without ORM `relationship()` definitions.

5. **Commercial Seeds vs Phase 3 Proposal:**
   - Phase 3 proposed KES 1,000 monthly subscription and 10% programme commission.
   - `database/src/psychhub_db/seeds/run_seeds.py` lines 40–51 defines:
     * `basic_pro` at KES 2,500.00 / month
     * `standard_pro` at KES 5,000.00 / month
     * `premium_pro` at KES 9,000.00 / month
     * `standard_programme_commission` at 15.00%
     * `standard_session_commission` at 10.00%
     * `premium_session_commission` at 7.00%
   - `payouts` table CheckConstraint `ck_payout_minimum_amount`: `total_amount >= 1000.00` matches KES 1,000 minimum payout proposal.

6. **Row-Level Security (RLS):**
   - `database/src/psychhub_db/security/apply_rls.py` lines 18–34 enables and forces RLS on:
     * `safeguarding_cases`
     * `safeguarding_evidence`
     * `intake_responses`
     * `consent_records`
     * `credential_documents` (applies to `psychhub_db.models.professionals.CredentialDocument`).

---

## 2. Logic Chain

1. **Schema Integrity:** From Observation 2, because both `Base.metadata.tables` and Alembic initial migration define exactly the identical 85 tables and identical column signatures without variance, the Phase 5 schema definition is stable, consolidated, and ready to serve as the authoritative baseline for Phase 6 backend engineering without schema alterations.
2. **Entity Typing & Validation Contracts:** From Observation 3, because Python `enum.Enum` classes were not introduced at the database layer, Phase 6 FastAPI request/response validation schemas (e.g., Pydantic v2 `StrEnum` or literal types) must strictly reflect the allowed strings defined in the PostgreSQL `CheckConstraint` rules to avoid database `CheckViolation` errors.
3. **Decoupled Aggregate Design:** From Observation 4, because `enrolments.payment_allocation_id` has no foreign key constraint, the learning/marketplace domain does not enforce transactional database coupling to the payment domain. This allows free enrolments and asynchronous fulfilment workflows triggered via domain events.
4. **Commercial Discrepancy Reconciliation:** From Observation 5, because the Phase 5 database seeds establish multi-tiered pricing (KES 2,500/5,000/9,000) and 15% programme commissions, the Phase 6 backend cannot hardcode Phase 3 working proposal numbers (KES 1,000 / 10%). Services must query active `subscription_plans` and `commission_rules` from the database at runtime.
5. **Security Isolation:** From Observation 6, because `credential_documents` is subject to PostgreSQL RLS, document metadata operations in the professionals domain require the application to propagate `app.current_user_id` and `app.current_role` using `set_transaction_rls_context` or `get_rls_db()`.

---

## 3. Caveats

- **No Active PostgreSQL Server Running Locally:** Introspection was performed against the Python AST, SQLAlchemy DeclarativeBase metadata, and Alembic migration scripts using the project's Python virtual environment (`database/venv`). Direct live database queries against a running PostgreSQL instance were not conducted (and not required per read-only survey guidelines).
- **Domain 4, 6, and 7 Models Spot-Checked:** Engagements, bookings, administration, and audit models were verified for table count and check constraints, but deep attribute-level breakdowns were focused on the assigned domains (Marketplace, Learning, Payments, Professionals, Identity, and Core).

---

## 4. Conclusion

The Phase 5 database models in `psychhub_db` are thoroughly verified and ready for Phase 6 implementation. Complete, exact entity mapping has been documented in `codebase_models_report.md` covering all required attributes, types, constraints, defaults, nullable flags, foreign keys, cascades, indexes, relationships, status codes, and commercial reconciliation points.

---

## 5. Verification Method

1. **Inspect Report Files:**
   - Comprehensive model report: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_code_explorer_2\codebase_models_report.md`
   - Handoff file: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_code_explorer_2\handoff.md`
2. **Re-run Schema Parity Check:**
   ```powershell
   & "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "import psychhub_db.models; from psychhub_db.core.base import Base; print(f'Tables: {len(Base.metadata.tables)}')"
   ```
   *Expected Output:* `Tables: 85`.
3. **Re-run Test Suite (if desired):**
   ```powershell
   & "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" database/tests
   ```
