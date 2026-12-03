# PsychHub Brand Fonts — Acquisition Dependency

No font binary files (`.woff2`, `.ttf`, `.otf`) were included in `PsychHub_Final_Brand_System_v1 (4).zip`.

## Required Official Typefaces

| Role | Family | Approved Weights | License |
| --- | --- | --- | --- |
| Display & Headings | **Manrope** | `400`, `500`, `600`, `700`, `800` | SIL Open Font License 1.1 (OFL) |
| Body & UI Interface | **Inter** | `400`, `500`, `600`, `700` | SIL Open Font License 1.1 (OFL) |

## Recommended Frontend Loading Strategy

- **Primary (Next.js App Router — Guidelines §09 stack)**: Use `next/font/google` (`Manrope` and `Inter`) with CSS variables (`--font-manrope`, `--font-inter`) and `display: "swap"`. Next.js automatically downloads and self-hosts optimized WOFF2 subsets at build time with zero runtime Google Fonts requests (privacy-safe for healthcare/mental-health portals).
- **Alternative (Air-gapped / Self-hosted WOFF2)**: Download official variable or static `.woff2` files via `@fontsource-variable/manrope` + `@fontsource-variable/inter` (or Google Fonts / official GitHub releases) and commit them into this `public/brand/fonts/` directory with `@font-face` declarations.

See `docs/brand/BRAND_TOKEN_REFERENCE.md` and `docs/brand/BRAND_IMPLEMENTATION_REPORT.md` for complete loading specifications.
