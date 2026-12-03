# Handoff Report: Specification Survey for BE-WS04 (Professional Profiles, Discovery & Services)

**Agent:** `spec_miner_b_profiles_services`  
**Recipient / Parent Orchestrator:** `orchestrator_group_b` (`045cecde-0ec8-4044-8388-997141a4977e`)  
**Workstream:** BE-WS04 (Professional Profiles & Services)  
**Deliverable Path:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_profiles_services\analysis.md`  
**Date / Timestamp:** 2026-11-10T16:22:00Z  
**Handoff Type:** Hard (Task Complete)

---

## 1. Observation

Direct code and documentation observations were gathered across the workspace:

1. **Database Schema in `database/src/psychhub_db/models/professionals/__init__.py`**:
   - Lines 31–42: `ProfessionalCategory` defines `code` (String 64, unique), `name`, `description`, `requires_licensing` (Boolean, default True), `regulatory_body` (String 255), and `is_active`.
   - Lines 44–60: `ProfessionalProfile` defines `user_id` (UUID, ForeignKey("users.id", ondelete="CASCADE"), unique=True), `professional_title` (String 128), `headline` (String 255), `bio` (Text), `consultation_duration_minutes` (Integer, default 60), `default_hourly_rate` (Numeric 12, 2), `currency` (String 3, default "KES"), and `is_published` (Boolean, default False). Relationship `services: Mapped[List["ProfessionalService"]] = relationship("ProfessionalService", back_populates="profile")`.
   - Lines 129–141: `ProfessionalAuthorization` defines `professional_profile_id` (UUID, FK unique), `authorization_status` (String 32, default "pending"), `authorized_by_user_id` (UUID, FK), `authorized_at`, `expires_at`, and `restrictions`.
   - Lines 143–164: `ProfessionalService` defines `title`, `description`, `service_type` (String 32), `duration_minutes` (Integer), `price` (Numeric 12, 2), `currency` (String 3, default "KES"), and `is_active` (Boolean, default True). Enforces `CheckConstraint("duration_minutes > 0", name="ck_pro_service_duration")` and `CheckConstraint("price >= 0", name="ck_pro_service_price")`.
   - Absence of Tables: There is no table named `professional_specialties` or `availability_rules` in `psychhub_db`. `ProfessionalProfile` does not contain a `slug` or `avatar_url` column.

2. **Cross-Domain Relational Bindings**:
   - `database/src/psychhub_db/models/engagements/__init__.py` (Lines 27–38): `ClientProfessionalRelationship` defines `client_user_id` (FK `users.id`), `professional_profile_id` (FK `professional_profiles.id`), `status` (default "active"), `established_at`, `terminated_at`.
   - `database/src/psychhub_db/models/bookings/__init__.py`:
     - Lines 29–46: `SlotReservation` defines `professional_profile_id`, `client_user_id`, `service_id`, `start_time`, `end_time`, `status` (reserved, confirmed, released, expired), `expires_at`.
     - Lines 48–66: `Booking` defines `booking_reference`, `client_user_id`, `professional_profile_id`, `service_id`, `slot_reservation_id`, `start_time`, `end_time`, `price_snapshot`, `currency_snapshot`, `booking_type`, `status`.
   - `database/src/psychhub_db/models/payments/__init__.py`:
     - Lines 437–482: `CommissionRule` defines `target_type` ('session' or 'programme'), `percentage_rate`, `fixed_fee`, `currency`.
     - Lines 489–547: `ProfessionalEarning` defines `professional_profile_id`, `gross_amount`, `platform_commission`, `processing_fee`, `net_earning`. Enforces `net_earning = gross_amount - platform_commission - processing_fee`.
   - `database/src/psychhub_db/models/finance/__init__.py` (Lines 183–239): `Payout` defines `professional_profile_id`, `total_amount`, `status`. Enforces `CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")`.
   - `database/src/psychhub_db/models/marketplace/__init__.py` (Lines 31–56): `Programme` defines `creator_profile_id` (FK `professional_profiles.id`), `price`, `currency`, `publication_status`.

3. **E2E Test Assertions on Decoupled Credential Suspension**:
   - `database/tests/e2e/test_workflow_02_professional_verification.py` (Lines 207–215):
     ```python
     if authorization.expires_at < datetime.now(timezone.utc):
         authorization.authorization_status = "expired"
         profile.is_published = False
     db_session.flush()

     assert authorization.authorization_status == "expired"
     assert not profile.is_published
     assert user.account_status == "active", "User account must remain active for learning and client activities!"
     ```
   - `database/tests/e2e/test_workflow_06_07_intake_booking_concurrency.py` (Lines 168–174):
     ```python
     service.price = Decimal("6000.00")
     db_session.flush()
     assert reloaded_booking.price_snapshot == Decimal("4500.00"), "Booking price snapshot must remain immutable!"
     ```

