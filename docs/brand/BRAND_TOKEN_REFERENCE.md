# PsychHub Official Brand Token Reference

- **Task ID**: `PH-IMPL-001`
- **Brand Version**: `1.0` (`Prepared by PrimeTech Nexus | 7 November 2026`)
- **Authoritative Sources Audited**:
  - `04_Brand_Foundations/official_palette.json` (`public/brand/tokens/official-palette.json`)
  - `05_Design_Tokens/design-tokens.json` (`public/brand/tokens/design-tokens.json`)
  - `05_Design_Tokens/psychhub-tokens.css` (`public/brand/tokens/psychhub-tokens.source.css`)
  - `03_Brand_Guidelines/PsychHub_Brand_Guidelines_v1.0.pdf`
  - `03_Brand_Guidelines/PsychHub_Logo_Usage_Quick_Reference.pdf`
  - `README.txt`
- **Prepared Frontend CSS**: `public/brand/tokens/psychhub-tokens.css`

> **GOVERNANCE NOTICE**: All token values in this reference match the supplied v1.0 brand files verbatim. No additional brand colours, status palettes, shadows, or breakpoints have been invented. Every inconsistency or gap discovered across the source files is explicitly documented in **Section 8** for Lead Architect resolution.

---

## 1. Official Colour Palette

### 1.1 Core Brand Colours (5-Colour System)

| Token Name | Hex | RGB | JSON Path (`design-tokens.json`) | CSS Variable | Role (`official_palette.json`) | Role (`Guidelines §03`) | Usage Rules |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Midnight Navy** | `#0B1F3B` | `11, 31, 59` | `color.brand.midnightNavy` | `--ph-color-midnight-navy` | Primary | Primary | Anchors identity; headings, key navigation, selected dark hero/footer/banner sections. |
| **Slate Blue** | `#2F4E73` | `47, 78, 115` | `color.brand.slateBlue` | `--ph-color-slate-blue` | Secondary | Secondary | Secondary headings, links, illustrations, supporting UI elements. |
| **Soft Gold** | `#D4A94F` | `212, 169, 79` | `color.brand.softGold` | `--ph-color-soft-gold` | Accent | Accent only | Restrained accent for small highlights, separators, icons, selected emphasis. **Never** a dominant surface or small text colour on Pearl/White. |
| **Pearl** | `#F8F6EF` | `248, 246, 239` | `color.brand.pearl` | `--ph-color-pearl` | Primary light surface | Light background | Primary light canvas for public website and customer-facing portal experiences. |
| **Cool Grey** | `#A7B7C7` | `167, 183, 199` | `color.brand.coolGrey` | `--ph-color-cool-grey` | Supporting neutral | Supporting neutral | Supporting information on dark surfaces, dividers, subtle borders, muted decorative components. |

### 1.2 Functional Interface Neutrals (Non-Core UI Tokens)

Per Guidelines §03: *"These are functional UI neutrals, not additional core brand colours."*

| Token Name | Hex | RGB | JSON Path (`design-tokens.json`) | CSS Variable | Intended UI Role |
| --- | --- | --- | --- | --- | --- |
| **Primary Text** | `#172335` | `23, 35, 53` | `color.text.primary` | `--ph-color-text-primary` | Default body copy and primary UI text on light surfaces (see Inconsistency `INC-03`). |
| **Secondary Text** | `#5D6875` | `93, 104, 117` | `color.text.secondary` | `--ph-color-text-secondary` | Helper text, metadata, captions, secondary labels on light surfaces. |
| **White Surface** | `#FFFFFF` | `255, 255, 255` | `color.surface.white` | `--ph-color-surface-white` | Cards, modals, forms, inputs, elevated panels over Pearl or Muted backgrounds. |
| **Muted Surface** | `#F1F3F5` | `241, 243, 245` | `color.surface.muted` | `--ph-color-surface-muted` | Subtle table headers, secondary panels, disabled/inactive backgrounds. |
| **Default Border** | `#E1E5EA` | `225, 229, 234` | `color.border.default` | `--ph-color-border` | Subtle structural dividers and card outlines (see WCAG note below). |

