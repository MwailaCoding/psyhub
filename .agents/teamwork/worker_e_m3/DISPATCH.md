## 2026-11-10T15:21:57Z
You are Worker E-M3 for Group E of the PsychHub Phase 6 Backend Engineering programme.
Your Identity: worker_e_m3
Your Working Directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m3
Original Request Path: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY FIRST STEP: Read the file at c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md completely.

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Input Reference Artifacts to read:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_e\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e1\survey_models_migrations.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e2\survey_seeds_commercial.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e3\survey_architecture_contracts.md

Your Milestone Scope: Milestone 3 (Cross-Group Contracts, Discrepancies, Mappings, Invariants & Acceptance Package)
You EXCLUSIVELY own and will author the following 6 deliverable files in `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e\`:
1. `api_and_event_contract_catalogue.md` (Deliverable 12: API and event contract catalogue)
2. `database_entity_mapping_to_phase5.md` (Deliverable 13: Database entity mapping to Phase 5)
3. `financial_invariants_and_test_matrix.md` (Deliverable 14: Financial invariants and test matrix)
4. `commercial_discrepancy_register.md` (Deliverable 15: Commercial discrepancy register)
5. `unresolved_decision_register.md` (Deliverable 16: Unresolved Decision Register)
6. `acceptance_criteria.md` (Deliverable 17: Acceptance criteria)

Key Technical Requirements for your Deliverables:
- API & Event Contract Catalogue:
  - Stable, versioned REST/JSON schemas and CloudEvents v1.0 contracts consumable by Groups A, B, C, D, F.
  - Group A: Database session lifecycle, RLS context propagation (`set_transaction_rls_context`), API error formats (RFC 7807), pagination/filtering/sorting, audit event envelopes, background worker job interfaces.
  - Group B: Payer identity (`payer_user_id`), professional identity (`professional_profile_id`), MSISDN normalization (`2547XXXXXXXX`).
  - Group C: Programme purchase obligations, payment verification, enrolment fulfilment events (`payment.fulfilled`), programme refund events (`payment.refunded`).
  - Group D: Booking payment obligations, slot reservation expiry TTL (15 min), appointment payment verification, cancellation refund events.
  - Group F: Financial notifications catalogue (SMS/Email receipts, payout alerts), clinical privacy redaction rules (NO clinical diagnoses or therapy notes in billing descriptions), administrative review queues.
- Database Entity Mapping to Phase 5:
  - Comprehensive mapping of all 16 Phase 5 financial entities across `payments` and `finance`: `payment_providers`, `payments`, `provider_events`, `financial_obligations`, `payment_allocations`, `refunds`, `subscription_plans`, `professional_subscriptions`, `commission_rules`, `professional_earnings`, `ledger_accounts`, `ledger_transactions`, `ledger_entries`, `payouts`, `payout_items`, `reconciliation_records`.
  - Document all table names, PKs, FKs, nullability, data types (Numeric(12,2)), check constraints, unique constraints, and PostgreSQL triggers (`trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`).
  - Explain explicitly how invoices are synthesized without creating a new `invoices` table.
- Financial Invariants & Test Matrix:
  - Formal definition of database-level and application-level invariants:
    1. Zero-sum ledger balancing per currency: sum(debits) - sum(credits) == 0.
    2. Immutability of posted ledger entries: No UPDATE/DELETE on posted rows.
    3. Non-negative amounts: all prices, obligations, payments, fees, earnings >= 0.
    4. Payout minimum threshold: payout amount >= 1,000.00 KES.
    5. Net earning invariant: net_earning = gross_amount - platform_commission - processing_fee.
    6. Refund ceiling: total refunded amount <= settled payment amount.
    7. Webhook idempotency: provider_events unique on provider_id + idempotency_key.
    8. Single allocation per earning: unique allocation_id on professional_earnings.
    9. Single payout inclusion: unique earning_id on payout_items.
    10. Fulfilment evidence invariant: No fulfilment on browser redirects.
  - Complete test matrix with test scenarios, setup, execution steps, expected outcomes, and boundary tests covering every invariant.
- Commercial Discrepancy Register:
  - Structured register documenting all 8 variations between Phase 3 working proposals and Phase 5 database seeds:
    - DISC-01: Professional subscription pricing (flat KES 1,000 vs 3-tier KES 2,500 / 5,000 / 9,000).
    - DISC-02: Annual subscription plan omission (Phase 3 KES 10,000 vs 0 seeded annual plans).
    - DISC-03: Programme commission tariff (Phase 3 10% vs Phase 5 15%).
    - DISC-04: Tiered session commission discount (Phase 3 10% vs Phase 5 7% for premium).
    - DISC-05: Payment gateway processing-fee absorption (Check constraint professional absorbs vs Account 5000 platform expense).
    - DISC-06: Minimum payout threshold reconciliation (100% match at KES 1,000).
    - DISC-07: Payout disbursement frequency (Phase 3 monthly vs Phase 5 on-demand batching).
    - DISC-08: Multi-currency operation (Phase 3 international ambitions vs Phase 5 KES-only seeds).
- Unresolved Decision Register:
  - Actionable decision items for Product Owner / Finance approval (DEC-COMM-01 through DEC-COMM-06) detailing context, options, financial trade-offs, and recommended resolution without encoding disputed values as binding business rules.
- Acceptance Criteria Matrix:
  - Traceable acceptance checklist mapping all R1-R5 requirements to specification sections, test cases, and verification commands.
- No placeholder TODOs or truncated sections. Complete, production-grade text.

Wave 1 Restrictions:
- Do NOT implement live checkout code or modify database migrations/schema.
