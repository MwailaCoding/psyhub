# PsychHub Public-Facing Website (`PH-FE-002`) — Reference Conflicts, Gaps & Resolution Register

- **Task**: `PH-FE-002` (Agent 1 — Reference and Design Analyst)
- **Date**: `2026-12-03`
- **Scope**: All 13 canonical public website screens (`PUB-01`–`PUB-13`), shared navigation/footer, brand assets, copy dependencies, and backend integration contracts.
- **Policy**: No missing specification, unapproved legal wording, or missing backend capability may be silently fabricated. Every conflict is resolved strictly using the 6-level Source-of-Truth Hierarchy below and tracked for Gate C / Screen Acceptance sign-off.

---

## 1. Authoritative 6-Level Source-of-Truth Hierarchy

All conflicts in this register are resolved in strict descending priority order:

| Level | Authority Source | Repository Artifacts |
| :---: | --- | --- |
| **1** | **Approved business decisions & explicitly locked product rules** | `docs/qa/16_g6_frontend_dob_integration_guide.md` (`APP-03` DOB/under-13/13–17), `docs/closure/06_APPROVAL_AND_RELEASE_READINESS_REGISTER.md` (`APP-01`–`APP-05`), `docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md`, `docs/specifications/wave1/group_b/01_BE_WS02_Identity_Authentication_Authorization_Specification.md`, `PH-FE-02-PUB-UIUX-001` §6 & §17 |
| **2** | **Relevant UI/UX specification for functionality** | `docs/references/public-website/spec/PsychHub_Public_Website_UI_UX_Specification_v1.0.docx` (`PH-FE-02-PUB-UIUX-001` v1.0), `docs/references/REFERENCE_INDEX.md`, `docs/references/REFERENCE_GAPS.md`, `docs/references/client-portal/spec/PsychHub_Customer_Portal_UI_UX_Specification_v1.0.pdf` (§30 routes, §33–§34) |
| **3** | **Exact mockup for approved visual appearance** | `docs/references/public-website/screens/PUB-01_homepage.png` through `PUB-13_not-found-unavailable.png` |
| **4** | **PsychHub Brand System v1.0 for visual identity** | `docs/brand/{BRAND_ASSET_INVENTORY,BRAND_DECISION_REGISTER,BRAND_IMPLEMENTATION_REPORT,BRAND_TOKEN_REFERENCE,LOGO_USAGE_GUIDE}.md`, `frontend/styles/{psychhub-tokens,ui-extension-tokens}.css`, `frontend/lib/brand/assets.ts` |
| **5** | **PsychHub Content Catalogue for approved wording** | *Missing from repository* (fallback to Level 2 UI/UX Spec §8 & Level 3 mockup copy where non-sensitive; flag sensitive gaps) |
| **6** | **Existing backend behavior for actual integration capabilities** | `docs/api/{API_ENDPOINT_INVENTORY,FEATURE_CAPABILITY_MATRIX}.md`, `docs/architecture/{BACKEND_AUDIT,INTEGRATION_RISKS}.md`, `backend/app/modules/{professionals,marketplace}/schemas.py` |

---

## 2. Master Conflict & Gap Summary Table

