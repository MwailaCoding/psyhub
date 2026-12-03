# PsychHub Platform Test Infrastructure Specification & Feature Mapping

**Document Reference:** `TEST_INFRA.md`  
**Consolidated Scope:** Group B (Identity & Professional Management) & Group D (Engagement, Booking & Scheduling)  
**Authors:** `test_writer_b_e2e` (Group B) & `test_writer_group_d` (Group D)  
**Version:** 2.0.0 (Consolidated Multi-Group Test Infrastructure)  
**Date:** 2026-11-10  

---

# Part 1: Group B — Identity, Authentication, Roles & Professional Management

**Scope:** Group B — Identity, Authentication, Roles & Professional Management (F01–F36)  
**Author:** `test_writer_b_e2e` (E2E Test Writer Specialist, QA)  
**Reporting To:** Agent B00 (Group Lead & Domain Architect)  
**Version:** 1.0.0  

## 1. Test Philosophy & Engineering Principles

### 1.1 Opaque-Box & Requirement-Driven Architecture
The Group B end-to-end (E2E) test suite is architected strictly under an **opaque-box paradigm**. Tests interact with the PsychHub platform solely via its public REST API contracts:
- Inbound interactions occur through HTTP requests (`POST`, `GET`, `PUT`, `DELETE`) dispatched via FastAPI `TestClient` / `httpx.AsyncClient`.
- Identity and session credentials flow through standard HTTP mechanisms: the `psychhub_session` cookie (`HttpOnly; Secure; SameSite=Lax`) or `Authorization: Bearer <token>` headers.
- Verifications validate observable behavior: HTTP status codes (RFC 9110), RFC 7807 problem details payloads, response schemas, and externalized domain side effects.
- Direct database inspection is limited strictly to invariant verification (e.g., asserting passwords in PostgreSQL are hashed with Argon2id and never plaintext, or asserting R2 document references contain no binary blobs).

### 1.2 Deterministic Isolation & Progressive Testability
1. **Self-Contained Isolation**: Every test case generates its own isolated identity credentials (unique UUIDs, case-normalized emails, isolated application payloads).
2. **Rollback & Transactional Hygiene**: Database sessions operate under transactional savepoints or isolated connection checkouts with clean pool recycling (`RESET ALL`).
3. **No Inter-Test State Bleed**: Tests execute independently of execution order and clean up any dynamic fixtures.
4. **Progressive Testability**: Tests are stratified by milestones (M1 Identity, M2 Onboarding & Verification, M3 Profiles & Catalogue) ensuring verifiable execution against each completed milestone.

---

## 2. Feature Inventory Mapping (F01 – F36)

