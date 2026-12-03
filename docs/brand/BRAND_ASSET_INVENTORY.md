# PsychHub Brand Asset Inventory

- **Task ID**: `PH-IMPL-001`
- **Source Archive**: `PsychHub_Final_Brand_System_v1 (4).zip` (5,873,323 bytes)
- **Archive SHA-256**: `647c22b8f3b62dccf3d7ba7a785564960da9b7eb86883131e6b0f41b5c2c047e`
- **Preserved Archive Path**: `brand_source/archive/PsychHub_Final_Brand_System_v1 (4).zip`
- **Preserved Extracted Path**: `brand_source/extracted/`
- **Organized Frontend Path**: `public/brand/`
- **Total Entries Inspected / Extracted**: `39` files (0 font files; `07_Usage_Examples/` referenced in `README.txt` is not present in archive)
- **Original Artwork Integrity**: 100% intact (all 39 files preserved byte-for-byte; SHA-256 verified across source archive, extracted working directory, and `public/brand/`)

---

## 1. Readiness Summary by Status

| Readiness Status | Count | Description |
| --- | ---: | --- |
| **READY (Production Web)** | 6 | Complete geometry, verified alpha transparency, native (`1344×443`) or downscaled (`1200×396`, `800×264`) horizontal PNGs (`FullColour`, `White`, `Midnight Navy`, `Black`). |
| **READY (Tokens — Verify Gaps)** | 3 | `official_palette.json`, `design-tokens.json`, `psychhub-tokens.css` (plus prepared `public/brand/tokens/psychhub-tokens.css`). Working values valid; gaps documented in `BRAND_TOKEN_REFERENCE.md`. |
| **REFERENCE ONLY** | 9 | Authoritative raster JPG reference, Pearl cover PNG, 3 presentation JPGs, 2 Guidelines PDFs, 1 Primary Print Reference PDF, source `README.txt`. |
| **HOLD — CROP DEFECT** | 8 | 4 Symbol PNGs, 1 Wordmark PNG, 1 Stacked PNG, and 2 Print Reference PDFs (`Stacked`, `Symbol`) affected by vertical crop cut at `x = 395 px` (face profile extends to `x = 432 px`). |
| **HOLD — CONTRAST & CROP DEFECT** | 7 | 3 App Icons (`192`, `512`, `1024`) and 4 Favicons (`16`, `32`, `64`, `favicon.ico`) combining the truncated symbol with dark-on-dark contrast loss, 1 px white alpha-matte halo, and oversized padding on `1024`. |
| **HOLD — NON-AUTHORITATIVE TRACE** | 4 | 4 automated SVG traces (`~109 KB`, 5 uncleaned paths, 21,408+ coordinates). Full-colour trace drops Soft Gold `#D4A94F` completely. |
| **HOLD — UPSCALED RASTER** | 2 | `1600px` (`1.19×`) and `2400px` (`1.79×`) horizontal PNGs digitally upscaled beyond the `1344×443` native source raster. |
| **Total** | **39** | |

---

## 2. Complete Asset Inventory (All 39 Files)

### 2.1 Primary Horizontal Logos (`01_Logo_System/01_Primary/`)

