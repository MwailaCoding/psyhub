# BRIEFING — 2026-11-10T15:58:35Z

## Mission
Remediate the PsychHub Group C Backend Specification (PH-P6-SPEC-GROUP-C-001) in `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md` based on review and challenge reports (DEF-C-01 through DEF-C-09).

## 🔒 My Identity
- Archetype: worker
- Roles: implementer, qa, specialist
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c_r2
- Original parent: cb205930-e081-4cd9-99c1-05a44a1a2a44
- Milestone: Phase 6 Group C Specification Remediation (Round 2)

## 🔒 Key Constraints
- Target file to edit: `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`
- STRICT RESTRICTION: Do NOT touch or modify any repository files in `c:\Users\Ledisha\Desktop\PsychHub\database\` or source tree.
- Genuine fixes for DEF-C-01 to DEF-C-09.

## Current Parent
- Conversation ID: cb205930-e081-4cd9-99c1-05a44a1a2a44
- Updated: not yet

## Task Summary
- **What to build**: Remediated Group C Backend Specification addressing all 9 defects.
- **Success criteria**:
  1. Deduplication (DEF-C-01): excision of lines 1528-2128; clean transition from Section 9 to Section 10.
  2. Re-purchase entitlement reactivation (DEF-C-04) in Section 11.4 and Section 6.3.
  3. Ghost state 'REMOVED' removed in Section 5.1 (replaced by 'suspended' and 'archived').
  4. Harmonize enrolment status enums across Sections 6.1, 10, and 11.
  5. Endpoint URI consistency in Sections 12, 13, and 15 (use heartbeat endpoint).
  6. Clarify physical DB uniqueness constraint on enrolments in Section 10.3 (application locking in Phase 5, Alembic migration in Wave 2 UDR-C-02).
  7. Pessimistic locking on progress rollups in Sections 7.2 and 12.
  8. Replace phantom table reference `draft_upload_intents` with `resources` in Section 13.2.
  9. Fix reconciliation SQL query in Section 13.5 (compute progress % with total lessons count).
- **Interface contracts**: `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`
- **Code layout**: Teamwork metadata under `.agents/teamwork/worker_m1_group_c_r2/`

## Key Decisions Made
- [TBD]

## Artifact Index
- `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md` — Remediated Specification
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c_r2\handoff.md` — Final Handoff Report

## Change Tracker
- **Files modified**: None yet
- **Build status**: N/A
- **Pending issues**: None

## Quality Status
- **Build/test result**: N/A
- **Lint status**: Clean
- **Tests added/modified**: N/A

## Loaded Skills
- None
