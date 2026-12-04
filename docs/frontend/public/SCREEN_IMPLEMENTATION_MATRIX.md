# PsychHub Public-Facing Website (`PH-FE-002`) — 13-Screen Implementation Matrix

- **Task**: `PH-FE-002` (Lead Architect Final Acceptance & Matrix Closure)
- **Date**: `2026-12-04`
- **Scope**: Master implementation tracker for all 13 canonical screens (`PUB-01` through `PUB-13`)
- **Cross-References**: `VISUAL_REFERENCE_ANALYSIS.md`, `REFERENCE_CONFLICTS.md`, `PUBLIC_WEBSITE_ROUTE_MAP.md`

---

## 1. Execution Ownership & Gate Sequence

| Agent Role | Assigned Scope | Gate / Milestone Notes |
| :--- | :--- | :--- |
| **Agent 1 (Ref Analyst)** | `docs/frontend/public/{VISUAL_REFERENCE_ANALYSIS,REFERENCE_CONFLICTS,PUBLIC_WEBSITE_ROUTE_MAP,SCREEN_IMPLEMENTATION_MATRIX}.md` | Phase 1 Foundation Complete (no source code edits) |
| **Agent 2 (Shared UI)** | `app/(public)/layout.tsx`, `PublicHeader`, `PublicFooter`, `Accordion`, `FilterSidebar`/`FilterDrawer`, `SearchBar`, `LegalDocReader`, `Avatar`, `BotanicalIllustrations`, `dev/foundation` relocation | Unblocks all page agents (`Agents 4–7`) |
| **Agent 3 (API & Types)** | Fix `PublicCreatorSummaryDTO.profile_id` drift, add `PublicProfessionalDetailDTO`, `PublicProgrammeDetailDTO`, `ContactEnquiryRequest`, FAQ/contact/categories service & `isDevMockEnabled()` adapters, live OpenAPI verification | Unblocks `Agents 5–7` (`PUB-04`–`07`, `PUB-09`–`11`) |
| **Agent 4 (Impl A)** | `PUB-01` Homepage, `PUB-02` About, `PUB-03` Services, `PUB-08` How It Works | **Early Gate C**: `PUB-01` reviewed & passed by Agent 0 & Agent 8 before proceeding to `PUB-02`–`PUB-13` |
| **Agent 5 (Impl B)** | `PUB-04` Professional Directory, `PUB-05` Professional Profile | Depends on Agent 2 + Agent 3 + Gate C pass |
| **Agent 6 (Impl C)** | `PUB-06` Programmes Listing, `PUB-07` Programme Detail | Depends on Agent 2 + Agent 3 + Gate C pass |
| **Agent 7 (Impl D)** | `PUB-09` FAQs, `PUB-10` Contact, `PUB-11` Privacy Notice, `PUB-12` Terms & Policies, `PUB-13` Not Found / Unavailable | Depends on Agent 2 + Agent 3 + Gate C pass |
| **Agent 8 (Visual QA)** | Independent visual, responsive (`1280px`/`768px`/`375px`), functional, safeguarding & accessibility QA across `PUB-01`–`PUB-13` + `docs/frontend/public/screenshots/` | Early Gate C (`PUB-01`) + Final Integration Verification |

---

## 2. 13-Screen Implementation Tracker (`PUB-01` – `PUB-13`)

