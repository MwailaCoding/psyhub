# PsychHub Design System Implementation (`PH-FE-001`)

- **Task ID**: `PH-FE-001`
- **Brand Authority**: `PH-IMPL-001` (`docs/brand/BRAND_TOKEN_REFERENCE.md`, `docs/brand/LOGO_USAGE_GUIDE.md`, `public/brand/tokens/psychhub-tokens.css`)
- **Implementation Root**: `frontend/styles/`, `frontend/components/`, `frontend/app/globals.css`

---

## 1. Official Brand Token Integration

### 1.1 Core Brand & Functional Neutral Tokens (`frontend/styles/psychhub-tokens.css`)
Copied verbatim from `public/brand/tokens/psychhub-tokens.css` and bound into Tailwind CSS v4 `@theme inline` in `frontend/app/globals.css`:

| Token | Hex | CSS Variable | Tailwind Theme Key | Usage Rule |
| --- | --- | --- | --- | --- |
| **Midnight Navy** | `#0B1F3B` | `--ph-color-midnight-navy` | `--color-brand-navy` | Primary headings, primary buttons, dark hero/band surfaces |
| **Slate Blue** | `#2F4E73` | `--ph-color-slate-blue` | `--color-brand-slate` | Secondary buttons, links, supporting headings |
| **Soft Gold** | `#D4A94F` | `--ph-color-soft-gold` | `--color-brand-gold` | Restrained accent highlights/borders only; **never** body text on light surfaces |
| **Pearl** | `#F8F6EF` | `--ph-color-pearl` | `--color-brand-pearl` | Default light page canvas |
| **Cool Grey** | `#A7B7C7` | `--ph-color-cool-grey` | `--color-brand-cool-grey` | Supporting text/accents on dark Navy only (`8.04:1`) |
| **Primary Text** | `#172335` | `--ph-color-text-primary` | `--color-text-primary` | Default body and UI text (`14.62:1` on Pearl) |
| **Secondary Text** | `#5D6875` | `--ph-color-text-secondary` | `--color-text-secondary` | Metadata, helper text, captions (`5.25:1` on Pearl) |
| **White Surface** | `#FFFFFF` | `--ph-color-surface-white` | `--color-surface-white` | Cards, modals, form inputs |
| **Muted Surface** | `#F1F3F5` | `--ph-color-surface-muted` | `--color-surface-muted` | Table headers, secondary panels, skeletons |
| **Default Border** | `#E1E5EA` | `--ph-color-border` | `--color-border-default` | Decorative card and table dividers (`1.27:1` — not for form controls) |

### 1.2 Functional UI Extension Tokens (`frontend/styles/ui-extension-tokens.css`)
Created strictly under the `--ph-ui-*` / `--ph-type-*` namespace to satisfy `PH-IMPL-001` Gaps `INC-04`, `INC-06`, and `INC-08` without inventing brand colours (pending formal `BRAND-DEC-06` Lead Architect sign-off):
- **Accessible Input Border**: `--ph-ui-input-border: #5D6875` (`5.67:1` on White, `5.25:1` on Pearl — meets WCAG 2.2 SC 1.4.11 `>= 3.0:1` for interactive form controls).
- **Focus Ring**: `--ph-ui-focus-ring: #2F4E73` (Slate Blue).
- **Functional Semantic States** (`--ph-ui-success-*`, `--ph-ui-warning-*`, `--ph-ui-error-*`, `--ph-ui-destructive-*`, `--ph-ui-info-*`): WCAG 2.2 AA `>= 4.5:1` text-on-tint contrast for alerts, badges, validation errors, and destructive buttons.
- **Restrained Elevation Shadows**: `--ph-ui-shadow-sm`, `--ph-ui-shadow-md`, `--ph-ui-shadow-lg` using low-opacity Midnight Navy (`rgba(11, 31, 59, ...)`).
- **Responsive Type Scale**: `clamp()` fluid variables for `Display` (`48–64px`), `H1` (`36–44px`), `H2` (`28–36px`), `H3` (`22–28px`), `H4` (`18–22px`), `Body` (`15–17px`), and `Supporting` (`13–14px`) matching Brand Guidelines §04.

---

## 2. Typography Loading (`Manrope` & `Inter`)

