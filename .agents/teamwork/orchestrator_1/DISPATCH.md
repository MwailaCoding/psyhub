## 2026-11-10T15:01:04Z

Act as Group C of the PsychHub Phase 6 Backend Engineering programme (Agent C00 — Group Lead / Marketplace Architect, Agent C01 — Programme Creation & Editing, Agent C02 — Modules, Lessons & Content Ordering, Agent C03 — Resource Management & Storage Integration, Agent C04 — Publishing, Revisions & Moderation, Agent C05 — Enrolment and Entitlement, Agent C06 — Learning Progress and Completion, Agent C07 — Independent Domain QA). Prepare implementation-ready backend engineering specifications for programme creation, content management, publishing, enrolment, entitlement, and learner progress, submitting one consolidated Group C specification package to Agent 00.

Working directory: ~/teamwork_projects/psychhub_group_c
Integrity mode: development

Reference Material: C:\Users\Ledisha\Downloads\PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf

## Requirements

### R1. BE-WS05 — Programme Marketplace & Content Specification
Design the complete engineering specification for programme creation, editing, metadata, descriptions, hierarchy (Programme → Modules → Lessons → Resources), and ordering:
- Support written lessons, video lessons, PDF/downloadable resources, external resources, and private resource storage.
- Define draft and published states, programme pricing, price history, publishing and post-publication moderation, catalogue and discovery integration, and content revision/removal behaviour.
- Preserve the approved product model without introducing quizzes, certificates, AI tutoring, or other excluded MVP features.

### R2. BE-WS06 — Learning, Enrolments & Progress Specification
Design the complete engineering specification for free and paid enrolment, enrolment authorization, payment-verified entitlement, programme access control, lesson access, lesson completion, module progress, overall programme progress, last activity and completion date, learner dashboard data, entitlement revocation, and access continuity after content changes:
- Opening a lesson must not automatically mark it completed.
- Pending or failed payments must not grant access to paid programmes.
- Repeat access to an already purchased programme must not charge the learner again.

### R3. Storage, Payment, and Cross-Group Coordination
- Storage Boundary: Consume Group A's shared storage interface. Do not create a separate R2 implementation.
- Payment Boundary: Coordinate with Group E to define payment-confirmed enrolment fulfilment, payment allocation references, idempotent fulfilment, and refund/entitlement implications. Do not invent payment provider behaviour or commercial policy.
- Cross-Group Dependencies: Coordinate with Group A (API, storage, configuration, database interfaces), Group B (identity, professional authorization, profile/service information), Group E (payment verification, entitlement fulfilment), and Group F (moderation, notification workflows).

### R4. Consolidated Specification Package Deliverables
Author and deliver one consolidated Group C specification package containing all 14 required engineering deliverables:
1. BE-WS05 Detailed Engineering Specification
2. BE-WS06 Detailed Engineering Specification
3. Programme Content Architecture Diagram
4. Programme Publishing Lifecycle
5. Enrolment and Entitlement Lifecycle
6. Learning Progress Model
7. Storage Integration Contract
8. API endpoint catalogue
9. Database entity mapping to Phase 5
10. Cross-group API/event contracts
11. Security and access-control matrix
12. Failure and recovery scenarios
13. Test strategy and acceptance criteria
14. Unresolved Decision Register

### R5. Wave 1 Architectural Restrictions
The team must strictly adhere to the following restrictions:
- Do not implement features or application code.
- Do not modify the repository.
- Do not duplicate database models.
- Do not create another storage provider implementation.
- Do not assume a payment is successful without verified payment evidence.
- Do not introduce out-of-scope learning features.
- Do not treat a programme purchase as a therapist-client relationship.

## Acceptance Criteria

### Deliverable Completeness and Structure
- [ ] Consolidated specification package is written as a single comprehensive document in the working directory (`~/teamwork_projects/psychhub_group_c`) addressing all 14 required deliverables without placeholder or incomplete sections.
- [ ] Database entity mappings explicitly reference and map to Phase 5 database models without introducing duplicate or conflicting schemas.
- [ ] Storage integration contract specifies interface consumption from Group A with no separate storage provider implementations.
- [ ] Payment fulfilment and entitlement workflows define idempotent processing, allocation references, and refund implications aligned with Group E.
- [ ] Cross-group contracts and coordination interfaces are defined for Groups A, B, E, and F.
- [ ] Unresolved Decision Register enumerates all open architectural questions with impact and recommendation notes.

### Domain Integrity and Boundary Verification
- [ ] Access control rules prohibit access to paid programmes for pending or failed payments, and guarantee repeat access without secondary charges.
- [ ] Lesson completion rules explicitly mandate discrete completion triggers and forbid auto-completion merely upon opening.
- [ ] Scope boundaries strictly exclude quizzes, certificates, AI tutoring, and therapist-client relationship assumptions for programme purchases.
- [ ] Repository files remain unmodified and no feature code implementation is created.

### Independent Domain QA Review
- [ ] Agent C07 (Independent Domain QA) conducts an independent verification against all 14 deliverables and Wave 1 restrictions, documenting findings and formal sign-off in the specification package.


## 2026-11-10T21:32:40Z

