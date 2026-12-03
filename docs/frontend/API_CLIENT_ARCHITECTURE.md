# PsychHub Frontend API Client Architecture (`PH-FE-001`)

- **Task ID**: `PH-FE-001`
- **Backend Audit Reference**: `docs/architecture/BACKEND_AUDIT.md`, `docs/architecture/INTEGRATION_RISKS.md`, `docs/api/API_ENDPOINT_INVENTORY.md`
- **Live OpenAPI Verified**: `http://127.0.0.1:8000/api/v1/openapi.json` (`PsychHub API v1.0.0`, `208` paths, `241` visible operations, `366` component schemas)

---

## 1. Live Backend Inspection Findings

Probing the local FastAPI instance (`backend/app/main.py`) during `PH-FE-001` confirmed the following runtime facts:
1. **Health Endpoints**:
   - `GET /health/live` -> `200 {"status":"alive"}`
   - `GET /health/ready` -> `200 {"status":"ready","checks":{"database":"ok"}}`
   - Both echo `X-Correlation-ID` and `X-Request-ID` headers (`access-control-expose-headers: X-Correlation-ID, X-Request-ID`).
2. **Authentication & Security Schemes**:
   - OpenAPI declares `BearerAuth` and `CookieAuth` (`psychhub_session`).
   - Unauthenticated `GET /api/v1/auth/me` returns `401 {"code":"UNAUTHORIZED","message":"Authentication required."}`.
   - `POST /api/v1/auth/refresh` does not exist; session lifetime is sliding 24h idle / 7d absolute via `psychhub_session` HttpOnly cookie.
3. **Parallel Stabilization Behavior Observed**:
   - Without a configured root `.env` matching local PostgreSQL credentials, `backend/app/core/lifespan.py` falls back to in-memory SQLite (`RISK-14`). Consequently, `/health/ready` returns `200` while database-backed routes such as `GET /api/v1/public/professionals` and `GET /api/v1/programmes` return `500 INTERNAL_SERVER_ERROR` (`{"meta": {...}, "error_code": "INTERNAL_SERVER_ERROR", "message": "An unexpected internal server error occurred."}`).
   - Furthermore, FastAPI's `500` responses lacked `Access-Control-Allow-Origin` when called cross-origin from `http://localhost:3000` to `http://localhost:8000`.
   - **Frontend Mitigation**: Routing browser API calls through the same-origin Next.js rewrite (`/api/backend/*` -> `API_PROXY_TARGET=http://127.0.0.1:8000`) preserves `Set-Cookie`, `X-Correlation-ID`, and full `500`/`422`/`401` JSON error envelopes without cross-origin CORS blocks. Direct backend URLs remain supported via `NEXT_PUBLIC_API_BASE_URL` for SSR, tests, and standalone deployments.

---

## 2. Centralized Typed API Client (`frontend/lib/api/`)

### 2.1 Transport & Session Guarantees (`client.ts`)
- **Credentials**: Every `fetch` call unconditionally sets `credentials: "include"` so `psychhub_session` HttpOnly cookies are sent and received automatically.
- **Zero Web Storage**: Neither `PsychHubApiClient` nor `AuthService`/`SessionProvider` reads or writes tokens in `localStorage` or `sessionStorage`.
- **Correlation IDs**: Every outbound request attaches UUIDv4 `X-Correlation-ID` and `X-Request-ID` headers (via `generateCorrelationId()`). Inbound response headers or `meta.correlation_id` are surfaced on every `ApiResult<T>`, `PaginatedApiResult<T>`, and `ApiClientError`.
- **Timeouts & Cancellation**: Enforces `AbortController` timeout (`env.apiTimeoutMs`, default `15000ms`) and chains optional caller `AbortSignal`s.
- **SSR + Browser Compatibility**: Relative proxy paths (`/api/backend`) automatically resolve against `API_PROXY_TARGET` when executed in Node.js Server Components/SSR.

### 2.2 Standardized Response Parsing (`parser.ts`)
FastAPI modules mix `StandardResponse[T]` / `PaginatedResponse[T]` (`engagements`, `bookings`, `payments`, `finance`, `communication`, `administration`) with raw DTOs/lists (`identity`, `professionals`, `marketplace`, `/health/*`) and `204 No Content` deletes (`BACKEND_AUDIT.md` §2.2, `RISK-09`).
- `parseSingleResponse<T>()` detects `StandardResponse<T>` (`meta` + `data`) and unwraps `data`, or passes raw DTOs/204 `undefined` into a uniform `ApiResult<T>` (`{ data, status, correlationId, meta, source }`).
- `parsePaginatedResponse<T>()` normalizes `PaginatedResponse<T>` (`meta` + `pagination` + `items`) into `PaginatedApiResult<T>`.

### 2.3 Standardized Error Normalization (`errors.ts`)
`normalizeBackendError()` translates all 3 observed FastAPI error payload shapes into `ApiClientError`:
1. **Canonical RFC 7807 `ErrorResponse`** (`RequestValidationError` 422, string `HTTPException`, `500` middleware): `{ meta, error_code, message, details, code? }`.
2. **`PsychHubAPIException` / `DomainException`**: `{ code, error_code, message, details? }` (no `meta` wrapper).
3. **Dict-detail `HTTPException`** (auth guards like `/api/v1/auth/me` `401`): `{ code, message }`.
4. **Network / Timeout / Abort**: Normalized into `ApiClientError` with `status: 0`, `isNetworkError`, `isTimeoutError`, and the outbound `correlationId`.

`PsychHubApiClient` also invokes an optional `onUnauthorized(error)` hook on HTTP `401` responses.

---

## 3. Service Boundaries & Development-Only Mock Adapters

All domain API calls live inside `frontend/services/` rather than UI components:

| Service | File | Backend Prefix | Notes |
| --- | --- | --- | --- |
| `HealthService` | `services/health.service.ts` | `/health/live`, `/health/ready` | Live liveness & readiness telemetry |
| `AuthService` | `services/auth.service.ts` | `/api/v1/auth/*` | Cookie-only session auth (`register`, `verifyEmail`, `login`, `logout`, `revokeAllSessions`, `forgotPassword`, `resetPassword`, `getMe`); omits absent `/auth/refresh` |
| `ProfessionalsService` | `services/professionals.service.ts` | `/api/v1/public/professionals*` | Uses dev-only mock fallback for missing `GET /api/v1/professionals/categories` on `404` |
| `ProgrammesService` | `services/programmes.service.ts` | `/api/v1/programmes*` | Public catalogue & detail |
| `BookingsService` | `services/bookings.service.ts` | `/api/v1/availability/*`, `/api/v1/bookings*` | Availability slots & booking listings |
| `NotificationsService` | `services/notifications.service.ts` | `/api/v1/communication/notifications*` | Inbox, unread count, dev mock fallback for missing `GET /preferences` |

**Development-Only Mock Guard (`services/mocks/guard.ts` & `unavailable-endpoints.ts`)**:
- `isDevMockEnabled()` returns `true` **only** when `NODE_ENV !== "production"`, `NEXT_PUBLIC_APP_ENV !== "staging"`, and `NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS === "true"`.
- `assertDevMockAllowed()` throws an error if invoked in staging or production.
- Mock responses carry `source: "dev-mock"` so callers and UI badges distinguish simulated endpoints from live backend data.