### 1.3 Verified WCAG 2.2 AA Contrast Matrix

Computed directly against the official v1.0 hex values per Guidelines §10 (`Target WCAG 2.2 AA for interface text and controls; test actual foreground/background pairs`):

| Foreground | Background | Contrast Ratio | Normal Text (`>= 4.5:1`) | Large Text / UI (`>= 3.0:1`) | Engineering Guidance |
| --- | --- | ---: | :---: | :---: | --- |
| Midnight Navy `#0B1F3B` | White `#FFFFFF` | `16.49 : 1` | PASS | PASS | Safe for all headings, text, icons. |
| Midnight Navy `#0B1F3B` | Pearl `#F8F6EF` | `15.25 : 1` | PASS | PASS | Safe for all headings, text, icons. |
| Midnight Navy `#0B1F3B` | Muted `#F1F3F5` | `14.83 : 1` | PASS | PASS | Safe for all headings, text, icons. |
| Primary Text `#172335` | White `#FFFFFF` | `15.81 : 1` | PASS | PASS | Safe for all body/UI copy. |
| Primary Text `#172335` | Pearl `#F8F6EF` | `14.62 : 1` | PASS | PASS | Safe for all body/UI copy. |
| Primary Text `#172335` | Muted `#F1F3F5` | `14.21 : 1` | PASS | PASS | Safe for all body/UI copy. |
| Secondary Text `#5D6875` | White `#FFFFFF` | `5.67 : 1` | PASS | PASS | Safe for normal & small UI text. |
| Secondary Text `#5D6875` | Pearl `#F8F6EF` | `5.25 : 1` | PASS | PASS | Safe for normal & small UI text. |
| Secondary Text `#5D6875` | Muted `#F1F3F5` | `5.10 : 1` | PASS | PASS | Safe for normal & small UI text. |
| Slate Blue `#2F4E73` | White `#FFFFFF` | `8.54 : 1` | PASS | PASS | Safe for links, secondary headings, buttons. |
| Slate Blue `#2F4E73` | Pearl `#F8F6EF` | `7.90 : 1` | PASS | PASS | Safe for links, secondary headings, buttons. |
| White `#FFFFFF` | Midnight Navy `#0B1F3B` | `16.49 : 1` | PASS | PASS | Safe for text/icons on dark hero & footer. |
| Pearl `#F8F6EF` | Midnight Navy `#0B1F3B` | `15.25 : 1` | PASS | PASS | Safe for warm light text on dark sections. |
| White `#FFFFFF` | Slate Blue `#2F4E73` | `8.54 : 1` | PASS | PASS | Safe for secondary CTA button labels. |
| Cool Grey `#A7B7C7` | Midnight Navy `#0B1F3B` | `8.04 : 1` | PASS | PASS | Safe for supporting copy on dark navy. |
| Soft Gold `#D4A94F` | Midnight Navy `#0B1F3B` | `7.53 : 1` | PASS | PASS | Safe for accent icons/highlights on dark navy. |
| Soft Gold `#D4A94F` | White `#FFFFFF` | `2.19 : 1` | **FAIL** | **FAIL** | Decorative accents only; **never** text or essential UI indicators. |
| Soft Gold `#D4A94F` | Pearl `#F8F6EF` | `2.03 : 1` | **FAIL** | **FAIL** | Decorative accents only; **never** text or essential UI indicators. |
| Cool Grey `#A7B7C7` | Pearl `#F8F6EF` | `1.90 : 1` | **FAIL** | **FAIL** | **Never** use Cool Grey text on Pearl or White. |
| Border `#E1E5EA` | White `#FFFFFF` | `1.27 : 1` | **FAIL** | **FAIL** | Decorative dividers/cards only; interactive form control borders require `>= 3.0:1` (SC 1.4.11) — see `INC-08`. |
| Border `#E1E5EA` | Pearl `#F8F6EF` | `1.17 : 1` | **FAIL** | **FAIL** | Decorative dividers/cards only — see `INC-08`. |