| Conflict ID | Domain / Screen(s) | Summary of Conflict or Gap | Winning Level & Resolution | Target Owner(s) |
| :--- | --- | --- | --- | --- |
| `CONFLICT-01` | All (`PUB-01`–`PUB-13`) | `PsychHub Content Catalogue (v0.1)` and `PH-FE-02-PUB-MASTER-001 v1.0` are missing from repository | **L2 + L3 (Fallback)**: Use UI/UX Spec §8 + approved mockup copy; do not invent sensitive claims; log in `PUBLIC_WEBSITE_SCREEN_ACCEPTANCE.md` | Agents 4–7, Agent 8 |
| `CONFLICT-02` | All (`PUB-01`–`PUB-13`) | `0` mobile or tablet mockups supplied (`GAP-12`) | **L2 + L4**: Follow `PH-FE-02-PUB-UIUX-001` §4 & §10 responsive rules and `PH-FE-001` breakpoints (`375px` mobile, `768px` tablet) | Agent 2, Agents 4–7 |
| `CONFLICT-03` | Global Auth Links (`GAP-06`) | `Sign In`, `Create Account`, `Forgot/Reset Password` have `0` public mockups | **L2**: Route to `/login`, `/register`, `/forgot-password`, `/reset-password` (excluded from `PUB-01`–`PUB-13`; `PH-FE-003` scope) | Agent 2, Agents 4–7 |
| `CONFLICT-04` | `PUB-04`, `PUB-05`, `PUB-06`, `PUB-07`, `PUB-13` | Standalone portraits (5), programme covers (8), and 404 signpost illustration missing from `public/` | **L2 + L4**: Render bespoke brand-palette SVGs (`Midnight Navy`, `Slate Blue`, `Soft Gold`, `Pearl`) & initial avatars; zero AI stock photos | Agent 2, Agents 5–7 |
| `CONFLICT-05` | Global Header/Footer, `Favicons` | Brand quarantines (`BRAND-DEC-01`–`03`, `07`): `<240px` logo rule, quarantined icons/favicons/SVGs, dark footer monochrome white logo | **L4**: Use ONLY the 6 staging horizontal PNGs (`>=240px`, `3.034:1`); use `psychhub-logo-horizontal-white.png` on `#0B1F3B` footer (`BRAND-DEC-07`); zero quarantined assets | Agent 2 |
| `CONFLICT-06` | All (`PUB-01`–`PUB-13`) | Soft Gold `#D4A94F` text on Pearl/White fails WCAG 2.2 AA (`2.03:1` / `2.19:1`); `#0B1F3B` vs `#172335` (`BRAND-DEC-04`); `--ph-ui-*` extensions (`BRAND-DEC-06`) | **L2 (WCAG 2.2 AA) + L4**: Reserve Soft Gold for decorative accents/dark-navy text (`7.53:1`); replace gold headline text on Pearl/White with `#2F4E73` or `#0B1F3B` (or document exact visual exception for Gate C); use `#0B1F3B` headings + `#172335` body | Agent 2, Agent 8 |
| `CONFLICT-07` | `PUB-01` Homepage | Master §8 lists Featured Professionals & Featured Programmes bands omitted in condensed approved mockup | **L3 (Approved Mockup)**: Render the 7-band condensed approved mockup layout; do not inject unmocked dynamic carousels on `PUB-01` | Agent 4, Agent 8 |
| `CONFLICT-08` | `PUB-02` About, `PUB-03` Services | Approval inferred by sequence (§15); detailed organizational copy open (§14) | **L2 + L3**: Implement exact mockup copy & layout; uphold no invented history/metrics/4th pillar; flag copy sign-off in Acceptance | Agent 4 |
| `CONFLICT-09` | `PUB-05`, `PUB-07` | Mockup AI typos: `"by this an apnessional."` (`PUB-05`) and `"individualsls"` (`PUB-07`) | **L2 + L3 (Errata Fix)**: Correct to `"by this professional."` and `"individuals"` | Agent 5, Agent 6 |
| `CONFLICT-10` | `PUB-08` How It Works | Mockup omits `"How It Works"` nav item, underlines `"Programmes"`, uses 3-col footer, and omits Master §8 step-by-step journeys & age baseline | **L2 + L3 Reconciliation**: Use canonical 8-link header (highlighting `How It Works`) & canonical 4-col footer; keep concise 2-pathway visual layout; include brief approved age-eligibility note (`<13` ineligible, `13–17` adolescent route, `18+` adult) without restoring lengthy copy; flag open status | Agent 4, Agent 8 |
| `CONFLICT-11` | `PUB-09` FAQs | Mockup omits global search bar locked by §8 and alters 6 category labels (`General` vs `About PsychHub`, etc.) | **L2 (UI/UX Spec §8 Wins)**: Add global FAQ search input above/within accordion filtering across all categories regardless of active category; reconcile category labels & flag unapproved status | Agent 7, Agent 8 |
| `CONFLICT-12` | Global Footer (`PUB-01`–`PUB-13`) | Footer shows `Help Centre`, `Cookie Policy`, `Privacy Policy`, `Terms of Service`, social icons (LinkedIn/IG/YT), and `© 2025` | **L2 (§4 & §8)**: Omit decorative non-functional social icons; link `Privacy Notice` (`/privacy`) and `Terms & Policies` (`/terms`); resolve `Help Centre` -> `/faqs` (or omit) & `Cookie Policy` -> `/privacy#cookies` (or omit); update year to `2026` | Agent 2 |
| `CONFLICT-13` | Global Header (`PUB-01`–`PUB-13`) | `Services v` dropdown caret shown on all 13 mockups despite single `PUB-03` Services screen | **L2 + L3**: Render accessible `Services` dropdown menu offering `Services Overview` (`/services`), `Professional Support` (`/services#professional-support`), and `Learning & Growth` (`/services#learning-growth`), plus direct click navigation | Agent 2 |
| `CONFLICT-14` | `PUB-08`, `PUB-09`, `PUB-11`, `PUB-12`, `PUB-13` | Explicit approval not recorded (§15); legal/FAQ/emergency copy pending (§14) | **L1 + L2 + L3**: Implement faithful to mockups + spec placeholders; enforce all safeguarding/legal boundaries; track pending sign-off in `PUBLIC_WEBSITE_SCREEN_ACCEPTANCE.md` | Agent 4, Agent 7, Agent 8 |
| `CONFLICT-15` | `PUB-04`, `PUB-09`, `PUB-10`, `PUB-11` | `GET /professionals/categories`, `GET /public/faqs`, `GET/POST /public/contact` return `404`; `GET /administration/privacy-notices/active` returns `401` | **L1 + L2 + L6**: Never fake contact submission success; surface honest `ErrorState`/unavailable state on live backend; allow dev-only mock (`isDevMockEnabled()`) strictly gated out of staging/prod; `PUB-09`/`PUB-11` use approved static baseline content until public endpoints exist | Agent 3, Agents 5, 7 |
| `CONFLICT-16` | `PUB-04`, `PUB-06` | `/public/professionals` ignores `category`/`currency` & lacks `location`/`practice_area`/`service`/`sort`/`is_featured`; `/programmes` lacks `category`/`audience`/`age_suitability`/`duration`/`is_featured`/`sort` | **L2 + L6**: Never pretend backend-ignored filters work; wire backend-supported params directly, clearly scope/disable or label client-side/unavailable filters per API contract | Agent 3, Agents 5–6 |
| `CONFLICT-17` | `PUB-04`–`PUB-07` | `PublicCreatorSummaryDTO` uses `profile_id` (not `id`); backend lacks `qualifications`, `experience`, `location`, `cover_url`, `audience`; local SQLite fallback yields `500` (`RISK-14`) | **L6**: Fix `frontend/types/domain.ts` (`profile_id`); render only verified backend fields with graceful omissions; handle `500` via `ErrorState` with correlation ID + dev-only mock fixture tests | Agent 3, Agents 5–6 |
| `CONFLICT-18` | Root `/` Route | `frontend/app/page.tsx` currently renders `PH-FE-001` Foundation Workbench | **L2**: Move/mount `PUB-01` Homepage at `/` via `app/(public)/page.tsx` (relocate workbench to `/dev/foundation` or remove if superseded per Agent 2/0) | Agent 2, Agent 4 |