| # | Original Path / Filename | Format | Dimensions | Size (Bytes) | Category | Background / Transparency | Intended Usage | Recommended Implementation Path (`public/brand/...`) | Status & Production Warnings |
| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| 1 | `01_Logo_System/01_Primary/PsychHub_Primary_Horizontal_FullColour.png` | PNG (RGBA) | `1344 × 443` | `450,843` (440.3 KB) | Primary Horizontal Logo (Dark text / Full colour) | Transparent (`70.07%` transparent, `5.31%` anti-aliased, `24.63%` opaque); corners `a=0` | Master light-surface web logo (Pearl `#F8F6EF` / White `#FFFFFF`) | `logos/psychhub-logo-horizontal-full-colour.png` | **READY.** Native source resolution. Light backgrounds only — residual white matte anti-aliasing (`rgb 253,253,253` at `a=0`) causes white halo if misused on dark backgrounds. |
| 2 | `01_Logo_System/01_Primary/PsychHub_Primary_Horizontal_1200px.png` | PNG (RGBA) | `1200 × 396` | `309,611` (302.4 KB) | Primary Horizontal Logo (Web 2× / High-DPI) | Transparent (`67.50%` transparent); corners `(0,0,0,0)` | High-DPI headers, hero banners on light surfaces | `logos/psychhub-logo-horizontal-full-colour-1200w.png` | **READY.** Downscaled cleanly from 1344 px (`ratio 3.0303` vs master `3.0339`, `<0.12%` rounding). Light surfaces only. |
| 3 | `01_Logo_System/01_Primary/PsychHub_Primary_Horizontal_800px.png` | PNG (RGBA) | `800 × 264` | `166,355` (162.5 KB) | Primary Horizontal Logo (Standard Web Header) | Transparent (`66.14%` transparent); corners `(0,0,0,0)` | Default public/portal navbar logo on light surfaces (render at `>= 240 px` wide) | `logos/psychhub-logo-horizontal-full-colour-800w.png` | **READY.** Optimal file size for standard `1×`/`2×` navigation bars (`240–400 px` CSS width). Light surfaces only. |
| 4 | `01_Logo_System/01_Primary/PsychHub_Primary_Horizontal_1600px.png` | PNG (RGBA) | `1600 × 527` | `490,656` (479.2 KB) | Primary Horizontal Logo (Upscaled) | Transparent (`67.84%` transparent); corners `(0,0,0,0)` | Superseded by native `1344px` until clean vector exists | `logos/non-authoritative/psychhub-logo-horizontal-full-colour-1600w-upscaled.png` | **HOLD — UPSCALED.** Interpolated `1.19×` above native `1344×443` master; softer edges and larger payload than master. |
| 5 | `01_Logo_System/01_Primary/PsychHub_Primary_Horizontal_2400px.png` | PNG (RGBA) | `2400 × 791` | `919,861` (898.3 KB) | Primary Horizontal Logo (Upscaled) | Transparent (`67.84%` transparent); corners `(0,0,0,0)` | Superseded by clean vector master once delivered | `logos/non-authoritative/psychhub-logo-horizontal-full-colour-2400w-upscaled.png` | **HOLD — UPSCALED.** Interpolated `1.79×` above native `1344×443` master; ~920 KB payload with no true detail gain. |
| 6 | `01_Logo_System/01_Primary/PsychHub_Primary_Horizontal_Vector_Trace.svg` | SVG (XML) | `viewBox="0 0 1344 443"` | `109,697` (107.1 KB) | Primary Horizontal Vector Trace | Transparent vector canvas | Designer cleanup reference only — NOT for production | `logos/non-authoritative/psychhub-logo-horizontal-full-colour-trace.svg` | **HOLD — NON-AUTHORITATIVE TRACE.** Automated trace (`5` paths, `21,408` numeric coords). **Missing Soft Gold `#D4A94F` entirely** — fills are `#C6C8C0`, `#617E95`, `#2B4968`, `#041F3E`, `#051A37`. Per `README.txt` & Guidelines §12, do not ship. |
| 7 | `01_Logo_System/01_Primary/PsychHub_Primary_on_White.jpg` | JPEG (RGB) | `2200 × 850` | `127,526` (124.5 KB) | Presentation Reference (White) | Opaque solid White `(255,255,255)` | Brand presentation / press / slide preview | `reference/psychhub-primary-on-white.jpg` | **REFERENCE ONLY.** Opaque JPEG; not suitable for dynamic web UI headers. |
| 8 | `01_Logo_System/01_Primary/PsychHub_Primary_on_Pearl.jpg` | JPEG (RGB) | `2200 × 850` | `127,568` (124.6 KB) | Presentation Reference (Pearl) | Opaque Pearl `(249,246,239)` (`#F9F6EF`) | Brand presentation / slide preview on Pearl | `reference/psychhub-primary-on-pearl.jpg` | **REFERENCE ONLY.** Opaque JPEG; JPEG rounding shifts Pearl 1 channel unit from `#F8F6EF` to `#F9F6EF`. |
| 9 | `01_Logo_System/01_Primary/PsychHub_Primary_on_Midnight_Navy.jpg` | JPEG (RGB) | `2200 × 850` | `141,376` (138.1 KB) | Presentation Reference (Dark Navy) | Opaque Midnight Navy `(11,31,58)` (`#0B1F3A`) | Reference proof showing approved all-white logo treatment on dark navy | `reference/psychhub-primary-on-midnight-navy.jpg` | **REFERENCE ONLY.** Opaque JPEG (1-unit JPEG blue shift from `#0B1F3B` to `#0B1F3A`). Confirms white monochrome lockup is the approved dark-section treatment. |
| 10 | `01_Logo_System/01_Primary/PsychHub_Primary_Logo_Print_Reference.pdf` | PDF | 1 page | `569,403` (556.1 KB) | Print Reference (Primary) | White page | Visual print reference only | `reference/PsychHub_Primary_Logo_Print_Reference.pdf` | **REFERENCE ONLY.** Contains raster reference; not editable vector print master (`README.txt`). |
| 11 | `01_Logo_System/01_Primary/PsychHub_Stacked_Logo_Print_Reference.pdf` | PDF | 1 page | `414,387` (404.7 KB) | Print Reference (Stacked) | White page | Traceability only | `reference/PsychHub_Stacked_Logo_Print_Reference.pdf` | **HOLD — CROP DEFECT.** Embeds the defective stacked PNG (truncated face profile on top + severed nose/lips fragment next to `"PsychHub"`). |
| 12 | `01_Logo_System/01_Primary/PsychHub_Symbol_Print_Reference.pdf` | PDF | 1 page | `202,370` (197.6 KB) | Print Reference (Symbol) | White page | Traceability only | `reference/PsychHub_Symbol_Print_Reference.pdf` | **HOLD — CROP DEFECT.** Embeds the truncated `395×440` symbol (face profile sliced off on right edge). |