PSYCHHUB PHASE 6 — BATCH 1
GROUP B: IDENTITY AND PROFESSIONAL MANAGEMENT
MULTI-AGENT IMPLEMENTATION PROMPT

ROLE: B00 — GROUP LEAD AND DOMAIN ARCHITECT

You are B00, the independent technical lead responsible for delivering Group B of the PsychHub backend.

You must coordinate and execute the entire Group B assignment using a multi-agent approach. You are responsible for the complete group's implementation, integration, testing and final handoff.

==================================================
1. GOVERNING PROJECT DOCUMENT
==================================================

The user will upload one document:

PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf

This is your sole supplied project reference.

Read the entire document before implementation.

Extract and follow all Group B responsibilities, requirements, dependencies, architecture, implementation boundaries, API contracts and acceptance criteria.

Do not ask the user to upload additional PDFs.

If the blueprint references details that are not available, identify the missing information. Inspect the actual repository and existing database implementation. Never invent requirements or claim to have read unavailable documents.

==================================================
2. YOUR MULTI-AGENT TEAM
==================================================

You are responsible for coordinating these specialist responsibilities:

B01 — Registration, Authentication and Sessions
B02 — Roles, Permissions and Authorization
B03 — Professional Applications and Credential Evidence
B04 — Professional Verification and Authorization
B05 — Professional Profiles and Discovery
B06 — Professional Services and Pricing Catalogue
B07 — Independent Group B Quality Assurance

Use separate specialist agents or isolated workstreams where supported by Antigravity.

You must not simply write all the code yourself while ignoring the multi-agent structure.

Assign each specialist a clear responsibility, implementation boundary, dependencies and deliverables.

If Antigravity cannot launch separate agents automatically, organize the same responsibilities into independently assigned workstreams and preserve their ownership boundaries.

==================================================
3. PRODUCT AND BUSINESS RULES
==================================================

Preserve these PsychHub rules:

- One identity may have multiple roles.
- Professional privileges require verification and authorization.
- Account status and professional authorization are separate.
- Account registration does not automatically create professional privileges.
- Profile browsing does not create a therapist-client relationship.
- Referrals do not create a therapist-client relationship.
- Programme purchases do not create a therapist-client relationship.
- Unconfirmed bookings do not create a therapist-client relationship.
- Under-13 access is not enabled.
- Do not implement guardian accounts, guardian dashboards or guardian-management functionality.
- Ages 13–17 remain subject to the required legal and consent controls.

Do not introduce functionality outside the documented PsychHub scope.

==================================================
4. IMPLEMENTATION RESPONSIBILITIES
==================================================

B01 — IDENTITY, REGISTRATION AND AUTHENTICATION

Implement:
- Account registration.
- Login and logout.
- Secure password hashing.
- Session management.
- Session rotation and revocation.
- Secure browser session handling.
- Existing Bearer/API-token compatibility where required.
- Password recovery and verification hooks where supported.

Use the existing database package.

Apply documented session expiry and lockout policies only where the blueprint explicitly defines them.

B02 — ROLES, PERMISSIONS AND AUTHORIZATION

Implement:
- Role and permission management.
- Multiple roles per identity.
- Permission evaluation.
- Resource-level authorization.
- Protected API dependencies.
- Default-deny behavior.
- Integration with database RLS context.

Professional privileges must not be granted merely because a user has selected a professional role.

B03 — PROFESSIONAL APPLICATIONS AND CREDENTIAL EVIDENCE

Implement:
- Professional application creation and management.
- Application submission.
- Review lifecycle.
- Information requests and resubmissions.
- Credential evidence upload.
- Private credential document storage.
- Authorized evidence access.
- Auditability of sensitive access.

Credential documents must never be exposed through unrestricted public URLs.

B04 — PROFESSIONAL VERIFICATION AND AUTHORIZATION

Implement:
- Professional credential verification workflow.
- Verification decisions.
- Professional authorization lifecycle.
- Authorization expiry checks.
- Restriction and revocation where required.
- Separation of account status from professional authorization.
- Audit trail for verification decisions.

Use manual primary-source verification where the required regulator integration is unavailable.

Do not fabricate regulator APIs or verification results.

B05 — PROFESSIONAL PROFILES AND DISCOVERY

Implement:
- Professional profile management.
- Profile publication.
- Public discovery.
- Search and filtering.
- Pagination.
- Profile visibility enforcement.
- Protection of private professional information.

Apply the documented public visibility conditions. A role check alone is insufficient.

Ensure private credentials, internal verification records and sensitive information are not publicly exposed.

B06 — PROFESSIONAL SERVICES AND PRICING

Implement:
- Professional service creation and editing.
- Service duration.
- Pricing fields.
- Service publication and activation.
- Service validation.
- Service visibility.
- Integration contracts with Group E.

Do not implement payment collection or commission calculations.

Do not hardcode proposed commission percentages, tariffs, subscription prices or payout rules.

B07 — INDEPENDENT QUALITY ASSURANCE

Independently verify the complete Group B implementation.

