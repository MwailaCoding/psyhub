# PsychHub Logo Usage Guide (Frontend Implementation Standard)

- **Task ID**: `PH-IMPL-001`
- **Source Authority**: `PsychHub_Brand_Guidelines_v1.0.pdf` (§02, §10, §12), `PsychHub_Logo_Usage_Quick_Reference.pdf`, and `README.txt`
- **Approved Visual Reference**: `public/brand/reference/psychhub-approved-logo-reference.jpg` (`1344 × 443 px`)
- **Tagline**: `Learn • Connect • Thrive`

> **CRITICAL PRODUCTION RULE — AUTOMATED SVG TRACES PROHIBITED**
> Per `README.txt` and Brand Guidelines §12, the four included SVG files (`*-trace.svg`) are **automated raster traces**, not manually reconstructed master artwork. Furthermore, audit `PH-IMPL-001` confirmed that `PsychHub_Primary_Horizontal_Vector_Trace.svg` completely lost Soft Gold (`#D4A94F`), replacing it with grey (`#C6C8C0`). **Do NOT use any `*-trace.svg` file in production.** Use the verified transparent PNGs in `public/brand/logos/` until a designer-approved master vector is signed off.

---

## 1. Logo Family Assessment & Classification

The PsychHub mark combines a **human profile**, **four growth leaves** (Slate Blue, Cool Grey, and Soft Gold), and a **supportive hand**, paired with the two-tone **PsychHub** wordmark (`Psych` in Midnight Navy, `Hub` in Slate Blue) and the **Learn • Connect • Thrive** tagline separated by Soft Gold dots.

| Required Role | Supplied Asset(s) | Organized Path (`public/brand/...`) | Production Readiness | Approved Usage |
| --- | --- | --- | --- | --- |
| **Primary Horizontal Logo (Full Colour / Dark Text)** | `PsychHub_Primary_Horizontal_FullColour.png` (`1344×443`), `1200px`, `800px` | `logos/psychhub-logo-horizontal-full-colour.png` (and `-1200w.png`, `-800w.png`) | **READY** | Preferred default for website headers, portal top bars, wide banners, and auth screens on **light surfaces** (`#F8F6EF` Pearl, `#FFFFFF` White, `#F1F3F5` Muted). |
| **Light Logo (White / Reversed for Dark Surfaces)** | `PsychHub_FullLogo_White.png` (`1344×443`) | `logos/psychhub-logo-horizontal-white.png` | **READY** | **Required** for dark navy brand sections (`#0B1F3B`), dark hero banners, dark footers, and dark brand presentation areas. Never place the full-colour logo on dark navy. |
| **Dark Logo (Monochrome Navy)** | `PsychHub_FullLogo_Midnight_Navy.png` (`1344×443`) | `logos/psychhub-logo-horizontal-midnight-navy.png` | **READY** | Single-colour reproduction on Pearl (`#F8F6EF`) or White (`#FFFFFF`) where multi-colour printing/rendering is constrained (official documents, certificates, email footers). |
| **Monochrome Black Logo** | `PsychHub_FullLogo_Black.png` (`1344×443`) | `logos/psychhub-logo-horizontal-black.png` | **READY** | Strict black-and-white print, invoices, legal/consent PDF exports, and grayscale reproduction on white. |
| **Stacked Logo** | `PsychHub_Stacked_FullColour.png` (`1400×1350`) | `logos/non-authoritative/psychhub-logo-stacked-full-colour-crop-defect.png` | **HOLD (CROP DEFECT)** | Intended for centered, square, or portrait placements (e.g., auth cards, splash screens, certificates). **Blocked until designer supplies uncropped master** (face sliced off on top; severed face fragments next to `"PsychHub"` on bottom; asymmetric 429 px bottom margin). |
| **Symbol-Only Mark** | `PsychHub_Symbol_FullColour.png`, `White`, `Midnight_Navy`, `Black` (`395×440`) | `logos/non-authoritative/psychhub-symbol-*-crop-defect.png` | **HOLD (CROP DEFECT)** | Intended for compact contexts where full wordmark is illegible (`< 240 px`, collapsed sidebars, app icons, avatars). **Blocked until designer supplies uncropped master** (face profile and right hand tip sliced off at `x = 395 px`). |
| **Wordmark with Tagline** | `PsychHub_Wordmark_Tagline.png` (`941×241`) | `logos/non-authoritative/psychhub-wordmark-tagline-crop-defect.png` | **HOLD (CROP DEFECT)** | Intended for limited typographic-only contexts where the symbol is omitted. **Blocked until designer removes stray severed face/hand fragments** on left edge. |
| **Wordmark without Tagline** | *None supplied* | *Missing dependency* | **MISSING** | Referenced in Guidelines §02 for widths `< 240 px`. Requires designer delivery; do NOT crop tagline out of PNGs without approval. |
| **Application Icons** | `PsychHub_App_Icon_192.png`, `512.png`, `1024.png` | `icons/psychhub-app-icon-{192,512,1024}.png` | **HOLD (CONTRAST & CROP DEFECT)** | PWA manifest and app store icons. **Blocked** due to truncated symbol, dark navy head/hand disappearing into `#0B1F3B` background with jagged 1 px white matte halo, and oversized ~30% margin on `1024px`. |
| **Favicons** | `favicon.ico` (`16/32/48/64`), `PsychHub_Favicon_{16,32,64}.png` | `favicons/favicon.ico`, `favicons/psychhub-favicon-{16,32,64}.png` | **HOLD (CONTRAST & CROP DEFECT)** | Browser tab & bookmark icons. **Blocked** due to truncated symbol and poor small-size contrast (dark navy mark on dark navy fill). |