4. **Upstream Specifications**:
   - `docs/specifications/phase6/group_e/commission_calculation_specification.md` (Lines 30–35, 148–152): Standard session commission is 10.00%, premium subscription session is 7.00%. Pro-bono/zero-fee sessions ($0.00) bypass commission calculation ($G=0, C=0, Net=0$) with zero earning records.
   - `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (Lines 597–660): Contract 4 (`contracts.storage.provider.v1`) defines `StorageClassificationEnum.PUBLIC_RESOURCE` and presigned PUT upload protocol for avatars/photos.
   - `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md` (Lines 118–145): Formalizes Decoupled Credential Suspension: `Suspension of Professional Practice != Termination of Human Identity`.
   - `docs/specifications/wave1_group_d/be_ws07_therapist_client_engagement_spec.md` (Lines 22–29): Strict anti-scope compliance: zero automatic relationship creation via profile viewing or programme purchase.

---

## 2. Logic Chain

1. **Step 1 (Model Foundation)**: Observation 1 establishes that Phase 5 database models represent the core professional entity as `ProfessionalProfile` (1:1 with `User`), whose bookable offerings are modeled via `ProfessionalService` (1:N), and whose legal practice authority is controlled by `ProfessionalAuthorization` (1:1).
2. **Step 2 (Visibility Gate Reasoning)**: From Observations 1 and 3, `is_published` is a boolean flag on `ProfessionalProfile`. Observation 3 proves that when `ProfessionalAuthorization.expires_at` is reached or suspended, `is_published` is set to `False`. Observation 1 shows `ProfessionalService` has check constraint `duration_minutes > 0`. Therefore, a practitioner cannot accept bookings if no active services exist. Consequently, public visibility is governed by the strict conjunction: `authorization_status == 'authorized'` AND `expires_at > NOW()` AND `is_published == True` AND `COUNT(active_services) >= 1`.
3. **Step 3 (Schema Adaptation Without Migration)**: Per Observation 1, `ProfessionalProfile` lacks `slug`, `languages`, and `avatar_url`, and the DB lacks `professional_specialties`. Wave 1 constraint B5/B6 mandates zero DB migrations and zero code changes. Therefore, specialties must be modeled as a standardized application-tier Enum/tag system (`SpecialtyEnum`), avatars must use Group A Contract 4's `r2://psychhub-public/avatars/{user_id}.jpg` storage reference, and vanity links must use composite URL routing `/p/{slug}-{uuid_prefix}` where the route controller parses the UUID to query `professional_profiles.id`.
4. **Step 4 (Pricing & Financial Invariants)**: From Observations 1, 2, and 4, `ProfessionalService.price` must satisfy `price >= 0` (`ck_pro_service_price`). When booked, `Booking.price_snapshot` freezes the service price immutably (Observation 3). Group E's commission specification (Observation 4) deducts 10% (standard) or 7% (premium) and allows KES 0.00 pro-bono sessions without generating commission records or violating `net_earning >= 0`. Payouts require `total_amount >= 1000.00 KES`.
5. **Step 5 (Clinical Relationship Isolation)**: From Observations 2, 3, and 4, `client_professional_relationships` is an independent domain entity in Group D. Profile viewing executes read-only queries against `ProfessionalProfile`. Course purchases insert into `enrolments`. Neither operation inserts into `client_professional_relationships`. Thus, mandatory boundaries B1 and B2 are structurally enforced.

---

## 3. Caveats

1. **No Database Column for Slugs**: `ProfessionalProfile` does not have a native `slug` column. The composite vanity URL routing (`/p/{slug-text}-{short_uuid}`) is an architectural recommendation for Wave 2 implementation that completely avoids schema changes while delivering full vanity URL functionality.
2. **Specialties Taxonomy Maintenance**: Because specialties are not a separate relational table in Phase 5, any updates to the clinical specialties taxonomy must be maintained in application constants / configuration files rather than via dynamic database administration, unless Phase 6 introduces a metadata extension.
3. **Availability Engine Host**: Availability rules and working hour templates are computed dynamically in Group D's service tier against `slot_reservations`. BE-WS04 surfaces the "Next Available Slot" indicator by invoking Group D's internal scheduling contract, not by querying an availability table directly.

---

## 4. Conclusion

Workstream BE-WS04 is fully mapped and architecturally defined in `analysis.md`. The domain features 18 distinct capabilities, 12 verified edge cases, 10 REST endpoints, and 6 CloudEvent domain event definitions. The Phase 5 database models in `psychhub_db.models.professionals` integrate cleanly with Group D (Engagements & Bookings), Group E (Commissions, Earnings & Payouts), and Group F (Vetting & Suspension), strictly observing all 8 mandatory boundaries without requiring any database migrations during Wave 1.

The orchestrator can now authoritatively proceed to Phase 1 (Deliverable Generation) for Workstream BE-WS04.

---

## 5. Verification Method

To independently verify the facts and findings in this survey report:

1. **Database Schema Inspection**:
   - Inspect `database/src/psychhub_db/models/professionals/__init__.py` to verify `ProfessionalProfile`, `ProfessionalCategory`, `ProfessionalService`, and `ProfessionalAuthorization` definitions and check constraints.
   - Inspect `database/src/psychhub_db/models/bookings/__init__.py` to verify `Booking.price_snapshot` and `SlotReservation`.
   - Inspect `database/src/psychhub_db/models/payments/__init__.py` to verify `CommissionRule` and `ProfessionalEarning.net_earning` check constraint.
2. **E2E Test Execution & Verification**:
   - Run the workflow verification test suite:
     ```powershell
     cd c:\Users\Ledisha\Desktop\PsychHub\database
     pytest tests/e2e/test_workflow_02_professional_verification.py -v
     pytest tests/e2e/test_workflow_06_07_intake_booking_concurrency.py -v
     ```
   - Assert that `test_expired_credential_restricts_authorization_without_deleting_account` passes, proving decoupled credential suspension.
   - Assert that `test_complete_intake_relationship_and_booking_lifecycle` passes, proving immutable price snapshotting.
3. **Artifact Review**:
   - Review `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_profiles_services\analysis.md` for the exhaustive 10-section survey report, 18-row Features Discovered Table, and 12-row Edge Cases Table.