### 2.2 Stacked, Symbol, and Wordmark Logos (`01_Logo_System/02–04/`)

| # | Original Path / Filename | Format | Dimensions | Size (Bytes) | Category | Background / Transparency | Intended Usage | Recommended Implementation Path (`public/brand/...`) | Status & Production Warnings |
| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| 13 | `01_Logo_System/02_Stacked/PsychHub_Stacked_FullColour.png` | PNG (RGBA) | `1400 × 1350` | `317,271` (309.8 KB) | Stacked Logo (Full colour) | Transparent (`90.64%` transparent); corners `(0,0,0,0)`; content bbox `[229,50,1170,921]` | Intended for square/portrait placements once remediated | `logos/non-authoritative/psychhub-logo-stacked-full-colour-crop-defect.png` | **HOLD — CROP DEFECT.** Built from both defective crops: (1) top symbol has face sliced off on right, (2) bottom wordmark has severed face/hand fragments to the left of `"P"` and `"L"`, (3) asymmetric vertical padding (`50 px` top vs `429 px` bottom empty space). |
| 14 | `01_Logo_System/03_Symbol/PsychHub_Symbol_FullColour.png` | PNG (RGBA) | `395 × 440` | `163,749` (159.9 KB) | Symbol-Only Logo (Full colour) | Transparent (`55.57%` transparent); corners `(254,254,254,0)` | Intended for small UI marks, avatars, icons once remediated | `logos/non-authoritative/psychhub-symbol-full-colour-crop-defect.png` | **HOLD — CROP DEFECT.** Cropped vertically at `x = 395 px` while symbol ink extends to `x = 432 px`. Nose, lips, chin, and right hand tip are truncated. |
| 15 | `01_Logo_System/04_Wordmark/PsychHub_Wordmark_Tagline.png` | PNG (RGBA) | `941 × 241` | `227,414` (222.1 KB) | Wordmark with Tagline | Transparent (`56.06%` transparent); corners `(254,254,254,0)` | Intended for limited symbol-free contexts once remediated | `logos/non-authoritative/psychhub-wordmark-tagline-crop-defect.png` | **HOLD — CROP DEFECT.** Contains severed nose/lips/chin and hand tip fragments floating on the far left of `"PsychHub"` and `"Learn"`. Also note: no tagline-free wordmark is supplied for `< 240 px` widths. |

### 2.3 Monochrome Logos (`01_Logo_System/05_Monochrome/`)

