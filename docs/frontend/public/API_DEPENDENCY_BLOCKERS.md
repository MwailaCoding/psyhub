# PsychHub Public-Facing Website (`PH-FE-002`) — API Dependency Blockers & DTO Fixes

- **Task**: `PH-FE-002` (Agent 3 — API and Backend Integration Engineer)
- **Date**: `2026-12-03`
- **Policy**: Zero backend code modifications (`backend/**` untouched). All blockers are documented for backend stabilization while the frontend handles live errors honestly.

---

## 1. Active Backend Blockers Affecting `PUB-01`–`PUB-13`

| Blocker ID | Affected Route(s) & Screen(s) | Observed Runtime Behavior | Root Cause / Risk Reference | Frontend Mitigation & Impact |
| :--- | :--- | :--- | :--- | :--- |
| **`BLK-01`** | `/api/v1/public/professionals*`, `/api/v1/programmes*`, `/api/v1/availability/professionals/{id}/services`, `/api/v1/administration/announcements/active` (`PUB-04`–`PUB-07`) | `GET /health/ready` returns `200`, **but** DB-backed public routes return `500 INTERNAL_SERVER_ERROR` with `X-Correlation-ID`. | **`RISK-14`**: Without configured PostgreSQL credentials in `.env`, `backend/app/core/lifespan.py:83-88` silently falls back to `sqlite:///:memory:` without migrated tables/seed data. | `PsychHubApiClient` normalizes `500` envelopes + `correlationId`; hooks surface `ApiClientError` so pages render `<ErrorState>` in live mode. Isolated `isDevMockEnabled()` fixtures (`mocks/public-website.ts`) allow dev/unit UI verification only. |
| **`BLK-02`** | `POST /api/v1/public/contact` (`PUB-10`) | Returns `404 HTTP_404` (`Not Found`). | **`CONFLICT-15`**: Only authenticated `POST /api/v1/support/tickets` exists (`require_active_principal`); no anonymous public contact endpoint is mounted. | `publicService.submitContactEnquiry()` throws real `404 ApiClientError` by default (never fakes submission success in staging/prod). Dev-mock requires explicit `useDevMock: true` AND `isDevMockEnabled()`. |
| **`BLK-03`** | `GET /api/v1/public/faqs` (`PUB-09`) | Returns `404 HTTP_404` (`Not Found`). | **`CONFLICT-15`**: No public FAQ endpoint exists in `backend/app`. | `PUB-09` renders approved v0.1 baseline FAQ content with global client-side search (`CONFLICT-11`); `publicService.listFaqs()` preserves `404` truth by default. |
| **`BLK-04`** | `GET /api/v1/professionals/categories` (`PUB-04`) | Returns `404 HTTP_404` (`Not Found`). | **`RISK-07` / `CONFLICT-15`**: `professional_categories` are seeded in DB only (`run_seeds.py`), with no router endpoint. | `professionalsService.listCategories()` falls back to `SEEDED_CATEGORIES_MIRROR` ONLY when `404` AND `isDevMockEnabled()` is `true`; throws `404` in staging/production so UI degrades gracefully. |
| **`BLK-05`** | `GET /api/v1/administration/privacy-notices/active` (`PUB-11`) | Returns `401 UNAUTHORIZED` (`{"code":"UNAUTHORIZED","message":"Authentication required."}`). | **`CONFLICT-15`**: Route enforces `Depends(require_active_principal)` in `administration/router.py:1524`. | `publicService.getActivePrivacyNotice()` handles `401` cleanly (`requiresAuth: true, available: false, notice: null`) without unhandled crashes; `PUB-11` displays v0.1 baseline privacy notice. |
| **`BLK-06`** | `GET /api/v1/public/professionals` (`PUB-04`) | `category` & `currency` ignored/stubbed; `practice_area`, `location`, `service`, `sort`, `is_featured` missing. | **`RISK-18` / `CONFLICT-16`**: Backend directory query lacks filter/sort parameters and hardcodes `"Mental Health Specialist"` fallback. | `professionalsService` exports `SUPPORTED_PROFESSIONAL_FILTERS`, `IGNORED_PROFESSIONAL_FILTERS`, and `UNSUPPORTED_PROFESSIONAL_FILTERS` so UI never pretends ignored/missing filters work server-side. |
| **`BLK-07`** | `GET /api/v1/programmes` (`PUB-06`) | `category`, `audience`, `age_suitability`, `duration`, `sort`, `is_featured` missing. | **`CONFLICT-16`**: Backend supports only `query`, `pricing_type`, `difficulty_level`, `min_price`, `max_price`, `page`, `limit`. | `programmesService` exports `SUPPORTED_PROGRAMME_FILTERS` and `UNSUPPORTED_PROGRAMME_FILTERS` for honest UI filter scoping. |
| **`BLK-08`** | `GET /api/v1/public/professionals/{slug_or_id}`, `GET /api/v1/programmes/{slug}` (`PUB-05`, `PUB-07`) | DTOs omit `qualifications`, `experience`, `location`, `practice_areas`, `languages`, `cover_url`, `audience`, `age_suitability`, `learning_objectives`, `reviews`. | **`CONFLICT-17`**: Fields do not exist on backend models/schemas (reviews/certificates are intentionally out of Phase 1 scope). | Frontend DTOs include ONLY verified backend fields; UI sections render optional backend attributes conditionally with zero fabricated credentials or reviews. |
| **`BLK-09`** | `GET /api/v1/health` | Returns `404 HTTP_404`. | `backend/app/api/health.py` mounts `/health/live` and `/health/ready` at root (not `/api/v1/health`). | All frontend health probes use `/health/live` and `/health/ready` via `healthService`. |