| # | Feature Code & Title | Workstream | Primary API Route | Tier 1 (Coverage) | Tier 2 (Boundaries) | Tier 3 (Combinations) | Tier 4 (Workloads) |
|---|----------------------|------------|-------------------|-------------------|---------------------|-----------------------|--------------------|
| **F01** | Account Self-Registration | B01 (Auth) | `POST /api/v1/auth/register` | `test_register_success` | `test_register_under_13_rejected`, `test_register_duplicate_email` | `test_full_registration_to_discovery_pipeline` | `test_practitioner_full_lifecycle` |
| **F02** | Password Hashing (Argon2id) | B01 (Auth) | `POST /api/v1/auth/register` | `test_register_password_hashed_argon2id` | `test_register_weak_password_rejected` | `test_password_recovery_and_login_flow` | `test_practitioner_full_lifecycle` |
| **F03** | Email Verification Lifecycle | B01 (Auth) | `POST /api/v1/auth/verify-email` | `test_verify_email_success` | `test_verify_email_token_reuse_rejected`, `test_verify_email_expired_token` | `test_full_registration_to_discovery_pipeline` | `test_practitioner_full_lifecycle` |
| **F04** | Credential Authentication | B01 (Auth) | `POST /api/v1/auth/login` | `test_login_success` | `test_login_invalid_password_timing_defense` | `test_full_registration_to_discovery_pipeline` | `test_practitioner_full_lifecycle` |
| **F05** | Server-Managed Sessions | B01 (Auth) | `POST /api/v1/auth/login` | `test_login_sets_cookie_and_bearer` | `test_session_cookie_security_flags` | `test_session_continuity_across_endpoints` | `test_practitioner_full_lifecycle` |
| **F06** | Dual-Expiry & Session Revocation | B01 (Auth) | `POST /api/v1/auth/logout`, `/auth/sessions/revoke-all` | `test_logout_and_revoke_all_sessions` | `test_expired_session_rejected` | `test_revocation_prevents_subsequent_calls` | `test_practitioner_full_lifecycle` |
| **F07** | Brute-Force Lockout | B01 (Auth) | `POST /api/v1/auth/login` | `test_login_failed_attempt_counter` | `test_five_failed_logins_trigger_account_lockout` | `test_lockout_prevents_even_correct_password` | `test_practitioner_full_lifecycle` |
| **F08** | Password Recovery & Reset | B01 (Auth) | `POST /api/v1/auth/forgot-password`, `/auth/reset-password` | `test_forgot_and_reset_password_success` | `test_forgot_password_zero_enumeration`, `test_invalid_reset_token` | `test_password_reset_revokes_active_sessions` | `test_practitioner_full_lifecycle` |
| **F09** | Multi-Role Possession & RBAC | B02 (RBAC) | `GET /api/v1/auth/me` | `test_multi_role_identity_me_endpoint` | `test_client_role_cannot_access_compliance` | `test_role_transition_after_approval` | `test_multi_role_practitioner_and_learner_isolation` |
| **F10** | Declarative Route Guards | B02 (RBAC) | All protected routes | `test_route_guards_require_auth` | `test_unauthenticated_returns_401`, `test_insufficient_role_returns_403` | `test_role_gating_across_workstreams` | `test_multi_role_practitioner_and_learner_isolation` |
| **F11** | Transaction-Local PostgreSQL RLS | B02 (RLS) | Database session injection | `test_rls_context_injected_per_request` | `test_rls_cross_user_isolation` | `test_rls_in_multi_stage_workflow` | `test_multi_role_practitioner_and_learner_isolation` |
| **F12** | Professional Application Lifecycle | B03 (Vetting) | `POST /api/v1/professionals/applications` | `test_create_application_draft` | `test_duplicate_application_conflict_409` | `test_full_registration_to_discovery_pipeline` | `test_practitioner_full_lifecycle` |
| **F13** | Credential Metadata Registration | B03 (Vetting) | `POST /api/v1/professionals/credentials` | `test_register_credential_metadata` | `test_credential_with_past_expiry_rejected` | `test_application_submission_with_credentials` | `test_practitioner_full_lifecycle` |
| **F14** | Presigned Upload Intent (Cloudflare R2) | B03 (Vetting) | `POST /api/v1/professionals/credentials/upload-url` | `test_presigned_upload_url_generation` | `test_upload_url_rejects_oversized_file`, `test_upload_url_rejects_disallowed_mime` | `test_upload_and_bind_credential` | `test_practitioner_full_lifecycle` |
| **F15** | Upload Confirmation & SHA-256 Binding | B03 (Vetting) | `POST /api/v1/professionals/credentials` | `test_credential_binding_with_sha256` | `test_credential_missing_storage_ref_rejected` | `test_credential_submission_pipeline` | `test_practitioner_full_lifecycle` |
| **F16** | Application Withdrawal | B03 (Vetting) | `POST /api/v1/professionals/applications/{id}/withdraw` | `test_withdraw_application_success` | `test_withdraw_approved_application_rejected` | `test_withdraw_and_reapply_flow` | `test_practitioner_full_lifecycle` |
| **F17** | Review Queue & Claiming | B04 (Compliance) | `POST /api/v1/compliance/applications/{id}/claim` | `test_claim_application_success` | `test_self_review_prohibition_rejected_403` | `test_claim_and_review_workflow` | `test_practitioner_full_lifecycle` |
| **F18** | Secure Document Inspection & Sensitive Audit | B04 (Compliance) | `GET /api/v1/compliance/credentials/{id}/document-view` | `test_document_view_presigned_url_success` | `test_document_view_rejects_missing_reason`, `test_document_view_rejects_short_reason` | `test_document_inspection_generates_audit_record` | `test_sensitive_document_access_audit_compliance` |
| **F19** | Primary-Source Verification Logging | B04 (Compliance) | `POST /api/v1/compliance/credentials/{id}/verify` | `test_verify_credential_primary_source` | `test_verify_credential_unauthorized_role_rejected` | `test_verification_enables_approval` | `test_practitioner_full_lifecycle` |
| **F20** | Information Request & Resubmission | B04 (Compliance) | `POST /api/v1/compliance/applications/{id}/request-changes` | `test_request_changes_transitions_status` | `test_resubmit_without_modifications_rejected` | `test_request_changes_and_resubmission_cycle` | `test_practitioner_full_lifecycle` |
| **F21** | Application Approval & Authorization | B04 (Compliance) | `POST /api/v1/compliance/applications/{id}/approve` | `test_approve_application_grants_authorization` | `test_approve_without_required_credentials_rejected` | `test_approval_grants_professional_role` | `test_practitioner_full_lifecycle` |
| **F22** | Application Rejection & Cooldown | B04 (Compliance) | `POST /api/v1/compliance/applications/{id}/reject` | `test_reject_application_success` | `test_reject_without_rationale_rejected` | `test_rejected_applicant_retains_active_client_account` | `test_practitioner_full_lifecycle` |
| **F23** | Decoupled Practice Lifecycle | B04 (Lifecycle) | `POST /api/v1/compliance/authorizations/{id}/suspend` | `test_suspend_reinstate_authorization` | `test_suspended_authorization_blocks_practice_actions` | `test_suspension_unpublishes_profile` | `test_decoupled_suspension_preserves_learner_access` |
| **F24** | Automated Expiration Sweeper | B04 (Lifecycle) | Background Sweeper Service | `test_sweeper_transitions_expired_authorizations` | `test_grace_period_handling` | `test_sweeper_unpublishes_expired_profiles` | `test_practitioner_full_lifecycle` |
| **F25** | Biographical Modeling | B05 (Profiles) | `PUT /api/v1/professionals/me/profile` | `test_update_practitioner_profile_bio` | `test_profile_short_bio_rejected` | `test_profile_update_and_public_reflection` | `test_practitioner_full_lifecycle` |
| **F26** | Practitioner Avatar Upload | B05 (Profiles) | `POST /api/v1/professionals/me/profile/avatar/presigned-upload` | `test_avatar_presigned_upload_intent` | `test_avatar_oversized_rejected` | `test_avatar_upload_and_confirm` | `test_practitioner_full_lifecycle` |
| **F27** | 3-Factor Visibility Conjunction | B05 (Profiles) | `POST /api/v1/professionals/me/profile/publish` | `test_publish_profile_three_factor_success` | `test_publish_without_authorization_rejected_403`, `test_publish_without_active_services_rejected_422` | `test_three_factor_visibility_conjunction_matrix` | `test_practitioner_full_lifecycle` |
| **F28** | Public Directory Search & Filtering | B05 (Discovery) | `GET /api/v1/public/professionals` | `test_public_directory_search_success` | `test_directory_pagination_limit_capped_at_100` | `test_directory_search_filters_by_specialty_and_price` | `test_practitioner_full_lifecycle` |
| **F29** | Vanity URL Routing & Public Profile View | B05 (Discovery) | `GET /api/v1/public/professionals/{slug_or_id}` | `test_public_profile_view_by_id_and_slug` | `test_unpublished_profile_returns_404` | `test_published_profile_accessible_via_slug` | `test_practitioner_full_lifecycle` |
| **F30** | Credential Privacy Guard | B05 (Profiles) | `GET /api/v1/public/professionals/{id}` | `test_public_profile_excludes_private_credentials` | `test_credential_document_urls_never_in_public_dto` | `test_internal_verification_notes_isolated_from_public` | `test_sensitive_document_access_audit_compliance` |
| **F31** | Anti-Scope Clinical Duty Barrier | B05 (Profiles) | `GET /api/v1/public/professionals/{id}` | `test_browsing_profile_does_not_create_relationship` | `test_unauthenticated_browsing_zero_side_effects` | `test_profile_browsing_and_catalogue_inspection` | `test_practitioner_full_lifecycle` |
| **F32** | Professional Services Catalogue | B06 (Catalogue) | `POST /api/v1/professionals/me/services` | `test_create_and_manage_service_offering` | `test_service_invalid_duration_rejected`, `test_service_negative_price_rejected` | `test_service_activation_satisfies_visibility` | `test_practitioner_full_lifecycle` |
| **F33** | Pro-Bono Consultation Support | B06 (Catalogue) | `POST /api/v1/professionals/me/services` | `test_create_pro_bono_zero_price_service` | `test_pro_bono_bypasses_floor_price_constraint` | `test_pro_bono_service_publication` | `test_pro_bono_zero_commission_and_price_snapshot` |
| **F34** | Immutable Booking Price Snapshotting | B06 (Catalogue) | Group D / Service Integration | `test_service_price_snapshot_immutability` | `test_mutating_service_does_not_mutate_snapshot` | `test_service_update_with_active_bookings` | `test_pro_bono_zero_commission_and_price_snapshot` |
| **F35** | Group E Financial Sync Contract | B06 (Catalogue) | Group E / Pricing Guardrails | `test_group_e_pricing_guardrails_respected` | `test_no_hardcoded_commission_in_group_b_responses` | `test_service_catalogue_with_financial_integration` | `test_pro_bono_zero_commission_and_price_snapshot` |
| **F36** | Practitioner Dashboard Aggregation | B06 (Catalogue) | `GET /api/v1/professionals/me/dashboard` | `test_practitioner_dashboard_metrics` | `test_dashboard_unauthenticated_returns_401` | `test_dashboard_reflects_verification_and_services` | `test_practitioner_full_lifecycle` |

