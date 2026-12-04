# PsychHub Public-Facing Website (`PH-FE-002`) — Implementation Report

- **Phase**: `PH-FE-002` — Public-Facing Website Implementation
- **Branch**: `feat/ph-fe-002-public-website` (`main` untouched)
- **Date**: `2026-12-04`
- **Status**: All 13 canonical public website screens (`PUB-01` through `PUB-13`) implemented, unit/integration tested, built for production, and browser-verified across Desktop (`1280×900`), Tablet (`768×1024`), and Mobile (`375×812`).

---

## 1. Architecture & Route Summary

The public website runs inside an isolated Next.js App Router route group `frontend/app/(public)/` paired with the global `frontend/app/not-found.tsx`, leaving the previous `PH-FE-001` workbench cleanly relocated at `/dev/foundation` (`CONFLICT-18`) and keeping future `/client/*`, `/professional/*`, `/admin/*`, and `(auth)/*` shells decoupled.

| Screen ID | Route | Implementation View | Status |
| :--- | :--- | :--- | :---: |
| `PUB-01` | `/` | `features/public/home/HomePageView.tsx` | `VERIFIED` |
| `PUB-02` | `/about` | `features/public/about/AboutPageView.tsx` | `VERIFIED` |
| `PUB-03` | `/services` | `features/public/services/ServicesPageView.tsx` | `VERIFIED` |
| `PUB-04` | `/professionals` | `features/public/professionals/ProfessionalsDirectoryView.tsx` | `VERIFIED` |
| `PUB-05` | `/professionals/[slug]` | `features/public/professional-profile/ProfessionalProfileView.tsx` | `VERIFIED` |
| `PUB-06` | `/programmes` | `features/public/programmes/ProgrammesCatalogView.tsx` | `VERIFIED` |
| `PUB-07` | `/programmes/[slug]` | `features/public/programme-detail/ProgrammeDetailView.tsx` | `VERIFIED` |
| `PUB-08` | `/how-it-works` | `features/public/how-it-works/HowItWorksPageView.tsx` | `VERIFIED` |
| `PUB-09` | `/faqs` | `features/public/faqs/FaqsPageView.tsx` | `VERIFIED` |
| `PUB-10` | `/contact` | `features/public/contact/ContactPageView.tsx` | `VERIFIED` |
| `PUB-11` | `/privacy` | `features/public/privacy/PrivacyPageView.tsx` | `VERIFIED` |
| `PUB-12` | `/terms` | `features/public/terms/TermsPageView.tsx` | `VERIFIED` |
| `PUB-13` | `app/not-found.tsx` | `components/public/PublicUnavailableState.tsx` | `VERIFIED` |

---

## 2. Key Technical Decisions

1. **Deterministic Self-Hosted Typography**: Replaced runtime/build-time Google Fonts network fetches (`next/font/google` failed under Node loader regex parsing) with `@fontsource/manrope` (`400`, `500`, `600`, `700`, `800`) and `@fontsource/inter` (`400`, `500`, `600`, `700`) imported cleanly in `frontend/app/layout.tsx`.
2. **Centralized API Client & Honest Error Surfaces**: Zero page-level `fetch()` calls exist; all live API calls route through `PsychHubApiClient` and typed domain services (`professionalsService`, `programmesService`, `publicService`). Live database-backed `500`, auth-gated `401`, and unimplemented `404` responses surface honest UI states with correlation IDs rather than faking functionality.
3. **Brand Governance & Security**: `brand-quarantine.test.ts` enforces zero imports of quarantined assets and zero `localStorage`/`sessionStorage` usage across all application code. `BrandLogo` preserves `>= 240px` minimum width and light/dark surface polarity (`psychhub-logo-horizontal-white.png` in Midnight Navy footer).
4. **Hero Underline Descender Fix**: Gate C screenshot review identified descender intersection on `PublicAccentPhrase` (e.g., `space.`), resolved cleanly via bottom padding (`pb-1.5`) above the Soft Gold highlight bar.