---

## 3. Detailed Resolution Analysis

### `CONFLICT-01`: Missing `PsychHub Content Catalogue (v0.1)` and `PH-FE-02-PUB-MASTER-001 v1.0`
- **Observation**: Exhaustive repository search across `docs/`, `frontend/`, `public/`, and `brand_source/` confirms neither `PsychHub Content Catalogue` (any version) nor `PH-FE-02-PUB-MASTER-001 v1.0` exists as a standalone file. Only `PH-FE-02-PUB-UIUX-001 v1.0` (which references `PH-FE-02-PUB-MASTER-001 v1.0` in §1) is present.
- **Hierarchy Resolution**: Per Level 2 (`PH-FE-02-PUB-UIUX-001` §6, §8, §14) and Level 3 (13 mockups), implementers use the non-sensitive editorial headings and layout copy verified in the 13 mockups and `PH-FE-02-PUB-UIUX-001` §8. Per Level 1 and R4, **do not silently invent** sensitive clinical claims, founding dates, organizational history, legal entity names, DPO contacts, response SLAs, or refund promises. Flag all placeholder/unratified copy in `PUBLIC_WEBSITE_SCREEN_ACCEPTANCE.md`.

### `CONFLICT-02`: Missing Tablet & Mobile Mockups (`GAP-12`)
- **Observation**: All 13 PNGs in `docs/references/public-website/screens/` are desktop viewports (`1024×1536`, `1199×1312`, `1536×1024`). Zero tablet or mobile mockups exist (`REFERENCE_GAPS.md` §2 `GAP-12`).
- **Hierarchy Resolution**: Level 2 (`PH-FE-02-PUB-UIUX-001` §4 & §10) + Level 4 (`DESIGN_SYSTEM_IMPLEMENTATION.md` §5) govern responsive behavior:
  - Breakpoints: Mobile `< 768px` (verified at `375px`), Tablet `768px–1023px` (verified at `768px`), Desktop `>= 1024px` (verified at `1280px`/`1440px`).
  - Header collapses to mobile drawer toggle below `lg` (`1024px`) while keeping `BrandLogo` width `>= 240px` (see `CONFLICT-05`).
  - Filter sidebars (`PUB-04`, `PUB-06`) collapse into slide-over mobile filter drawers; FAQ sidebar (`PUB-09`) and sticky legal TOC (`PUB-11`, `PUB-12`) become compact top jump selectors/accordions on mobile/tablet.
  - Multi-column grids stack cleanly (`3 -> 2 -> 1` or `2 -> 1`) with zero horizontal overflow.