| Screen ID | Screen Name | Canonical Route (`App Router`) | Implementation Owner | Upstream Dependencies | Backend API Endpoints & Readiness | Approval Status (`Spec §15`) | Conflict IDs | Implementation Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **`PUB-01`** | Homepage | `/` (`app/(public)/page.tsx`) | **Lead Architect / Agent 4** | `PublicPageShell`, `PublicHeader`, `PublicFooter`, `PublicAccordion`, `PublicArtwork`, **Gate C Passed** | Static editorial (no live API calls on condensed mockup) | **Explicitly Approved** | `CONFLICT-02`, `CONFLICT-03`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-07`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-18` | `VERIFIED` |
| **`PUB-02`** | About | `/about` (`app/(public)/about/page.tsx`) | **Lead Architect** | `PublicPageShell`, `PublicHero`, `PublicCtaBanner`, `PublicArtwork`, Gate C pass | Static editorial (open factual copy §14) | **Inferred by Sequence** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-08`, `CONFLICT-12`, `CONFLICT-13` | `VERIFIED` |
| **`PUB-03`** | Services | `/services` (`app/(public)/services/page.tsx`) | **Lead Architect** | `PublicPageShell`, `PublicHero`, `PublicCtaBanner`, `PublicArtwork`, Gate C pass | Static editorial (`#professional-support`, `#learning-growth`) | **Inferred by Sequence** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-08`, `CONFLICT-12`, `CONFLICT-13` | `VERIFIED` |
| **`PUB-04`** | Professional Directory | `/professionals` (`app/(public)/professionals/page.tsx`) | **Lead Architect** | `PublicSearchBar`, `PublicFilterSidebar`, `PublicMobileFilterDrawer`, `Pagination`, `PublicPortraitAvatar`, `usePublicProfessionals` | `GET /api/v1/public/professionals` (live `500` on SQLite fallback `RISK-14`; ignores `category`/`currency` `RISK-18`); `GET /api/v1/professionals/categories` (`404`) | **Explicitly Approved** | `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-15`, `CONFLICT-16`, `CONFLICT-17` | `VERIFIED` |
| **`PUB-05`** | Professional Profile | `/professionals/[slug]` (`app/(public)/professionals/[slug]/page.tsx`) | **Lead Architect** | `PublicBreadcrumbBar`, `PublicPortraitAvatar`, `Badge`, `Modal`, `usePublicProfessionalDetail` | `GET /api/v1/public/professionals/{slug_or_id}` (`500` on SQLite fallback; `404` -> `PublicUnavailableState`) | **Explicitly Approved** | `CONFLICT-02`, `CONFLICT-03`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-09`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-17` | `VERIFIED` |
| **`PUB-06`** | Programmes Listing | `/programmes` (`app/(public)/programmes/page.tsx`) | **Lead Architect** | `PublicSearchBar`, `PublicFilterSidebar`, `PublicMobileFilterDrawer`, `Pagination`, `PublicArtwork`, `usePublicProgrammes` | `GET /api/v1/programmes` (supports `query`, `pricing_type`, `difficulty_level`, `min_price`, `max_price`, `page`, `limit`; `500` on SQLite fallback `RISK-14`) | **Explicitly Approved** | `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-16`, `CONFLICT-17` | `VERIFIED` |
| **`PUB-07`** | Programme Detail | `/programmes/[slug]` (`app/(public)/programmes/[slug]/page.tsx`) | **Lead Architect** | `PublicBreadcrumbBar`, `PublicAccordion`, `Modal`, `PublicArtwork`, `usePublicProgrammeDetail` | `GET /api/v1/programmes/{slug}`, `GET /access`, `GET /lessons/{lesson_slug}/preview`; auth-gated `POST /enroll` & `POST /checkout` | **Explicitly Approved** | `CONFLICT-02`, `CONFLICT-03`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-09`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-17` | `VERIFIED` |
| **`PUB-08`** | How It Works (Pathways) | `/how-it-works` (`app/(public)/how-it-works/page.tsx`) | **Lead Architect** | `PublicHeader`, `PublicFooter`, `PublicArtwork`, Gate C pass | Static editorial (concise pathways + age eligibility baseline) | **Unclear / Revised** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-10`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-14` | `VERIFIED` |
| **`PUB-09`** | FAQs | `/faqs` (`app/(public)/faqs/page.tsx`) | **Lead Architect** | `PublicSearchBar`, `PublicAccordion` (`mode="single"`), category sidebar/mobile selector | `GET /api/v1/public/faqs` (**`404` unimplemented**; renders approved v0.1 baseline FAQs + global search) | **Not Recorded** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-11`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-14`, `CONFLICT-15` | `VERIFIED` |
| **`PUB-10`** | Contact | `/contact` (`app/(public)/contact/page.tsx`) | **Lead Architect** | `FormField`, `Input`, `Select`, `Textarea`, `Alert`, `publicService.submitContactEnquiry` | `POST /api/v1/public/contact` (**`404` unimplemented**; live mode surfaces honest unavailable error; dev-mock guarded) | **Explicitly Approved** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-15` | `VERIFIED` |
| **`PUB-11`** | Privacy Notice | `/privacy` (`app/(public)/privacy/page.tsx`) | **Lead Architect** | `PublicStickyToc`, `Alert`, `publicService.getActivePrivacyNotice` | `GET /api/v1/administration/privacy-notices/active` (**`401` auth-gated**; public view uses v0.1 baseline notice) | **Not Recorded** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-14`, `CONFLICT-15` | `VERIFIED` |
| **`PUB-12`** | Terms & Policies | `/terms` (`app/(public)/terms/page.tsx`) | **Lead Architect** | `PublicStickyToc`, 16 anchored legal sections, `Alert` | Static legal document (v0.1 baseline pending legal sign-off) | **Not Recorded** | `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-14` | `VERIFIED` |
| **`PUB-13`** | Not Found / Unavailable | `app/not-found.tsx` + `PublicUnavailableState` | **Lead Architect** | `PublicHeader`, `PublicFooter`, `PublicArtwork` (`signpost-404`), `PublicPillLink` | Client/SSR recovery UI (supports 5 unavailability scenarios without leaking internals) | **Not Recorded** | `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-14` | `VERIFIED` |

---

## 3. Shared Verification & Acceptance Criteria (Before `SCREEN_IMPLEMENTATION_MATRIX` Closure)

Before any screen transitions from `PLANNED` to `VERIFIED` / `DONE`:
1. **No Hardcoded Brand Hexes or Quarantined Assets**: ESLint (`no-restricted-imports`) and `brand-quarantine.test.ts` pass; `BrandLogo` width `>= 240px`; dark footer uses `psychhub-logo-horizontal-white.png`.
2. **Centralized API Client Only**: Zero page-level `fetch()` calls; all requests go through `frontend/lib/api/` via `frontend/services/`; `isDevMockEnabled()` stays strictly unreachable in `staging`/`production`.
3. **Truthful States & Safeguarding**: Honest loading/empty/error UI (`404`/`401`/`500` with `correlationId`), zero fake contact/booking/enrolment success, under-13 ineligibility & 13–17 safeguarding rules respected, AI typos fixed (`"professional"`, `"individuals"`).
4. **Responsive & Accessibility QA**: Verified at Desktop (`1280px`), Tablet (`768px`), and Mobile (`375px`) with zero horizontal overflow, zero hydration mismatches, zero console errors, keyboard navigation, and WCAG 2.2 AA contrast compliance.