---

## 2. Typography & Responsive Type Scale

### 2.1 Official Font Families & Weights

| Role | Family | Approved Weights | Fallback Stack (`psychhub-tokens.css`) | JSON Path | CSS Variable | Intended Scope (`Guidelines §04`) |
| --- | --- | --- | --- | --- | --- | --- |
| **Display & Headings** | **Manrope** | `400`, `500`, `600`, `700`, `800` | `'Manrope', sans-serif` | `typography.display` | `--ph-font-display` | Prominent headlines, page titles, section headings, marketing statements. |
| **Body & Interface** | **Inter** | `400`, `500`, `600`, `700` | `'Inter', sans-serif` | `typography.body` | `--ph-font-body` | Paragraphs, navigation, forms, buttons, tables, helper text, system messages. |

### 2.2 Font Weight Tokens

| Weight Name | Numeric Value | CSS Variable | Manrope | Inter |
| --- | ---: | --- | :---: | :---: |
| Regular | `400` | `--ph-font-weight-regular` | Yes | Yes |
| Medium | `500` | `--ph-font-weight-medium` | Yes | Yes |
| SemiBold | `600` | `--ph-font-weight-semibold` | Yes | Yes |
| Bold | `700` | `--ph-font-weight-bold` | Yes | Yes |
| ExtraBold | `800` | `--ph-font-weight-extrabold` | Yes | **No** (max 700) |

### 2.3 Responsive Type Scale (Source: `PsychHub_Brand_Guidelines_v1.0.pdf` §04)

Note: These size ranges are documented in Guidelines §04 but are **not yet encoded** in `design-tokens.json` or `psychhub-tokens.css` (logged as Gap `INC-04`).

| Level | Font Family | Documented Size Range | Guidelines Notes |
| --- | --- | --- | --- |
| **Display** | Manrope | `48–64 px` | Prominent marketing/hero statements |
| **H1** | Manrope | `36–44 px` | Page titles |
| **H2** | Manrope | `28–36 px` | Major section headings |
| **H3** | Manrope | `22–28 px` | Subsection / card group headings |
| **H4** | Manrope | `18–22 px` | Component / card titles |
| **Body** | Inter | `15–17 px` | Comfortable line height, readable paragraph widths |
| **Supporting Text** | Inter | `13–14 px` | Helper text, captions, metadata; avoid long passages in all caps |

---

## 3. Spacing Scale

Source: `05_Design_Tokens/design-tokens.json` (`spacing.*`). Base unit: `4 px`.

| Scale Key | Value | JSON Path | Prepared CSS Variable | Typical Application |
| --- | ---: | --- | --- | --- |
| `1` | `4px` | `spacing.1` | `--ph-space-1` | Micro gaps, icon-to-label tight spacing |
| `2` | `8px` | `spacing.2` | `--ph-space-2` | Inline element gaps, compact input padding |
| `3` | `12px` | `spacing.3` | `--ph-space-3` | Form field spacing, compact card padding |
| `4` | `16px` | `spacing.4` | `--ph-space-4` | Base layout gutter, standard button/card padding |
| `5` | `20px` | `spacing.5` | `--ph-space-5` | Card inner spacing |
| `6` | `24px` | `spacing.6` | `--ph-space-6` | Standard card/panel padding, section grid gaps |
| `8` | `32px` | `spacing.8` | `--ph-space-8` | Major component separation, logo clear-space buffers |
| `10` | `40px` | `spacing.10` | `--ph-space-10` | Subsection vertical rhythm |
| `12` | `48px` | `spacing.12` | `--ph-space-12` | Page section padding (tablet/portal) |
| `16` | `64px` | `spacing.16` | `--ph-space-16` | Public website hero & major band vertical padding |