### `CONFLICT-03`: Missing Shared Authentication Mockups (`GAP-06`)
- **Observation**: Every public screen header and footer contains `Sign In` and `Create Account`, and `PUB-05`/`PUB-07` route anonymous users into authentication before booking/enrolment. Yet `PH-FE-02-PUB-UIUX-001` §3 explicitly excludes auth screens (`REFERENCE_GAPS.md` `GAP-06`).
- **Hierarchy Resolution**: Level 2 (`PH-FE-02-PUB-UIUX-001` §3–§4, §7 & `PH-UIUX-CLIENT-001` §30) dictates that Public Website links point to `/login` and `/register` (and `/register?intent=professional` for `Apply to Join` / `Publish a Programme`), preserving `?next=...`, `?serviceId=...`, or `?programme=...` query context where supported. Auth screens themselves belong to `PH-FE-003` / shared auth scope (`app/(auth)/*`).

### `CONFLICT-04`: Missing Standalone Imagery Assets (`PUB-04`, `PUB-05`, `PUB-06`, `PUB-07`, `PUB-13`)
- **Observation**: `frontend/public/` contains only the 6 staging logos and Next.js defaults (`file.svg`, `globe.svg`, `next.svg`, `vercel.svg`, `window.svg`). The 5 professional headshots (`PUB-04`/`PUB-05`), 8 illustrated programme covers (`PUB-06`/`PUB-07`), hero botanical/profile line art (`PUB-01`–`PUB-12`), and 404 signpost illustration (`PUB-13`) exist only flattened inside the PNG mockups.
- **Hierarchy Resolution**: Level 2 (`PH-FE-02-PUB-UIUX-001` §5) + Level 4 (`BRAND_TOKEN_REFERENCE.md` §5) prohibit AI-generated stock people, brain/neon clichés, or unapproved photography:
  - **Hero & Section Botanical/Profile Art**: Author clean, bespoke inline/static SVG components using strictly the official 5-colour palette (`#0B1F3B`, `#2F4E73`, `#D4A94F`, `#F8F6EF`, `#A7B7C7`) matching the mockup compositions (`PUB-01`–`PUB-13` leaf/profile motifs and `PUB-13` signpost).
  - **Professional Portraits (`PUB-04`, `PUB-05`, `PUB-07`)**: Render `avatar_url` only when supplied by a verified backend record; otherwise render an accessible brand-styled initials avatar (`Slate Blue` / `Pearl` / `Midnight Navy`, `aria-hidden="true"` when adjacent to name). Zero hardcoded stock photos or AI-generated portraits.
  - **Programme Covers (`PUB-06`, `PUB-07`)**: Author reusable geometric/botanical brand-palette SVG cover artwork variants mapped deterministically by programme slug/category (or render backend `cover_url` if/when supported).

### `CONFLICT-05`: Brand Quarantines, `>= 240px` Logo Minimum & Dark Footer Logo Variant (`BRAND-DEC-01`–`03`, `07`)
- **Observation**:
  1. `BRAND_DECISION_REGISTER.md` quarantines all 15 crop-defective symbol/stacked/wordmark/icon/favicon files (`x=395px` slice), 4 auto-traced SVGs (missing Soft Gold), and 2 upscaled PNGs (`eslint.config.mjs` & `brand-quarantine.test.ts` enforce this).
  2. Guidelines §02 (`LOGO_USAGE_GUIDE.md` §3) forbids rendering the horizontal lockup below `240px` wide (`LOGO_HORIZONTAL_MIN_WIDTH_PX = 240`).
  3. All 13 mockup PNGs depict a dark Midnight Navy footer logo with coloured leaves + white `"PsychHub"` text, whereas the only verified dark-surface asset in the brand archive is pure all-white monochrome `psychhub-logo-horizontal-white.png` (`BRAND-DEC-07`).
- **Hierarchy Resolution**: Level 4 (`LOGO_USAGE_GUIDE.md` §2–§3, `BRAND_DECISION_REGISTER.md` §1, `BrandLogo.tsx`) overrides the mockup's unarchived dark-footer colour-leaf variant and prevents compact `<240px` symbol usage:
  - **Header**: Render `BrandLogo` (`surface="pearl"` / `surface="white"`, `width={240}` on mobile `375px` leaving `>= 75px` for hamburger toggle + padding; `240px–280px` on tablet/desktop).
  - **Footer**: Render `BrandLogo` with `surface="navy"` which automatically selects `psychhub-logo-horizontal-white.png` (`BRAND-DEC-07` Option A alignment).
  - **Favicons/Icons**: Do **not** reference quarantined `public/brand/favicons/` or `public/brand/icons/` (`BRAND-DEC-01`–`02` remain OPEN).