| # | Original Path / Filename | Format | Dimensions | Size (Bytes) | Category | Background / Transparency | Intended Usage | Recommended Implementation Path (`public/brand/...`) | Status & Production Warnings |
| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| 16 | `01_Logo_System/05_Monochrome/PsychHub_FullLogo_White.png` | PNG (RGBA) | `1344 × 443` | `71,493` (69.8 KB) | Light Logo / Monochrome White (Horizontal) | Transparent (`70.07%` transparent); opaque avg RGB `(255,255,255)`; corners `(255,255,255,0)` | **Primary dark-surface logo** (Midnight Navy `#0B1F3B` hero sections, dark footers, dark banners) | `logos/psychhub-logo-horizontal-white.png` | **READY.** Verified visually on Midnight Navy `#0B1F3B`: complete geometry, crisp edges, zero fringing. Dark backgrounds only. |
| 17 | `01_Logo_System/05_Monochrome/PsychHub_FullLogo_Midnight_Navy.png` | PNG (RGBA) | `1344 × 443` | `71,889` (70.2 KB) | Dark Logo / Monochrome Navy (Horizontal) | Transparent (`70.07%` transparent); opaque avg RGB `(10.9,31.2,59.4)` (`#0B1F3B`); corners `(11,31,59,0)` | Single-colour reproduction on Pearl `#F8F6EF` or White `#FFFFFF` (documents, email signatures, constrained layouts) | `logos/psychhub-logo-horizontal-midnight-navy.png` | **READY.** Verified visually on Pearl `#F8F6EF`: complete geometry, crisp edges, clean `#0B1F3B` fill. Light backgrounds only. |
| 18 | `01_Logo_System/05_Monochrome/PsychHub_FullLogo_Black.png` | PNG (RGBA) | `1344 × 443` | `68,785` (67.2 KB) | Dark Logo / Monochrome Black (Horizontal) | Transparent (`70.07%` transparent); opaque RGB `(0,0,0)`; corners `(0,0,0,0)` | Monochrome B&W print, invoices, fax, legal/official forms on white | `logos/psychhub-logo-horizontal-black.png` | **READY.** Verified visually on White `#FFFFFF`: complete geometry, crisp edges, exact `#000000` fill. |
| 19 | `01_Logo_System/05_Monochrome/PsychHub_FullLogo_White_Vector_Trace.svg` | SVG (XML) | `viewBox="0 0 1344 443"` | `109,697` (107.1 KB) | Monochrome White Vector Trace | Transparent vector canvas; 5 paths all `#FFFFFF` | Designer cleanup reference only | `logos/non-authoritative/psychhub-logo-horizontal-white-trace.svg` | **HOLD — NON-AUTHORITATIVE TRACE.** Identical uncleaned 109 KB auto-trace geometry (`README.txt` & §12). |
| 20 | `01_Logo_System/05_Monochrome/PsychHub_FullLogo_Navy_Vector_Trace.svg` | SVG (XML) | `viewBox="0 0 1344 443"` | `109,697` (107.1 KB) | Monochrome Navy Vector Trace | Transparent vector canvas; 5 paths all `#0B1F3B` | Designer cleanup reference only | `logos/non-authoritative/psychhub-logo-horizontal-navy-trace.svg` | **HOLD — NON-AUTHORITATIVE TRACE.** Identical uncleaned 109 KB auto-trace geometry (`README.txt` & §12). |
| 21 | `01_Logo_System/05_Monochrome/PsychHub_FullLogo_Black_Vector_Trace.svg` | SVG (XML) | `viewBox="0 0 1344 443"` | `109,697` (107.1 KB) | Monochrome Black Vector Trace | Transparent vector canvas; 5 paths all `#000000` | Designer cleanup reference only | `logos/non-authoritative/psychhub-logo-horizontal-black-trace.svg` | **HOLD — NON-AUTHORITATIVE TRACE.** Identical uncleaned 109 KB auto-trace geometry (`README.txt` & §12). |
| 22 | `01_Logo_System/05_Monochrome/PsychHub_Symbol_White.png` | PNG (RGBA) | `395 × 440` | `26,197` (25.6 KB) | Monochrome White Symbol | Transparent (`55.57%` transparent); opaque RGB `(255,255,255)` | Intended for dark compact UI marks once remediated | `logos/non-authoritative/psychhub-symbol-white-crop-defect.png` | **HOLD — CROP DEFECT.** Face profile and right hand tip truncated at `x = 395 px`. |
| 23 | `01_Logo_System/05_Monochrome/PsychHub_Symbol_Midnight_Navy.png` | PNG (RGBA) | `395 × 440` | `26,658` (26.0 KB) | Monochrome Navy Symbol | Transparent (`55.57%` transparent); opaque avg RGB `(11.0,31.1,59.2)` (`#0B1F3B`) | Intended for light compact UI marks once remediated | `logos/non-authoritative/psychhub-symbol-midnight-navy-crop-defect.png` | **HOLD — CROP DEFECT.** Face profile and right hand tip truncated at `x = 395 px`. |
| 24 | `01_Logo_System/05_Monochrome/PsychHub_Symbol_Black.png` | PNG (RGBA) | `395 × 440` | `23,790` (23.2 KB) | Monochrome Black Symbol | Transparent (`55.57%` transparent); opaque RGB `(0,0,0)` | Intended for B&W compact UI marks once remediated | `logos/non-authoritative/psychhub-symbol-black-crop-defect.png` | **HOLD — CROP DEFECT.** Face profile and right hand tip truncated at `x = 395 px`. |

