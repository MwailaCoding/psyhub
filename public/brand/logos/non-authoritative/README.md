# Non-Authoritative & Quarantined Logo Assets — DO NOT SHIP TO PRODUCTION

All files in this directory are unmodified copies of assets supplied in `PsychHub_Final_Brand_System_v1 (4).zip` that **failed production readiness checks** during audit `PH-IMPL-001`.

They are preserved here strictly for traceability and designer remediation reference:

1. **Automated Vector Traces (`*-trace.svg`)**:
   - Auto-traced from raster artwork (~109 KB, 5 uncleaned paths, 21,408+ coordinates).
   - `psychhub-logo-horizontal-full-colour-trace.svg` drops Soft Gold (`#D4A94F`) entirely, substituting `#C6C8C0` grey and four off-palette blues.
   - Explicitly flagged as non-authoritative in `README.txt` and Brand Guidelines §12.
2. **Crop-Defective Derived Assets (`*-crop-defect.png`)**:
   - The vertical split of the 1344×443 master raster occurred at `x = 395 px` instead of the transparent whitespace gap (`x = 436..458 px`).
   - All four symbol exports (`full-colour`, `white`, `midnight-navy`, `black`) have the right side of the human profile (nose, lips, chin) and hand tip truncated.
   - `psychhub-wordmark-tagline-crop-defect.png` carries the severed face/hand fragments on the far left of `"PsychHub"`.
   - `psychhub-logo-stacked-full-colour-crop-defect.png` combines both defective crops and has uneven vertical canvas padding (`429 px` empty bottom vs. `50 px` top).
3. **Digitally Upscaled Rasters (`*-1600w-upscaled.png`, `*-2400w-upscaled.png`)**:
   - Upscaled from the `1344×443 px` native master raster (`1.19×` and `1.79×`), adding blur and file bloat without genuine resolution gain.

**Production-safe logos** are located one level up in `public/brand/logos/`. See `docs/brand/BRAND_ASSET_INVENTORY.md` and `docs/brand/LOGO_USAGE_GUIDE.md`.