### `CONFLICT-06`: Soft Gold Text Contrast Failure on Light Surfaces & Token Conventions (`BRAND-DEC-04`, `BRAND-DEC-06`, `INC-03`, `INC-08`)
- **Observation**:
  1. Mockups (`PUB-01`, `PUB-02`, `PUB-03`, `PUB-04`, `PUB-06`, `PUB-08`, `PUB-09`, `PUB-11`, `PUB-12`, `PUB-13`) render accent words in hero headings (`"deserves space."`, `"PsychHub."`, `"that page."`) and active nav underlines/eyebrow dashes in Soft Gold (`#D4A94F`) over Pearl (`#F8F6EF`) or White (`#FFFFFF`). Per `BRAND_TOKEN_REFERENCE.md` §1.3, `#D4A94F` on `#F8F6EF` has contrast **`2.03:1`** and on `#FFFFFF` has **`2.19:1`** — failing WCAG 2.2 AA both for normal text (`4.5:1`) and large text (`3.0:1`). Similarly, `PUB-06` shows `"Free"` in green and `PUB-05` shows `"Verified Professional"` in green (`--ph-ui-success-text` `#065F46` on `--ph-ui-success-bg` `#ECFDF3` satisfies `>= 4.5:1`).
  2. `BRAND-DEC-04` (`#0B1F3B` vs `#172335`) and `BRAND-DEC-06` (`--ph-ui-*` extensions) are OPEN.
- **Hierarchy Resolution**:
  - Level 2 (`PH-FE-02-PUB-UIUX-001` §5: *"WCAG 2.2 AA target: contrast..."*) + Level 4 (`BRAND_TOKEN_REFERENCE.md` §1.1 & §1.3: *"Never a dominant surface or small text colour on Pearl/White"*) take precedence over decorative gold text on light surfaces.
  - **Action**:
    - Use `--ph-color-midnight-navy` (`#0B1F3B`) for headings/nav and `--ph-color-text-primary` (`#172335`) for body copy (`BRAND-DEC-04` Option A, matching `globals.css`).
    - Use `--ph-color-soft-gold` (`#D4A94F`) on light surfaces **strictly** for non-text decorative rules/accents (`eyebrow` divider lines, active nav bottom border paired with `font-semibold` `#0B1F3B` text, `★` star icon fills paired with `#172335` text) and for text/buttons on `#0B1F3B` Midnight Navy (`7.53:1` PASS).
    - For hero accent phrase emphasis on light surfaces (`"deserves space."`, `"PsychHub."`, etc.), use `--ph-color-slate-blue` (`#2F4E73`, `7.90:1` PASS on Pearl) with optional subtle Soft Gold bottom underline accent, **or** request explicit Product Owner/Agent 8 Gate C waiver if exact `#D4A94F` display text is mandated over WCAG 2.2 AA compliance.
    - Use `--ph-ui-*` semantic tokens (`ui-extension-tokens.css`) for `"Verified Professional"` / `"Free"` badges (`>= 4.5:1`) and `--ph-ui-input-border` (`#5D6875`, `>= 3.0:1`) for form inputs (`INC-08`).

### `CONFLICT-07`: `PUB-01` Homepage Omitted Featured Professionals & Featured Programmes Bands
- **Observation**: `PH-FE-02-PUB-UIUX-001` §8 (`PUB-01`) master list mentions *"featured professionals, programmes"* alongside hero, introduction, services overview, How PsychHub Works, trust/privacy, FAQ preview, professional invitation, and footer. However, the explicitly approved mockup `PUB-01_homepage.png` (§15: *"Mockup explicitly approved"*) omits dynamic Featured Professionals and Featured Programmes carousels/grids, condensing the page into 7 clean editorial bands (Hero, What is PsychHub?, How PsychHub Works, A safe and trusted space, FAQ preview, Join PsychHub as a Professional, Footer).
- **Hierarchy Resolution**: Level 3 (`PUB-01_homepage.png`, explicitly approved in §15) + Level 2 minimalism feedback (§5, §15) govern `PUB-01`'s visual structure. Render the 7-band approved mockup faithfully; Featured Professionals and Featured Programmes live on `PUB-04` (`/professionals`) and `PUB-06` (`/programmes`), linked directly from `PUB-01`'s Hero and Pillar CTAs.

### `CONFLICT-08`: `PUB-02` About & `PUB-03` Services Inferred Approval & Copy Dependencies
- **Observation**: §15 marks `PUB-02` and `PUB-03` *"Approval inferred by proceeding in sequence"*, and §14 leaves detailed factual organizational copy open (`CONFLICT-01`).
- **Hierarchy Resolution**: Level 2 + Level 3 govern implementation: reproduce `PUB-02_about.png` and `PUB-03_services.png` copy and sections verbatim while upholding §8 boundaries (no invented founding dates, awards, metrics, or 4th product pillar; do not imply all services are bookable or that purchase creates a clinical relationship).

### `CONFLICT-09`: `PUB-05` & `PUB-07` AI Mockup Copy Typos
- **Observation**: Visual inspection confirms AI-generated typos in two approved mockups:
  1. `PUB-05_professional-profile.png` (`Programmes by Dr. Grace` subtitle): `"Explore learning programmes created and facilitated by this an apnessional."`
  2. `PUB-07_programme-detail.png` (`Programme Creator` card bio): `"A clinical psychologist dedicated to supporting individualslls..."` (specifically rendered as `"supporting individualsls"`).
