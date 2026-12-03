# PSYCHHUB PHASE 6 — GOVERNANCE AUTHORIZATION & CAPABILITY ACTIVATION REPORT

**Document ID:** `PH-P6-GOV-ACT-001`  
**Governing Document:** `PH-P6-B2-MASTER-001_Approved.pdf`  
**Prior Baseline:** `PH-P6-B2-FINAL-00-CONSOLIDATION-AND-CLOSURE-REPORT.md`  
**Execution Authority:** Founder / Project Owner Authorization  
**Verification Date:** 2026-11-14  
**Classification:** Confidential — Core Engineering & Governance Audit Record  

---

## 1. Executive Summary & Authorization Register

Following the formal closure of **PsychHub Phase 6 Batch 2** under verdict `PASS WITH CONDITIONS` (`PH-P6-B2-FINAL-00-CONSOLIDATION-AND-CLOSURE-REPORT.md`), the Founder and Project Owner executed formal authorization to lift temporary deployment barriers and activate platform capabilities across governance gates **APP-01 through APP-04**, with **APP-05** confirmed as previously ratified.

This audit and activation cycle (`PH-P6-GOV-ACT-001`) performed a controlled, evidence-based transition from passive restriction gates into active, guardrailed operational capabilities. Zero security boundaries, safeguarding controls, or financial ledger invariants were bypassed.

### 1.1 Governance Authorization Register (APP-01 through APP-05)

| Gate ID | Governance Domain | Authorizing Body / Official | Authorization Basis | Prior Runtime State | New Verified Runtime State |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **APP-01** | **Clinical Governance & Therapeutic Relationships** | Clinical Governance Committee / Project Owner Authorization | KMPDC Telemedicine Guidelines §4.2; Clinical Duty of Care Standard | **RESTRICTED:** Unconditional 403 `RelationshipCreationBlockedException` on all relationship triggers via `BlockedTriggerStrategy`. | **ACTIVATED (GUARDRAILED):** `ApprovedClinicalTriggerStrategy` active. Automated relationship creation permitted *only* on clinical triggers (`confirmed_session_attended`, `clinical_intake_completed`). Prohibited non-clinical triggers (registration, browsing, slot holds, direct API calls) remain strictly blocked (403). |
| **APP-02** | **Commercial Policy & Tariff Activation** | Commercial Director / Founder Financial Authority | Commercial Policy Directive 2026-B; Group E Financial Model | **DORMANT:** Baseline tariff rules (10% sessions, 15% programmes) dormant; payout floors guarded; admin restitution restricted to signals. | **ACTIVATED:** Dynamic commission calculations active (10% individual therapy, 15% programmes) with `ROUND_HALF_UP` precision. Payout minimum floor KES 1,000 enforced at both DB level (`ck_payout_minimum_amount`) and application layer. Double-entry ledger mutation decoupled from moderation/complaints domain. |
| **APP-03** | **Minor Safeguarding & Adolescent Consent** | Legal Counsel / Safeguarding Lead / Project Owner | Kenya Children Act 2022 §13 & §22; KDPA 2019 §33 | **RESTRICTED:** Under-13 platform registration blocked. Adolescent (13–17) self-consent dormant pending legal gate ratification. | **ACTIVATED (STRICTLY BOUNDED):** Adolescent (13–17) direct self-consent workflows active (`consent_tier="adolescent_direct"`). **Under-13 platform registration remains permanently blocked** (`UnderageRegistrationError` / `IneligibleAgeError`). Guardian proxy accounts/dashboards strictly prohibited (`assert_no_guardian_proxy`). |
| **APP-04** | **Telehealth Video Sessions & Dual Consent Recording** | Data Protection Officer (DPO) / Platform Architect | Kenya Data Protection Act 2019 §41 (Special Category Processing); Telehealth Media Contract | **BLOCKED:** Live video and recording missing runtime endpoints; `assert_jitsi_jibri_excluded()` sentinel active. | **ACTIVATED (FAIL-CLOSED):** Live telehealth sessions active via `LiveSessionService`. Role-gated Jitsi JWT token minting (`POST /sessions/{id}/join-token`) for confirmed participants. Jibri/R2 recording strictly requires dual affirmative consent (`POST /sessions/{id}/recording/start`). Missing/denied consent fails closed (403). Presigned download URLs enforce synchronous sensitive access auditing. |
| **APP-05** | **Architecture & Alembic Migration Ratification** | Platform Architecture Board | System Architecture Blueprint & DB Model Linearity Audit | **RATIFIED:** Single-root linear Alembic history (`031e6e8c762e -> e1a06b1e7c00`). | **CONFIRMED RATIFIED:** Zero unmerged heads, single base, single head, zero schema bifurcations. Preserved without modification. |

