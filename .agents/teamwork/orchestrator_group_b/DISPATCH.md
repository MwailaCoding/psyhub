# Dispatch Log

## 2026-11-10T15:47:16Z

Act as Group B of the PsychHub Phase 6 Backend Engineering programme (Agent B00 — Group Lead / Domain Architect; Agent B01 — Registration, Authentication & Sessions; Agent B02 — Roles, Permissions & Authorization; Agent B03 — Professional Applications & Credentials; Agent B04 — Verification Review & Professional Authorization; Agent B05 — Professional Profiles & Discovery; Agent B06 — Services, Pricing & Publishing; Agent B07 — Independent Domain QA). Prepare implementation-ready specifications for identity, authentication, professional onboarding, verification, profiles and professional services.

Working directory: docs/specifications/wave1/group_b/
Integrity mode: development

Reference Material: Authoritative Phase 1–6 documents, G0 audit, approved Multi-Agent Parallel Execution Strategy v1.0, and Phase 6 Master Plan in the local workspace and environment.

## Requirements

### R1. BE-WS02 — Identity, Authentication & Authorization Specification
Produce a detailed engineering specification covering:
- Registration and account creation.
- Login and logout.
- Email verification.
- Password recovery and reset.
- Password hashing requirements.
- Secure server-managed browser sessions.
- Session expiration and revocation.
- Account profiles and lifecycle.
- Role and permission assignment.
- Resource-level authorization.
- Authentication security events.
- Age-aware eligibility boundaries.

Preserve one central identity with multiple roles. Account creation does not automatically create professional authorization or a therapist-client relationship. Do not invent final session lifetimes, age policy, or unresolved identity rules.

### R2. BE-WS03 — Professional Onboarding & Verification Specification
Produce a detailed engineering specification covering:
- Professional application lifecycle.
- Application submission.
- Qualification and credential evidence.
- Private document upload and access.
- Reviewer assignment and decisions.
- Information requests and resubmission.
- Approval, rejection, and withdrawal.
- Professional authorization.
- Restricted and revoked authorization.
- Credential expiry and renewal.
- Verification history and audit.

Preserve the distinction between account status and professional authorization. Prepare a proposed category-based credential matrix, clearly marking regulatory requirements that need confirmation and approval.

### R3. BE-WS04 — Professional Profiles & Services Specification
Produce a detailed engineering specification covering:
- Professional profile creation and editing.
- Public profile visibility.
- Specialties and professional categories.
- Discovery and search requirements.
- Professional service catalogue.
- Service descriptions and durations.
- Professional-defined pricing within platform policy.
- Profile publication and visibility controls.
- Shareable professional profile links.
- Dashboard requirements.

### R4. Cross-Group Architecture Contracts & Phase 5 Entity Mapping
Coordinate and publish interfaces early:
- Coordinate with Group A for database sessions, API conventions, configuration, storage abstraction, security dependencies, and audit interfaces.
- Coordinate with Group F for administrative review, credential moderation, audit and sensitive-access logging, and notifications.
- Coordinate with Group D for professional service availability, booking, and therapist-client workflows.
- Map domain entities to Phase 5 database models without duplicating Phase 5 database models.

### R5. Consolidated Deliverables and Mandatory Boundaries
All assigned agents work concurrently on separate specification responsibilities, producing one consolidated domain specification set formatted as Markdown documents with embedded Mermaid.js diagrams rather than disconnected documents with conflicting contracts. Submit deliverables to Agent 00 for G1 review.

Mandatory boundaries:
- No guardian accounts, guardian dashboards, or guardian-management module.
- Do not assume under-13 registration eligibility.
- Do not invent regulatory approval.
- Do not grant professional privileges merely because an account exists.
- Do not create a therapist-client relationship through profile viewing or programme purchase.
- Do not duplicate Phase 5 database models.
- Do not modify the repository during Wave 1.

## Acceptance Criteria

### Required Deliverables
- [ ] Deliverable 1: BE-WS02 Detailed Engineering Specification
- [ ] Deliverable 2: BE-WS03 Detailed Engineering Specification
- [ ] Deliverable 3: BE-WS04 Detailed Engineering Specification
- [ ] Deliverable 4: Identity and Role Architecture Diagram (Mermaid.js)
- [ ] Deliverable 5: Authentication and Session Lifecycle Diagram (Mermaid.js)
- [ ] Deliverable 6: Professional Application Lifecycle Diagram (Mermaid.js)
- [ ] Deliverable 7: Credential Verification Workflow (Mermaid.js)
- [ ] Deliverable 8: Professional Authorization Matrix
- [ ] Deliverable 9: Profile and Service Data/API Contract
- [ ] Deliverable 10: Authorization and Access Control Matrix
- [ ] Deliverable 11: API endpoint catalogue
- [ ] Deliverable 12: Database entity mapping to Phase 5
- [ ] Deliverable 13: Cross-group dependency contracts
- [ ] Deliverable 14: Test scenarios and acceptance criteria
- [ ] Deliverable 15: Unresolved Decision Register

### Verification and Quality Gates
- [ ] All 15 deliverables are present in `docs/specifications/wave1/group_b/` as Markdown documents with embedded Mermaid.js diagrams.
- [ ] Consolidated domain specification set is audited and verified for internal consistency across workstreams BE-WS02, BE-WS03, and BE-WS04 by Agent B07 (Independent Domain QA).
- [ ] All mandatory boundaries in Section 7 are strictly respected: no repository code modifications during Wave 1, no duplicate Phase 5 database models, no guardian accounts/dashboards, no under-13 registration assumptions, and no invented regulatory approvals.
- [ ] Deliverables package is submitted to Agent 00 for G1 gate review and audit signoff.
