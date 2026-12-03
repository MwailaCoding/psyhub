# PsychHub Public Website (`PH-FE-002`) — Shared Components & Design System Report

- **Author**: Agent 2 (Shared Component and Design System Engineer)
- **Branch / Worktree**: `feat/pub-ag2-shared` (`c:\Users\Ledisha\Desktop\PsychHub\.worktrees\fe-ag2`)
- **Date**: `2026-12-03`
- **Design & Spec Authorities**: `DESIGN_SYSTEM_IMPLEMENTATION.md`, `VISUAL_REFERENCE_ANALYSIS.md`, `REFERENCE_CONFLICTS.md`, `PUBLIC_WEBSITE_ROUTE_MAP.md`

---

## 1. Design System Extensions (`PH-FE-002` Additive Tokens)

Preserving every `PH-FE-001` core token (`frontend/styles/psychhub-tokens.css`) and functional token (`frontend/styles/ui-extension-tokens.css`), the following additive CSS variables and utility classes were introduced strictly under `--ph-ui-*` and `.ph-*`:

| Token / Utility | File | Purpose & Official Palette Basis |
| --- | --- | --- |
| `--ph-ui-tint-slate-bg`, `--ph-ui-tint-slate-border` | `frontend/styles/ui-extension-tokens.css` | Cool-blue pillar wash (`color-mix` of `--ph-color-slate-blue` 8%/18% with `--ph-color-surface-white`/`--ph-color-border`) for Professional Support panels (`PUB-01`, `PUB-03`, `PUB-05`, `PUB-07`, `PUB-08`, `PUB-11`). |
| `--ph-ui-tint-gold-bg`, `--ph-ui-tint-gold-border` | `frontend/styles/ui-extension-tokens.css` | Warm-gold pillar wash (`color-mix` of `--ph-color-soft-gold` 12%/30% with `--ph-color-surface-white`/`--ph-color-border`) for Learning Programmes & Featured cards (`PUB-01`, `PUB-03`, `PUB-04`, `PUB-05`, `PUB-06`, `PUB-08`, `PUB-09`). |
| `--ph-ui-gold-pill-bg`, `--ph-ui-gold-pill-hover`, `--ph-ui-navy-hover`, `--ph-ui-navy-divider`, `--ph-ui-navy-surface-subtle`, `--ph-ui-navy-backdrop` | `frontend/styles/ui-extension-tokens.css` | Dark-surface CTA pill states (`#D4A94F` on `#0B1F3B`, `7.53:1` WCAG AAA), Cool Grey dividers, and accessible drawer backdrops. |
| `--ph-ui-hero-wash-slate`, `--ph-ui-hero-wash-gold`, `.ph-hero-wash` | `frontend/styles/ui-extension-tokens.css`, `frontend/app/globals.css` | Soft ambient radial gradients behind public hero compositions. |
| `.ph-prose-legal`, smooth scroll (`prefers-reduced-motion: no-preference`) | `frontend/app/globals.css` | Legal reading column max width (`72ch`) for `PUB-11`/`PUB-12` and accessible anchor jumping. |

### Contrast & Brand Quarantine Guarantees (`CONFLICT-05`, `CONFLICT-06`)
- **Zero Soft Gold text on light surfaces**: Emphasized hero words (`"deserves space."`, `"that page."`) use `<PublicAccentPhrase />` (`--ph-color-slate-blue` `#2F4E73`, `7.90:1` on Pearl) paired with a decorative `--ph-color-soft-gold` underline bar.
- **Active Nav Indicator**: Midnight Navy bold text + `2px` Soft Gold bottom border on light headers (`16.49:1` text contrast); Soft Gold active links in the Midnight Navy footer (`7.53:1` contrast).
- **Zero Quarantined Brand Assets**: `BrandLogo` (`>= 240px`, locked `3.034:1` ratio) uses only `full-colour-800w` on light headers and `white` (`psychhub-logo-horizontal-white.png`) on the Midnight Navy footer (`BRAND-DEC-07`).

---

## 2. Shared Component Inventory (`frontend/components/public/`)

All components are exported from `@/components/public` and re-exported from `@/components`.