---

## 4. Border Radius Scale

Source: `05_Design_Tokens/design-tokens.json` (`radius.*`). Guidelines §05: *"Use restrained corner radii and subtle dividers; avoid decorative effects that reduce clarity."*

| Scale Key | Value | JSON Path | Prepared CSS Variable | Typical Application |
| --- | ---: | --- | --- | --- |
| `sm` | `6px` | `radius.sm` | `--ph-radius-sm` | Form inputs, small badges, tags, compact buttons |
| `md` | `10px` | `radius.md` | `--ph-radius-md` | Primary/secondary buttons, alerts, dropdowns |
| `lg` | `16px` | `radius.lg` | `--ph-radius-lg` | Standard cards, dashboard widgets, modals |
| `xl` | `24px` | `radius.xl` | `--ph-radius-xl` | Featured promotional containers, hero callout panels |

---

## 5. Appearance & Visual Governance Rules

Source: `official_palette.json`, `design-tokens.json` (`appearance`), `README.txt`, and `PsychHub_Brand_Guidelines_v1.0.pdf` (§01, §05–§08).

| Rule Domain | JSON Token / Value | Approved Rule |
| --- | --- | --- |
| **Appearance Mode** | `appearance.mode: "hybrid"` | Primarily **light** customer-facing experience (Pearl `#F8F6EF` and White `#FFFFFF` surfaces) with **selective dark Midnight Navy (`#0B1F3B`)** sections (heroes, promotional banners, footers, brand presentation areas). **Do NOT default the application to a fully dark UI.** |
| **Gold Usage** | `appearance.goldUsage: "accent"` | **Accent only.** Use Soft Gold (`#D4A94F`) sparingly for small highlights, separators, icons, and selected emphasis. Never use as a dominant fill or body text colour on light surfaces. |
| **Photography** | `appearance.photography: "authentic"` | Authentic, inclusive, natural, and professional. Natural colour and exposure; no heavy filters, no exaggerated distress, no stereotypes; genuine professional photos only with permission; meaningful `alt` text required. |
| **Iconography** | Guidelines §07 | Simple, consistent line-icon family with controlled stroke weight; subtle shapes inspired by learning, connection, and growth; no neon effects, excessive gradients, or visual clutter. |
| **Brand Voice** | Guidelines §08 | Empathetic, clear, respectful, non-judgemental, accessible; avoid unnecessary clinical jargon; no guaranteed healing/treatment claims; respect professional boundaries. Approved tagline: `Learn • Connect • Thrive`. Optional supporting line (where approved): *"A space for psychological wellness and personal transformation"*. |

---

## 6. Official Design Token Mapping (JSON ↔ CSS ↔ Tailwind Target)

Guidelines §09 identifies the target frontend stack as **Next.js, TypeScript, and Tailwind CSS**. Below is the exact 1-to-1 mapping for future integration (to be wired only after Lead Architect approval):