- **Hierarchy Resolution**: Level 2 + `REFERENCE_INDEX.md` (lines 20, 22) mandate correcting both typos to `"Explore learning programmes created and facilitated by this professional."` and `"supporting individuals"` respectively.

### `CONFLICT-10`: `PUB-08` How It Works Mockup Navigation/Footer Bugs & Scope Reconciliation
- **Observation**: `PUB-08_how-it-works-revised-pathways.png` has three distinct defects/conflicts:
  1. **Top Navigation Bug**: Omits `"How It Works"` from the 8-item nav bar and mistakenly places the gold active underline under `"Programmes"`.
  2. **Footer Bug**: Renders a 3-column footer (`Explore`, `Support`, `Legal`), dropping the `Platform` column and moving `FAQs` under `Support` (all other 12 mockups use the 4-column `Explore | Platform | Support | Legal` footer).
  3. **Scope Conflict (Master §8 vs Post-Feedback Revision)**: Master §8 describes step-by-step Professional & Learning journeys plus the Age baseline (`< 13` blocked, `13–17` safeguarding/consent, `18+` adult), whereas the revised mockup removed all lengthy step-by-step copy in favor of two minimalist pathway cards (`Find a Professional` -> `Browse Professionals`, `Explore Programmes` -> `Browse Programmes`). §15–§16 record `"explicit approval status unclear"` and `"Reconcile route/screen against master"`.
- **Hierarchy Resolution**:
  - **Header/Footer**: Level 2 (§4) + Level 3 (12 canonical screens) override `PUB-08`'s defective header/footer. Use the shared `<PublicHeader />` (with `"How It Works"` present and highlighted on `/how-it-works`) and shared 4-column `<PublicFooter />`.
  - **Page Content**: Follow Level 2 §8 & §15 guidance (*"do not silently restore lengthy copy"*): keep the clean minimalist 2-pathway visual layout of `PUB-08_how-it-works-revised-pathways.png`, and incorporate a concise, restrained **Eligibility & Age Access Note** card/strip below the two pathway cards reflecting Level 1 locked rules (`18+` adult access; `13–17` direct adolescent access under PsychHub safeguarding guidelines; under `13` ineligible) without restoring bloated prose. Flag `PUB-08` formal approval status as pending in `PUBLIC_WEBSITE_SCREEN_ACCEPTANCE.md`.

### `CONFLICT-11`: `PUB-09` FAQs Missing Global Search Bar & Category Label Drift
- **Observation**:
  1. `PH-FE-02-PUB-UIUX-001` §8 & §17 lock *"global search across all questions/answers regardless of selected category"* and *"one item open at a time"* on `PUB-09`. However, `PUB-09_faqs.png` renders NO search input at all.
  2. Category labels in `PUB-09_faqs.png` (`General`, `Professional Support`, `Learning Programmes`, `Account & Access`, `Payments & Billing`, `Privacy & Security`) differ in wording from §8's list (`About PsychHub`, `Finding a professional`, `Appointments and consultations`, `Programmes and learning`, `Accounts, privacy and eligibility`, `Payments and support`).
  3. §15 records *"explicit approval not recorded"* and §14 notes final approved FAQ answers are a client dependency.
- **Hierarchy Resolution**:
  - **Global Search (Level 2 Wins)**: Per Level 2 (`PH-FE-02-PUB-UIUX-001` §8, §17) and `REFERENCE_GAPS.md` §5.2, implement the global FAQ search input prominently at the top of the FAQ content panel (or hero search bar matching `PUB-04`/`PUB-06` styling). When a search query is entered, filter across **all** FAQ categories regardless of sidebar selection, announce result count via `aria-live="polite"`, and display a helpful no-results state routing to `/contact`.
  - **Single-Open Accordion**: Enforce single-item-open-at-a-time per §8.
  - **Category Labels**: Retain the clean 6-category structure; align labels cleanly (keeping concise sidebar scannability while covering all 6 §8 topics, including eligibility/age rules under Account & Access) and document unapproved FAQ copy (`GET /api/v1/public/faqs` returns `404`) in `PUBLIC_WEBSITE_SCREEN_ACCEPTANCE.md`.

### `CONFLICT-12`: Global Footer Links, Unapproved Social Icons & Copyright Year
- **Observation**: All 12 canonical footers (`PUB-01`–`PUB-07`, `PUB-09`–`PUB-13`) render:
  - Social icons (`LinkedIn`, `Instagram`, `YouTube`) on the left column
  - `Help Centre` under `Support` (no dedicated screen in `PUB-01`–`PUB-13`)
  - `Cookie Policy` under `Legal` (no dedicated screen in `PUB-01`–`PUB-13`)
  - `Privacy Policy` & `Terms of Service` labels (whereas `PUB-11` is `Privacy Notice` and `PUB-12` is `Terms & Policies`)
  - `© 2025 PsychHub. All rights reserved.` (while Brand System v1.0 & product docs are dated Nov–Dec 2026)