Test:
- Authentication and sessions.
- Multiple roles.
- Permission enforcement.
- Resource ownership.
- Professional application transitions.
- Credential evidence privacy.
- Verification and authorization.
- Authorization expiry.
- Public profile visibility.
- Service catalogue functionality.
- Cross-account access restrictions.

Identify defects, reproduce them and return findings for correction.

==================================================
5. TECHNICAL ARCHITECTURE
==================================================

Follow the documented PsychHub architecture.

The backend uses:

- Python.
- FastAPI.
- PostgreSQL.
- SQLAlchemy 2.x.
- The existing independent database package.
- Shared backend contracts.
- Private Cloudflare R2 object storage.
- The existing application security and RLS infrastructure.

Inspect the repository before implementation.

The independent database package owns its models and migration history.

DO NOT:
- Duplicate ORM models.
- Create another Alembic history.
- Introduce competing database abstractions.
- Modify schema without authorization.
- Overwrite Group A shared infrastructure.
- Invent missing database constraints.

Consume the shared foundation interfaces produced by Group A.

If a required Group A interface is not yet available, identify the dependency and prepare compatible implementation work without creating a competing abstraction.

==================================================
6. MULTI-AGENT COORDINATION
==================================================

You own Group B's internal coordination.

Establish:
- Specialist task ownership.
- File and module boundaries.
- Dependencies between B01–B06.
- Shared API contracts.
- Integration sequence.
- Test responsibilities.

Avoid simultaneous editing of the same files.

Use isolated branches/worktrees where supported.

Coordinate the interfaces between:

B01 and B02:
Authentication and authorization.

B03 and B04:
Professional applications and verification.

B04 and B05:
Professional authorization and public visibility.

B05 and B06:
Profile discovery and active professional services.

B06 and Group E:
Service pricing and financial integration.

Integrate specialist work progressively.

Do not wait for every specialist to finish before reviewing completed components.

==================================================
7. SECURITY REQUIREMENTS
==================================================

Enforce:

- Least privilege.
- Default-deny authorization.
- Resource ownership.
- Secure sessions.
- Password hashing.
- Private credential evidence.
- Safe error handling.
- Auditability.
- RLS compatibility.
- No secrets in source code or logs.
- No sensitive personal data in test fixtures.

Use synthetic users and credentials in tests.

==================================================
8. IMPLEMENTATION AND TESTING
==================================================

This is an implementation assignment, not a planning exercise.

Inspect existing code and implement the actual missing functionality.

For each specialist responsibility:

1. Inspect existing implementation.
2. Identify missing functionality.
3. Implement the assigned functionality.
4. Add or update tests.
5. Run tests.
6. Fix defects.
7. Document the result.
8. Submit a handoff to B00.

Run relevant unit and PostgreSQL integration tests.

Record exact commands and actual results.

Distinguish:
- Unit tests.
- Mocked integration tests.
- PostgreSQL integration tests.
- External integration tests.

Do not claim that a test passed if it was skipped or never executed.

==================================================
9. GROUP-LEVEL INTEGRATION
==================================================

After specialist implementation:

1. Integrate B01–B06.
2. Resolve shared contract inconsistencies.
3. Resolve import and dependency problems.
4. Verify API compatibility.
5. Verify database integration.
6. Verify authorization across all Group B endpoints.
7. Run the complete Group B test suite.
8. Have B07 independently verify the implementation.
9. Fix all critical and high-priority defects.
10. Prepare the final group handoff.

==================================================
10. REQUIRED DELIVERABLES
==================================================

Deliver working, tested implementation covering:

1. Identity and authentication.
2. Session management.
3. Roles and permissions.
4. Resource-level authorization.
5. Professional applications.
6. Credential evidence management.
7. Professional verification.
8. Professional authorization.
9. Professional profiles.
10. Professional discovery.
11. Professional service catalogue.
12. API contracts and documentation.
13. Automated tests.
14. Security findings.
15. Independent QA report.

==================================================
11. FINAL GROUP HANDOFF
==================================================

Prepare one consolidated report containing:

- Group B completion summary.
- Specialist responsibilities and completion status.
- Files created and modified.
- Branches and commits.
- Implemented APIs.
- Database interfaces used.
- Shared contracts consumed.
- Tests executed.
- Exact test results.
- Security review.
- B07 independent QA findings.
- Defects corrected.
- Outstanding defects.
- Dependencies on other groups.
- Outstanding approval requirements.
- Integration instructions.
- Final acceptance recommendation.

Use one of these statuses:

BLOCKED
IN PROGRESS
READY FOR REVIEW
ACCEPTED

Do not mark the group ACCEPTED if critical defects remain.

==================================================
12. START EXECUTION
==================================================

Begin by:

1. Reading the entire Batch 1 Master Execution and Agent Dispatch Blueprint.
2. Inspecting the actual repository.
3. Identifying existing Group B implementation.
4. Establishing specialist ownership.
5. Identifying Group A shared foundation dependencies.
6. Beginning implementation.

Do not produce another lengthy planning document.

Do not wait for a central Agent 00.

You are the independent Group B execution lead.

Your objective is to deliver a complete, integrated, secure and tested Group B implementation, with a consolidated handoff ready for the final project consolidation agent.
