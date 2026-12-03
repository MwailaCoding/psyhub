# BRIEFING — 2026-11-10T16:03:00Z

## Mission
Author three authoritative Wave 1 Group B specification and contract documents:
1. `docs/specifications/wave1/group_b/03_BE_WS04_Professional_Profiles_Services_Specification.md`
2. `docs/specifications/wave1/group_b/09_Profile_and_Service_Data_API_Contract.md`
3. `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md`

## 🔒 My Identity
- Archetype: implementer, qa, specialist
- Roles: implementer, qa, specialist
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m3_profiles_services\
- Original parent: 045cecde-0ec8-4044-8388-997141a4977e
- Milestone: M3 (Professional Profiles & Services Specifications and Group B Complete API Catalogue)

## 🔒 Key Constraints
- Exclusive write ownership limited strictly to the 3 target files:
  * `docs/specifications/wave1/group_b/03_BE_WS04_Professional_Profiles_Services_Specification.md`
  * `docs/specifications/wave1/group_b/09_Profile_and_Service_Data_API_Contract.md`
  * `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md`
- Integrity mandate: No cheating, no fake/dummy implementations or fabrications.
- Mandatory clinical relationship boundary: viewing a profile or purchasing a course NEVER creates a `ClientProfessionalRelationship`.
- Do not grant professional privileges merely because an account exists.
- Do not assume under-13 registration eligibility; no guardian accounts.
- Do not duplicate Phase 5 database models or modify repository code during Wave 1 specification authoring.
- Align strictly with Group A (storage abstraction `PUBLIC_RESOURCE`), Group D (booking snapshotting `price_snapshot`), and Group E (commission 10% standard, 7% premium).

## Current Parent
- Conversation ID: 045cecde-0ec8-4044-8388-997141a4977e
- Updated: 2026-11-10T16:03:00Z

## Task Summary
- **What to build**: Production-grade engineering specification for BE-WS04 (Profiles, Services, Discovery, Pricing, Dashboards), complete Pydantic/CloudEvents Data & API contract for Profiles & Services, and the unified REST API Endpoint Catalogue for the entire Group B domain (Auth, Accounts, Verifications, Profiles, Services).
- **Success criteria**: Comprehensive, unambiguous, production-ready specifications meeting all architectural invariants, covering every endpoint and contract schema specified in the dispatch.
- **Interface contracts**: `docs/specifications/wave1/group_b/`
- **Code layout**: Existing codebase models in `src/`

## Change Tracker
- **Files modified**: None yet
- **Build status**: N/A (specification documents)
- **Pending issues**: None

## Quality Status
- **Build/test result**: In-progress
- **Lint status**: Clean
- **Tests added/modified**: N/A

## Loaded Skills
- None

## Key Decisions Made
- Will follow standard professional profile visibility conjunction: `ProfessionalAuthorization.authorization_status == 'authorized'` AND `expires_at > NOW()` AND `ProfessionalProfile.is_published == True` AND `COUNT(active_services) >= 1`.
- Will define vanity routing composite format `/p/{slug}-{short_uuid}` avoiding DB schema changes in Wave 1.
- Will align commission deduction: 10% standard, 7% premium tier.

## Artifact Index
- `.agents/teamwork/worker_b_m3_profiles_services/DISPATCH.md` — Dispatch instructions
- `.agents/teamwork/worker_b_m3_profiles_services/progress.md` — Execution progress tracking
- `docs/specifications/wave1/group_b/03_BE_WS04_Professional_Profiles_Services_Specification.md` — BE-WS04 Specification
- `docs/specifications/wave1/group_b/09_Profile_and_Service_Data_API_Contract.md` — Profiles & Services Data Contract
- `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md` — Group B Consolidated API Catalogue
