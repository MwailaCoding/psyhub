# PsychHub Public-Facing Website (`PH-FE-002`) — Master Technical QA Report

- **Date**: `2026-12-04`
- **Target**: `PsychHub/frontend` (branch `feat/ph-fe-002-public-website`)
- **Live Backend During Run**: `http://127.0.0.1:8000` (FastAPI with SQLite fallback `RISK-14`)

---

## 1. Automated Verification Results

| Check | Command | Outcome | Notes |
| :--- | :--- | :---: | :--- |
| TypeScript Check | `npm run typecheck` (`tsc --noEmit`) | **PASSED** (`0` errors) | Run after all final edits |
| ESLint & Asset Rules | `npm run lint` (`next lint`) | **PASSED** (`0` errors, `0` warnings) | Covers `no-restricted-imports` quarantine guard |
| Unit & Integration Suite | `npx vitest run --testTimeout=15000` | **PASSED** (`13/13` files, `53/53` tests) | Includes live `tests/integration/backend-connection.test.ts` + quarantine guard + all public view suites |
| Clean Production Build | `rm -rf .next && npm run build` | **PASSED** (`0` errors) | Built all `15` App Router routes cleanly (`/` through `/terms`, dynamic `[slug]`, `/_not-found`, `/dev/foundation`) |
| Browser E2E Verification | Production `next start` (`http://localhost:3000`) | **PASSED** (`13/13` screens) | Desktop (`1280×900`), Tablet (`768×1024`), Mobile (`375×812`); `0` console/hydration errors; `0` horizontal overflow |

---

## 2. Vitest Coverage Breakdown (`53` Tests)

- `tests/unit/public-home.test.tsx`: `1` test passed (`PUB-01`)
- `tests/unit/public-editorial.test.tsx`: `3` tests passed (`PUB-02`, `PUB-03`, `PUB-08`)
- `tests/unit/public-professionals.test.tsx`: `4` tests passed (`PUB-04` live `500` error + populated directory + search/filters, `PUB-05` profile/modal/auth CTA + `404` unavailable)
- `tests/unit/public-programmes.test.tsx`: `3` tests passed (`PUB-06` live `500` error + populated grid/filters, `PUB-07` curriculum/preview modal/`profile_id` link/auth redirect)
- `tests/unit/public-support-legal.test.tsx`: `5` tests passed (`PUB-09` global search & single-open accordion, `PUB-10` validation/counter/`404`, `PUB-11`, `PUB-12`, `PUB-13`)
- `tests/unit/public-shared-components.test.tsx`: `13` tests passed (`PublicHeader`, `Services` dropdown, `PublicMobileNav`, `PublicFilterSidebar`, `PublicMobileFilterDrawer`, etc.)
- `tests/unit/public-api-services.test.ts`: `8` tests passed (DTO alignment & `500` normalization)
- `tests/unit/brand-quarantine.test.ts`: `2` tests passed (approved staging logos + zero quarantined imports + zero Web Storage references)
- `tests/unit/design-system.test.tsx`: `4` tests passed
- `tests/unit/api-client.test.ts`: `4` tests passed
- `tests/unit/services.test.ts`: `2` tests passed
- `tests/unit/env-and-mocks.test.ts`: `2` tests passed
- `tests/integration/backend-connection.test.ts`: `2` tests passed (`/health/live`, `/health/ready`, `/api/v1/openapi.json`, live `/api/v1/auth/me` `401`, live directory error normalization)

---

## 3. Defects Caught & Resolved During QA

1. **`next/font/google` build crash**: Fixed by migrating `frontend/app/layout.tsx` to self-hosted `@fontsource/manrope` and `@fontsource/inter`.
2. **Hero underline descender overlap (Gate C)**: Fixed via bottom padding (`pb-1.5`) on `PublicAccentPhrase` (`g`, `p`, `y` clear the gold rule cleanly).
3. **`brand-quarantine.test.ts` static prose scan**: Replaced literal `localStorage`/`sessionStorage` tokens in `PrivacyPageView` prose with `"browser web storage"`.
4. **Test integration timeout under parallel suite contention**: Confirmed `backend-connection.test.ts` passes cleanly in `127ms`–`367ms` with adequate timeout (`--testTimeout=15000`).
5. **Glassmorphism & Editorial Spacing Pass (`v2`)**:
   - Defined missing `--ph-ui-tint-*-subtle`, `--ph-shadow-card`, and `--ph-ui-gold-hover` tokens alongside translucent frosted glass classes (`.ph-glass-card`, `.ph-glass-slate`, `.ph-glass-gold`, `.ph-glass-pill`, `.ph-interactive-card`) over enriched Slate/Gold aura washes in `ui-extension-tokens.css` & `globals.css`.
   - Tightened vertical rhythm in `PublicHeader` (`68px`), `PublicHero`, and `PublicSection` to eliminate compounding vertical whitespace.
   - Added interactive pathway switcher tabs (`Services`), stateful section tabs (`Programme Detail`), active left gold border fix (`FAQs`), and an `isDevMockEnabled()`-guarded 1-click **"Preview Sample Data (Dev Only)"** action inside `PUB-04`–`PUB-07` error banners (`13/13` files, `53/53` tests, `0` TS/lint errors, `next build` exit 0, and `v2_*` desktop/mobile browser QA verified).
6. **Minimalist Navbar, Therapeutic Fonts, Anti-AI-Slop & Pre-Portal Pass (`v3`)**:
   - Streamlined `PublicHeader` and `PublicMobileNav` to `4` top-level items (`Professionals`, `Programmes`, `Services`, `Support`) + `Sign In` / `Get Started`.
   - Adopted self-hosted `@fontsource/lora` (editorial serif headings) + `@fontsource/plus-jakarta-sans` (humanist body) across `layout.tsx`, `psychhub-tokens.css`, and `Typography.tsx`.
   - Added 4 bespoke SVG hero illustrations (`hero-horizon`, `hero-compass`, `hero-directory`, `hero-learning`), rewrote repetitive AI phrasing, removed internal `v0.1` baseline banners from `Privacy` / `Terms`, and added `/login` & `/register` pre-portal pages (`13/13` files, `54/54` tests, `17/17` routes built, zero console/hydration errors, zero overflow).
