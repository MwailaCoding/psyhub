# Project: PsychHub Phase 6 Wave 1 — Group B Backend Engineering Specifications

## Architecture
- **Domain Scope**: Identity, Authentication & Sessions (BE-WS02); Professional Onboarding & Verification (BE-WS03); Professional Profiles, Discovery & Services (BE-WS04).
- **Target Deliverable Directory**: `docs/specifications/wave1/group_b/`
- **Output Standard**: Implementation-ready engineering specifications formatted in Markdown with embedded Mermaid.js architecture and sequence diagrams.
- **Data Flow & Boundaries**:
  - Central identity model: Single `User` root anchor with 1:1 `UserProfile` and 1:N `UserRole`.
  - Strict decoupling: `User.account_status` (`pending_verification`, `active`, `suspended`, `deactivated`) is strictly decoupled from `ProfessionalAuthorization.authorization_status` (`pending`, `authorized`, `restricted`, `suspended`, `expired`, `revoked`).
  - Zero-Trust storage: Zero credential binaries in PostgreSQL; private Cloudflare R2 bucket with 15-minute presigned PUT/GET URLs, mandatory `sensitive_access_events` logging (min 10-char reason, signature tokens stripped).
  - Public visibility 3-Factor conjunction: Profile visible if and only if `ProfessionalAuthorization.authorization_status == 'authorized'` AND `expires_at > NOW()` AND `ProfessionalProfile.is_published == True` AND `active_services >= 1`.
  - Clinical relationship isolation: Profile viewing and course purchases never create a `ClientProfessionalRelationship`.
  - Zero repository modification in Wave 1: No schema migrations or code changes to Phase 5 models.

