# PsychHub Frontend Architecture (`PH-FE-001`)

- **Task ID**: `PH-FE-001` — PsychHub Frontend Foundation & Brand Implementation
- **Location**: `PsychHub/frontend/` (integrated inside the existing PsychHub monorepo; no separate repository created and no backend/database directories altered)
- **Framework Stack**: Next.js `15.3.2` (App Router, Turbopack), React `19`, TypeScript `5` (`strict: true`), Tailwind CSS `v4` (`@tailwindcss/postcss`), ESLint `9` (`eslint-config-next`), Vitest `5.1.2` + React Testing Library.
- **Status**: **Foundation Complete — Pending Lead Architect Approval Gate before `PH-FE-002` (Public Website)**

---

## 1. Repository & Directory Structure

```text
PsychHub/
├── frontend/
│   ├── app/
│   │   ├── globals.css                 # Tailwind v4 @theme bindings + psychhub-tokens.css + ui-extension-tokens.css
│   │   ├── layout.tsx                  # RootLayout: build-time self-hosted Manrope & Inter fonts + SessionProvider
│   │   └── page.tsx                    # PH-FE-001 Internal Foundation & Design System Workbench (NOT public website)
│   ├── components/
│   │   ├── brand/                      # BrandLogo (enforces staging-only horizontal logos, polarity, >=240px, 3.034:1)
│   │   ├── layout/                     # Container, Stack, Grid responsive layout primitives
│   │   ├── ui/                         # 20 reusable WCAG 2.2 AA design system primitives + index.ts barrel
│   │   └── index.ts
│   ├── features/
│   │   ├── auth/                       # SessionProvider (cookie-only auth context; zero Web Storage)
│   │   └── foundation/                 # BrandShowcase, ComponentShowcase, BackendConnectionPanel
│   ├── hooks/                          # useCorrelationId, useMediaQuery, useSession
│   ├── lib/
│   │   ├── api/                        # PsychHubApiClient, errors.ts, parser.ts
│   │   ├── brand/                      # APPROVED_STAGING_LOGOS registry + surface pairing resolver
│   │   ├── utils/                      # cn(), generateCorrelationId()
│   │   └── env.ts                      # Typed runtime environment config (SSR/client parity)
│   ├── public/
│   │   └── brand/
│   │       ├── logos/                  # ONLY the 6 staging-approved horizontal PNGs (SHA-256 verified)
│   │       └── tokens/                 # design-tokens.json, official-palette.json
│   ├── services/
│   │   ├── mocks/                      # Dev-only mock guard + adapters for unimplemented backend endpoints
│   │   ├── auth.service.ts
│   │   ├── bookings.service.ts
│   │   ├── health.service.ts
│   │   ├── notifications.service.ts
│   │   ├── professionals.service.ts
│   │   └── programmes.service.ts
│   ├── styles/
│   │   ├── psychhub-tokens.css         # Verbatim PH-IMPL-001 CSS tokens
│   │   └── ui-extension-tokens.css     # Functional UI extension tokens (--ph-ui-*, pending BRAND-DEC-06)
│   ├── tests/
│   │   ├── setup.ts
│   │   ├── unit/                       # api-client, brand-quarantine, design-system, env-and-mocks, services
│   │   └── integration/                # backend-connection (live FastAPI probes & error normalization)
│   ├── types/                          # api.ts, auth.ts, domain.ts (aligned to live /api/v1/openapi.json)
│   ├── .env.example
│   ├── .env.local
│   ├── eslint.config.mjs               # Includes no-restricted-imports quarantine rules
│   ├── next.config.ts                  # images.unoptimized=true + /api/backend/:path* BFF rewrite
│   ├── tsconfig.json                   # strict=true + clean @/* path aliases
│   └── vitest.config.mts
└── docs/frontend/                      # PH-FE-001 deliverables
```

---

## 2. Import Aliases & Module Boundaries

`frontend/tsconfig.json` defines `baseUrl: "."` with explicit path mappings:
- `@/*` -> `./*`
- `@/app/*`, `@/components/*`, `@/features/*`, `@/hooks/*`, `@/lib/*`, `@/services/*`, `@/types/*`, `@/styles/*`, `@/tests/*`

`vitest.config.mts` mirrors `@` -> `.` so unit and integration tests resolve aliases identically to Next.js.

**Layer Dependency Direction**:
1. `types/` and `styles/` have zero internal runtime dependencies.
2. `lib/` depends only on `types/`.
3. `services/` depends on `lib/` and `types/` (never on React/components).
4. `components/` depends on `lib/utils/`, `lib/brand/`, and `styles/`.
5. `hooks/` and `features/` compose `components/`, `services/`, and `types/`.
6. `app/` mounts route layouts and feature compositions without embedding raw `fetch` calls.

---

## 3. Environment Configuration & Runtime Modes

Implemented in `frontend/lib/env.ts` (`getEnvConfig`, `env`):

| Variable | Default | Purpose | Production Guard |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `/api/backend` | Base URL for `PsychHubApiClient` (same-origin Next.js rewrite or explicit origin) | Normalized (trailing slashes stripped) |
| `NEXT_PUBLIC_APP_ENV` | `development` | `development` \| `test` \| `staging` \| `production` | Clamped to known values |
| `NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS` | `false` (`true` in `.env.local`) | Enables dev-only mock adapters for unmounted endpoints | Forced `false` when `NODE_ENV=production` or `APP_ENV` is `staging`/`production` |
| `NEXT_PUBLIC_API_TIMEOUT_MS` | `15000` | Request abort timeout in ms (`1000`–`120000`) | Clamped to safe bounds |
| `API_PROXY_TARGET` | `http://127.0.0.1:8000` | Server-side Next.js rewrite destination for `/api/backend/:path*` | Used server-side only |

`getEnvConfig()` accesses `process.env.NEXT_PUBLIC_*` statically in its default branch so Next.js Turbopack/Webpack inlines identical values into both SSR and browser bundles, preventing hydration drift.

---

## 4. Brand Governance & Quarantine Enforcement

Per `PH-IMPL-001` (`docs/brand/BRAND_DECISION_REGISTER.md` and `public/brand/logos/STAGING_APPROVAL.md`):
- Only the **6 staging-approved horizontal PNG logos** were copied into `frontend/public/brand/logos/`, with SHA-256 checksums verified byte-for-byte against the source archive.
- `frontend/public/brand/` contains **no** `non-authoritative/`, `icons/`, or `favicons/` directories.
- `frontend/eslint.config.mjs` enforces `no-restricted-imports` rejecting `*non-authoritative*`, `*crop-defect*`, `*-trace.svg`, `*upscaled*`, `*brand/icons*`, and `*brand/favicons*`.
- `frontend/tests/unit/brand-quarantine.test.ts` scans all application source files for quarantined asset references and Web Storage (`localStorage`/`sessionStorage`) calls.

---

## 5. Acceptance Gate Boundary

Per `PH-FE-001` Section 8, `frontend/app/page.tsx` renders an internal **Foundation & Design System Workbench** (`FoundationWorkbenchPage`) exclusively for verifying tokens, brand assets, UI primitives, and live backend connectivity. None of the 13 public website screens (`PUB-01`–`PUB-13`) or portal screens have been started.
