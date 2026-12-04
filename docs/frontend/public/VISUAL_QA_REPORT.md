# PsychHub Public-Facing Website (`PH-FE-002`) — Visual QA Report

- **Date**: `2026-12-04`
- **Verified Server**: Production `next start` (`http://localhost:3000`)
- **Viewports Checked**: Desktop (`1280×900`), Tablet (`768×1024`), Mobile (`375×812`)
- **Screenshot Archive**: `docs/frontend/public/screenshots/`

---

## 1. Visual & Brand Compliance Matrix

| Check | Result | Verification Evidence |
| :--- | :---: | :--- |
| Official 5-colour brand palette (`#0B1F3B`, `#2F4E73`, `#D4A94F`, `#F8F6EF`, `#A7B7C7`) | **PASS** | Inspected across `PUB-01`–`PUB-13` screenshots; WCAG AA Slate Blue + Soft Gold underline (`CONFLICT-06`) confirmed |
| Self-hosted `Manrope` (`h1`–`h4`) & `Inter` (`body`) | **PASS** | WOFF2 assets served `HTTP 200` locally; zero external `fonts.googleapis.com` requests |
| Horizontal BrandLogo integrity & footer polarity | **PASS** | Light header logo (`>= 240px`), dark Midnight Navy footer uses white logo (`240×79`); `badImgs: []` |
| Desktop (`1280×900`) zero horizontal overflow | **PASS** | All 13 routes measured `<= 1280px` (`1265px`/`1280px`) |
| Tablet (`768×1024`) responsive transition | **PASS** | `/services`, `/faqs`, `/contact` measured `753px <= 768px`; header swaps cleanly to menu button |
| Mobile (`375×812`) stacking & drawer controls | **PASS** | `/`, `/professionals`, `/terms`, `/faqs`, `/contact` measured `360px <= 375px`; mobile drawer, `<select>` TOC/categories & `"Filters"` button verified |
| Bespoke brand-palette artwork & zero quarantined/AI photos | **PASS** | Inline React botanical SVG compositions rendered cleanly across heroes, cards, covers & `PUB-13` signpost |

---

## 2. Captured Reference Screenshots (`docs/frontend/public/screenshots/`)

### Initial Production QA (`next start`)
- `PUB-01_desktop.png` / `PUB-01_home_desktop.png` / `PUB-01_tablet.png` / `PUB-01_mobile.png`
- `PUB-02_about_desktop.png`
- `PUB-03_services_desktop.png`
- `PUB-04_professionals_desktop.png`
- `PUB-05_professional_profile_desktop.png`
- `PUB-06_programmes_desktop.png`
- `PUB-07_programme_detail_desktop.png`
- `PUB-08_how_it_works_desktop.png`
- `PUB-09_faqs_desktop.png` / `PUB-09_faqs_mobile.png`
- `PUB-10_contact_desktop.png` / `PUB-10_contact_tablet.png` / `PUB-10_contact_mobile.png`
- `PUB-11_privacy_desktop.png`
- `PUB-12_terms_desktop.png`
- `PUB-13_404_desktop.png`

### v2 Glassmorphism, Tight Spacing & Populated Dev-Preview QA (`next dev`)
- `v2_PUB-01_home_desktop.png` / `v2_PUB-01_home_mobile.png`
- `v2_PUB-02_about_desktop.png`
- `v2_PUB-03_services_desktop.png`
- `v2_PUB-04_directory_populated_desktop.png` (verified via 1-click Dev Preview on `500`)
- `v2_PUB-05_profile_populated_desktop.png`
- `v2_PUB-06_programmes_populated_desktop.png` (verified via 1-click Dev Preview on `500`)
- `v2_PUB-07_detail_populated_desktop.png`
- `v2_PUB-08_how_it_works_desktop.png`
- `v2_PUB-09_faqs_desktop.png`

### v3 Minimalist Navbar, Therapeutic Typography & Pre-Portal QA (`next dev`)
- `v3_PUB-01_home_desktop.png` / `v3_PUB-01_home_mobile.png`
- `v3_PUB-02_about_desktop.png`
- `v3_PUB-04_directory_desktop.png`
- `v3_PUB-06_programmes_desktop.png`
- `v3_register_desktop.png`
