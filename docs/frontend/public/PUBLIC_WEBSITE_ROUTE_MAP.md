# PsychHub Public-Facing Website (`PH-FE-002`) — Canonical Route Map

- **Task**: `PH-FE-002` (Agent 1 — Reference and Design Analyst)
- **Date**: `2026-12-03`
- **Framework**: Next.js `15.3.2` App Router (`frontend/app/`)
- **Authorities**: `PH-FE-02-PUB-UIUX-001` v1.0 (§3, §4, §8, §13), `PH-UIUX-CLIENT-001` (§30), `REFERENCE_INDEX.md`, `REFERENCE_CONFLICTS.md`

---

## 1. App Router Layout Isolation (`app/(public)/` vs Future Portals)

To ensure clean architectural isolation between the 13-screen Public Website (`PH-FE-002`), shared Authentication (`GAP-06`), and future authenticated portals (`PH-FE-003` Client Portal, Professional Portal, Admin Portal):

```text
frontend/app/
├── layout.tsx                              # RootLayout ONLY: html/body, self-hosted Manrope & Inter, SessionProvider, global CSS
├── not-found.tsx                           # PUB-13 Global 404 / Not Found (uses PublicHeader + PublicFooter shell)
├── (public)/                               # Route Group (zero URL segment added) — PH-FE-002 Public Website ONLY
│   ├── layout.tsx                          # PublicShellLayout: <PublicHeader /> + <main> + <PublicFooter />
│   ├── page.tsx                            # PUB-01: /
│   ├── about/page.tsx                      # PUB-02: /about
│   ├── services/page.tsx                   # PUB-03: /services
│   ├── professionals/
│   │   ├── page.tsx                        # PUB-04: /professionals
│   │   └── [slug]/page.tsx                 # PUB-05: /professionals/[slug]
│   ├── programmes/
│   │   ├── page.tsx                        # PUB-06: /programmes
│   │   └── [slug]/page.tsx                 # PUB-07: /programmes/[slug]
│   ├── how-it-works/page.tsx               # PUB-08: /how-it-works
│   ├── faqs/page.tsx                       # PUB-09: /faqs
│   ├── contact/page.tsx                    # PUB-10: /contact
│   ├── privacy/page.tsx                    # PUB-11: /privacy
│   └── terms/page.tsx                      # PUB-12: /terms
├── (auth)/                                 # [OUT OF PH-FE-002 SCOPE — GAP-06] /login, /register, /forgot-password, /reset-password
├── client/                                 # [FUTURE PH-FE-003] /client/dashboard, /client/appointments, etc.
├── professional/                           # [FUTURE] Professional Portal routes
├── admin/                                  # [FUTURE] Admin Portal routes
└── dev/foundation/page.tsx                 # Relocated PH-FE-001 Foundation Workbench (dev-only)
```

### Isolation Guarantees
1. `frontend/app/(public)/layout.tsx` mounts `<PublicHeader />` and `<PublicFooter />` exclusively for `PUB-01`–`PUB-12` (with `app/not-found.tsx` wrapping the same public shell for `PUB-13`), so future `/client/*`, `/professional/*`, `/admin/*`, and `(auth)/*` layouts never inherit the public marketing header/footer.
2. **Root `/` Relocation (`CONFLICT-18`)**: Existing `frontend/app/page.tsx` (`FoundationWorkbenchPage` from `PH-FE-001`) must be relocated to `frontend/app/dev/foundation/page.tsx` (or removed from `/`) so `frontend/app/(public)/page.tsx` cleanly owns `/`.
3. **Anonymous Access**: Every route under `app/(public)/` is publicly accessible without authentication (`PH-FE-02-PUB-UIUX-001` §2). Protected actions (booking, paid/free programme enrolment) transition explicitly to `/login` or `/register`.

---

## 2. Canonical 13-Screen Public Route Table (`PUB-01` – `PUB-13`)

