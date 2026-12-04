# PsychHub Public-Facing Website (`PH-FE-002`) — Screen Acceptance & Open Sign-Off Register

- **Date**: `2026-12-04`
- **Cross-References**: `SCREEN_IMPLEMENTATION_MATRIX.md`, `REFERENCE_CONFLICTS.md`, `API_DEPENDENCY_BLOCKERS.md`

---

## 1. Per-Screen Technical & Client Acceptance Status

| Screen ID | Route | Frontend Implementation & QA | Spec Approval Status (`Spec §15`) | Open Client / Backend Dependencies Requiring Follow-Up |
| :--- | :--- | :---: | :--- | :--- |
| `PUB-01` | `/` | **PASSED** (Gate C + Final QA) | Explicitly Approved | None blocking frontend delivery |
| `PUB-02` | `/about` | **PASSED** | Approval Inferred by Sequence | Final verified organisational facts/copy sign-off (`CONFLICT-01`, `CONFLICT-08`) |
| `PUB-03` | `/services` | **PASSED** | Approval Inferred by Sequence | Final service editorial copy review (`CONFLICT-08`) |
| `PUB-04` | `/professionals` | **PASSED** | Explicitly Approved | Backend Postgres DB connectivity (`BLK-01`/`RISK-14`); backend category/location/practice_area/sort filter implementation (`RISK-18`, `CONFLICT-16`); `GET /api/v1/professionals/categories` (`404`) |
| `PUB-05` | `/professionals/[slug]` | **PASSED** | Explicitly Approved | Backend Postgres DB connectivity (`BLK-01`); optional extended profile DTO fields if approved (`qualifications`, `location`, `programmes[]` per `CONFLICT-17`); typo fixed (`"professional"`) |
| `PUB-06` | `/programmes` | **PASSED** | Explicitly Approved | Backend Postgres DB connectivity (`BLK-01`); backend category/audience/age_suitability/duration/sort/featured params (`CONFLICT-16`) |
| `PUB-07` | `/programmes/[slug]` | **PASSED** | Explicitly Approved | Backend Postgres DB connectivity (`BLK-01`); creator linkage uses `creator.profile_id` (`CONFLICT-17`); typo fixed (`"individuals"`) |
| `PUB-08` | `/how-it-works` | **PASSED** | **Explicit Approval Unclear** (`§15`–`§16`) | Formal client confirmation of post-feedback minimalist pathways + concise age eligibility strip (`CONFLICT-10`) |
| `PUB-09` | `/faqs` | **PASSED** | **Approval Not Recorded** (`§15`) | Final legal/support approval of v0.1 FAQ answers (`CONFLICT-11`); backend `GET /api/v1/public/faqs` (`404`) |
| `PUB-10` | `/contact` | **PASSED** | Explicitly Approved | Backend `POST /api/v1/public/contact` currently returns `404` (`CONFLICT-15`); UI preserves fields and displays honest unavailable alert |
| `PUB-11` | `/privacy` | **PASSED** | **Approval Not Recorded** (`§15`) | Final DPO/controller/retention legal sign-off (`CONFLICT-14`); public endpoint access for active notice (`401` on `/api/v1/administration/privacy-notices/active` for anonymous users) |
| `PUB-12` | `/terms` | **PASSED** | **Approval Not Recorded** (`§15`) | Final legal entity, governing jurisdiction, and commercial refund/cancellation ratification (`CONFLICT-14`) |
| `PUB-13` | `404` / Unavailable | **PASSED** | **Approval Not Recorded** (`§15`) | Client sign-off on recovery screen & copy (`CONFLICT-14`) |

---

## 2. Explicit Scope & Integrity Attestations

1. **No Unratified Claims**: Zero fabricated organisational founding dates, team bios, client metrics, credentials, star ratings, enrolment counts, refund deadlines, support SLAs, or social media handles were introduced.
2. **Age & Safeguarding Baseline**: `PUB-08`, `PUB-09`, `PUB-11`, and `PUB-12` consistently uphold adults `18+`, adolescents `13–17` with direct self-consent under safeguarding guidelines, and strict under-13 ineligibility.
3. **Auth & Payment Honesty**: `PUB-05` (`Choose This Service`) and `PUB-07` (`Enrol in Programme`) route anonymous users via `/login?next=...` and paid checkout initiation never grants entitlement client-side.