---

# Part 2: Group D — Engagement, Booking, Availability & Scheduling

**Scope:** Group D — Therapeutic Engagement, Dynamic Intake, Versioned Consent, Availability, GiST Slot Holds, Booking Negotiation, Rescheduling & Attendance (F01–F28)  
**Author:** `test_writer_group_d` (E2E Test Writer Specialist, QA)  
**Reporting To:** Agent D00 (`a3c50fdf-fae9-405c-84aa-c30356ac3829`, Lead & Domain Architect)  
**Version:** 1.0.0 (Production-Ready Test Infrastructure)  
**Date:** 2026-11-10  
**Test Suite Path:** `backend/tests/e2e/test_group_d_e2e.py`  

---

## 1. Test Philosophy & Engineering Principles

### 1.1 Strictly Opaque-Box & Behavioral Verification
The Group D End-to-End (E2E) test suite is implemented strictly under an **opaque-box paradigm**, interacting exclusively through FastAPI application router routes mounted at `/api/v1`:
- All requests are initiated via standard HTTP methods (`GET`, `POST`, `PATCH`) utilizing `fastapi.testclient.TestClient`.
- Caller identity and authentication are scoped dynamically using `auth_scope(app, principal)` overriding FastAPI dependency `get_current_principal`.
- Observable outcomes verified include HTTP status codes (200, 201, 400, 403, 409, 422), RFC response contracts (`StandardResponse[T]`), database state consistency, and cross-module boundary integrity.
- **Zero Tautological Tests**: Every test exercises genuine application services (`EngagementService`, `IntakeService`, `ConsentService`, `BookingService`), repositories (`EngagementsRepository`, `BookingRepository`), and PostgreSQL table exclusion constraints.