| Screen ID | Screen Name | Canonical URL | App Router File | Auth Required | Dynamic / Query Support |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `PUB-01` | Homepage | `/` | `frontend/app/(public)/page.tsx` | No | None |
| `PUB-02` | About | `/about` | `frontend/app/(public)/about/page.tsx` | No | None |
| `PUB-03` | Services | `/services` | `frontend/app/(public)/services/page.tsx` | No | Hash anchors: `#professional-support`, `#learning-growth` |
| `PUB-04` | Professional Directory | `/professionals` | `frontend/app/(public)/professionals/page.tsx` | No | `?query`, `?category`, `?min_price`, `?max_price`, `?currency`, `?page`, `?limit` (see §5) |
| `PUB-05` | Professional Profile | `/professionals/[slug]` | `frontend/app/(public)/professionals/[slug]/page.tsx` | No | `[slug]` accepts vanity slug **or** `profile_id` UUID (`slug_or_id`); `#services` anchor |
| `PUB-06` | Programmes Listing | `/programmes` | `frontend/app/(public)/programmes/page.tsx` | No | `?query`, `?pricing_type`, `?difficulty_level`, `?min_price`, `?max_price`, `?page`, `?limit` (see §5) |
| `PUB-07` | Programme Detail | `/programmes/[slug]` | `frontend/app/(public)/programmes/[slug]/page.tsx` | No (Enrol triggers auth) | `[slug]` programme slug; `#overview`, `#curriculum`, `#creator` anchors |
| `PUB-08` | How It Works (Pathways) | `/how-it-works` | `frontend/app/(public)/how-it-works/page.tsx` | No | None |
| `PUB-09` | FAQs | `/faqs` | `frontend/app/(public)/faqs/page.tsx` | No | `?category`, `?q` (global search across all categories) |
| `PUB-10` | Contact | `/contact` | `frontend/app/(public)/contact/page.tsx` | No | Optional `?category=` prefill |
| `PUB-11` | Privacy Notice | `/privacy` | `frontend/app/(public)/privacy/page.tsx` | No | Section anchors `#section-1`..`#section-10`, `#cookies` |
| `PUB-12` | Terms & Policies | `/terms` | `frontend/app/(public)/terms/page.tsx` | No | Section anchors `#section-1`..`#section-16` |
| `PUB-13` | Not Found / Unavailable | *(404 fallback)* | `frontend/app/not-found.tsx` + shared `<UnavailableState />` | No | Invoked automatically on unmatched URLs or `notFound()` from `/professionals/[slug]` & `/programmes/[slug]` |

> **Optional Legacy Alias Redirects**: If `/privacy-notice` or `/terms-and-policies` are ever requested, configure permanent/server redirects to `/privacy` and `/terms` respectively (via Next.js `redirect()` or `next.config.ts`) so canonical URLs stay singular.

---

## 3. Navigation, Dropdown & Footer Link Resolution

### 3.1 Primary Header Navigation (`<PublicHeader />`)

| Order | Label | Destination | Active Match Rule | Notes |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `Home` | `/` | `pathname === "/"` | Also logo click -> `/` |
| 2 | `About` | `/about` | `pathname === "/about"` | |
| 3 | `Services v` | Dropdown + `/services` | `pathname.startsWith("/services")` | See §3.2 (`CONFLICT-13`) |
| 4 | `Find a Professional` | `/professionals` | `pathname.startsWith("/professionals")` | Covers `PUB-04` & `PUB-05` |
| 5 | `Programmes` | `/programmes` | `pathname.startsWith("/programmes")` | Covers `PUB-06` & `PUB-07` |
| 6 | `How It Works` | `/how-it-works` | `pathname === "/how-it-works"` | Fixes `PUB-08` mockup omission (`CONFLICT-10`) |
| 7 | `FAQs` | `/faqs` | `pathname === "/faqs"` | |
| 8 | `Contact` | `/contact` | `pathname === "/contact"` | |
| — | `Sign In` | `/login` | N/A | Shared auth transition |
| — | `Create Account` | `/register` | N/A | Shared auth transition |

### 3.2 `Services v` Dropdown Destinations (`CONFLICT-13`)

| Dropdown Item | Target URL | Purpose |
| :--- | :--- | :--- |
| `Services Overview` | `/services` | Full `PUB-03` Services overview |
| `Professional Support` | `/services#professional-support` | Pillar 1 overview (with CTA to `/professionals`) |
| `Learning & Growth` | `/services#learning-growth` | Pillar 2 overview (with CTA to `/programmes`) |

### 3.3 Footer Link Resolution (`<PublicFooter />` — `CONFLICT-12`)

