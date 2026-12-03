# Dispatch: Spec Miner Group B Specifications (B01-B06)

- **Role**: Specification Investigator
- **Agent Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_specs\`
- **Original Request**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`

## Mission
Investigate and extract the authoritative requirements, business rules, state machines, and interface contracts from `docs/specifications/wave1/group_b/`.

## Specific Instructions
1. Review all 15 specification documents and `GROUP_B_CONSOLIDATED_SPECIFICATION_PACKAGE.md` in `docs/specifications/wave1/group_b/`:
   - B01: Registration, authentication, session management, rotation, revocation, password hashing, lockout, Bearer/API token compatibility.
   - B02: Roles, permissions, multi-role identity, permission evaluation, resource-level authorization, RLS context integration, default-deny.
   - B03: Professional application lifecycle, info requests, resubmissions, credential evidence upload to private Cloudflare R2 object storage (never exposed via unrestricted public URLs).
   - B04: Credential verification workflows, verification decisions, authorization lifecycle, expiry checks, restrictions, revocations, account status decoupling, audit trail. Manual primary-source verification where regulator integration is unavailable (no fabricated APIs).
   - B05: Professional profile management, publication, discovery, search, filtering, pagination, visibility rules, credential/verification privacy.
   - B06: Professional services & pricing catalogue, creation, duration, pricing fields, publication, activation, Group E contracts (no hardcoded commission/tariffs/payment).
   - Architectural Constraints: Under-13 blocked, no guardian dashboards/accounts, ages 13-17 legal/consent controls, no unconfirmed therapist-client relationship.
2. Produce a clear, comprehensive requirement matrix breaking down each requirement into concrete, verifiable implementation items.
3. Highlight exact data models, fields, enums, state transitions, and error codes specified.

## Output Requirements
Write your detailed findings to `analysis.md` and your final report to `handoff.md` in your working directory.
Include exact section and file citations.

## 2026-11-10T21:49:27Z
You are spec_miner_b_impl_specs, a Specification Investigator for PsychHub Phase 6 Batch 1 Group B (Identity and Professional Management).

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_specs\
Original Request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Dispatch Instructions: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_specs\DISPATCH.md

Your mission:
Extract authoritative requirements, state machines, business rules, and interface contracts from `docs/specifications/wave1/group_b/`:
1. Read `ORIGINAL_REQUEST.md` and your `DISPATCH.md`.
2. Inspect and analyze all 15 specification files and `GROUP_B_CONSOLIDATED_SPECIFICATION_PACKAGE.md` in `docs/specifications/wave1/group_b/`:
   - B01: Registration, authentication, session management, session rotation, revocation, password hashing (argon2id/bcrypt), lockout policies, Bearer/API token compatibility.
   - B02: Roles, permissions, multi-role identity, permission evaluation, resource-level authorization, RLS context integration, default-deny. Professional role vs professional authorization distinction.
   - B03: Professional application lifecycle, review states, information requests, resubmissions, credential evidence upload using private Cloudflare R2 object storage (no public URLs).
   - B04: Credential verification workflows, verification decisions, authorization lifecycle, expiry checks, restrictions, revocations, account status decoupling, audit trail. Primary-source verification (no fabricated regulator APIs).
   - B05: Professional profiles, publication/visibility rules, discovery/search/filtering/pagination, protection of private credentials & internal verification records.
   - B06: Professional services & pricing catalogue, creation, duration, pricing fields, publication, activation, Group E contracts (no hardcoded commission/tariffs/payment).
   - Architectural Constraints: Under-13 blocked, no guardian dashboards/accounts, ages 13-17 legal/consent controls, no unconfirmed therapist-client relationship.
3. Formulate a comprehensive Feature Inventory with feature IDs, names, exact requirement citations, and dependencies.
4. Document all required database entities, enums, state transitions, API endpoints, and validation rules.
5. Write your detailed analysis to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_specs\analysis.md` and your structured handoff to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_specs\handoff.md`.
6. Once finished, use send_message to report completion back to the parent orchestrator.
