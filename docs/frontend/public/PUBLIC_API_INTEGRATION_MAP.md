# PsychHub Public-Facing Website (`PH-FE-002`) — Public API Integration Map

- **Task**: `PH-FE-002` (Agent 3 — API and Backend Integration Engineer)
- **Date**: `2026-12-03`
- **Live OpenAPI Verified**: `http://127.0.0.1:8000/api/v1/openapi.json` (`OpenAPI 3.1.0`, `PsychHub API`, `210` paths, `369` component schemas)
- **Centralized Client**: `frontend/lib/api/client.ts` (`PsychHubApiClient` / `apiClient` via Next.js `/api/backend/*` proxy in browser and `API_PROXY_TARGET` in SSR)

---

## 1. Endpoint Readiness Classification Legend

| Classification | Meaning |
| :--- | :--- |
| **`READY`** | Route exists in FastAPI, requires no DB migration beyond startup, and returns valid `200` JSON live. |
| **`LIVE_DB_DEPENDENT_500`** | Route is mounted in FastAPI OpenAPI and typed against backend Pydantic schemas, **but** returns `500 INTERNAL_SERVER_ERROR` locally when FastAPI falls back to unmigrated in-memory SQLite (`RISK-14`). Works once PostgreSQL + Alembic head + seeds are configured. |
| **`PARTIAL_FILTER_DRIFT`** | Route exists in OpenAPI, **but** ignores or omits UI-requested filter/sort parameters (`RISK-18`, `CONFLICT-16`). |
| **`AUTH_GATED_401`** | Route exists in FastAPI, **but** enforces `require_active_principal` (`401 UNAUTHORIZED` for anonymous public website visitors). |
| **`MISSING_404`** | Route does not exist in FastAPI routers (`404 HTTP_404`). |

---

## 2. Public Endpoint Readiness & Service Mapping

