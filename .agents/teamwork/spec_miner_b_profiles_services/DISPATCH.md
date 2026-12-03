## 2026-11-10T15:51:08Z
[Message] timestamp=2026-11-10T15:51:08Z sender=045cecde-0ec8-4044-8388-997141a4977e priority=MESSAGE_PRIORITY_HIGH content=You are spec_miner_b_profiles_services (Agent B05/B06 representative in Survey Phase).
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_profiles_services\
Read the original user request at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

Your task is to conduct an exhaustive specification survey for Workstream BE-WS04 (Professional Profiles, Discovery & Services):
1. Investigate authoritative database models in `database/src/psychhub_db/models/professionals/`:
   - ProfessionalProfile, ProfessionalSpecialty, ProfessionalCategory, ProfessionalService.
   - Look at relationships with `engagements/` (ClientProfessionalRelationship), `bookings/` (ServiceBooking, AvailabilityRule), and `finance/` (CommissionRule, ProfessionalEarnings).
2. Inspect existing upstream architecture and contracts:
   - `docs/specifications/phase6/group_e/commission_calculation_specification.md`
   - `docs/specifications/phase6/group_e/professional_earnings_and_payout_lifecycle.md`
   - `docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md`
   - `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
   - `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`
3. Map every required capability in BE-WS04:
   - Professional profile creation and editing (bio, languages, years of experience, avatar/photo via storage abstraction, educational credentials, practice modalities).
   - Public profile visibility rules: profile is ONLY publicly visible when professional authorization is ACTIVE/APPROVED, profile is explicitly published, and at least one active service is offered.
   - Specialties and professional categories mapping.
   - Discovery and search requirements: filtering by specialty, category, language, price range, session format (online/in-person), rating/reviews, availability. Pagination and sorting.
   - Professional service catalogue: service definitions, session types (individual therapy, couples therapy, consultation, psychiatric evaluation, group session), duration increments (e.g. 30, 50, 60, 90 mins).
   - Professional-defined pricing within platform policy: currency (e.g. KES / USD), floor and ceiling price boundaries, platform commission deduction alignment (Group E), free introductory consultation policy.
   - Profile publication and visibility controls: DRAFT, PUBLISHED, HIDDEN, ARCHIVED. Automatic unpublishing on authorization suspension/revocation.
   - Shareable professional profile links (slugs, vanity URLs, SEO metadata, deep links).
   - Professional Dashboard requirements: overview metrics (profile views, active services, onboarding checklist, verification status banner, quick links to schedule/bookings).
4. Mandatory boundaries:
   - Profile viewing does NOT create a therapist-client relationship.
   - Programme purchase does NOT create a therapist-client relationship.
   - Professional privileges cannot be exercised without active verified authorization.

Write your exhaustive report to:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_profiles_services\analysis.md`
Follow the Handoff Protocol (Observation, Logic Chain, Caveats, Conclusion, Verification Method) in your handoff report and notify me via send_message when complete.