### 1.2 Real PostgreSQL GiST Concurrency Protection
Unlike naive testing against in-memory SQLite mocks (which lack range types and GiST exclusion indices), this test suite runs against active **PostgreSQL 18.6** equipped with the `btree_gist` extension:
- Exercises PostgreSQL exclusion constraint:
  ```sql
  CONSTRAINT ex_slot_reservations_no_overlap
  EXCLUDE USING gist (
      professional_profile_id WITH =,
      tstzrange(start_time, end_time, '[)') WITH &&
  ) WHERE (status IN ('reserved', 'confirmed'))
  ```
- Validates the deterministic transformation of PostgreSQL error `23P01 (exclusion_violation)` into HTTP `409 Conflict` with code `"SLOT_ALREADY_RESERVED"`.

### 1.3 APP-01 Restriction Enforcement
In strict compliance with architectural directive **APP-01**:
- Automated client-professional relationship creation triggers are disabled across user registration, dynamic intake form submission, and consultation booking requests.
- Relationships can only transition through authorized state-machine endpoints (`initiate`, `accept`, `pause`, `close`, `reopen`).

---

## 2. Feature Inventory Mapping (F01 – F28)

The table below maps all Group D features to their implementation modules, API routes, and assigned 4-Tier test cases:

| # | Feature Code & Title | Workstream | Primary API Route | Tier 1 (Coverage) | Tier 2 (Boundaries) | Tier 3 (Combinations) | Tier 4 (Workloads) |
|---|----------------------|------------|-------------------|-------------------|---------------------|-----------------------|--------------------|
| **F01** | 5-State Relationship Machine | D01 (Engagements) | `/api/v1/engagements/relationships/{id}/[accept\|pause\|close\|reopen]` | `test_tier1_01_engagement_lifecycle_5_state_machine` | — | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F02** | Dynamic Intake Questionnaire | D01 (Intake) | `POST /api/v1/intake/submissions`, `PATCH .../answers`, `POST .../submit` | `test_tier1_02_dynamic_intake_questionnaire_and_submission` | `test_tier2_06_post_submission_intake_immutable_lock` | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F03** | Versioned Informed Consent | D01 (Consents) | `GET /api/v1/consents/records/verify`, `POST /api/v1/consents/records` | `test_tier1_03_versioned_informed_consent_grant_and_verify` | `test_tier2_05_mandatory_informed_consent_missing_precondition` | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F04** | Non-EHR Session Summaries | D01 (Summaries) | `POST /api/v1/engagements/relationships/{id}/summaries` | — | — | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F05** | Collaborative Objectives | D01 (Objectives) | `POST /api/v1/engagements/relationships/{id}/objectives` | Verified in unit test suite | — | — | — |
| **F06** | Shared Psychoeducational Resources | D01 (Resources) | `POST /api/v1/engagements/relationships/{id}/resources` | Verified in unit test suite | — | — | — |
| **F07** | APP-01 Relationship Block Barrier | D01 (Policy) | Global engagement creation hooks | — | — | `test_tier3_01_app01_relationship_creation_blocked_by_policy` | — |
| **F08** | Unified Booking Creation | D02 (Bookings) | `POST /api/v1/bookings/reserve`, `POST /api/v1/bookings/request` | `test_tier1_05_slot_reservation_15m_hold`, `test_tier1_06_booking_request_creation_and_non_auto_confirm` | — | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F09** | Booking Retrieval & Ownership Guard | D02 (Bookings) | `GET /api/v1/bookings/{id}` | `test_tier1_06_booking_request_creation_and_non_auto_confirm` | — | — | `test_tier4_02_complex_negotiation_reschedule_attendance_lifecycle` |
| **F10** | Booking Confirmation on Payment | D02 (Bookings) | `POST /api/v1/bookings/{id}/confirm` | `test_tier1_08_atomic_rescheduling_workflow` | — | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F11** | Working Hours & Buffer Engine | D03 (Availability) | `GET /api/v1/availability/professionals/{id}/slots` | `test_tier1_04_availability_slot_calculation_and_buffers` | `test_tier2_01_adjacent_back_to_back_slots_no_collision` | — | — |
| **F12** | Calendar Overrides & Blackouts | D03 (Availability) | `POST /api/v1/availability/professionals/{id}/overrides` | Verified in availability calculation engine | — | — | — |
| **F13** | PostgreSQL GiST Double-Booking Guard | D03 (Concurrency) | PostgreSQL `ex_slot_reservations_no_overlap` | `test_tier1_05_slot_reservation_15m_hold` | `test_tier2_01_adjacent_back_to_back_slots_no_collision` | `test_tier3_03_simultaneous_booking_collision_raises_409` | — |
| **F14** | 15-Minute Slot Hold State Machine | D03 (Concurrency) | `SlotReservation.status` (`reserved` -> `confirmed` / `released`) | `test_tier1_05_slot_reservation_15m_hold` | — | `test_tier3_02_negotiation_counter_proposal_hold_allocation` | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F15** | Idempotency Key Interceptor | D03 (Concurrency) | Header `X-Idempotency-Key` | Handled via reservation uniqueness & transaction isolation | — | — | — |
| **F16** | Atomic Appointment Rescheduling | D04 (Reschedule) | `POST /api/v1/bookings/{id}/reschedule` | `test_tier1_08_atomic_rescheduling_workflow` | `test_tier2_02_reschedule_cutoff_boundary` | — | `test_tier4_02_complex_negotiation_reschedule_attendance_lifecycle` |
| **F17** | Booking Cancellation Workflow | D04 (Cancel) | `POST /api/v1/bookings/{id}/cancel` | `test_tier1_09_cancellation_workflow_and_slot_liberation` | `test_tier2_03_cancellation_reason_length_validation` | `test_tier3_04_booking_cancellation_liberates_slot` | — |
| **F18** | Post-Session Attendance Recording | D04 (Attendance) | `POST /api/v1/bookings/{id}/attendance` | `test_tier1_10_attendance_recording_workflow` | — | — | `test_tier4_02_complex_negotiation_reschedule_attendance_lifecycle` |
| **F19** | 3-Way Booking Negotiation Protocol | D04 (Negotiation) | `POST /api/v1/bookings/{id}/[accept\|reject\|counter-propose]` | `test_tier1_07_negotiation_protocol_accept_reject_counter` | — | — | `test_tier4_02_complex_negotiation_reschedule_attendance_lifecycle` |
| **F20** | Client Review of Counter-Proposal | D04 (Negotiation) | `POST /api/v1/bookings/{id}/[accept-counter\|reject-counter]` | `test_tier1_07_negotiation_protocol_accept_reject_counter` | — | `test_tier3_02_negotiation_counter_proposal_hold_allocation` | `test_tier4_02_complex_negotiation_reschedule_attendance_lifecycle` |
| **F21** | Transactional Outbox Event Dispatch | D05 (Integration) | Outbox logging | Domain events staged atomically with booking state | — | — | — |
| **F22** | Late Payment Conflict Resolution | D05 (Integration) | Payment callback | Validated in slot state check during confirmation | — | — | — |
| **F23** | Master Router Mounting & Versioning | D06 (Routing) | `/api/v1/*` | Integrated in `group_d_app` fixture | — | — | — |
| **F24** | Transaction-Local Row-Level Security | D06 (Security) | DB Session context | Tested via principal scoping | — | — | — |
| **F25** | Synchronous Sensitive Access Auditing | D06 (Audit) | Audit logging | Verified in intake retrieval | — | — | `test_tier4_01_end_to_end_onboarding_and_consultation_flow` |
| **F26** | Under-13 Prohibition Barrier | D06 (Guardrails) | `/api/v1/auth/register` | — | `test_tier2_04_prohibited_under_13_access` | — | — |
| **F27** | Comprehensive 4-Tier Test Suite | D07 (QA) | `backend/tests/e2e/test_group_d_e2e.py` | 10 Tests | 6 Tests | 4 Tests | 2 Tests |
| **F28** | Adversarial Concurrency Validation | D07 (QA) | Database challenge pool & GiST index | — | — | `test_tier3_03_simultaneous_booking_collision_raises_409` | — |