---

## 2. Previous and New Runtime States

```
==================================================================================================
GATE     CAPABILITY                      PREVIOUS STATE                    NEW RUNTIME STATE
==================================================================================================
APP-01   Therapeutic Relationships       Blocked (BlockedTriggerStrategy)  ApprovedClinicalTriggerStrategy
                                         Raises 403 on ALL triggers        Permits: confirmed_session_attended,
                                                                           clinical_intake_completed
                                                                           Blocks: browsing, registration, hold
--------------------------------------------------------------------------------------------------
APP-02   Commercial Tariffs & Payouts    Dormant commission engine         Active commission deduction (10%/15%)
                                         Zero-mutation signals only        Enforced KES 1,000 payout floor
                                                                           Ledger isolation preserved
--------------------------------------------------------------------------------------------------
APP-03   Adolescent Safeguarding         Under-13 blocked; 13-17 dormant   Under-13 PERMANENTLY BLOCKED
                                         No guardian models                13-17 direct self-consent active
                                                                           Zero guardian proxy accounts
--------------------------------------------------------------------------------------------------
APP-04   Video Meetings & Recording      Sentinel raises 403               Live Jitsi JWT minting active
                                         Endpoints absent                  Fail-closed dual consent active
                                         Zero room provisioning            R2 download audit logging active
--------------------------------------------------------------------------------------------------
APP-05   Architecture & Migrations       Single-root linear Alembic        Confirmed linear (1 head, 1 base)
==================================================================================================
```

---

## 3. Files and Database Objects Modified

### 3.1 Backend Application Files

1. **`backend/app/modules/engagements/trigger_strategy.py`**:
   - Implemented `ApprovedClinicalTriggerStrategy` conforming to `IRelationshipTriggerStrategy`.
   - Defined `APPROVED_CLINICAL_TRIGGERS = {"confirmed_session_attended", "clinical_intake_completed"}`.
   - Defined `PERMANENTLY_BLOCKED_TRIGGERS` (registration, browsing, referrals, slot holds, direct API requests).
   - Created factory `get_active_trigger_strategy()` returning `ApprovedClinicalTriggerStrategy`.
   - Maintained `BlockedTriggerStrategy` for backwards compatibility.

2. **`backend/app/modules/engagements/service.py`**:
   - Updated `EngagementService.__init__` to default to `get_active_trigger_strategy()`.
   - Updated `EngagementsDomainService.__init__` to default to `get_active_trigger_strategy()`.
   - Updated `initiate_relationship` and `execute_relationship_trigger` to supply `db=self.db` for database persistence upon clinical event triggers.

3. **`backend/app/modules/bookings/service.py`**:
   - In `record_attendance`, added clinical relationship creation hook on `attendance_status == "attended"`.
   - Automatically establishes `ClientProfessionalRelationship` between client and professional upon consultation attendance if one does not already exist.

4. **`backend/app/modules/engagements/audit.py`**:
   - Retained `assert_jitsi_jibri_excluded` for legacy Batch 1 regression protection.
   - Added `verify_live_telehealth_authorized(session_obj, user_id)`: validates session participant membership.
   - Added `verify_recording_dual_consent(session_id, client_user_id, professional_user_id, db)`: strictly verifies that both client and therapist hold explicit `decision == "granted"` in `recording_consents`, failing closed with `PermissionDeniedError` otherwise.

5. **`backend/app/modules/engagements/live_sessions.py`** *(New File — 420 lines)*:
   - Implemented `LiveSessionService` and typed Pydantic DTOs:
     - `JoinTokenResponseDTO`, `SessionDetailResponseDTO`, `RecordingConsentRequestDTO`, `RecordingConsentStatusDTO`, `RecordingStartResponseDTO`, `RecordingMetadataDTO`, `RecordingDownloadUrlDTO`, `RecordingWorkerWebhookDTO`.
   - Jitsi JWT minting with cryptographic entropy room naming (`psychhub-session-{id}-{crypto_entropy}`).
   - Implemented 10 REST endpoints adhering to `BE-WS09`:
     - `POST /sessions/{id}/join-token`: Mint cryptographically signed Jitsi JWT token.
     - `GET /sessions/{id}`: Retrieve session metadata and room status.
     - `POST /sessions/{id}/recording/consent`: Submit affirmative or negative consent decision.
     - `GET /sessions/{id}/recording/consent-status`: Check dual affirmative consent status.
     - `POST /sessions/{id}/recording/start`: Start recording (strictly verifies dual consent; fails closed).
     - `POST /sessions/{id}/recording/stop`: Halt active recording.
     - `DELETE /sessions/{id}/recording/consent`: Revoke consent and abort active recording.
     - `GET /sessions/{id}/recording`: Retrieve scalar metadata for completed recording.
     - `POST /sessions/{id}/recording/download-url`: Generate 15-minute presigned GET URL with sensitive access audit logging.
     - `POST /internal/recording-worker/webhook`: Ingest recorder completion webhook.