---

## 2. DTO Schema Fixes Applied (`frontend/types/domain.ts`)

1. **`PublicCreatorSummaryDTO` (`CONFLICT-17` Fix)**:
   - **Before (`PH-FE-001` drift)**: `{ id: string; professional_title: string; headline?: string | null }`
   - **After (verified against `backend/app/modules/marketplace/schemas.py:390-393` & live OpenAPI)**:
     - `profile_id: string` (required UUID)
     - `professional_title?: string | null` (nullable)
     - `headline?: string | null` (nullable)
2. **`PublicProfessionalItemDTO` & `PublicProfessionalDetailDTO`**:
   - Added missing OpenAPI fields `slug?: string | null` and `avatar_url?: string | null`.
   - Added `PublicServiceItemDTO` unifying `professionals.schemas.ProfessionalServiceDTO` and `bookings.schemas.ProfessionalServiceDTO` (`created_at`/`updated_at` optional).
   - Typed `professionalsService.getPublicDetail()` to `ApiResult<PublicProfessionalDetailDTO>` (replacing `Record<string, unknown>`).
3. **Public Programme Detail, Access, Preview, Enrolment & Checkout DTOs**:
   - Added `PublicSyllabusLessonDTO`, `PublicSyllabusModuleDTO`, `PublicProgrammeDetailDTO`, `PublicProgrammeAccessDTO`, `LessonPreviewDTO`, `ProgrammeEnrolmentActionDTO`, `ProgrammeCheckoutRequest`, `ProgrammeCheckoutInitDTO`.
   - Typed `programmesService.getPublicDetail()` to `ApiResult<PublicProgrammeDetailDTO>` (replacing `Record<string, unknown>`).
4. **Administration & Public Website DTOs**:
   - Added `ActiveAnnouncementDTO` (`AnnouncementDTO`), `PrivacyNoticeVersionDTO`, `PublicPrivacyNoticeStatusDTO`, `ContactEnquiryRequest`, `ContactEnquiryResponseDTO`, and `PublicFaqItemDTO`.