---

## 2. Background & Surface Pairing Rules (Light vs. Dark Separation)

Never confuse light-surface and dark-surface variants. Visual composite verification (`PH-IMPL-001`) confirmed that placing `psychhub-logo-horizontal-full-colour.png` onto `#0B1F3B` Midnight Navy causes the navy profile/wordmark to lose contrast **and** exposes a 1 px white anti-aliasing halo around every stroke.

| Surface Background | Hex | Approved Logo Variant | Prohibited Variants |
| --- | --- | --- | --- |
| **Pearl** (Primary light surface) | `#F8F6EF` | `psychhub-logo-horizontal-full-colour-*.png` (default) or `psychhub-logo-horizontal-midnight-navy.png` | `psychhub-logo-horizontal-white.png` |
| **Pure White** | `#FFFFFF` | `psychhub-logo-horizontal-full-colour-*.png` (default), `midnight-navy`, or `black` (B&W docs) | `psychhub-logo-horizontal-white.png` |
| **Muted Surface** | `#F1F3F5` | `psychhub-logo-horizontal-full-colour-*.png` or `psychhub-logo-horizontal-midnight-navy.png` | `psychhub-logo-horizontal-white.png` |
| **Midnight Navy** (Selective dark brand sections) | `#0B1F3B` | **`psychhub-logo-horizontal-white.png` ONLY** | Full-colour, Midnight Navy monochrome, Black monochrome |
| **Slate Blue** (Dark accent banners, if used) | `#2F4E73` | **`psychhub-logo-horizontal-white.png` ONLY** | Full-colour, Midnight Navy monochrome, Black monochrome |
| **Busy Photography / Gradients / Low Contrast** | Any | **Prohibited** — place logo on a clean solid Pearl, White, or Midnight Navy container | Full-colour or monochrome over busy imagery |

---

## 3. Clear Space, Proportions, and Minimum Sizing

From `PsychHub_Brand_Guidelines_v1.0.pdf` §02:

1. **Clear Space (`x`-unit)**:
   - Maintain unobstructed clear space around the complete logo equal to **at least the height of the capital letter `'P'` in `PsychHub`** on all four sides (`top`, `right`, `bottom`, `left`).
   - In the native `1344 × 443 px` horizontal lockup, capital `'P'` height is ~`156 px` (`~35%` of total logo height).
   - **Frontend CSS rule of thumb**: Apply padding around the logo container of at least `0.35 × rendered logo height` (e.g., for an `80 px` tall logo, maintain `>= 28 px` clear space; for a `48 px` tall navbar logo, maintain `>= 16 px` clear space — using `--ph-space-4` to `--ph-space-8`).
   - Do not allow navigation links, buttons, borders, badges, or imagery to intrude into this clear-space zone.