- **Hierarchy Resolution**:
  - **Social Icons**: Level 2 (`PH-FE-02-PUB-UIUX-001` §4: *"Do not invent public email, telephone, physical address or social accounts"*) + R2 (*"do not add decorative non-functional buttons"*) **prohibit** rendering dead or invented social media links. Omit the 3 social icons from `<PublicFooter />` until official URLs are supplied.
  - **Legal Link Labels & Targets**: Use canonical names `Privacy Notice` (`/privacy`) and `Terms & Policies` (`/terms`). For `Cookie Policy`, either omit until dedicated policy exists or anchor to `/privacy#cookies` (document choice in `PUBLIC_WEBSITE_ROUTE_MAP.md`). For `Help Centre`, route to `/faqs` (or omit to avoid duplicate link to `FAQs` in `Platform` column — recommended: route `Support` column to `Contact Us` -> `/contact` and `FAQs / Help` -> `/faqs`, or keep `Contact Us` + `FAQs` cleanly without dead `#` links).
  - **Copyright Year**: Update to `© 2026 PsychHub. All rights reserved.` (matching active deployment year).
  - **`PUB-13` Minimal Footer**: §8 mentions *"minimal footer"* for `PUB-13`, while `PUB-13_not-found-unavailable.png` renders the full 4-column footer. Retaining the shared `<PublicFooter />` matches the visual mockup (`L3`) consistently across all 13 pages.

### `CONFLICT-13`: Global Header `Services v` Dropdown Caret
- **Observation**: Every mockup renders `Services v` with a downward chevron caret in the top navbar, even though only one Services screen (`PUB-03`) exists in the 13-screen scope.
- **Hierarchy Resolution**: Level 2 (`PH-FE-02-PUB-UIUX-001` §4, §7) + Level 3: Make `Services v` a genuinely functional, keyboard-accessible (`Enter`/`Space`/`Escape`, `aria-expanded`, `aria-haspopup`) dropdown menu offering:
  1. `Services Overview` -> `/services`
  2. `Professional Support` -> `/services#professional-support` (plus quick link to `/professionals`)
  3. `Learning & Growth` -> `/services#learning-growth` (plus quick link to `/programmes`)
  Direct click on `Services` or `Services Overview` navigates to `/services`; zero dead decorative chevrons.

### `CONFLICT-14`: Unapproved Screen Statuses (`PUB-08`, `PUB-09`, `PUB-11`, `PUB-12`, `PUB-13`) & Open Client Dependencies (§14)
- **Observation**: Per `PH-FE-02-PUB-UIUX-001` §15–§16:
  - **Explicitly Approved (6)**: `PUB-01`, `PUB-04`, `PUB-05`, `PUB-06`, `PUB-07`, `PUB-10`
  - **Approval Inferred by Sequence (2)**: `PUB-02`, `PUB-03`
  - **Unclear / Revised (1)**: `PUB-08`
  - **Explicit Approval Not Recorded (4)**: `PUB-09`, `PUB-11`, `PUB-12`, `PUB-13`
  - Additionally, §14 lists 15 open client/product dependencies (About facts, legal entity/jurisdiction, lawful bases, DPO/privacy contact, retention periods, refund/cancellation rules, response SLAs, emergency/safeguarding wording, final FAQs, professional recruitment wording).
- **Hierarchy Resolution**: Implement all 13 screens faithfully to their mockups and Level 1–2 rules using existing approved/v0.1 baseline wording, avoid inventing any unratified legal/clinical/commercial guarantees, and explicitly log all pending approvals in `PUBLIC_WEBSITE_SCREEN_ACCEPTANCE.md`.

### `CONFLICT-15`: Missing Backend Public Endpoints (`404` / `401`)
- **Observation**: Backend introspection (`API_ENDPOINT_INVENTORY.md`, `PH-FE-001`) proves:
  - `GET /api/v1/professionals/categories` -> `404`
  - `GET /api/v1/public/faqs` -> `404`
  - `GET/POST /api/v1/public/contact` -> `404` (`POST /api/v1/support/tickets` requires `require_active_principal` authentication)
  - `GET /api/v1/administration/privacy-notices/active` -> `401` (requires `require_active_principal` auth)
