# PsychHub Public-Facing Website (`PH-FE-002`) — Visual Reference Analysis

- **Task**: `PH-FE-002` (Agent 1 — Reference and Design Analyst)
- **Date**: `2026-12-03`
- **Visual Sources Inspected**: All `13 / 13` PNGs in `docs/references/public-website/screens/` (`PUB-01`–`PUB-13`)
- **Functional & Brand Authorities**: `PH-FE-02-PUB-UIUX-001` v1.0, `docs/brand/{BRAND_TOKEN_REFERENCE,LOGO_USAGE_GUIDE,BRAND_DECISION_REGISTER}.md`, `frontend/styles/{psychhub-tokens,ui-extension-tokens}.css`

---

## 1. Global Visual System, Tokens & Shared Shell Anatomy

### 1.1 Surface Color Polarity & Official Brand Tokens

All styling MUST reference CSS custom properties / Tailwind `@theme` bindings in `frontend/styles/psychhub-tokens.css`, `frontend/styles/ui-extension-tokens.css`, and `frontend/app/globals.css`. **Zero hardcoded hex codes in page components and zero unapproved brand colours.**

| Visual Surface / Role in Mockups | Official Token Name | CSS Variable | Hex | WCAG 2.2 AA Rule |
| :--- | :--- | :--- | :--- | :--- |
| **Page Canvas** (default light background across all 13 screens) | **Pearl** | `--ph-color-pearl` | `#F8F6EF` | Primary light canvas (`appearance.mode: "hybrid"`). |
| **Cards, Form Panels, Search Bars, Sticky TOC, Filter Sidebars** | **White Surface** | `--ph-color-surface-white` | `#FFFFFF` | Elevated content surfaces; pair with `--ph-color-border` (`#E1E5EA`) and `--ph-ui-shadow-sm`/`md`. |
| **Dark Hero/Pro Banners & Global Footer** | **Midnight Navy** | `--ph-color-midnight-navy` | `#0B1F3B` | Selective dark bands (`PUB-01`, `PUB-02`, `PUB-03`, `PUB-06`, `PUB-07`, and global footer). |
| **Primary Headings, Nav Links, Primary Filled Buttons** | **Midnight Navy** | `--ph-color-midnight-navy` | `#0B1F3B` | `15.25:1` on Pearl, `16.49:1` on White (`PASS AAA`). |
| **Secondary Headings, Links, Botanical Accents** | **Slate Blue** | `--ph-color-slate-blue` | `#2F4E73` | `7.90:1` on Pearl, `8.54:1` on White (`PASS AAA`). |
| **Body Copy & Default UI Text** | **Primary Text** | `--ph-color-text-primary` | `#172335` | `14.62:1` on Pearl, `15.81:1` on White (`PASS AAA`). |
| **Subtitles, Metadata, Captions, Placeholders** | **Secondary Text** | `--ph-color-text-secondary` | `#5D6875` | `5.25:1` on Pearl, `5.67:1` on White (`PASS AA`). |
| **Accents, Eyebrow Dashes, Active Nav Underline, Dark-Surface CTA Buttons** | **Soft Gold** | `--ph-color-soft-gold` | `#D4A94F` | **Accent only.** Safe on `#0B1F3B` (`7.53:1`). **Fails** as text on Pearl (`2.03:1`) and White (`2.19:1`) — see `CONFLICT-06`. |
| **Supporting Text / Dividers on Dark Navy** | **Cool Grey** | `--ph-color-cool-grey` | `#A7B7C7` | `8.04:1` on `#0B1F3B`. **Never** use as text on Pearl/White (`1.90:1`). |
| **Subtle Neutral Panels, Inactive Pill Backgrounds** | **Muted Surface** | `--ph-color-surface-muted` | `#F1F3F5` | Secondary containers, trust strips, skeletons. |
| **Card & Table Structural Dividers** | **Default Border** | `--ph-color-border` | `#E1E5EA` | Decorative card outlines only (`1.27:1` on White). |
| **Interactive Form Control Borders & Focus Ring** | **UI Input Border / Focus Ring** | `--ph-ui-input-border` / `--ph-ui-focus-ring` | `#5D6875` / `#2F4E73` | `>= 3.0:1` non-text contrast per WCAG 2.2 SC 1.4.11 (`CONFLICT-06`). |
| **Verified / Free Badges** | **UI Success Tokens** | `--ph-ui-success-bg` / `--ph-ui-success-text` | `#ECFDF3` / `#065F46` | `>= 4.5:1` accessible green badge pairing (matching `PUB-05` Verified badge & `PUB-06` Free label). |

> **Soft Tinted Pillar Cards (`PUB-01`–`PUB-08`, `PUB-11`–`PUB-12`)**: Mockups render subtle cool-blue and warm-amber card tints for the two product pillars (*Professional Support* vs *Learning Programmes*). Implement these cleanly using low-opacity alpha washes over `--ph-color-surface-white` / `--ph-color-pearl` derived from approved tokens (`color-mix(in srgb, var(--ph-color-slate-blue) 8%, var(--ph-color-surface-white))` and `color-mix(in srgb, var(--ph-color-soft-gold) 12%, var(--ph-color-surface-white))`) rather than inventing unapproved hex codes.

> **Hero Gold Headline Words (`CONFLICT-06`)**: Mockups display hero accent words (e.g., `"deserves space."`, `"PsychHub."`, `"that page."`) in gold over Pearl. Because `#D4A94F` on `#F8F6EF` is `2.03:1` (fails WCAG 2.2 AA `3.0:1` large-text threshold), render emphasized hero phrases in `--ph-color-slate-blue` (`#2F4E73`, `7.90:1`) paired with a decorative `--ph-color-soft-gold` (`#D4A94F`) underline/rule, unless Product Owner grants an explicit Gate C visual waiver.