## Feature Inventory
Every capability and edge case discovered across survey reports (`spec_miner_b_identity`, `spec_miner_b_verification`, `spec_miner_b_profiles_services`) is catalogued and assigned:

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| F01 | Account Registration & User Creation | Single identity creation with case-insensitive unique email and default client role | M1 | BE-WS02 Survey |
| F02 | Password Hashing (Argon2id) | OWASP-compliant Argon2id parameters ($m=65536, t=3, p=4$) and constant-time verification | M1 | BE-WS02 Survey |
| F03 | Email Verification Lifecycle | Cryptographically secure token, 24h TTL, single-use invalidation, status transition | M1 | BE-WS02 Survey |
| F04 | Password Recovery & Reset | Ephemeral hashed token (Redis/DB), 15-min TTL, atomic password update & session purge | M1 | BE-WS02 Survey |
| F05 | Server-Managed Browser Sessions | Cookie `psychhub_session` (HttpOnly, Secure, SameSite=Lax), hashed DB storage, dual expiry | M1 | BE-WS02 Survey |
| F06 | Session Expiration & Revocation | 24h idle timeout, 7d absolute ceiling, explicit logout, bulk revocation on password change | M1 | BE-WS02 Survey |
| F07 | Account Lifecycle & Status History | State machine (`pending_verification` -> `active` -> `suspended` -> `deactivated`) with audit | M1 | BE-WS02 Survey |
| F08 | Multi-Role Possession & RBAC | Central identity possessing multiple roles (`client`, `professional`, `moderator`, etc.) | M1 | BE-WS02 Survey |
| F09 | Code-Defined RBAC to Permissions | In-memory permission set evaluation matching Group A Contract 2 without DB migration | M1 | BE-WS02 Survey |
| F10 | Transaction-Local PostgreSQL RLS | Session-scoped `set_config('app.current_user_id', ...)` preventing pooled context leak | M1 | BE-WS02 Survey |
| F11 | Safeguarding Access Isolation | Strict RLS blocking ordinary admins/support from accessing safeguarding cases | M1 | BE-WS02 Survey |
| F12 | Security Telemetry & Lockouts | Failed login counter, exponential lockout (5 attempts -> 15 min), security event auditing | M1 | BE-WS02 Survey |
| F13 | Age-Aware Eligibility Boundaries | Strict rejection of under-13, no guardian accounts/dashboards, adolescent consent flag | M1 | BE-WS02 Survey |
| F14 | Professional Application Lifecycle | State machine: `draft` -> `submitted` -> `under_review` -> `approved` / `rejected` / `withdrawn` | M2 | BE-WS03 Survey |
| F15 | Credential & Qualification Evidence | Degree, medical/clinical license, board certification, malpractice insurance models | M2 | BE-WS03 Survey |
| F16 | Private Document Upload & Presigned URLs | Cloudflare R2 presigned PUT/GET (15-min TTL, 20MB limit, PDF/JPEG/PNG, zero binaries in DB) | M2 | BE-WS03 Survey |
| F17 | Sensitive Access Logging | Synchronous audit logging on credential view (`sensitive_access_events`, min 10-char reason) | M2 | BE-WS03 Survey |
| F18 | Reviewer Moderation & Re-submission | Reviewer assignment (`credential_verifier`, `compliance_officer`), request changes loop | M2 | BE-WS03 Survey |
| F19 | Decoupled Professional Authorization | Strict separation: clinical authorization suspension leaves `users.account_status = active` | M2 | BE-WS03 Survey |
| F20 | Automated Expiry Sweepers & Grace Periods | Background verification sweepers, 30/14/7-day renewal notifications, auto-expiry | M2 | BE-WS03 Survey |
| F21 | Category-Based Credential Matrix | Matrix for 6 practitioner types with statutory boards marked `[NEEDS CONFIRMATION]` | M2 | BE-WS03 Survey |
| F22 | Professional Profile Creation & Editing | Bio, headline, languages, experience, avatar R2 storage reference, hourly rate | M3 | BE-WS04 Survey |
| F23 | 3-Factor Profile Visibility Conjunction | Profile public iff authorized + active + published + has at least one active service | M3 | BE-WS04 Survey |
| F24 | Specialties Taxonomy & Categorization | Standardized application-tier clinical specialty enum/tags mapped to professional categories | M3 | BE-WS04 Survey |
| F25 | Professional Discovery & Search | Multi-facet filtering (specialty, category, fee, language, format), sorting, pagination | M3 | BE-WS04 Survey |
| F26 | Professional Services Catalogue | Service definitions (individual, couples, evaluation), durations (30, 50, 60, 90 mins) | M3 | BE-WS04 Survey |
| F27 | Professional-Defined Pricing | Price guardrails, pro-bono zero-fee support, currency consistency, Group E commission sync | M3 | BE-WS04 Survey |
| F28 | Immutable Price Snapshotting | Integration with Group D bookings: booking creation freezes service price snapshot | M3 | BE-WS04 Survey |
| F29 | Profile Publication Controls | Manual publication toggle with automated unpublishing on authorization lapse | M3 | BE-WS04 Survey |
| F30 | Shareable Profile Links & Vanity URLs | Composite routing `/p/{slug}-{short_uuid}` avoiding schema changes during Wave 1 | M3 | BE-WS04 Survey |
| F31 | Professional Dashboard Requirements | KPI widgets, onboarding checklist, verification status banner, earnings preview | M3 | BE-WS04 Survey |
| F32 | Clinical Relationship Anti-Scope Boundary | Profile viewing and course purchases strictly barred from creating clinical relationships | M3 | BE-WS04 Survey |
| F33 | Phase 5 Physical Database Entity Mapping | Column-by-column mapping of all Domain 1 & Domain 2 tables with check constraints | M4 | Synthesis |
| F34 | Cross-Group Dependency Contracts | Standardized contracts with Group A (Security/Storage), Group D (Bookings), Group E (Commissions), Group F (Audit/Admin) | M4 | Synthesis |
| F35 | Multi-Tier Test Scenarios & Acceptance | Unit, integration, PostgreSQL RLS, contract, and workflow verification test specifications | M4 | Synthesis |
| F36 | Unresolved Decision & Regulatory Register | Comprehensive register for adolescent consent, statutory approvals, and Redis token cache | M4 | Synthesis |

## Milestones

| # | Name | Scope / Deliverables | Dependencies | Status |
|---|------|----------------------|-------------|--------|
| M1 | Workstream BE-WS02 Specification Package | Deliverables 1, 4, 5, 10 (Specs, Architecture Diagram, Auth/Session Diagram, Access Control Matrix) | None | PLANNED |
| M2 | Workstream BE-WS03 Specification Package | Deliverables 2, 6, 7, 8 (Specs, Application Lifecycle Diagram, Verification Workflow, Credential Matrix) | M1 Interfaces | PLANNED |
| M3 | Workstream BE-WS04 Specification Package | Deliverables 3, 9, 11 (Specs, Profile/Service Contract, API Endpoint Catalogue) | M1, M2 Interfaces | PLANNED |
| M4 | Architecture Integration, Governance & Master Package | Deliverables 12, 13, 14, 15 + Master Consolidated Specification Document | M1, M2, M3 Outputs | PLANNED |
| QA | Independent QA Review & Verification Gate | Agent B07 Independent Review, Adversarial Challengers, Forensic Audit | M1, M2, M3, M4 | PLANNED |

