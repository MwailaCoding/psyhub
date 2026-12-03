## 2026-11-10T16:02:04Z
You are worker_b_m3_profiles_services, representing Agents B05 (Professional Profiles & Discovery) and B06 (Services, Pricing & Publishing).
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m3_profiles_services\
Read the original user request at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read the project scope and feature inventory at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b\PROJECT.md
Read the comprehensive survey analysis at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_profiles_services\analysis.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP (You own and must author ONLY these 3 files):
1. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\03_BE_WS04_Professional_Profiles_Services_Specification.md`
2. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\09_Profile_and_Service_Data_API_Contract.md`
3. `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1\group_b\11_API_Endpoint_Catalogue.md`

REQUIREMENTS FOR YOUR DELIVERABLES:
1. `03_BE_WS04_Professional_Profiles_Services_Specification.md`:
   - Detailed, production-ready engineering specification for BE-WS04.
   - Complete technical coverage of:
     * Professional profile creation and editing (bio, headline, professional title, languages, years of experience, avatar photo via Group A storage abstraction `StorageClassificationEnum.PUBLIC_RESOURCE`, default hourly rate, consultation duration).
     * 3-Factor Public Profile Visibility Conjunction: Profile is public if and only if `ProfessionalAuthorization.authorization_status == 'authorized'` AND `expires_at > NOW()` AND `ProfessionalProfile.is_published == True` AND `COUNT(active_services) >= 1`.
     * Specialties and professional categories mapping: Standardized application-tier clinical specialty enum/taxonomy (`SpecialtyEnum`), avoiding schema changes during Wave 1 while supporting multi-specialty tagging.
     * Discovery and search requirements: Multi-facet search architecture, filtering (specialty, category, language, price range, session modality online/in-person, gender preference, next available slot), deterministic sorting, cursor-based pagination.
     * Professional service catalogue: Service offerings attached to profile (`ProfessionalService`), session types (individual therapy, couples therapy, psychiatric evaluation, consultation, group therapy), standard duration increments (30, 50, 60, 90 mins).
     * Professional-defined pricing within platform policy: Currency support (KES default, ISO 4217), floor and ceiling price boundaries per professional category, pro-bono zero-fee ($0.00) sessions without negative earnings, platform commission deduction alignment (Group E: standard 10%, premium subscription 7%), immutable booking price snapshotting (`Booking.price_snapshot` in Group D).
     * Profile publication and visibility controls: Lifecycle states (`draft`, `published`, `hidden`, `archived`), manual toggles, automated unpublishing on authorization lapse or suspension.
     * Shareable professional profile links: Composite vanity routing `/p/{slug}-{short_uuid}` avoiding schema changes during Wave 1, SEO OpenGraph metadata generation, deep links.
     * Professional Dashboard requirements: Operational dashboard widgets (verification status banner, onboarding checklist, profile completion score, upcoming bookings summary, active services count, earnings summary).
     * Mandatory clinical relationship boundary: Explicit architectural guarantee that viewing a profile or purchasing a course NEVER creates a `ClientProfessionalRelationship`.

2. `09_Profile_and_Service_Data_API_Contract.md`:
   - Comprehensive API and Data Contract specification for Profiles & Services:
     * Complete Pydantic schemas / DTOs for Profile requests, responses, public views, and dashboard summaries.
     * Service catalogue DTOs (create, update, list, public detail).
     * Discovery search query parameters, filter payload, and paginated response envelope.
     * CloudEvents domain event schemas emitted by BE-WS04 (`profile.created`, `profile.updated`, `profile.published`, `profile.unpublished`, `service.created`, `service.updated`, `service.deactivated`).

3. `11_API_Endpoint_Catalogue.md`:
   - Exhaustive, consolidated REST API endpoint catalogue covering all Group B workstreams (BE-WS02, BE-WS03, BE-WS04):
     * Authentication & Session endpoints (`POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `POST /api/v1/auth/verify-email`, `POST /api/v1/auth/password-reset/request`, `POST /api/v1/auth/password-reset/confirm`, `GET /api/v1/auth/sessions`, `DELETE /api/v1/auth/sessions/{id}`).
     * Account & Profile endpoints (`GET /api/v1/users/me/profile`, `PUT /api/v1/users/me/profile`, `POST /api/v1/users/me/roles`).
     * Professional Application & Verification endpoints (`POST /api/v1/professionals/apply`, `GET /api/v1/professionals/applications/me`, `POST /api/v1/professionals/credentials`, `POST /api/v1/professionals/credentials/{id}/documents`, `GET /api/v1/professionals/credentials/{id}/documents/{doc_id}/download`, `POST /api/v1/admin/professionals/applications/{id}/reviews`, `POST /api/v1/admin/professionals/authorizations/{id}/status`).
     * Professional Profile & Discovery endpoints (`GET /api/v1/professionals`, `GET /api/v1/professionals/{identifier}`, `GET /api/v1/professionals/me/profile`, `PUT /api/v1/professionals/me/profile`, `POST /api/v1/professionals/me/publish`, `POST /api/v1/professionals/me/unpublish`).
     * Professional Services Catalogue endpoints (`GET /api/v1/professionals/{id}/services`, `POST /api/v1/professionals/me/services`, `PUT /api/v1/professionals/me/services/{service_id}`, `DELETE /api/v1/professionals/me/services/{service_id}`).
     * For EVERY endpoint: HTTP method, path, required authorization/role, rate-limiting tier, request body schema, response schema, error codes (400, 401, 403, 404, 422, 429).