### 1.2 Typography Hierarchy (`Manrope` + `Inter`)

Self-hosted at build time via `next/font/google` in `frontend/app/layout.tsx` (`--ph-font-display` for `Manrope` 400–800; `--ph-font-body` for `Inter` 400–700):

| Role | Font Family | CSS Token | Size Range (`ui-extension-tokens.css`) | Weight | Color Token |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **Hero Display** (`PUB-01`, `PUB-13`) | Manrope | `--ph-type-display` | `48–64px` (clamp `3rem`–`4rem`), `lh 1.1` | `700`/`800` | `--ph-color-midnight-navy` |
| **Page H1** (`PUB-02`–`PUB-12`) | Manrope | `--ph-type-h1` | `36–44px` (clamp `2.25rem`–`2.75rem`), `lh 1.15` | `700`/`800` | `--ph-color-midnight-navy` |
| **Major Section H2** | Manrope | `--ph-type-h2` | `28–36px` (clamp `1.75rem`–`2.25rem`), `lh 1.2` | `700` | `--ph-color-midnight-navy` |
| **Card / Pillar H3** | Manrope | `--ph-type-h3` | `22–28px` (clamp `1.375rem`–`1.75rem`), `lh 1.25` | `700` | `--ph-color-midnight-navy` |
| **Sub-card / Sidebar H4** | Manrope | `--ph-type-h4` | `18–22px` (clamp `1.125rem`–`1.375rem`), `lh 1.3` | `600`/`700` | `--ph-color-midnight-navy` |
| **Body & Lead Paragraphs** | Inter | `--ph-type-body` | `15–17px` (`0.9375rem`–`1.0625rem`), `lh 1.6` | `400`/`500` | `--ph-color-text-primary` |
| **Eyebrows, Meta, Badges, Nav** | Inter | `--ph-type-supporting` | `13–14px` (`0.8125rem`–`0.875rem`), `lh 1.4` | `500`/`600` | `--ph-color-text-secondary` (or `#0B1F3B` for nav/eyebrow) |

### 1.3 Spacing, Containers & Radii

- **Base Grid**: `4px` unit (`--ph-space-1` = `4px` to `--ph-space-16` = `64px`); 8-point vertical section rhythm (`48px–64px` section padding on desktop, `32px–40px` on tablet/mobile).
- **Container Max Width**: `max-w-7xl` (`1280px`) with `px-4 sm:px-6 lg:px-8` gutters. Legal reading column (`PUB-11`, `PUB-12`) max prose width `65ch–75ch`.
- **Border Radii**: `--ph-radius-sm` (`6px`) for inputs/tags/badges; `--ph-radius-md` (`10px`) for buttons/dropdowns/alerts (pill `rounded-full` for primary/secondary marketing CTAs matching mockups); `--ph-radius-lg` (`16px`–`20px` per Spec §5) for standard cards and sidebars; `--ph-radius-xl` (`24px`) for hero callout panels and dark CTA banners.

### 1.4 Global Header & Footer Anatomy

#### Global Header (`<PublicHeader />`)
- **Surface**: `--ph-color-surface-white` (`#FFFFFF`) or `--ph-color-pearl` (`#F8F6EF`) sticky/top bar (`h-18`–`h-20`, bottom `1px` `--ph-color-border`).
- **Left**: `<BrandLogo surface="pearl" width={240–260} />` linking to `/` (`aria-label="PsychHub Home"`). **Never** drop below `240px` width (`CONFLICT-05`).
- **Center (Desktop `>= 1024px`)**: 8 horizontal navigation links (`14px`, `Inter Medium`, `--ph-color-midnight-navy`):
  1. `Home` (`/`)
  2. `About` (`/about`)
  3. `Services v` (`/services` + accessible dropdown: *Services Overview*, *Professional Support*, *Learning & Growth* — `CONFLICT-13`)
  4. `Find a Professional` (`/professionals`)
  5. `Programmes` (`/programmes`)
  6. `How It Works` (`/how-it-works`)
  7. `FAQs` (`/faqs`)
  8. `Contact` (`/contact`)
  - **Active indicator**: `2px` bottom `--ph-color-soft-gold` (`#D4A94F`) underline + `font-semibold` `--ph-color-midnight-navy` text.
- **Right**: `Sign In` (outline pill button -> `/login`) and `Create Account` (solid `--ph-color-midnight-navy` pill button with white text -> `/register`).

#### Global Footer (`<PublicFooter />`)
- **Surface**: `--ph-color-midnight-navy` (`#0B1F3B`) with `--ph-color-surface-white` / `--ph-color-cool-grey` text (`14px`).
- **Left Brand Column**: `<BrandLogo surface="navy" width={240} />` (monochrome `psychhub-logo-horizontal-white.png` per `BRAND-DEC-07` / `CONFLICT-05`) + tagline *"Mental wellness support and learning, in one place."* + vertical `1px` Cool Grey (`rgba(167,183,199,0.25)`) divider on desktop. **Omit** decorative LinkedIn/Instagram/YouTube icons per Spec §4 (`CONFLICT-12`).
- **4 Link Columns (Desktop)**:
  - **Explore**: `Home` (`/`), `About PsychHub` (`/about`), `Services` (`/services`), `Find a Professional` (`/professionals`), `Programmes` (`/programmes`)
  - **Platform**: `How It Works` (`/how-it-works`), `FAQs` (`/faqs`), `Create Account` (`/register`), `Sign In` (`/login`)
  - **Support**: `Contact Us` (`/contact`), `FAQs & Help` (`/faqs` — resolved from `Help Centre` per `CONFLICT-12`)
  - **Legal**: `Privacy Notice` (`/privacy` — resolved from `Privacy Policy`), `Terms & Policies` (`/terms` — resolved from `Terms of Service`)