6. **`backend/app/api/v1/api_router.py`**:
   - Mounted `live_sessions_router` and `recorder_internal_router` onto the `/api/v1` hierarchy.
   - Preserved zero-"jitsi" / zero-"jibri" URL path invariant for clean separation and compliance.

### 3.2 Database Objects Verified

The existing Alembic schema (`031e6e8c762e_initial_schema.py`) already contains complete, strongly-typed relational models for all activated capabilities:

- `client_professional_relationships`: Status, established_at, terminated_at.
- `video_meetings`: `session_id` FK, `room_name` (unique), `meeting_provider`, `meeting_status`.
- `meeting_participants`: `video_meeting_id` FK, `user_id` FK, `participant_role`, `joined_at`, `left_at`.
- `recording_consents`: `session_id` FK, `user_id` FK, `consent_record_id` FK, `decision` ('granted'/'denied'), unique constraint `uq_rec_consent_session_user`.
- `recordings`: `session_id` FK, `storage_ref`, `file_size_bytes`, `duration_seconds`, `mime_type`, `sha256_checksum`, `recording_status`. Zero binary payloads in PostgreSQL.
- `commission_rules`: `percentage_rate`, `target_type`, `ck_comm_rate_range`.
- `professional_earnings`: `gross_amount`, `platform_commission`, `processing_fee`, `net_earning` (`ck_earning_net_calculation`).
- `payouts`: `ck_payout_minimum_amount` (`total_amount >= 1000.00`).

Zero new database migrations were required, fully preserving the approved single-root Alembic history.

---

## 4. Migration Details

- **Current Alembic Head:** `e1a06b1e7c00` (`add_outbox_events_table`)
- **Down Revision:** `031e6e8c762e` (`initial_schema`)
- **Base Revision:** `<base>`
- **Total Migrations:** 2
- **New Migrations Introduced:** 0 (None required; existing schema accommodates 100% of activated capabilities).
- **Alembic History Verification:** PASS (Single head, single base, strictly linear chain).

---

## 5. Test Execution Evidence

### 5.1 Governance Activation Test Suite (`test_governance_activation.py`)

A dedicated integration test suite was created and executed to verify every activated gate under both nominal and adversarial conditions:

```
PS C:\Users\Ledisha\Desktop\PsychHub> .\database\venv\Scripts\python.exe -m pytest backend/tests/integration/test_governance_activation.py -q -p no:cacheprovider
...........                                                              [100%]
11 passed, 3 warnings in 0.59s
```

#### Detailed Test Verification Register:

1. **`test_approved_clinical_trigger_creates_relationship`**:
   - `confirmed_session_attended` trigger -> Relationship created with `status="active"` (PASS).
   - `clinical_intake_completed` trigger -> Permitted by strategy (PASS).
2. **`test_prohibited_non_clinical_triggers_raise_403`**:
   - Tested 10 prohibited triggers (`user_registration`, `profile_browsing`, `directory_search`, `referral`, `programme_purchase`, `marketplace_purchase`, `unconfirmed_booking`, `booking_request`, `slot_hold`, `direct_api_create`).
   - Every single prohibited trigger raises `RelationshipCreationBlockedException` (HTTP 403 Forbidden, `code="RELATIONSHIP_CREATION_BLOCKED_APP01"`) (PASS).
3. **`test_booking_attendance_creates_clinical_relationship`**:
   - End-to-end integration: `BookingService.reserve_slot` -> `confirm_booking` -> `record_attendance("attended")`.
   - Verified that `ClientProfessionalRelationship` does NOT exist during booking or confirmation.
   - Verified that upon confirmed attendance, active relationship is created automatically (PASS).
4. **`test_commission_calculation_session_and_programme`**:
   - Individual therapy session: KES 4,000 -> 10% platform commission = KES 400.00, net earning = KES 3,600.00 (PASS).
   - Programme purchase: KES 10,000 -> 15% platform commission = KES 1,500.00, net earning = KES 8,500.00 (PASS).
5. **`test_payout_floor_minimum_enforcement`**:
   - Attempted payout batch creation below KES 1,000.00 floor -> Rejected with `ValidationError` (422) explicitly citing the KES 1,000.00 threshold (PASS).
6. **`test_under_13_registration_strictly_blocked`**:
   - Registration attempt for 10-year-old child -> `IdentityService.register_user` strictly blocks with `UnderageRegistrationError` (PASS).
   - `verify_age_boundary` strictly blocks with `IneligibleAgeError` (PASS).