- **Hierarchy Resolution**: Level 1 + Level 2 (§7, §12, R3) + Level 6:
  - **`PUB-10` Contact**: Attempt `POST /api/v1/public/contact` via centralized `PsychHubApiClient` (or dedicated service). On `404` / `5xx` in staging/production, render an honest `Alert`/`ErrorState` (*"Public enquiry submission is currently unavailable"*) — **never** fake submission success. Only when `isDevMockEnabled()` is `true` (guarded against staging/prod) may dev-mock tests exercise the success state.
  - **`PUB-04` Categories**: `ProfessionalsService.listCategories()` already handles `404` with `isDevMockEnabled()` fallback; when `404` in non-mock mode, degrade gracefully (hide or show empty-filter state without crashing the directory).
  - **`PUB-09` FAQs & `PUB-11` Privacy Notice**: Render the approved static baseline sections/items from `PUB-09_faqs.png` / `PUB-11_privacy-notice.png` & §8 directly in frontend content modules (clearly tagged as v0.1 baseline pending backend CMS/public endpoint availability).

### `CONFLICT-16`: Backend Filter & Sort Parameter Gaps (`PUB-04`, `PUB-06`, `RISK-18`)
- **Observation**:
  - `GET /api/v1/public/professionals` accepts `query`, `category`, `min_price`, `max_price`, `currency`, `page`, `limit`, **but** `INTEGRATION_RISKS.md` `RISK-18` confirms the backend currently ignores `category` and `currency`, hardcodes `category_name`, and has **no** backend params for `specialty`, `practice_area`, `location`, `service`, `sort`, or `is_featured`.
  - `GET /api/v1/programmes` accepts `query`, `pricing_type`, `difficulty_level`, `min_price`, `max_price`, `page`, `limit`, and has **no** backend params for `category`, `audience`, `age_suitability`, `duration`, `is_featured`, or `sort`.
- **Hierarchy Resolution**: Level 2 (§7, §13, R3: *"never pretend backend-ignored filters work"*):
  - Wire supported query params (`query`, `min_price`, `max_price`, `page`, `limit`, plus `pricing_type`, `difficulty_level` on `/programmes`) directly to `PsychHubApiClient`.
  - For UI filter controls shown in `PUB-04`/`PUB-06` mockups that lack backend filter support (`location`, `practice_area`, `service`, `audience`, `age_suitability`, `duration`, `sort`, and `category` while ignored): either apply transparent client-side filtering/sorting strictly on the loaded dataset when fields exist (clearly scoped) or mark/disable unsupported filters with an honest availability note rather than sending fake-working query params. Track all backend filter gaps in `PUBLIC_API_INTEGRATION_MAP.md` & `API_DEPENDENCY_BLOCKERS.md` (Agent 3).

### `CONFLICT-17`: Backend DTO Schema Drift & Local SQLite `500` Fallback (`RISK-14`, `RISK-02`)
- **Observation**:
  1. `backend/app/modules/marketplace/schemas.py:390-393` defines `PublicCreatorSummaryDTO` with **`profile_id: UUID`** (required) and `professional_title: Optional[str]`, whereas `frontend/types/domain.ts:27-31` expects `id: string` and non-optional `professional_title`.
  2. `PublicProfessionalDetailDTO` (`professionals/schemas.py:209-210`) lacks `qualifications`, `experience`, `location`, `practice_areas`, `languages`, and `programmes[]` (though `avatar_url` and `slug` exist as `Optional[str]`).
  3. `PublicProgrammeSummaryDTO` / `PublicProgrammeDetailDTO` lack `cover_url`, `category`, `audience`, `age_suitability`, and `learning_objectives` fields.
  4. When FastAPI falls back to in-memory SQLite (`RISK-14`), DB-backed routes return `500 INTERNAL_SERVER_ERROR` via `/api/backend/*`.
- **Hierarchy Resolution**: Level 6:
  - Agent 3 must align `frontend/types/domain.ts` to live OpenAPI (`profile_id`, nullable `professional_title`, `PublicProfessionalDetailDTO`, `PublicProgrammeDetailDTO`).
  - `PUB-04`–`PUB-07` must handle `500` errors gracefully using `<ErrorState>` (displaying `errorCode` and `correlationId` without leaking stack traces) alongside isolated `isDevMockEnabled()` / Vitest mock fixtures for populated UI verification.
  - Omit optional profile/programme sections (e.g., `Qualifications`, `Areas of Support`, `What you'll learn`) or show graceful empty notes when backend DTOs do not provide those fields—never fabricate credentials or outcomes.

### `CONFLICT-18`: Existing `PH-FE-001` Root `/` Route Ownership
- **Observation**: `frontend/app/page.tsx` currently renders `FoundationWorkbenchPage` (`PH-FE-001`).
- **Hierarchy Resolution**: Level 2: Once Agent 2 sets up `app/(public)/layout.tsx` and Agent 4 implements `PUB-01` at `app/(public)/page.tsx`, `/` serves the Public Website Homepage (`PUB-01`). Relocate the internal `PH-FE-001` workbench to `/dev/foundation` (or remove/gate behind `NODE_ENV === "development"`) so `/` maps cleanly to `PUB-01` without route conflicts.
