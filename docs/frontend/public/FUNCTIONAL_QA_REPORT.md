# PsychHub Public-Facing Website (`PH-FE-002`) — Functional & Integration QA Report

- **Date**: `2026-12-04`
- **Target**: Production `next start` (`http://localhost:3000`) + Live FastAPI (`http://127.0.0.1:8000`)

---

## 1. Interactive Control Verification (`browser` + Vitest)

| Screen / Component | Interactive Behavior Verified | Outcome |
| :--- | :--- | :---: |
| **Global Header (`PublicHeader`)** | Active soft-gold underline updates across routes (`How It Works`, `FAQs`, etc.); `Services` dropdown toggles cleanly; mobile hamburger drawer opens/closes at `375px` & `768px` | **PASS** |
| **`PUB-01` Homepage** | Primary CTAs link to `/professionals`, `/programmes`, `/how-it-works`, `/faqs`, `/register?intent=professional`; FAQ preview items expand & collapse interactively | **PASS** |
| **`PUB-02` / `PUB-03` / `PUB-08`** | Pillar/anchor links (`#professional-support`, `#learning-growth`), service cross-links, and concise age eligibility link (`/faqs`) resolve cleanly | **PASS** |
| **`PUB-04` Directory** | Live backend `500 INTERNAL_SERVER_ERROR` displays honest `ErrorState` with Correlation ID (`ec6d7554-0c3d-416e-85ba-20037d10c687`) & `"Try Again"`; Vitest confirms populated card rendering, keyword search submission, & honest disabled notes on unsupported filters | **PASS** |
| **`PUB-05` Profile** | Live `500` error / `404` unavailable states handled without exceptions; Vitest confirms `Details` `<Modal>`, `"Share Profile"`, and unauthenticated `"Choose This Service"` -> `/login?next=...&serviceId=...` | **PASS** |
| **`PUB-06` Programmes** | Live `500` error displays explicit `ErrorState` with Correlation ID (`b94fdd94-a430-4dd5-85ec-d190ab7e5ce1`) & retry; Vitest confirms 3-col grid, search, supported pricing/difficulty filters, and honest unsupported filter notes | **PASS** |
| **`PUB-07` Programme Detail** | Live `500` handled gracefully; Vitest confirms module accordion, `is_preview === true` lesson preview modal, `creator.profile_id` link, and auth redirect on unauthenticated Enrol | **PASS** |
| **`PUB-09` FAQs** | Searching `"adolescents"` searches across all 6 categories simultaneously; single-open accordion verified (`aria-expanded` switches `["true","false"]` -> `["false","true"]`) | **PASS** |
| **`PUB-10` Contact** | Client validation catches empty required fields; message counter increments live (`35 / 1,000`); live submit against `POST /api/backend/api/v1/public/contact -> 404` preserves input values and renders honest unavailable alert with Correlation ID (`abec9786-39df-4dd4-a729-cb9c4393e28f`) | **PASS** |
| **`PUB-11` Privacy Notice** | Calls `/api/v1/administration/privacy-notices/active`; renders 10 anchored sections + TOC cleanly on `401`, zero PDF download buttons | **PASS** |
| **`PUB-12` Terms & Policies** | Sticky 16-section TOC (`<select>` on mobile/tablet) + zero PDF download buttons | **PASS** |
| **`PUB-13` 404 Recovery** | Unknown route returns HTTP `404` with signpost artwork, `"Return Home"`, `"Contact PsychHub"`, and canonical header/footer | **PASS** |

---

## 2. Observed Expected Network Diagnostics vs. App Errors

- **Unhandled JS Exceptions / React Hydration Mismatches**: **0** across all 13 routes.
- **Expected Backend HTTP Statuses Handled Gracefully**:
  - Live `500` on DB-dependent marketplace/directory routes (`/api/backend/api/v1/public/professionals*`, `/api/backend/api/v1/programmes*`) due to local SQLite fallback (`RISK-14`).
  - Live `404` on `/api/backend/api/v1/public/contact` (`CONFLICT-15`).
  - Background Next.js link prefetch `404` on `/login` and `/register` (deferred to `PH-FE-003` Auth/Portal phase).