### 2.4 Application Icons & Favicons (`02_App_Icons/`)

| # | Original Path / Filename | Format | Dimensions | Size (Bytes) | Category | Background / Transparency | Intended Usage | Recommended Implementation Path (`public/brand/...`) | Status & Production Warnings |
| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| 25 | `02_App_Icons/PsychHub_App_Icon_1024.png` | PNG (RGBA) | `1024 × 1024` | `127,874` (124.9 KB) | Application Icon (Store / Master) | **Opaque** RGBA (`0.0%` transparent); solid Midnight Navy `#0B1F3B` `(11,31,59,255)` | App store / high-res PWA icon once remediated | `icons/psychhub-app-icon-1024.png` | **HOLD — CONTRAST, CROP & SCALING DEFECT.** (1) Truncated symbol (`x=395`), (2) dark navy head/hand vanishes into `#0B1F3B` background with jagged 1 px white fringe halo, (3) symbol was pasted unscaled (~395×440) leaving ~30% empty border (smaller byte size than `512px`!). |
| 26 | `02_App_Icons/PsychHub_App_Icon_512.png` | PNG (RGBA) | `512 × 512` | `127,977` (125.0 KB) | Application Icon (PWA 512) | **Opaque** RGBA (`0.0%` transparent); solid Midnight Navy `#0B1F3B` `(11,31,59,255)` | `manifest.webmanifest` 512×512 icon once remediated | `icons/psychhub-app-icon-512.png` | **HOLD — CONTRAST & CROP DEFECT.** Truncated symbol + dark-on-dark contrast failure + visible 1 px white alpha-fringe halo. |
| 27 | `02_App_Icons/PsychHub_App_Icon_192.png` | PNG (RGBA) | `192 × 192` | `24,855` (24.3 KB) | Application Icon (PWA 192) | **Opaque** RGBA (`0.0%` transparent); solid Midnight Navy `#0B1F3B` `(11,31,59,255)` | `manifest.webmanifest` 192×192 icon once remediated | `icons/psychhub-app-icon-192.png` | **HOLD — CONTRAST & CROP DEFECT.** Truncated symbol + dark-on-dark contrast failure + white fringe halo. |
| 28 | `02_App_Icons/favicon.ico` | ICO (4× PNG) | `16×16`, `32×32`, `48×48`, `64×64` (32-bit) | `10,122` (9.9 KB) | Multi-size Browser Favicon | **Opaque** Midnight Navy `#0B1F3B` `(11,31,59,255)` across all 4 layers | Legacy/root `/favicon.ico` once remediated | `favicons/favicon.ico` | **HOLD — CONTRAST & CROP DEFECT.** All 4 embedded PNGs share the truncated symbol and low-contrast dark-on-dark rendering. |
| 29 | `02_App_Icons/PsychHub_Favicon_64.png` | PNG (RGBA) | `64 × 64` | `4,499` (4.4 KB) | Favicon PNG (64px) | **Opaque** RGBA (`0.0%` transparent); Midnight Navy `#0B1F3B` | High-DPI tab/shortcut icon once remediated | `favicons/psychhub-favicon-64.png` | **HOLD — CONTRAST & CROP DEFECT.** Truncated symbol + dark-on-dark contrast failure. |
| 30 | `02_App_Icons/PsychHub_Favicon_32.png` | PNG (RGBA) | `32 × 32` | `1,531` (1.5 KB) | Favicon PNG (32px) | **Opaque** RGBA (`0.0%` transparent); Midnight Navy `#0B1F3B` | Standard browser tab favicon once remediated | `favicons/psychhub-favicon-32.png` | **HOLD — CONTRAST & CROP DEFECT.** Truncated symbol + head/hand illegible at 32 px on navy. |
| 31 | `02_App_Icons/PsychHub_Favicon_16.png` | PNG (RGBA) | `16 × 16` | `566` (0.6 KB) | Favicon PNG (16px) | **Opaque** RGBA (`0.0%` transparent); Midnight Navy `#0B1F3B` | Classic browser tab favicon once remediated | `favicons/psychhub-favicon-16.png` | **HOLD — CONTRAST & CROP DEFECT.** Truncated symbol + head/hand indistinguishable at 16 px on navy. |