| Category | `design-tokens.json` Path | Exact Value | CSS Custom Property (`public/brand/tokens/psychhub-tokens.css`) | Recommended Tailwind Theme Key |
| --- | --- | --- | --- | --- |
| Brand Colour | `color.brand.midnightNavy` | `#0B1F3B` | `--ph-color-midnight-navy` | `colors.brand.navy` |
| Brand Colour | `color.brand.slateBlue` | `#2F4E73` | `--ph-color-slate-blue` | `colors.brand.slate` |
| Brand Colour | `color.brand.softGold` | `#D4A94F` | `--ph-color-soft-gold` | `colors.brand.gold` |
| Brand Colour | `color.brand.pearl` | `#F8F6EF` | `--ph-color-pearl` | `colors.brand.pearl` |
| Brand Colour | `color.brand.coolGrey` | `#A7B7C7` | `--ph-color-cool-grey` | `colors.brand.cool-grey` |
| UI Text | `color.text.primary` | `#172335` | `--ph-color-text-primary` | `colors.text.primary` |
| UI Text | `color.text.secondary` | `#5D6875` | `--ph-color-text-secondary` | `colors.text.secondary` |
| UI Surface | `color.surface.white` | `#FFFFFF` | `--ph-color-surface-white` | `colors.surface.white` |
| UI Surface | `color.surface.muted` | `#F1F3F5` | `--ph-color-surface-muted` | `colors.surface.muted` |
| UI Border | `color.border.default` | `#E1E5EA` | `--ph-color-border` | `colors.border.DEFAULT` |
| Typography | `typography.display.family` | `Manrope` | `--ph-font-display` | `fontFamily.display` |
| Typography | `typography.body.family` | `Inter` | `--ph-font-body` | `fontFamily.sans` |
| Spacing | `spacing.1` … `spacing.16` | `4px` … `64px` | `--ph-space-1` … `--ph-space-16` | Default Tailwind 4px scale (`1`–`16`) |
| Radius | `radius.sm` / `md` / `lg` / `xl` | `6px` / `10px` / `16px` / `24px` | `--ph-radius-sm` … `--ph-radius-xl` | `borderRadius.sm` / `md` / `lg` / `xl` |

---

## 7. Font Loading Recommendations

No font binaries were supplied in the brand archive (`0` font files in `PsychHub_Final_Brand_System_v1 (4).zip`). Both **Manrope** and **Inter** are open-source fonts under the **SIL Open Font License 1.1 (OFL)**.

### Option A (Recommended for Next.js App Router — Guidelines §09 Stack)
Use `next/font/google` in the root layout (`app/layout.tsx`):
- Load `Manrope` with `weights: ["400", "500", "600", "700", "800"]`, `subsets: ["latin"]`, `variable: "--ph-font-display"`, `display: "swap"`.
- Load `Inter` with `weights: ["400", "500", "600", "700"]`, `subsets: ["latin"]`, `variable: "--ph-font-body"`, `display: "swap"`.
- **Privacy & Compliance Advantage**: `next/font/google` downloads WOFF2 files at **build time** and self-hosts them from the application origin — zero third-party Google Fonts network requests from client/patient browsers (critical for healthcare/mental-health privacy posture).

### Option B (Self-Hosted Local WOFF2 / Air-Gapped CI Builds)
If CI environments have restricted outbound internet access during builds:
- Install `@fontsource-variable/manrope` and `@fontsource-variable/inter` (or commit verified WOFF2 binaries into `public/brand/fonts/` with explicit `@font-face` rules for the approved weight ranges).
- Never hotlink external `<link href="https://fonts.googleapis.com/...">` at runtime on authenticated health portals.

---

## 8. Documented Inconsistencies & Token Gaps (Not Silently Resolved)

Per Task `PH-IMPL-001` Part 3, every discrepancy between the supplied JSON, CSS, Guidelines PDF, and logo artwork is documented verbatim below for architect review:

| ID | Inconsistency / Gap | Source A | Source B | Impact & Required Action |
| --- | --- | --- | --- | --- |
| `INC-01` | **Working Palette Hex vs. Sampled Approved Raster Artwork** | Official palette: Midnight Navy `#0B1F3B`, Slate Blue `#2F4E73`, Soft Gold `#D4A94F`, Cool Grey `#A7B7C7` | `PsychHub_Approved_Logo_Reference.jpg` sampled averages: `"Psych"` `#041E3C`, `"Hub"` `#587FA0` (lighter gradient), gold leaf `#DFB15A` (`#D4A244`–`#ECC36B`), gold dots `#E4B452`, light leaf `#9DB3C8` | `README.txt` and Guidelines §03 note palette values are working selections to be verified against final master vector. Confirm whether digital UI keeps official hexes verbatim (`#2F4E73`, `#D4A94F`, etc.) while raster logo retains its subtle leaf/letter gradients. |
| `INC-02` | **Role Wording Variance (`official_palette.json` vs. Guidelines §03)** | `official_palette.json`: Soft Gold = `"Accent"`, Pearl = `"Primary light surface"` | `Guidelines §03`: Soft Gold = `"Accent only"`, Pearl = `"Light background"` | Minor editorial difference (`official_palette.json` also has top-level `"gold_usage": "Accent only"`). Treat Soft Gold strictly as accent only. |
| `INC-03` | **Primary Text Colour Ambiguity (`#0B1F3B` vs. `#172335`)** | Guidelines §03 Colour Hierarchy: *"Midnight Navy (`#0B1F3B`) ... is used for primary text, headings, key navigation..."* | Guidelines §03 Interface Neutrals, `design-tokens.json`, `psychhub-tokens.css`: `primary text` = `#172335` (`--ph-color-text-primary`) | Both pass WCAG AAA on Pearl & White (`15.25:1` vs `14.62:1`). Requires architect decision on standard convention (recommended: `#0B1F3B` for headings/nav/brand display, `#172335` for body/UI primary text). |
| `INC-04` | **`psychhub-tokens.css` Omits Tokens Declared in `design-tokens.json`** | `design-tokens.json` declares `spacing` (`1`–`16`), `radius` (`sm`–`xl`), `typography.*.weights`, and `appearance` | `05_Design_Tokens/psychhub-tokens.css` only includes the 10 colour variables and 2 font-family variables | Original source CSS preserved untouched at `public/brand/tokens/psychhub-tokens.source.css`; prepared `public/brand/tokens/psychhub-tokens.css` adds the exact `spacing`, `radius`, and `font-weight` variables from `design-tokens.json`. |
| `INC-05` | **Border Token Naming Variance** | `design-tokens.json`: `color.border.default` | `psychhub-tokens.css`: `--ph-color-border` (no `-default` suffix) | Preserved `--ph-color-border` verbatim in prepared CSS for backward compatibility with supplied starter CSS. |
| `INC-06` | **Missing Component System Tokens Required by Guidelines §09** | Guidelines §09 requires destructive buttons, alerts/toasts (`error`, `success`, `warning`, `info`), `shadows`, `breakpoints`, and §04 specifies responsive type sizes | `design-tokens.json` & `psychhub-tokens.css` contain **zero** semantic feedback/status colours, **zero** focus-ring tokens, **zero** shadows, **zero** breakpoints, and **zero** font-size/line-height tokens | Do NOT invent unapproved tokens during `PH-IMPL-001`. Must be authored & approved in a formal Token Extension decision before portal UI component engineering begins. |
| `INC-07` | **Auto-Traced SVG Fill Mismatch** | Official palette (`#0B1F3B`, `#2F4E73`, `#D4A94F`, `#A7B7C7`) | `PsychHub_Primary_Horizontal_Vector_Trace.svg` fills: `#C6C8C0`, `#617E95`, `#2B4968`, `#041F3E`, `#051A37` | Soft Gold is completely absent from the SVG trace. Quarantined under `public/brand/logos/non-authoritative/`. |
| `INC-08` | **Form Control Border Contrast (WCAG 2.2 SC 1.4.11)** | `--ph-color-border: #E1E5EA` | Contrast vs White (`1.27:1`) and Pearl (`1.17:1`) is below WCAG 2.2 AA `3.0:1` non-text contrast for interactive form fields | Safe for decorative card borders/dividers; interactive inputs (text fields, checkboxes, radios) will require an approved higher-contrast input border token (e.g., `#5D6875` or `#2F4E73` on focus) per architect approval. |
| `INC-09` | **Portal Naming Convention Variance** | Task/Architecture: `client portal`, `professional portal`, `admin portal` | Guidelines §05 & §11: `learner dashboard`, `professional dashboard`, `administration console` | Align product copy/routes consistently; does not impact visual tokens. |