---

## 3. The 4-Tier E2E Testing Topology for Group D

```
┌────────────────────────────────────────────────────────────────────────┐
│                   GROUP D 4-TIER E2E TEST ARCHITECTURE                 │
├────────────────────────────────────────────────────────────────────────┤
│ Tier 4: Real-World Scenarios & Full Workflow Workloads (2 Tests)       │
│         - Complete onboarding: Consent -> Intake -> Slot Hold ->        │
│           Booking Confirmation -> Session -> Non-EHR Summary Co-view   │
│         - Complex lifecycle: Negotiation -> Counter-Proposal -> Hold   │
│           -> Payment Confirm -> 24h+ Reschedule -> Post-Session Attend │
├────────────────────────────────────────────────────────────────────────┤
│ Tier 3: Cross-Feature Combinations & State Machine Pairwise (4 Tests)  │
│         - APP-01 restriction: Registration & Booking never auto-link   │
│         - Negotiation counter-proposal acceptance secures 15m hold     │
│         - Simultaneous booking collision -> PostgreSQL GiST 409 error  │
│         - Booking cancellation liberates GiST slot for instant re-book │
├────────────────────────────────────────────────────────────────────────┤
│ Tier 2: Boundary Value Analysis & Guardrail Corner Cases (6 Tests)     │
│         - Adjacent back-to-back half-open slots [10:00,11:00) &        │
│           [11:00,12:00) strictly do NOT collide                        │
│         - Reschedule 24h cutoff: >= 24h passes, < 24h rejected (400)   │
│         - Cancellation reason minimum length (< 10 chars -> 422)       │
│         - Under-13 access strictly prohibited (HTTP 422)               │
│         - Missing mandatory consent blocks downstream preconditions    │
│         - Post-submission intake modification immutably locked (403)   │
├────────────────────────────────────────────────────────────────────────┤
│ Tier 1: Feature Coverage & Happy Paths across F01 - F20 (10 Tests)     │
│         - 5-State legal relationship machine lifecycle                 │
│         - Dynamic intake form questionnaire schema & submission        │
│         - Versioned informed consent discovery & affirmative grant     │
│         - Dynamic availability calculation with duration & buffer      │
│         - 15-minute slot reservation hold (900s TTL)                   │
│         - Booking request creation without auto-confirmation           │
│         - 3-Way negotiation protocol (accept, reject, counter-propose) │
│         - Atomic rescheduling preserving 24h cutoff window             │
│         - Booking cancellation & slot release                          │
│         - Post-session attendance recording                            │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Test Infrastructure Architecture & Fixtures

### 4.1 FastAPI Application Fixture (`group_d_app`)
Instantiates a pristine FastAPI application using `create_app()` and mounts all Group D domain routers:
- `engagements_aggregate_router` under `/api/v1` (containing `engagements_router`, `intake_router`, `consents_router`, `sessions_router`).
- `bookings_router` under `/api/v1/bookings`.
- `availability_router` under `/api/v1/availability`.

### 4.2 Database Transaction Isolation (`db_session`)
- Uses SQLAlchemy 2.x session attached to the PostgreSQL engine with `join_transaction_mode="create_savepoint"`.
- Each test runs inside an isolated transaction savepoint that automatically rolls back upon test completion, preventing inter-test data pollution.

### 4.3 Client & Authentication Scoping (`group_d_client`, `auth_scope`)
- `group_d_client` binds `FastAPI.dependency_overrides[get_db]` to the transactional `db_session`.
- `auth_scope(app, principal)` context manager dynamically injects authenticated identities (`AuthenticatedPrincipal`) with required roles (`client`, `professional`, `system_admin`), ensuring realistic permission enforcement without hardcoded mocks.

---

## 5. Test Execution Protocol & Commands

All Group D E2E tests are executed via PowerShell using the project Python virtual environment:

```powershell
# 1. Run all Group D E2E tests
& "database\venv\Scripts\pytest.exe" backend/tests/e2e/test_group_d_e2e.py -v -o cache_dir=.pytest_cache_fresh

# 2. Run Tier 1: Feature Coverage
& "database\venv\Scripts\pytest.exe" backend/tests/e2e/test_group_d_e2e.py -k "TestTier1" -v

# 3. Run Tier 2: Boundary & Corner Cases
& "database\venv\Scripts\pytest.exe" backend/tests/e2e/test_group_d_e2e.py -k "TestTier2" -v

# 4. Run Tier 3: Cross-Feature Combinations
& "database\venv\Scripts\pytest.exe" backend/tests/e2e/test_group_d_e2e.py -k "TestTier3" -v

# 5. Run Tier 4: Real-World Workloads
& "database\venv\Scripts\pytest.exe" backend/tests/e2e/test_group_d_e2e.py -k "TestTier4" -v
```