## Interface Contracts

### BE-WS02 ↔ Group A (Core / Security / Storage)
- **Session Cookie**: `psychhub_session`, HttpOnly, Secure, SameSite=Lax.
- **Argon2id**: Memory $65536\text{ KiB}$, time $3$, parallelism $4$, salt $16\text{ bytes}$, hash $32\text{ bytes}$.
- **AuthenticatedPrincipal**: Contract 2 (`contracts.auth.principal.v1`). Injected via FastAPI dependency `get_current_principal`.
- **Database Connection Context**: Checkout hook executes `set_config('app.current_user_id', :user_id, true)` and `set_config('app.current_role', :role, true)`.

### BE-WS03 ↔ Group F (Administration, Moderation & Governance)
- **Reviewer Roles**: `credential_verifier`, `compliance_officer`, `clinical_director`.
- **Audit Logging**: Contract 1 (`audit_events`) publishing `professional.application.*` and `professional.authorization.*`.
- **Sensitive Access Logging**: Contract 3 (`sensitive_access_events`) required for every credential document access (`target_data_domain = 'credential_document'`).
- **Decoupled Suspension**: Practice restriction/suspension triggers `ProfessionalAuthorization.authorization_status = 'suspended'` without altering `User.account_status`.

### BE-WS04 ↔ Group D (Engagements & Bookings)
- **Service Invariant**: Only services belonging to published, authorized professionals (`is_published = true`, `status = 'authorized'`, `expires_at > NOW()`) can be booked.
- **Price Immutability**: Booking creation takes immutable `price_snapshot` and `currency_snapshot` from `ProfessionalService`.
- **No Relationship on Viewing**: Profile viewing produces zero rows in `client_professional_relationships`.

### BE-WS04 ↔ Group E (Payments, Finance & Commissions)
- **Commission Rates**: Deduct 10.00% (Standard) or 7.00% (Premium) on gross service price. Zero-fee pro-bono sessions ($0.00) bypass commission calculation.
- **Net Earnings Invariant**: `net_earning = gross_amount - platform_commission - processing_fee` (PostgreSQL CheckConstraint `ck_earnings_net_calc`).

## Code Layout & Deliverable Paths
All 15 deliverables must be located exclusively in `docs/specifications/wave1/group_b/`:
1. `docs/specifications/wave1/group_b/01_BE_WS02_Identity_Authentication_Authorization_Specification.md`
2. `docs/specifications/wave1/group_b/02_BE_WS03_Professional_Onboarding_Verification_Specification.md`
3. `docs/specifications/wave1/group_b/03_BE_WS04_Professional_Profiles_Services_Specification.md`
4. `docs/specifications/wave1/group_b/04_Identity_and_Role_Architecture_Diagram.md`
5. `docs/specifications/wave1/group_b/05_Authentication_and_Session_Lifecycle_Diagram.md`
6. `docs/specifications/wave1/group_b/06_Professional_Application_Lifecycle_Diagram.md`
7. `docs/specifications/wave1/group_b/07_Credential_Verification_Workflow.md`
8. `docs/specifications/wave1/group_b/08_Professional_Authorization_Matrix.md`
9. `docs/specifications/wave1/group_b/09_Profile_and_Service_Data_API_Contract.md`
10. `docs/specifications/wave1/group_b/10_Authorization_and_Access_Control_Matrix.md`
11. `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md`
12. `docs/specifications/wave1/group_b/12_Database_Entity_Mapping_to_Phase_5.md`
13. `docs/specifications/wave1/group_b/13_Cross_Group_Dependency_Contracts.md`
14. `docs/specifications/wave1/group_b/14_Test_Scenarios_and_Acceptance_Criteria.md`
15. `docs/specifications/wave1/group_b/15_Unresolved_Decision_Register.md`
16. `docs/specifications/wave1/group_b/GROUP_B_CONSOLIDATED_SPECIFICATION_PACKAGE.md`