Canonical 4-column layout matching 12 of 13 mockups (and overriding `PUB-08`'s defective 3-column footer):

| Footer Column | Link Label | Resolved Destination | Conflict / Adjustment Note |
| :--- | :--- | :--- | :--- |
| **Explore** | `Home` | `/` | Exact match |
| **Explore** | `About PsychHub` | `/about` | Exact match |
| **Explore** | `Services` | `/services` | Exact match |
| **Explore** | `Find a Professional` | `/professionals` | Exact match |
| **Explore** | `Programmes` | `/programmes` | Exact match |
| **Platform** | `How It Works` | `/how-it-works` | Exact match |
| **Platform** | `FAQs` | `/faqs` | Exact match |
| **Platform** | `Create Account` | `/register` | Shared auth entry |
| **Platform** | `Sign In` | `/login` | Shared auth entry |
| **Support** | `Contact Us` | `/contact` | Exact match |
| **Support** | `FAQs & Help` | `/faqs` | Replaces unimplemented `Help Centre` (`CONFLICT-12`) |
| **Legal** | `Privacy Notice` | `/privacy` | Aligned from `Privacy Policy` (`PUB-11` title) |
| **Legal** | `Terms & Policies` | `/terms` | Aligned from `Terms of Service` (`PUB-12` title) |
| **Legal** | *(Cookie Policy)* | *Omitted or `/privacy#cookies`* | No dedicated Cookie Policy screen in `PUB-01`–`PUB-13`; omit or anchor to `/privacy#cookies` |
| **Brand Left** | *(Social Icons)* | **Omitted** | `PH-FE-02-PUB-UIUX-001` §4 forbids inventing social accounts (`CONFLICT-12`) |

---

## 4. Protected & Auth Transition Contracts (`PH-FE-002` -> `PH-FE-003` / `(auth)`)

All external/auth routes below live outside `app/(public)/` (`PH-UIUX-CLIENT-001` §30 & `PH-FE-02-PUB-UIUX-001` §3–§4, §7). **Never** place PII, clinical details, tokens, or DOB in query parameters (`§6`, `§13`).

| Source Screen & Trigger | Target Route | Query Parameters Preserved | Post-Auth Destination / Intent |
| :--- | :--- | :--- | :--- |
| Header / Footer `Sign In` | `/login` | Optional `?next=<relative_path>` | Returns to `<next>` or role dashboard |
| Header / Footer `Create Account` | `/register` | Optional `?next=<relative_path>` | Client onboarding (`CLI-S01`–`S03`, mandatory DOB `>= 13`) |
| `PUB-01` `"Apply to Join →"` & `PUB-06` `"Publish a Programme →"` | `/register` | `?intent=professional` | Professional registration (`TH-01`) |
| `PUB-05` `"Choose This Service →"` (anonymous user) | `/login` | `?next=/client/professionals/<profileId>/book&serviceId=<serviceId>` | Preserves selected professional & service ID into Client Portal booking flow |
| `PUB-05` `"Choose This Service →"` (authenticated client) | `/client/professionals/[id]/book` | `?serviceId=<serviceId>` | Enters `CLI-S07` Booking: Choose Time |
| `PUB-07` `"Enrol in Programme →"` (anonymous user) | `/login` | `?next=/programmes/<slug>&action=enrol` | Returns to `PUB-07` (or triggers free/paid enrolment flow) |
| `PUB-07` `"Enrol in Programme →"` (authenticated client, already entitled) | `/client/programmes/[id]/learn` (or `/client/programmes/my-learning`) | None | `My Learning` / Lesson Player (`CLI-SUPP-02`) |
| Auth recovery links (`GAP-06`) | `/forgot-password`, `/reset-password` | None (reset token handled per auth contract) | Shared auth scope |

> **Security Rule on `next` Parameter**: Any future consumer of `?next=` MUST validate that `next` is a same-origin relative path starting with `/` (and not `//`) to prevent open-redirect vulnerabilities.

---

## 5. Query Parameter Contracts (`PUB-04`, `PUB-06`, `PUB-09`, `PUB-10`)

### 5.1 `/professionals` (`PUB-04`)

| Query Param | Type | Backend API Param (`GET /api/v1/public/professionals`) | Status & Handling |
| :--- | :--- | :--- | :--- |
| `query` | `string` | `query` | **Backend-supported** (searches title/bio/headline) |
| `min_price` | `number` | `min_price` | **Backend-supported** |
| `max_price` | `number` | `max_price` | **Backend-supported** |
| `page` | `number` (default `1`) | `page` | **Backend-supported** |
| `limit` | `number` (default `10`) | `limit` | **Backend-supported** |
| `category` | `string` | `category` | **Backend-ignored (`RISK-18`)** — do not claim backend category filtering works until fixed |
| `currency` | `string` | `currency` | **Backend-ignored (`RISK-18`)** |
| `specialty`, `practiceArea`, `location`, `service`, `sort` | `string` | **Not in backend schema** | **Unsupported by backend (`CONFLICT-16`)** — disable/annotate honestly or apply strictly on loaded results without misrepresenting server filtering |

### 5.2 `/programmes` (`PUB-06`)

| Query Param | Type | Backend API Param (`GET /api/v1/programmes`) | Status & Handling |
| :--- | :--- | :--- | :--- |
| `query` | `string` | `query` | **Backend-supported** |
| `pricing_type` | `"free" \| "paid"` | `pricing_type` | **Backend-supported** (maps to `Price` radios: All / Free / Paid) |
| `difficulty_level` | `string` | `difficulty_level` | **Backend-supported** |
| `min_price` | `number` | `min_price` | **Backend-supported** |
| `max_price` | `number` | `max_price` | **Backend-supported** |
| `page` | `number` (default `1`) | `page` | **Backend-supported** |
| `limit` | `number` (default `12`) | `limit` | **Backend-supported** |
| `category`, `audience`, `ageSuitability`, `duration`, `sort` | `string` | **Not in backend schema** | **Unsupported by backend (`CONFLICT-16`)** — disable/annotate honestly or scope strictly client-side |

### 5.3 `/faqs` (`PUB-09`) & `/contact` (`PUB-10`)

| Route | Query Param | Type | Behavior |
| :--- | :--- | :--- | :--- |
| `/faqs` | `category` | `string` | Selects active FAQ category tab (`general`, `professional-support`, `learning-programmes`, `account-access`, `payments-billing`, `privacy-security`). |
| `/faqs` | `q` | `string` | Global FAQ search term (`CONFLICT-11`): filters across **all** categories regardless of `category` param. |
| `/contact` | `category` | `string` | Optional pre-selection of `Enquiry category` dropdown (`general`, `professional-services`, `booking`, `programmes`, `payments`, `account`, `technical`, `other`). |