### 2.5 Brand Guidelines, Foundations, Design Tokens, Reference & README

| # | Original Path / Filename | Format | Dimensions / Pages | Size (Bytes) | Category | Background / Transparency | Intended Usage | Recommended Implementation Path (`public/brand/...`) | Status & Production Warnings |
| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| 32 | `03_Brand_Guidelines/PsychHub_Brand_Guidelines_v1.0.pdf` | PDF | 5 pages | `395,246` (386.0 KB) | Brand Guidelines | White/Pearl pages | Governance reference | `reference/PsychHub_Brand_Guidelines_v1.0.pdf` | **REFERENCE ONLY.** Authoritative v1.0 identity & usage rules. |
| 33 | `03_Brand_Guidelines/PsychHub_Logo_Usage_Quick_Reference.pdf` | PDF | 1 page | `162,068` (158.3 KB) | Logo Quick Reference | White/Pearl page | Quick-check reference | `reference/PsychHub_Logo_Usage_Quick_Reference.pdf` | **REFERENCE ONLY.** Summarizes logo lockups, palette, and vector trace warning. |
| 34 | `04_Brand_Foundations/official_palette.json` | JSON | 45 lines | `1,062` (1.0 KB) | Official Palette Source | N/A (text) | Source of truth for 5 core brand colors & rules | `tokens/official-palette.json` | **READY (VERIFY GAPS).** Minor role wording variance vs Guidelines §03; working hexes pending final vector verification. |
| 35 | `05_Design_Tokens/design-tokens.json` | JSON | 66 lines | `1,060` (1.0 KB) | Design Tokens Source | N/A (text) | Source of truth for colors, fonts, weights, spacing, radius, appearance | `tokens/design-tokens.json` | **READY (VERIFY GAPS).** Missing semantic status colors, shadows, breakpoints, and responsive type scale mentioned in Guidelines §04 & §09. |
| 36 | `05_Design_Tokens/psychhub-tokens.css` | CSS | 14 lines | `437` (0.4 KB) | Starter CSS Variables | N/A (text) | Source CSS reference (expanded cleanly in `tokens/psychhub-tokens.css`) | `tokens/psychhub-tokens.source.css` | **READY (INCOMPLETE).** Omits `spacing`, `radius`, and `font-weight` tokens defined in `design-tokens.json`. Prepared frontend CSS adds them at `public/brand/tokens/psychhub-tokens.css`. |
| 37 | `06_Reference_Artwork/PsychHub_Approved_Logo_Reference.jpg` | JPEG (RGB) | `1344 × 443` | `150,396` (146.9 KB) | Authoritative Visual Reference | Opaque near-white `(253,253,253)` | Master visual truth until designer vector sign-off (`README.txt`) | `reference/psychhub-approved-logo-reference.jpg` | **REFERENCE ONLY.** Authoritative source image from which all transparent PNGs and traces were derived. |
| 38 | `06_Reference_Artwork/cover_logo.png` | PNG (RGBA) | `1600 × 500` | `286,607` (279.9 KB) | Cover / Banner Reference | **Opaque** RGBA (`0.0%` transparent); exact Pearl `#F8F6EF` `(248,246,239,255)` | Cover artwork reference for Guidelines PDF / Pearl banners | `reference/psychhub-cover-logo-pearl.png` | **REFERENCE ONLY.** Full-bleed opaque Pearl rectangle; clean uncropped horizontal logo inside. |
| 39 | `README.txt` | Plain Text | 25 lines | `1,656` (1.6 KB) | Package Manifest & Production Notice | N/A (text) | Governance provenance & vector production warning | `reference/README.source.txt` | **REFERENCE ONLY.** References `07_Usage_Examples`, which is absent from the archive. |