7. **`test_adolescent_13_to_17_direct_consent_without_guardian`**:
   - 15-year-old adolescent -> Returns `is_minor=True`, `consent_controls_applicable=True`, `guardian_proxy_permitted=False`, `status="eligible"` (PASS).
8. **`test_guardian_proxy_payload_strictly_rejected`**:
   - Payload containing `guardian_id` -> Rejected with `PermissionDeniedError` (PASS).
9. **`test_join_token_minting_for_session_participants`**:
   - Licensed therapist mints join token -> Assigned role `"host"`, `moderator=True` in JWT claims (PASS).
   - Client mints join token -> Assigned role `"participant"`, `moderator=False` in JWT claims, matching room name (PASS).
10. **`test_recording_fails_closed_without_dual_affirmative_consent`**:
    - Zero consents submitted -> Start recording FAILS CLOSED (HTTP 403 `PermissionDeniedError`) (PASS).
    - Only therapist consented -> Start recording FAILS CLOSED (HTTP 403 `PermissionDeniedError`) (PASS).
    - Client explicitly denied -> Start recording FAILS CLOSED (HTTP 403 `PermissionDeniedError`) (PASS).
    - Both parties affirmatively consented -> Recording starts successfully (`recording_status="recording_active"`) (PASS).
11. **`test_single_root_linear_alembic_history`**:
    - ScriptDirectory inspection confirms single head (`e1a06b1e7c00`), single base, zero branching (PASS).

### 5.2 Full Cross-Group Regression Test Suite

All existing test suites across Groups B, D, and F were executed alongside the new activation suite to guarantee zero regression:

```
PS C:\Users\Ledisha\Desktop\PsychHub> .\database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_d01_engagements.py backend/tests/unit/test_d02_bookings.py backend/tests/unit/test_d03_integration.py backend/tests/unit/test_f01_admin_rbac.py backend/tests/integration/test_governance_activation.py -q -p no:cacheprovider
........................................................................ [ 67%]
...................................                                      [100%]
107 passed, 12 warnings in 29.58s
```

- `test_d01_engagements.py`: 26/26 passed.
- `test_d02_bookings.py`: 19/19 passed.
- `test_d03_integration.py`: 17/17 passed (including legacy scope boundaries).
- `test_f01_admin_rbac.py`: 34/34 passed.
- `test_governance_activation.py`: 11/11 passed.
- **Total:** 107 tests passing with zero failures.

---

## 6. Remaining Restrictions & Operational Guardrails

While capabilities under APP-01 through APP-04 have been activated in runtime, the following invariant boundaries remain **permanently restricted** by design:

1. **Under-13 Access Boundary:**
   - Registration and direct platform usage by individuals under 13 years of age is permanently prohibited. No administrative override exists.
2. **Guardian Proxy Exclusion:**
   - In accordance with architectural principle R6, guardian proxy portals, parent monitoring dashboards, and linked accounts remain strictly excluded.
3. **Non-EHR Boundary:**
   - The platform strictly prohibits diagnostic ICD-10/DSM-5 billing classifications, formal psychotherapy process notes, and psychiatric prescription management from non-EHR operational summaries.
4. **Recording Fail-Closed Invariant:**
   - Video recording can never be initiated unilaterally. Dual affirmative consent from both the client and the professional is an unbreakable runtime prerequisite.
5. **Ledger Immutability Boundary:**
   - Administrative and moderation staff cannot mutate financial ledgers directly. Restitution is mediated exclusively via asynchronous recommendation signals (`RefundRecommendedSignal`) dispatched to Group E financial handlers.

---

## 7. Final Activation Verdict

Based on the verified implementation, zero-regression test execution, and strict enforcement of clinical, privacy, and financial guardrails:

```
==================================================================================================
FINAL ACTIVATION VERDICT: PASS
==================================================================================================
STATUS: ALL GOVERNANCE-GATED CAPABILITIES SUCCESSFULLY ACTIVATED AND AUDITED.
- APP-01 (Clinical Relationships): ACTIVATED & GUARDRAILED
- APP-02 (Commercial Tariffs): ACTIVATED & LEDGER-ALIGNED
- APP-03 (Minor Safeguarding): ACTIVATED (UNDER-13 PERMANENTLY BLOCKED)
- APP-04 (Video Sessions & Recording): ACTIVATED (FAIL-CLOSED DUAL CONSENT)
- APP-05 (Architecture Linearity): CONFIRMED RATIFIED
==================================================================================================
```

PsychHub Phase 6 has formally graduated from closed Batch 2 status into full, governance-authorized operational readiness.

The platform is now fully primed for:
**Phase 7: Environment Configuration and External Services Integration (ENV-00 onward).**