| Screen(s) | Method & Path | Classification | Live Probe Result (2026-12-03) | Frontend Service Method | Notes & Honest Handling |
| :--- | :--- | :--- | :--- | :--- | :--- |
| System / Diagnostics | `GET /health/live` | **`READY`** | `200 {"status":"alive"}` | `healthService.getLive()` | Echoes `X-Correlation-ID`. Note: `GET /api/v1/health` returns `404`. |
| System / Diagnostics | `GET /health/ready` | **`READY`** | `200 {"status":"ready","checks":{"database":"ok"}}` | `healthService.getReady()` | Returns `200` even under SQLite fallback (`RISK-14`). |
| OpenAPI Schema | `GET /api/v1/openapi.json` | **`READY`** | `200` (`210` paths, `369` schemas) | `apiClient.get("/api/v1/openapi.json")` | Live source of truth for DTOs (non-production). |
| `PUB-04` | `GET /api/v1/public/professionals` | **`LIVE_DB_DEPENDENT_500`** + **`PARTIAL_FILTER_DRIFT`** | `500 INTERNAL_SERVER_ERROR` | `professionalsService.listPublic()` / `usePublicProfessionals()` | Accepts `query`, `min_price`, `max_price`, `page`, `limit`. `category` & `currency` marked `IGNORED_PROFESSIONAL_FILTERS`; `practice_area`, `location`, `service`, `sort` marked `UNSUPPORTED_PROFESSIONAL_FILTERS`. |
| `PUB-05` | `GET /api/v1/public/professionals/{slug_or_id}` | **`LIVE_DB_DEPENDENT_500`** | `500 INTERNAL_SERVER_ERROR` | `professionalsService.getPublicDetail()` / `usePublicProfessionalDetail()` | Accepts vanity `slug` or UUID `profile_id`. Returns `PublicProfessionalDetailDTO` (including `services[]`). |
| `PUB-05` | `GET /api/v1/availability/professionals/{id}/services` | **`LIVE_DB_DEPENDENT_500`** | `500 INTERNAL_SERVER_ERROR` | `professionalsService.listServices()` | Public `StandardResponse[List[PublicServiceItemDTO]]`. |
| `PUB-04` | `GET /api/v1/professionals/categories` | **`MISSING_404`** | `404 HTTP_404` | `professionalsService.listCategories()` / `useProfessionalCategories()` | Never faked in staging/prod; falls back to `mockGetProfessionalCategories()` (`source: "dev-mock"`) ONLY on `404` when `isDevMockEnabled()` is `true`. |
| `PUB-06` | `GET /api/v1/programmes` | **`LIVE_DB_DEPENDENT_500`** + **`PARTIAL_FILTER_DRIFT`** | `500 INTERNAL_SERVER_ERROR` | `programmesService.listPublic()` / `usePublicProgrammes()` | Supports `query`, `pricing_type`, `difficulty_level`, `min_price`, `max_price`, `page`, `limit`. `category`, `audience`, `age_suitability`, `duration`, `sort` marked `UNSUPPORTED_PROGRAMME_FILTERS`. |
| `PUB-07` | `GET /api/v1/programmes/{slug}` | **`LIVE_DB_DEPENDENT_500`** | `500 INTERNAL_SERVER_ERROR` | `programmesService.getPublicDetail()` / `usePublicProgrammeDetail()` | Returns `PublicProgrammeDetailDTO` with `creator.profile_id` and `modules[]` (non-preview content masked). |
| `PUB-07` | `GET /api/v1/programmes/{slug}/access` | **`LIVE_DB_DEPENDENT_500`** | `500 INTERNAL_SERVER_ERROR` | `programmesService.getAccessStatus()` | Uses `get_optional_principal`; returns `PublicProgrammeAccessDTO` (`has_access`, `is_entitled`, `reason`). |
| `PUB-07` | `GET /api/v1/programmes/{slug}/lessons/{lesson_slug}/preview` | **`LIVE_DB_DEPENDENT_500`** | `500 INTERNAL_SERVER_ERROR` | `programmesService.getLessonPreview()` | Serves `LessonPreviewDTO` only when `is_preview === true`; non-preview returns `403`. |
| `PUB-07` (auth action) | `POST /api/v1/programmes/{slug}/enroll` | **`AUTH_GATED_401`** | `401 UNAUTHORIZED` | `programmesService.enrollFree()` | Requires `require_active_principal` session cookie; anonymous users redirect to `/login?next=/programmes/<slug>&action=enrol`. |
| `PUB-07` (auth action) | `POST /api/v1/programmes/{slug}/checkout` | **`AUTH_GATED_401`** | `401 UNAUTHORIZED` | `programmesService.createCheckout()` | Requires `require_active_principal` session cookie; creates `pending_payment` enrolment + `FinancialObligation` without granting access. |
| Global / Banners | `GET /api/v1/administration/announcements/active?cohort=all` | **`LIVE_DB_DEPENDENT_500`** | `500 INTERNAL_SERVER_ERROR` | `publicService.listAnnouncements()` | Publicly callable for `cohort=all\|professionals\|clients` (never call `cohort=staff` from public UI). |
| `PUB-11` | `GET /api/v1/administration/privacy-notices/active` | **`AUTH_GATED_401`** | `401 UNAUTHORIZED` | `publicService.getActivePrivacyNotice()` | Catches `401` cleanly (`requiresAuth: true, available: false, notice: null`) without throwing unhandled crashes; `PUB-11` renders v0.1 baseline notice. |
| `PUB-09` | `GET /api/v1/public/faqs` | **`MISSING_404`** | `404 HTTP_404` | `publicService.listFaqs()` | Throws real `404 ApiClientError` by default; `PUB-09` renders v0.1 baseline FAQs with global client-side search across all categories (`CONFLICT-11`). Dev-mock requires explicit `useDevMock: true` AND `isDevMockEnabled()`. |
| `PUB-10` | `POST /api/v1/public/contact` | **`MISSING_404`** | `404 HTTP_404` | `publicService.submitContactEnquiry()` | Throws real `404 ApiClientError` by default (never fakes success in live/staging/prod). Dev-mock requires explicit `useDevMock: true` AND `isDevMockEnabled()`. |

---

## 3. Verified Filter Capability Matrix (`CONFLICT-16`)

Frontend UI components MUST read capability constants exported from `frontend/services/` instead of hardcoding assumptions:

1. **Professionals Directory (`PROFESSIONAL_FILTER_CAPABILITIES`)**:
   - **Supported by backend**: `query`, `min_price`, `max_price`, `page`, `limit`
   - **Accepted in OpenAPI but backend-ignored / stubbed (`RISK-18`)**: `category`, `currency`
   - **Unsupported by backend schema**: `practice_area`, `location`, `service`, `sort`
2. **Programmes Catalogue (`PROGRAMME_FILTER_CAPABILITIES`)**:
   - **Supported by backend**: `query`, `pricing_type`, `difficulty_level`, `min_price`, `max_price`, `page`, `limit`
   - **Unsupported by backend schema**: `category`, `audience`, `age_suitability`, `duration`, `sort`

---

## 4. Strict Development-Only Mock Guard (`frontend/services/mocks/`)

`isDevMockEnabled()` in `frontend/services/mocks/guard.ts` returns `true` **ONLY** when ALL of the following hold:
1. `NODE_ENV !== "production"`
2. `NEXT_PUBLIC_APP_ENV !== "staging"`
3. `NEXT_PUBLIC_APP_ENV !== "production"`
4. `NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS === "true"`

Isolated populated UI verification fixtures live in `frontend/services/mocks/public-website.ts` (all guarded via `assertDevMockAllowed()` and tagged `source: "dev-mock"`). Hooks (`usePublicProfessionals`, `usePublicProgrammes`, `usePublicProfessionalDetail`, `usePublicProgrammeDetail`) default to `useDevMockOnServerError = false`, propagating real `ApiClientError` (`500`/`404`/`401`) states with `correlationId` in live/staging/production.