2. **Minimum Digital Size**:
   - **Full Horizontal Lockup (with tagline)**: **Minimum `240 px` wide** (which renders at `~79 px` tall at the native `3.034 : 1` aspect ratio).
   - **Below `240 px` wide** (e.g., narrow mobile top bars or collapsed dashboard sidebars): Guidelines §02 require switching to the **Symbol-only** mark or a **Wordmark without tagline**.
   - *Interim engineering note*: Because the supplied symbol crops are defective (`HOLD`) and no tagline-free wordmark exists, compact mobile/collapsed-sidebar placements `< 240 px` are **blocked on designer remediation** (see `BRAND_IMPLEMENTATION_REPORT.md` Decision `DEC-01` & `DEC-03`).
3. **Aspect Ratio Lock**:
   - Native horizontal aspect ratio is **`1344 / 443 ≈ 3.03386 : 1`**.
   - Always render with `height: auto` (or explicit `aspect-ratio: 1344 / 443` and `object-fit: contain`) so the mark is never stretched or compressed.
4. **Print Minimums**:
   - Proof at actual physical size before print release (only after clean vector masters are approved).

---

## 4. Portal-by-Portal Placement Guidance

| Surface / Portal | Primary Header / Sidebar Surface | Recommended Asset | Recommended Rendered Width | Notes |
| --- | --- | --- | --- | --- |
| **Public Website — Header** | Pearl (`#F8F6EF`) or White (`#FFFFFF`) | `psychhub-logo-horizontal-full-colour-800w.png` (or `-1200w.png` for 3× Retina) | `240 px – 300 px` | Never drop below `240 px` with tagline. |
| **Public Website — Dark Hero / Footer** | Midnight Navy (`#0B1F3B`) | `psychhub-logo-horizontal-white.png` | `240 px – 320 px` | Verified crisp on `#0B1F3B`. |
| **Client (Learner) Portal — Header / Sidebar** | White (`#FFFFFF`) or Pearl (`#F8F6EF`) | `psychhub-logo-horizontal-full-colour-800w.png` | `240 px` (expanded) | Collapsed rail (`< 240 px`) awaits remediated Symbol mark. |
| **Professional Portal — Header / Sidebar** | White (`#FFFFFF`) or Pearl (`#F8F6EF`) | `psychhub-logo-horizontal-full-colour-800w.png` | `240 px` (expanded) | Same identity foundation; denser workspace layout per §11. |
| **Admin Portal — Sidebar / Header** | Midnight Navy (`#0B1F3B`) or White (`#FFFFFF`) | `psychhub-logo-horizontal-white.png` (if dark navy sidebar) OR `full-colour-800w.png` (if light sidebar) | `240 px` (expanded) | Confirm sidebar polarity before implementation. |
| **Official Print / PDF Exports (Invoices, Certificates, Consent Forms)** | White (`#FFFFFF`) | `psychhub-logo-horizontal-midnight-navy.png` or `psychhub-logo-horizontal-black.png` | `>= 240 px` equivalent | Upgrade to clean vector SVG/PDF once master vectors are signed off. |

---

## 5. Correct and Incorrect Use (Do's & Don'ts)

### Do
- Use only the unmodified assets from `public/brand/logos/` (never `non-authoritative/`).
- Preserve original proportions (`3.034 : 1`) and approved colour relationships.
- Match logo polarity to background polarity: Full Colour / Navy on Light; White on Midnight Navy.
- Provide meaningful `alt="PsychHub — Learn • Connect • Thrive"` on informative logo images (or `alt="PsychHub"` when linking to home with an accessible label).

### Do Not
- **Do NOT** stretch, compress, skew, rotate, crop, or rearrange logo elements.
- **Do NOT** recolour the logo via CSS `filter`, tint overlays, or manual pixel edits.
- **Do NOT** add drop shadows, outer glows, bevels, strokes, gradients, or neon effects.
- **Do NOT** change the tagline text (`Learn • Connect • Thrive`), separator dots, spacing, leaf colours, or symbol geometry.
- **Do NOT** place the full-colour logo on Midnight Navy (`#0B1F3B`), dark banners, busy photography, or low-contrast backgrounds.
- **Do NOT** use `*-trace.svg`, `*-crop-defect.png`, or `*-upscaled.png` files in production builds.
- **Do NOT** invent new logo variations or manually reconstruct a vector logo without brand owner & designer sign-off.
