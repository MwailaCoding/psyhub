## 2026-11-10T21:47:01Z
Implement production-ready Group B (Identity and Professional Management) backend services for PsychHub Phase 6 Batch 1, coordinating specialist responsibilities B01 through B07 using a multi-agent team or isolated workstreams.

Integrity mode: development

Reference material: `docs/specifications/wave1/group_b/`, `docs/qa/`, and existing database package in `database/`.

## Requirements

### R1. Identity, Registration, Authentication, and Sessions (B01)
Implement account registration, login, logout, secure password hashing, session management, session rotation and revocation, and secure browser session handling using the existing database package. Support Bearer and API token compatibility where required. Apply documented session expiry and lockout policies only where explicitly defined.

### R2. Roles, Permissions, and Authorization (B02)
Implement role and permission management supporting multiple roles per identity, permission evaluation, resource-level authorization, protected API dependencies, and default-deny behavior integrated with PostgreSQL Row-Level Security (RLS) context. Professional privileges must not be granted merely because a user selected a professional role.

### R3. Professional Applications and Credential Evidence (B03)
Implement professional application creation, submission, review lifecycle, information requests, resubmissions, and credential evidence upload using private Cloudflare R2 object storage with authorized access and auditability. Credential documents must never be exposed through unrestricted public URLs.

### R4. Professional Verification and Authorization (B04)
Implement professional credential verification workflows, verification decisions, professional authorization lifecycle, authorization expiry checks, restrictions, and revocations, separating account status from professional authorization with a complete audit trail. Use manual primary-source verification where regulator integration is unavailable, without fabricating regulator APIs or results.

### R5. Professional Profiles and Discovery (B05)
Implement professional profile management, profile publication, public discovery, search, filtering, and pagination, enforcing public visibility conditions and protecting private professional credentials and internal verification records from public exposure.

### R6. Professional Services and Pricing Catalogue (B06)
Implement professional service creation, duration, pricing fields, publication, activation, validation, and integration contracts with Group E. Do not implement payment collection, commission calculations, or hardcode commission percentages, tariffs, or payout rules.

### R7. Architectural and Domain Constraints
Enforce PsychHub business rules: under-13 access is not enabled; do not implement guardian accounts, dashboards, or guardian-management; ages 13–17 remain subject to required legal and consent controls; profile browsing, referrals, programme purchases, and unconfirmed bookings do not create a therapist-client relationship. Do not duplicate ORM models, create competing Alembic histories, introduce competing database abstractions, modify schema without authorization, or overwrite Group A shared infrastructure.

### R8. Independent Quality Assurance and Handoff (B07)
Independently test and verify the complete Group B implementation across authentication, sessions, multiple roles, permission enforcement, resource ownership, application transitions, credential privacy, verification, authorization expiry, public visibility, service catalogue, and cross-account isolation. Fix all critical and high-priority defects, and prepare a consolidated Group B handoff report with one of the standard statuses: BLOCKED, IN PROGRESS, READY FOR REVIEW, or ACCEPTED.

## Verification Resources
- Test suites: `pytest database/tests/` (including `database/tests/e2e/test_workflow_01_registration_rbac.py` and `database/tests/e2e/test_workflow_02_professional_verification.py`)
- QA matrices and specifications: `docs/qa/` (including `05_postgresql_verification_matrix.md`, `07_security_and_privacy_test_matrix.md`, and `14_g5_backend_acceptance_report_template.md`)
- Group B detailed specifications: `docs/specifications/wave1/group_b/`