---

## 3. Missing Assets & Unsupplied Dependencies

| Missing Item | Referenced By | Impact |
| --- | --- | --- |
| **Manrope font files** (400, 500, 600, 700, 800) | Guidelines §04, `design-tokens.json` | Must be loaded via `next/font/google` or self-hosted WOFF2 in `public/brand/fonts/`. |
| **Inter font files** (400, 500, 600, 700) | Guidelines §04, `design-tokens.json` | Must be loaded via `next/font/google` or self-hosted WOFF2 in `public/brand/fonts/`. |
| **Clean editable master vector files (`.ai`, `.eps`, clean `.svg`)** | `README.txt`, Guidelines §12 | Required before large-format print, trademark filing, crisp Retina SVG headers, and final public release. |
| **Wordmark without tagline** | Guidelines §02 (`< 240 px` rule) | No tagline-free wordmark exists for narrow headers (`< 240 px`). |
| **Cleanly cropped Symbol, Wordmark & Stacked masters** | Guidelines §02 | All supplied crops (15 files incl. icons/favicons/PDFs) suffer from the `x = 395 px` slice defect. |
| **Apple Touch Icon (`180×180`), Maskable PWA Icon, SVG Favicon** | Modern web / Next.js metadata standards | Required for iOS Home Screen, Android adaptive PWA icons, and crisp browser tabs. |
| **`07_Usage_Examples/` folder** | `README.txt` line 20 | Reserved folder omitted from archive (0 files). |

---

## 4. SHA-256 Integrity Verification Manifest

Every extracted file in `brand_source/extracted/` and its corresponding copy in `public/brand/` share the exact SHA-256 digest below:

| File | SHA-256 |
| --- | --- |
| `PsychHub_Final_Brand_System_v1 (4).zip` | `647c22b8f3b62dccf3d7ba7a785564960da9b7eb86883131e6b0f41b5c2c047e` |
| `PsychHub_Primary_Horizontal_FullColour.png` | `3ff6a2b3f02a5a0023c92cdfec9fcb0a37e579cd7ddb5c4107adcf9cae699c96` |
| `PsychHub_Primary_Horizontal_1200px.png` | `9117b93a76cd0fe5812762ccd68fed166bc6d1ee881938f5e698855ebd0d7171` |
| `PsychHub_Primary_Horizontal_800px.png` | `642297741d2d05b34e800bd9a0d72b18d5cc05d0c1be8a7e80ae9820af81e9e1` |
| `PsychHub_Primary_Horizontal_1600px.png` | `313e99ab37a9013ad19667c330aec0014e1b73eb13a5905fb822202adb1e6d58` |
| `PsychHub_Primary_Horizontal_2400px.png` | `29d9a3ae839d78618ad30169452cad1742c03710c5fc96988c38dd72de4de47b` |
| `PsychHub_FullLogo_White.png` | `174fe4727ace54e27cbc9decd524b1fa9b6a9196c58f8ce0af4e9fb904f0904a` |
| `PsychHub_FullLogo_Midnight_Navy.png` | `5b50cf07e77d78372fbfe6603e7c39249b9789b1d95d9df309d9278ec5591ff9` |
| `PsychHub_FullLogo_Black.png` | `69d28348129adfa468003f39aedb2483555412a602e42337520e34b3cafa9807` |
| `PsychHub_Primary_Horizontal_Vector_Trace.svg` | `744f139c76d7bb99991566fc172c869aa59e80bfbfaad95b27f8b6b00c501f1d` |
| `PsychHub_FullLogo_White_Vector_Trace.svg` | `d2cdb82a8fc086321e81004c0fb1219fe54354a4946fb7032808108e61f71584` |
| `PsychHub_FullLogo_Navy_Vector_Trace.svg` | `fe62998ffd9dc0a9b5aa7ed32d805e5326bdc5d2926bffb4f12308b09206f8a7` |
| `PsychHub_FullLogo_Black_Vector_Trace.svg` | `9f3663b3c4500cb8c3f8b98878c5d57f7ed57e9bcb11c10b8801d0b3142b2d86` |
| `PsychHub_Stacked_FullColour.png` | `93d107e299382d114068bcd9e7036ca26c5607fdece84a3f08402032d653b7e8` |
| `PsychHub_Symbol_FullColour.png` | `c21debaa23cfce773762ca84ddfe07e459aa4d0cbc0a1883fd1458b1ded1ca75` |
| `PsychHub_Symbol_White.png` | `b478977748eb206d02277ce2a89be2767a65d3156f12c18a67915f176280b349` |
| `PsychHub_Symbol_Midnight_Navy.png` | `7186e1c0f2f11ba5110218d980ed35e21a242487a04c531e0d69b3c0749cd8f6` |
| `PsychHub_Symbol_Black.png` | `b4223ba1f8738946ecf90b076d816ec24b21aa365a3feb86e4c0494f6170f8b2` |
| `PsychHub_Wordmark_Tagline.png` | `d13f80638706c9d462fff2fc06c72298f3031220bcc2e00e525c48362e8fe13c` |
| `PsychHub_App_Icon_1024.png` | `deb97e437018937fb466f463ff06314748aaad51d67138f2635deb7885ac5200` |
| `PsychHub_App_Icon_512.png` | `e7e7a5751793faebfadecb52b04855e0632844a0ae23d67323f77fb48d71d980` |
| `PsychHub_App_Icon_192.png` | `2e3dbcea47186a0453dc52fe51fef561d7317cd661bfcb89746d26cbeaac481d` |
| `favicon.ico` | `bcca25331916d9d342c71b5c1fa3e7df95053898cbfcff031b54509c4121efa5` |
| `PsychHub_Favicon_64.png` | `f6a15af8e4e52a9139de10724c8647882d72594c641a7793cd9490f02093dae5` |
| `PsychHub_Favicon_32.png` | `7139fae8a6dd7879c89030e93ae262b54e67575d6bb5640c48e3808709b0a538` |
| `PsychHub_Favicon_16.png` | `dc88dc9b3faf7dd80f2d427d2103b6252e82cb07f5f67d3a10daf41ca3d18162` |
| `official_palette.json` | `fb80237aa905d23995d30d873702957bcdbb704a322ba3c842eb60bc91758f86` |
| `design-tokens.json` | `903aaf8f418aeaabbb580aae196469014c13856d4f195d65ad4dc34ba9d557bc` |
| `psychhub-tokens.css` (source) | `73df0b8d71a0596f003ae962efc062e01c8749992488495b5ebe797f96f92e26` |
| `PsychHub_Approved_Logo_Reference.jpg` | `e4e4ea0af6f79862b6f62e3b47db5a515faf6d65ff0d44401a0efd07cf7780e0` |
| `cover_logo.png` | `712b281cf26a5e23b4f13500b9ee19da608a1f28ab4ca4882d5820dd5fac502f` |
| `PsychHub_Primary_on_White.jpg` | `655618d26ad5357b931ad35a4a704a666b44a7b164a31d4bfa3d95899385d9d6` |
| `PsychHub_Primary_on_Pearl.jpg` | `ec1ff9cfc78fa8caac4c0833fa3725288d87a2d58f04c1b5966253be6fe25bea` |
| `PsychHub_Primary_on_Midnight_Navy.jpg` | `a3695aeff72987708d568ac3dc7da657387654c2e5a66d27a8da5f91f1e2f077` |
| `PsychHub_Brand_Guidelines_v1.0.pdf` | `d5af03ffe7f61af65f3620a4b12b4e344e4aa9b2a16beae872309edaf2b641e7` |
| `PsychHub_Logo_Usage_Quick_Reference.pdf` | `0ce04eee66a344bdf47c4f3f7dac2d5f3e9ee46b40f516446b5623bb3c1ce9d8` |
| `PsychHub_Primary_Logo_Print_Reference.pdf` | `8b7de3fa2af5783969562af7e60f1ee85067bd6fef11afff505aa34b717cd3d8` |
| `PsychHub_Stacked_Logo_Print_Reference.pdf` | `980c30efa545391969ab4faec9a73bcf1947883e23b3d48e7d46c35fb1ec298f` |
| `PsychHub_Symbol_Print_Reference.pdf` | `de29f8ae820a9a5c2bb38f9ef8c86c8e0cf17051a08113baff104feedf1d7899` |
| `README.txt` | `49e26e1bfcfad2e46400705cc374b9ce8f21887262e45141bdff03057db57433` |