Per `BRAND-DEC-05` Option A (`docs/brand/BRAND_TOKEN_REFERENCE.md` §7), `frontend/app/layout.tsx` loads both fonts via `next/font/google` at build time:
- `Manrope` (`weights: ["400", "500", "600", "700", "800"]`, CSS variable `--ph-font-display`, `display: "swap"`).
- `Inter` (`weights: ["400", "500", "600", "700"]`, CSS variable `--ph-font-body`, `display: "swap"`).

Next.js self-hosts the WOFF2 assets from the application origin during `next build` so client browsers make **zero runtime requests** to external font CDNs.

---

## 3. Staging Brand Asset Component (`BrandLogo`)

`frontend/components/brand/BrandLogo.tsx` pairs with `frontend/lib/brand/assets.ts` (`APPROVED_STAGING_LOGOS`):
1. Restricts imports to the 6 staging-approved horizontal PNGs in `frontend/public/brand/logos/`.
2. Enforces light/dark surface polarity (`surface="navy"` or `"slate"` automatically resolves `psychhub-logo-horizontal-white.png`; light surfaces resolve `full-colour-800w`, `full-colour-1200w`, `full-colour`, `midnight-navy`, or `black` on white).
3. Clamps rendered `width >= 240` px per Brand Guidelines §02 (`LOGO_HORIZONTAL_MIN_WIDTH_PX = 240`).
4. Locks aspect ratio via `height: "auto"`, `object-contain`, and `aspectRatio: "1344 / 443"` (`3.034:1`).

---

## 4. Implemented Reusable Component Inventory

| Category | Module(s) | Key Exports & Accessibility Features |
| --- | --- | --- |
| **Brand** | `components/brand/BrandLogo.tsx` | `BrandLogo` (polarity guard, `>= 240px`, locked `3.034:1`) |
| **Layout** | `components/layout/{Container,Stack,Grid}.tsx` | `Container`, `Stack`, `Grid` (responsive gutters & 1–4 col grids) |
| **Typography** | `components/ui/Typography.tsx` | `Heading` (`display`, `h1`–`h4`), `Text` (`body`, `supporting`, `caption`) |
| **Buttons** | `components/ui/Button.tsx` | `Button` (`primary`, `secondary`, `outline`, `ghost`, `destructive`; `sm`/`md`/`lg`; `loading` + `aria-busy`) |
| **Form Controls** | `components/ui/{Input,Textarea,Select,Checkbox,RadioGroup,FormField}.tsx` | Accessible `>=3:1` borders, `aria-invalid`, `aria-describedby` linking hints & error alerts |
| **Cards** | `components/ui/Card.tsx` | `Card` (`white`, `pearl`, `muted`, `navy`), `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` |
| **Navigation** | `components/ui/{NavLink,Breadcrumbs,Tabs,Pagination}.tsx` | `NavLink` (`aria-current="page"`), `Breadcrumbs`, `Tabs` (`role="tablist"`/`tab`/`tabpanel`), `Pagination` |
| **Modals** | `components/ui/Modal.tsx` | `Modal` (`role="dialog"`, `aria-modal="true"`, Escape & backdrop dismissal) |
| **Feedback** | `components/ui/{Alert,Badge}.tsx` | `Alert` (`info`, `success`, `warning`, `error`, dismissible), `Badge` (8 variants) |
| **Data** | `components/ui/Table.tsx` | `Table`, `TableHeader`, `TableBody`, `TableRow`, `TableHead`, `TableCell` (`overflow-x-auto` responsive wrapper) |
| **Async States** | `components/ui/{Loading,EmptyState,ErrorState}.tsx` | `Spinner`, `Skeleton`, `LoadingState`, `EmptyState`, `ErrorState` (shows `errorCode`, `correlationId`, retry action) |

---

## 5. Responsive Design Conventions

- **Breakpoints**: `sm` (`640px`), `md` (`768px`), `lg` (`1024px`), `xl` (`1280px`), `2xl` (`1536px`) exposed in `styles/ui-extension-tokens.css` and `hooks/use-media-query.ts` (`BREAKPOINTS`).
- **Fluid Container Gutters**: `px-4` (`16px` mobile) -> `sm:px-6` (`24px` tablet) -> `lg:px-8` (`32px` desktop).
- **Horizontal Overflow Prevention**: Responsive grids collapse to 1 column below `sm`/`md`, tables scroll inside `div.overflow-x-auto`, and flex action bars use `flex-wrap`. Verified at `390×844` mobile with zero page-level horizontal overflow.