| Component / Module | File | Reused `PH-FE-001` Primitives | Target Screens & Behavior |
| --- | --- | --- | --- |
| `PUBLIC_NAV_ITEMS`, `PUBLIC_FOOTER_COLUMNS`, `isPublicNavItemActive` | `navigation.ts` | — | Canonical 8-link nav, `Services` 3-item submenu, 4-column footer (`PUBLIC_WEBSITE_ROUTE_MAP.md` §3). |
| `PublicHeader` | `PublicHeader.tsx` | `BrandLogo`, `Container` | Sticky white/pearl header, `BrandLogo` (`240px`), 8 nav links, keyboard-accessible `Services v` dropdown (`aria-expanded`, `aria-haspopup="menu"`, `ArrowUp`/`ArrowDown`/`Home`/`End`/`Escape`/outside-click), `Sign In` & `Create Account` pills, mobile toggle (`>= 44x44px`). |
| `PublicMobileNav` | `PublicMobileNav.tsx` | `BrandLogo` | `< 1024px` slide-over `role="dialog"` drawer with expandable `Services` submenu, Escape/backdrop dismissal, close button, auth CTAs, zero overflow at `375px`. |
| `PublicFooter` | `PublicFooter.tsx` | `BrandLogo`, `Container` | Midnight Navy footer, monochrome white `BrandLogo`, positioning statement, Cool Grey divider, 4 columns (`Explore`, `Platform`, `Support`, `Legal`), zero social icons, zero dead `Help Centre` links, `© 2026 PsychHub. All rights reserved.` |
| `PublicShellLayout` | `app/(public)/layout.tsx` | — | Isolated `(public)` route group layout mounting skip-to-content link, `<PublicHeader />`, `<main id="main-content">`, `<PublicFooter />` (`overflow-x-clip` preserves `position: sticky`). |
| `PublicPageShell` & `PublicSection` | `PublicPageShell.tsx`, `PublicSection.tsx` | `Container` | Page wrapper and section bands supporting `pearl`, `white`, `navy`, `gold-tint`, and `slate-tint` surfaces. |
| `PublicHero`, `PublicEyebrow`, `PublicAccentPhrase` | `PublicHero.tsx` | `Container`, `Heading`, `Text` | Split/compact hero with eyebrow + gold rule, accessible accent phrase, tagline, metadata row, CTA slot, elevated search bar slot, and artwork slot. |
| `PublicBreadcrumbBar` | `PublicBreadcrumbBar.tsx` | `Container`, `Breadcrumbs` | Pearl breadcrumb strip for `PUB-05` and `PUB-07`. |
| `PublicCtaBanner` & `PublicPillLink` | `PublicCtaBanner.tsx` | `Container`, `Heading`, `Text` | Dark `navy`, `gold-tint`, and `slate-tint` banners with WCAG AA pill CTAs (`gold-on-navy`, `outline-white`, `navy`, `outline-navy`). |
| `PublicSearchBar` | `PublicSearchBar.tsx` | `Button` | Elevated white pill search form (`PUB-04`, `PUB-06`, `PUB-09`) with `>= 16px` input text, clear button, and submit handler. |
| `PublicFilterSidebar` & `PublicMobileFilterDrawer` | `PublicFilterSidebar.tsx`, `PublicMobileFilterDrawer.tsx` | `Card`, `Checkbox`, `RadioGroup`, `Select`, `Button`, `Badge` | Collapsible checkbox/radio/select filter groups, `"Show more"` / `"Show less"`, honest `unavailableNote` & `disabled` flags (`CONFLICT-16`), `"Clear All"` / `"Apply Filters"`, and `< 1024px` slide-over drawer. |
| `PublicAccordion` | `PublicAccordion.tsx` | — | `mode="single"` (`PUB-01`, `PUB-09`) and `mode="multiple"` with `"Expand All"` / `"Collapse All"` (`PUB-07`), `chevron` or `plus-minus` icons, optional numbered badges. |
| `PublicStickyToc` | `PublicStickyToc.tsx` | `Card`, `Select` | Desktop sticky `On this page` sidebar with `IntersectionObserver` active tracking + `< 1024px` compact `<Select>` jump menu (`PUB-11`, `PUB-12`). |
| `PublicPortraitAvatar` | `PublicPortraitAvatar.tsx` | — | Renders verified `avatarUrl` with `onError` fallback, or brand-styled initials avatar (`CONFLICT-04`). |
| `PublicArtwork` | `PublicArtwork.tsx` | — | Bespoke inline brand-palette SVGs (`hero-profile`, `leaf-cluster`, `corner-wave`, `signpost-404`, and 6 deterministic `programme-cover` themes). |
| `PublicUnavailableState` | `PublicUnavailableState.tsx` | `Container`, `Button`, `Heading`, `Text` | `PUB-13` Not Found & reusable unavailable resource recovery block (404, unavailable profile/programme, expired link, service failure with optional Retry). |
| `PublicStateBanner` & `PublicListSkeleton` | `PublicStateBanner.tsx` | `LoadingState`, `Skeleton`, `EmptyState`, `ErrorState`, `Alert` | Unified loading, empty, error (`errorCode` + `correlationId`), notice, and directory/programme card skeletons. |

---

## 3. Verification Summary

Executed inside `c:\Users\Ledisha\Desktop\PsychHub\.worktrees\fe-ag2\frontend`:
- `npx tsc --noEmit`: Passed (`0` errors, exit code `0`).
- `npm run lint`: Passed (`✔ No ESLint warnings or errors`, exit code `0`).
- `npx vitest run tests/unit`: Passed (`6 passed (6)` test files, `27 passed (27)` tests — including `public-shared-components.test.tsx` (13), `brand-quarantine.test.ts` (2), `design-system.test.tsx` (4), `api-client.test.ts` (4), `env-and-mocks.test.ts` (2), `services.test.ts` (2)).
- `npm run build`: Passed (`✓ Compiled with warnings in 85s` — Windows case-sensitivity symlink warning inside `node_modules` only; `✓ Generating static pages (5/5)`; Route `/` `26.6 kB`, `/_not-found` `973 B`, exit code `0`).