- **Bottom Legal Bar**: Horizontal divider + centered `"© 2026 PsychHub. All rights reserved."` (`CONFLICT-12`).
- *Note*: `PUB-08` mockup's 3-column footer and missing `"How It Works"` nav link are corrected by using this shared shell (`CONFLICT-10`).

---

## 2. Screen-by-Screen Visual & Layout Breakdown (`PUB-01` – `PUB-13`)

### `PUB-01` — Homepage (`/`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-01_homepage.png` (`1024 × 1536`, `2:3` portrait composite)
- **Approval Status**: Explicitly approved (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical 8-link nav (`Home` active with gold underline) + `Sign In` / `Create Account`.
  2. **Asymmetric Split Hero (Pearl `#F8F6EF` + soft Slate/Gold organic wash)**:
     - Left: Eyebrow `"LEARN • CONNECT • THRIVE"`, Display H1 `"Your mental wellbeing deserves space."`, subtitle *"Discover professional support and learning experiences that help you navigate life, understand yourself and grow."*, primary CTA `"Find a Professional →"` (Midnight Navy pill -> `/professionals`), secondary CTA `"Explore Programmes →"` (outline pill -> `/programmes`), tertiary text link `"How PsychHub Works →"` (`/how-it-works`).
     - Right: Bespoke minimalist line-art human profile with Slate Blue & Soft Gold botanical leaves (`<BotanicalHeroArt variant="profile" />`).
  3. **What is PsychHub? (Centered Intro + 2-Column Pillar Cards)**:
     - Centered H2 `"What is PsychHub?"` flanked by thin horizontal `--ph-color-soft-gold` accent rules + concise two-line subtitle.
     - 2 equal cards (`rounded-2xl` / `20px`, subtle cool-blue vs warm-gold corner wave SVGs):
       - *Professional Support* (users icon, description, `"Find a Professional →"` -> `/professionals`)
       - *Learning Programmes* (book icon, description, `"Explore Programmes →"` -> `/programmes`)
  4. **How PsychHub Works (2-Column 3-Step Visual Strips)**:
     - Centered H2 `"How PsychHub Works"` + subtitle *"Get support or learn at your own pace in a few simple steps."*
     - Left panel (`Get Professional Support` Slate Blue pill badge): Steps `1. Find a professional that fits your needs.` -> `2. Choose a session time and book.` -> `3. Meet online and get the support you need.` (with search, calendar, video line icons + right arrows).
     - Right panel (`Explore Programmes` Soft Gold pill badge): Steps `1. Browse available programmes.` -> `2. Enrol and learn at your own pace.` -> `3. Build practical skills for everyday wellbeing.` (play, cursor, bars line icons + right arrows).
  5. **Trust Strip (`A safe and trusted space`)**:
     - Light Muted/Pearl horizontal rounded container (`rounded-xl`), left title `"A safe and trusted space"` with vertical gold divider, followed by 4 icon-above-text pillars: *Verified professionals*, *Your privacy matters*, *Respect and inclusion*, *Quality experience*.
  6. **FAQ Preview (Asymmetric 2-Column)**:
     - Left: `"Frequently Asked Questions"`, short intro, `"View all FAQs →"` link (`/faqs`) with subtle botanical leaves behind.
     - Right: Vertical gold accent bar + 3 expandable accordion rows (`+` toggle): `"How do I find the right professional for me?"`, `"Are the programmes self-paced?"`, `"Is my information kept private?"`.
  7. **Professional Invitation Banner**:
     - Full-width rounded `--ph-color-midnight-navy` (`#0B1F3B`) banner (`rounded-2xl`) with user-star badge icon, vertical gold rule, `"Join PsychHub as a Professional"` heading + copy, subtle leaf backdrop, and Soft Gold CTA pill `"Apply to Join →"` (`/register?intent=professional`).
  8. **Footer**: Canonical 4-column Midnight Navy footer.
- **Conflicts**: `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-07`, `CONFLICT-12`, `CONFLICT-13`, `CONFLICT-18`.

---

### `PUB-02` — About (`/about`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-02_about.png` (`1024 × 1536`, `2:3`)
- **Approval Status**: Approval inferred by sequence (`§15`); factual copy open (`§14`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`About` active).
  2. **Split Hero**: Eyebrow `"ABOUT PSYCHHUB"` + gold rule, H1 `"A little more about PsychHub."`, intro paragraph, gold-accent tagline `"Learn • Connect • Thrive"`, right profile+leaves SVG.
  3. **Our Purpose Dark Banner**: Full-width rounded `--ph-color-midnight-navy` panel (`24px` radius), eyebrow `"OUR PURPOSE"`, H2 `"Mental wellness support and learning, brought together."`, body copy, tagline `"A space to discover support. A space to learn. A space to grow."`, right botanical leaves art.
  4. **Different needs. One platform.**: Centered H2 + 2 pillar cards (*Professional Support* -> `/professionals`, *Learning Programmes* -> `/programmes`).
  5. **Different ways to access support and learning.**: Centered H2 + 4 horizontal step cards linked by arrows: `Discover` -> `Choose` -> `Access` -> `Grow`.
  6. **Our Approach**: Centered H2 `"Our Approach"` + 4-column rounded strip (*Trust*, *Privacy*, *Accessibility*, *Respect*) separated by subtle vertical gold hairlines.
  7. **Bottom Dark CTA Banner**: Midnight Navy banner `"Explore what PsychHub has to offer."` with right-aligned stacked pills `"Explore Services →"` (Soft Gold fill -> `/services`) and `"Contact PsychHub →"` (outline white -> `/contact`).
  8. **Footer**: Canonical 4-column footer.
- **Safeguarding & Copy Rules**: Do **not** invent founding dates, team bios, impact statistics, awards, or partnerships (`§8`).
- **Conflicts**: `CONFLICT-01`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-08`, `CONFLICT-12`.

---

### `PUB-03` — Services (`/services`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-03_services.png` (`1024 × 1536`, `2:3`)
- **Approval Status**: Approval inferred by sequence (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`Services v` active).
  2. **Split Hero**: Eyebrow `"OUR SERVICES"`, H1 `"Support and learning, in one place."`, subtitle, CTAs `"Find a Professional →"` & `"Explore Programmes →"`, right profile+leaves SVG.
  3. **Pillar 1 Panel (`#professional-support`)**: Soft cool-blue rounded container (`24px` radius). Left column: users icon + `"PROFESSIONAL SUPPORT"` eyebrow, H2 `"Connect with a mental wellness professional."`, description, `"Explore Professionals →"` (`/professionals`). Right 2×2 grid of white sub-cards: *Discover Professionals*, *Explore Services*, *Request Appointments*, *Online Consultations*.
  4. **Pillar 2 Panel (`#learning-growth`)**: Soft warm-gold rounded container (`24px` radius). Left column: book icon + `"LEARNING & GROWTH"` eyebrow, H2 `"Explore learning at your own pace."`, description, `"Explore Programmes →"` (`/programmes`). Right 2×2 grid of white sub-cards: *Programme Discovery*, *Structured Content*, *Learning Resources*, *Learner Access*.
  5. **One Place to Discover**: Centered eyebrow `"ONE PLACE TO DISCOVER"`, H2 `"Find what you're looking for. Explore what's available."`, two flanking botanical leaf SVGs, and two connected summary pills (`Professionals` ↔ `Programmes`).
  6. **How You Access Each Pathway**: 2-column numbered (`01`–`03`) step cards (*Professional Services* on left, *Learning Programmes* on right).
  7. **Bottom Dark CTA Banner**: `"Where would you like to begin?"` with `"Find a Professional →"` (Soft Gold) & `"Browse Programmes →"` (outline white).
  8. **Footer**: Canonical 4-column footer.
- **Safeguarding & Copy Rules**: Explicitly uphold two product pillars only (no 3rd/4th pillar); do not imply all services are bookable or that purchasing/browsing creates a clinical relationship (`§2`, `§8`).
- **Conflicts**: `CONFLICT-01`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-08`, `CONFLICT-12`, `CONFLICT-13`.

---

### `PUB-04` — Professional Directory (`/professionals`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-04_professional-directory.png` (`1199 × 1312`, `~0.91:1`)
- **Approval Status**: Explicitly approved (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`Find a Professional` active).
  2. **Directory Hero + Full-Width Search Bar**:
     - Eyebrow `"PROFESSIONAL DIRECTORY"`, H1 `"Find a mental wellness professional."`, subtitle, subtle right profile+leaves graphic.
     - Elevated white search bar (`rounded-full` / `rounded-xl` pill, shadow-sm): magnifying glass icon + input `"Search by name, specialty or keyword"` + Midnight Navy `"Search"` submit button.
  3. **2-Column Main Workspace (`280px` Left Sidebar + Fluid Main Column)**:
     - **Desktop Filter Sidebar** (collapsible sections in white card): *Filter Professionals*, `Specialty` checkboxes (`+ Show more`), `Practice Area` checkboxes (`+ Show more`), `Location` select, `Service` select, bottom sticky row `"Clear All"` + `"Apply Filters"`. (Mobile: `"Filters"` button opening slide-over drawer per §8 & §10).
     - **Featured Professionals Band** (separated above ordinary results per §8): Header `"Featured Professionals"` + gold `★ Featured` badge; 2-column warm-tinted cards with avatar, name, verified check badge, title, 2-line bio, specialty chips, `"View Profile →"` CTA. *Note: Show only when backend returns verified featured records; omit gracefully if unsupported.*
     - **Results Header**: `"{N} Professionals found"` (dynamic `aria-live="polite"`) + `"Sort by: Relevance"` select.
     - **Ordinary Result Cards (Stacked Horizontal List)**: White cards (`16px` radius, border) with 3 zones: Avatar (`96×96px` rounded-lg initials/URL) | Middle (`Name`, verified badge, `Title • Location`, 2-line bio, specialty pills) | Right (`Services` bullet list + `"View Profile →"` button).
     - **Pagination Bar**: Centered `< Previous`, numbered page pills (`1` active Midnight Navy), `Next >`.
  4. **Footer**: Canonical 4-column footer.
- **Interactive Controls & States**: Search form, sidebar checkboxes/selects/Clear/Apply, mobile filter drawer, Sort select, card `"View Profile →"` (`/professionals/[slug]`), Pagination. Must render distinct **Loading** (skeleton cards), **Empty** (no matching professionals + `"Clear filters"`), and **Error** (`<ErrorState>` on `500` with `correlationId` & retry) states.
- **Imagery & Backend Boundaries**: Mockup's 5 portraits are **not** in repo (`CONFLICT-04`) — render verified `avatar_url` or crisp initials avatar. Per `CONFLICT-16`, `GET /api/v1/public/professionals` currently ignores `category` & `currency` and lacks `location`/`practice_area`/`service`/`sort`/`is_featured`; never pretend ignored backend filters work (`RISK-18`).
- **Conflicts**: `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-15`, `CONFLICT-16`, `CONFLICT-17`.

---

### `PUB-05` — Professional Profile (`/professionals/[slug]`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-05_professional-profile.png` (`1024 × 1536`, `2:3`)
- **Approval Status**: Explicitly approved (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`Find a Professional` active).
  2. **Breadcrumbs**: `Home > Find a Professional > Professional Profile` (or dynamic name).
  3. **Profile Hero Card (Pearl + right botanical profile graphic)**:
     - Left: Large portrait frame (`160×190px` rounded-xl; verified `avatar_url` or initials emblem).
     - Right: Green pill badge `"Verified Professional"` (rendered **only** when backend confirms active verified status), H1 professional name, title, location + delivery mode metadata row, specialty pill tags, concise bio, CTAs `"Explore Services ↓"` (smooth-scroll to `#services`) & `"Share Profile"` (copies canonical URL with `"Link copied"` accessible toast/status).
  4. **2-Column Editorial Info Grid (2/3 + 1/3)**:
     - Left card: `"About {Name}"` multi-paragraph bio.
     - Right card: `"Qualifications & Experience"` icon rows (rendered only when supplied by backend DTO).
  5. **Areas of Support Strip**: Cool-tinted horizontal panel with `"Areas of support"` + 6 white mini icon tiles (rendered only when backend provides tags/specialties).
  6. **Services Offered (Service-First Section `#services`)**:
     - 3-column card grid (collapsing 2-col tablet, 1-col mobile). Each service card: line icon + title, short description, `Duration`, `Mode`, `Fee` (`KES ...`), and dual actions: `"Choose This Service →"` (primary Midnight Navy -> `/login?next=...&serviceId=...` or booking flow if authenticated) + `"Details"` (opens accessible `<Modal>` with full service description).
  7. **Programmes by Professional**: Warm-tinted container (`rounded-2xl`) with corrected subtitle `"Explore learning programmes created and facilitated by this professional."` (**fixes AI typo `"apnessional"` per `CONFLICT-09`**) and 2 horizontal mini-cards linking `"View Programme →"` to `/programmes/[slug]`.
  8. **How Booking Works Strip**: Cool-tinted 3-step horizontal bar (`1. Choose a service` -> `2. Review details` -> `3. Book appointment`).
  9. **Footer**: Canonical 4-column footer.
- **Safeguarding & Privacy**: Never expose private credential PDFs, National ID, verification notes, email/phone, or imply browsing creates a clinical relationship (`§6`, `§8`).
- **Conflicts**: `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-09`, `CONFLICT-12`, `CONFLICT-17`.

---

### `PUB-06` — Programmes Listing (`/programmes`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-06_programmes-listing.png` (`1024 × 1536`, `2:3`)
- **Approval Status**: Explicitly approved (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`Programmes` active).
  2. **Hero + Search Bar**: Eyebrow `"PSYCHHUB LEARNING"`, H1 `"Explore programmes for your mental wellness journey."`, subtitle, profile+leaves graphic, full-width pill search bar (`"Search programmes by title or topic"` + `"Search Programmes"` button).
  3. **Featured Programmes Carousel/Band**:
     - Header `"Featured Programmes"` + `< >` circular nav buttons (functional keyboard-accessible prev/next).
     - 2-column warm-tinted featured cards: bespoke SVG cover left + right content (`★ Featured` badge, title, summary, creator attribution `"By ..."`, `Modules` count, `Self-paced` indicator, `"View Programme →"`). *Omit/hide band gracefully if backend returns no featured flag (`CONFLICT-16`).*
  4. **2-Column Catalogue (`280px` Filter Sidebar + 3-Col Programme Grid)**:
     - **Sidebar (`Filter Programmes`)**: `Category` checkboxes (`+ Show more`), `Audience` checkboxes, `Age Suitability` select, `Price` radio group (`All Programmes` / `Free Programmes` / `Paid Programmes` — maps to `pricing_type`), `Duration` select, `"Clear Filters"` + `"Apply Filters"`. (Mobile: `"Filters"` drawer).
     - **Catalogue Top Row**: `"All Programmes"` + `"{N} programmes found"`, active filter chips (`Category: All ×`, `Audience: All ×`, `"Clear All"`), `"Sort by: Featured first"` select.
     - **3-Column Card Grid** (`3` desktop `>=1024px`, `2` tablet `768px`, `1` mobile `375px`): White cards (`16px` radius) with top 16:9 SVG cover (`CONFLICT-04`), uppercase category eyebrow, title, 3-line summary, `"By {Creator}"`, `Modules` + `Self-paced` row, bottom bar with price (`KES 3,500` or green `"Free"` via `--ph-ui-success-text`) + `"View Programme →"` (`/programmes/[slug]`).
     - **Pagination**: `< Previous`, `1 2 3 ... 8`, `Next >`.
  5. **Professional Publish Banner**: Full-width Midnight Navy rounded banner `"Are you a verified professional?"` + Soft Gold button `"Publish a Programme →"` (`/register?intent=professional`).
  6. **Footer**: Canonical 4-column footer.
- **Rules**: Editorial learning library (no ratings, star scores, reviews, or enrolment counts); only published programmes from verified professionals (`§8`).
- **Conflicts**: `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-16`, `CONFLICT-17`.

---

### `PUB-07` — Programme Detail (`/programmes/[slug]`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-07_programme-detail.png` (`1024 × 1536`, `2:3`)
- **Approval Status**: Explicitly approved (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`Programmes` active).
  2. **Breadcrumbs**: `Home > Programmes > {Programme Title}`.
  3. **Top Detail Hero Grid (2/3 Left + 1/3 Sticky Enrol Card Right)**:
     - Left: Programme cover (`220×220px` rounded-xl SVG/backend cover) beside category pill, H1 title, summary, `"Created by {Creator}"` + verified badge, metadata pills (`Self-paced`, `Adults`, `Age 18+`).
     - Tab/Jump Pill Bar: `Overview` (active dark pill), `Curriculum`, `About the Creator` (scrolls or switches cleanly).
     - Right: Dark Midnight Navy Enrolment Card (`24px` radius, subtle leaf art at bottom right): eyebrow `"ENROL IN THIS PROGRAMME"`, `"Ready to begin?"`, concise copy, large price (`KES 3,500` or `Free`), full-width Soft Gold CTA `"Enrol in Programme →"`, shield icon disclosure: *"Access is activated after enrolment and (where applicable) verified payment."*
  4. **Main Body 2-Column Grid (2/3 Left + 1/3 Right)**:
     - Left Card 1 (`#overview`): `"Programme overview"` description, `"What you'll learn"` checkmark list (rendered if supplied), and 4-cell metadata strip (`Intended audience`, `Age suitability`, `Duration`, `Access: Lifetime access after enrolment`).
     - Left Card 2 (`#curriculum`): `"Programme curriculum"` + `"Expand All"` / `"Collapse All"` toggle + numbered Module accordions (`01`..`06`) showing module title, description, and nested Lesson rows (`Lesson 1: ...`, with preview action **only** when `is_preview === true` per `/lessons/{lesson_slug}/preview`). Protected lesson bodies remain hidden.
     - Right Card 1 (`#creator`): `"Programme Creator"` with avatar, name, verified badge, title, bio (**fixes AI typo `"individualsls"` -> `"individuals"` per `CONFLICT-09`**), and `"View Professional Profile →"` (`/professionals/[profile_id]`).
     - Right Card 2: `"Programme at a glance"` icon-row key-value list (`Category`, `Audience`, `Age suitability`, `Duration`, `Price`, `Access: Lifetime access after enrolment`).
  5. **Bottom Access Banner**: Cool-tinted rounded bar with botanical mark, `"Access to the programme"` (*"This is a self-paced programme. After successful enrolment (and payment, where applicable), you'll find it in My Learning."*), and Soft Gold CTA `"Enrol in Programme →"`.
  6. **Footer**: Canonical 4-column footer.
- **Safeguarding & Business Rules**: Lifetime access after verified enrolment; zero certificates, quizzes, exams, live group classes, AI tutoring, or refund promises (`§8`); enrolment does not create a clinical relationship (`APP-01`); payment initiation never grants access (`§6`, `§8`). Wire `GET /api/v1/programmes/{slug}`, `GET /api/v1/programmes/{slug}/access`, and auth-gated `POST /enroll` / `POST /checkout`.
- **Conflicts**: `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-09`, `CONFLICT-12`, `CONFLICT-17`.

---

### `PUB-08` — How It Works (Revised Minimalist Pathways) (`/how-it-works`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-08_how-it-works-revised-pathways.png` (`1536 × 1024`, `3:2` landscape)
- **Approval Status**: Revised after feedback; explicit approval status unclear (`§15`–`§16`).
- **Section-by-Section Breakdown**:
  1. **Header**: **Use canonical `<PublicHeader />` with `How It Works` present & active** (fixes mockup bug omitting `How It Works` and underlining `Programmes` per `CONFLICT-10`).
  2. **Minimalist Hero**: Centered/left-aligned H1 `"Explore support and learning on PsychHub."`, subtitle *"Find a verified professional or enrol in a mental wellness programme."*, right botanical leaves SVG.
  3. **2-Column Pathway Cards**:
     - Left Card (cool-blue tint, `20px` radius): users icon tile, H2 `"Find a Professional"`, copy *"Connect with verified mental wellness professionals and book a service."*, button `"Browse Professionals →"` (`/professionals`), bottom-right leaf SVG.
     - Right Card (warm-gold tint, `20px` radius): layers icon tile, H2 `"Explore Programmes"`, copy *"Discover self-paced mental wellness programmes and start learning."*, button `"Browse Programmes →"` (`/programmes`), bottom-right leaf SVG.
  4. **Concise Age & Eligibility Baseline Note (`CONFLICT-10`)**: Compact, restrained 1-line/card notice below the pathway cards stating PsychHub's locked eligibility baseline (*Adults 18+ and adolescents 13–17 with direct self-consent under safeguarding guidelines; individuals under 13 are ineligible*), preserving the post-feedback minimalism without restoring lengthy step-by-step copy (`§8`).
  5. **Footer**: **Use canonical 4-column `<PublicFooter />`** (fixes mockup's 3-column footer defect per `CONFLICT-10`).
- **Conflicts**: `CONFLICT-02`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-10`, `CONFLICT-12`, `CONFLICT-14`.

---

### `PUB-09` — FAQs (`/faqs`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-09_faqs.png` (`1024 × 1536`, `2:3`)
- **Approval Status**: Explicit approval not recorded (`§15`); final FAQ answers open (`§14`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`FAQs` active).
  2. **Split Hero**: Eyebrow `"FREQUENTLY ASKED QUESTIONS"`, H1 `"Got questions? We've got answers."`, subtitle, right circular botanical illustration.
  3. **Global FAQ Search Bar (`CONFLICT-11` Spec Override)**: Placed prominently above the 2-column FAQ workspace (styled identically to `PUB-04`/`PUB-06` white pill search bar): `"Search all questions and answers..."` + `"Clear"` button. Filtering searches **all** categories simultaneously regardless of active category tab and announces match count via `aria-live="polite"`.
  4. **2-Column FAQ Workspace (`280px` Category Sidebar + Accordion Card)**:
     - **Left Category Sidebar** (`Browse by category` white card; collapses to horizontal select/pills on mobile/tablet): 6 categories (`General / About PsychHub`, `Professional Support`, `Learning Programmes`, `Account & Access`, `Payments & Billing`, `Privacy & Security` — reconciling `§8` & mockup labels per `CONFLICT-11`).
     - **Right Accordion Panel**: Active category title + subtitle (or `"Search results for '{query}'"` when searching), single-open FAQ accordion items (`aria-expanded`, `aria-controls`, chevron indicator — **strictly one item open at a time per `§8`**), no-results empty state with `"Reset search"` & `"Contact Us →"`, plus bottom inline support callout `"Still have questions? Contact Us →"` (`/contact`).
  5. **Bottom Help Banner**: Warm-tinted rounded bar with leaf mark, `"Need more help?"`, and Midnight Navy `"Go to Contact →"` (`/contact`).
  6. **Footer**: Canonical 4-column footer.
- **Safeguarding & Content Rules**: Do not invent SLA response times, refund deadlines, or legal assurances (`§8`). Include accurate age eligibility answer (`13+`, under-13 ineligible, 13–17 safeguarding).
- **Conflicts**: `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-11`, `CONFLICT-12`, `CONFLICT-14`, `CONFLICT-15`.

---

### `PUB-10` — Contact (`/contact`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-10_contact.png` (`1536 × 1024`, `3:2`)
- **Approval Status**: Explicitly approved (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical (`Contact` active).
  2. **2-Column Split Main Canvas (Pearl `#F8F6EF` with subtle left/right leaf SVGs)**:
     - **Left Column**: Eyebrow `"CONTACT US"` + gold line, H1 `"Get in touch."`, concise description (*"Have a question, feedback or a specific enquiry? Send us a message and we'll direct it to the right team."*), subtle non-clinical/emergency boundary note (*do not submit sensitive clinical details, passwords, payment details, or emergencies*; link to `/faqs`). Zero photography (`§9`).
     - **Right Column**: Elevated white form card (`24px` radius, shadow-md) containing 5 required fields (`*`):
       1. `Full name *` (`input[type="text"]`, required)
       2. `Email address *` (`input[type="email"]`, required)
       3. `Enquiry category *` (`select`: *General enquiry*, *Professional services*, *Appointment or booking*, *Programmes and learning*, *Payments*, *Account assistance*, *Technical support*, *Other* — per `§8`)
       4. `Subject *` (`input[type="text"]`, required)
       5. `Message *` (`textarea` with live `0 / 1,000` character counter, maxLength `1000`, required)
       - Full-width Midnight Navy submit button with send icon `"Send Enquiry"` (loading spinner + duplicate-submit lock while submitting).
  3. **Footer**: Canonical 4-column footer.
- **Backend Truth & Error States (`CONFLICT-15`)**: `POST /api/v1/public/contact` currently returns `404` on the backend. **Never** fake a success toast/confirmation when backend returns `404`/`500`: render an honest inline `<Alert variant="error">` preserving user-entered fields and displaying correlation ID / unavailable message (`§7`, `§12`, R3). Dev-only mock success state may run ONLY when `isDevMockEnabled()` is `true` (never in staging/production).
- **Conflicts**: `CONFLICT-02`, `CONFLICT-05`, `CONFLICT-12`, `CONFLICT-15`.

---

### `PUB-11` — Privacy Notice (`/privacy`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-11_privacy-notice.png` (`1536 × 1024`, `3:2`)
- **Approval Status**: Explicit approval not recorded (`§15`); legal content pending (`§14`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical.
  2. **Document Header**: Eyebrow `"PRIVACY NOTICE"`, H1 `"Your privacy matters."`, subtitle, metadata bar with calendar/refresh icons (`Effective: ...` | `Last updated: ...` — clearly marked as v0.1 planning baseline pending legal sign-off), right botanical leaves SVG.
  3. **2-Column Legal Reader (`280px` Sticky TOC + White Prose Document Card)**:
     - **Left Sticky TOC (`On this page`)**: White card (`16px` radius) listing all 10 numbered sections (`1. Introduction` through `10. Privacy Contact & Updates`) with active highlight (cool-blue tint pill + left gold indicator). Collapses to compact top jump select/dropdown on mobile/tablet (`§8`, `§10`).
     - **Right Legal Document Card**: White card (`20px` radius) with H2 `"Privacy Notice"`, intro paragraph, and 10 anchored sections (`scroll-mt-24`) with thin gold accent dashes beside headings. **Website reading only — NO PDF download button (`§8`).**
  4. **Footer**: Canonical 4-column footer (`Privacy Notice` active).
- **Legal & Safeguarding Content Boundaries**: Must reflect Kenya DPA 2019 / PsychHub principles (data minimisation, public/private separation, under-13 ineligibility, 13–17 adolescent safeguarding, recording disabled by default) without inventing unratified DPO emails, controller entities, or retention durations (`CONFLICT-01`, `CONFLICT-14`). Note `GET /api/v1/administration/privacy-notices/active` returns `401` for anonymous users (`CONFLICT-15`).
- **Conflicts**: `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-14`, `CONFLICT-15`.

---

### `PUB-12` — Terms & Policies (`/terms`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-12_terms-and-policies.png` (`1536 × 1024`, `3:2`)
- **Approval Status**: Explicit approval not recorded (`§15`); legal/commercial content pending (`§14`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical.
  2. **Document Header**: Eyebrow `"TERMS & POLICIES"`, H1 `"Terms & Policies"`, subtitle, metadata bar (`Effective` | `Last updated`), right botanical leaves SVG.
  3. **2-Column Legal Reader (`280px` Sticky TOC + White Prose Document Card)**:
     - **Left Sticky TOC (`On this page`)**: 16 numbered sections (`1. Introduction` through `16. Contact & Legal Information` per `§8`). Compact jump select on mobile/tablet.
     - **Right Legal Document Card**: H2 `"Terms & Policies"` + 16 anchored sections. **Website reading only — NO PDF download (`§8`).**
  4. **Footer**: Canonical 4-column footer (`Terms & Policies` active).
- **Mandatory Product Rules (`§8`, `APP-01`–`04`)**: Must clearly uphold: (a) booking request != confirmation; (b) payment initiation != proof; (c) programme enrolment != clinical relationship; (d) PsychHub is not a diagnosis or emergency-response service; (e) under-13 ineligible. Do not invent legal entity/jurisdiction, cancellation fees, or refund timelines (`CONFLICT-14`).
- **Conflicts**: `CONFLICT-01`, `CONFLICT-02`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-14`.

---

### `PUB-13` — Not Found / Unavailable (`app/not-found.tsx` + `<UnavailableState />`)
- **Reference PNG**: `docs/references/public-website/screens/PUB-13_not-found-unavailable.png` (`1536 × 1024`, `3:2`)
- **Approval Status**: Explicit approval not recorded (`§15`).
- **Section-by-Section Breakdown**:
  1. **Header**: Canonical.
  2. **Centered Recovery Canvas (Pearl `#F8F6EF`, soft corner wave shapes)**:
     - Bespoke SVG signpost illustration (`Midnight Navy`, `Slate Blue`, `Soft Gold` leaves & directional signposts inside soft cool-blue aura circle — `CONFLICT-04`).
     - Display H1: `"We couldn't find that page."` (or scenario-specific heading for unavailable profile/programme/expired link/temporary error per `§8`).
     - Concise 2-line message: *"The page may have moved, or it may no longer be available. Let's help you find your way."*
     - Max 2 CTA pills (`gap-4`, `flex-wrap`): `"Return Home"` (Midnight Navy fill + home icon -> `/`) and `"Contact PsychHub"` (white/outline + mail icon -> `/contact`). Optional `"Retry"` ONLY for temporary service failure (`§8`).
  3. **Footer**: Canonical 4-column footer (`CONFLICT-12`).
- **Security Rule**: Never expose stack traces, server file paths, raw SQL/DB errors, or internal UUIDs (`§8`, `§12`).
- **Conflicts**: `CONFLICT-02`, `CONFLICT-04`, `CONFLICT-05`, `CONFLICT-06`, `CONFLICT-12`, `CONFLICT-14`.

---

## 3. Imagery & Custom SVG Illustration Strategy

Per `CONFLICT-04` and `PH-FE-02-PUB-UIUX-001` §5 (`"Avoid artificial AI people, generic mental-health stock... brain illustrations"`):
1. **Zero Quarantined Brand Files**: Never import from `public/brand/logos/non-authoritative/`, `icons/`, or `favicons/`.
2. **Hero & Section Artwork**: Create clean React/SVG components in `frontend/components/public/illustrations/` using strictly official palette CSS variables (`var(--ph-color-midnight-navy)`, `var(--ph-color-slate-blue)`, `var(--ph-color-soft-gold)`, `var(--ph-color-cool-grey)`):
   - `BotanicalProfileArt` (`PUB-01`–`PUB-06` heroes)
   - `BotanicalLeafCluster` (`PUB-02`, `PUB-03`, `PUB-07`–`PUB-12` banners/heroes)
   - `SignpostIllustration` (`PUB-13` 404/unavailable)
   - `ProgrammeCoverGraphic` (`PUB-06`, `PUB-07` deterministic brand-palette botanical/landscape SVGs keyed by slug/category)
3. **Professional Avatars (`PUB-04`, `PUB-05`, `PUB-07`)**: Render `<Avatar>` with `avatar_url` when supplied by verified backend records; fall back cleanly to accessible monogram/initials avatars (`--ph-color-slate-blue` on tinted Pearl/White) when `avatar_url` is `null`.

---

## 4. Documented Responsive Rules (`768px` Tablet & `375px` Mobile)

Because `GAP-12` supplies `0` tablet or mobile mockups, Agents 2 and 4–7 MUST enforce these rules per `PH-FE-02-PUB-UIUX-001` §4 & §10:

| Component / Pattern | Desktop (`>= 1024px`) | Tablet (`768px` – `1023px`) | Mobile (`375px` – `767px`) |
| :--- | :--- | :--- | :--- |
| **Header Navbar** | Full 8 links + `Sign In` + `Create Account` inline | Logo (`240px`) + hamburger drawer (prevents overcrowding `§10`) | Logo (`240px` min per Guidelines §02) + `Menu` toggle button (`44×44px` touch target) opening slide-over drawer with all 8 links + `Services` sub-links + auth CTAs |
| **Hero Sections** | 2-col asymmetric split (text left, botanical SVG right) | 2-col compact or stacked; SVG scaled cleanly (`max-w-[280px]`) | Single column stacked; concise text first, SVG hidden or compact decorative header (`max-w-[220px]`) |
| **Pillar & Feature Grids** | 2-col (`PUB-01`, `02`, `08`) / 3-col (`PUB-05`, `06`) / 4-col (`PUB-02` steps/approach) | 2-col grid (`grid-cols-2`) | 1-col stack (`grid-cols-1`), full-width CTA buttons (`w-full sm:w-auto`) |
| **Directory & Catalogue Filters (`PUB-04`, `PUB-06`)** | Persistent `280px` left sidebar | Collapsible filter drawer button above results | Full-height mobile slide-over `<FilterDrawer>` with `"Apply Filters"` & `"Clear All"` |
| **FAQ & Legal Navigation (`PUB-09`, `PUB-11`, `PUB-12`)** | Sticky `280px` left category/TOC sidebar | Compact top category/section select bar (`<select>` or pill strip) above content | Compact top category/section `<select>` jump menu + full-width accordion/prose card |
| **Programme Detail Enrol Card (`PUB-07`)** | Right sticky column beside overview/curriculum | Stacked summary card above curriculum | Full-width top summary card + bottom sticky/inline `"Enrol in Programme →"` CTA |
| **Footer** | Brand column + 4 link columns | Brand column full-width top + 2×2 link grid | Stacked brand block + 2-col or accordion/stacked link groups + centered copyright |
| **Overflow & Touch Targets** | Zero horizontal scroll | Zero horizontal scroll; `>= 44×44px` interactive targets | Zero horizontal scroll (`overflow-x-hidden` safe wrappers only after true flex/grid wrapping); `>= 44×44px` tap targets; `>= 16px` input font size to prevent iOS zoom |
