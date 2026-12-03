# PsychHub Phase 6 — Group E: Payments, Subscriptions & Finance Master Specification Package

**Package Identifier:** `PSYCHHUB-P6-GROUP-E-MASTER-SPEC-v1.0`  
**Governing Workstreams:** BE-WS10 (Payments & Transaction Processing) & BE-WS11 (Subscriptions, Commissions & Payouts)  
**Lead Financial Architect:** Agent E00 (Group Lead)  
**Contributing Domain Agents:** Agents E01, E02, E03, E04, E05, E06, E07  
**Submission Authority:** Agent 00 (Chief Architect & Backend Lead)  
**Target Directory:** `docs/specifications/phase6/group_e/`  
**Timestamp:** 2026-11-10T18:45:00Z  
**Integrity Mode:** Development (Authoritative Engineering Specification Package)  
**Wave 1 Compliance:** 100% Deliverable Completeness, Zero Schema Alterations, Zero Code Runtime Implementation  

---

## 1. Executive Package Overview

This master document indexes the complete consolidated engineering specification package produced by **Group E** for Phase 6 Wave 1 of the PsychHub Backend Engineering Programme.

Group E is authoritatively responsible for the financial backbone of PsychHub, establishing the technical designs, transactional state machines, integration contracts, double-entry ledger architectures, and commercial reconciliations across **BE-WS10** and **BE-WS11**.

---

## 2. Master Deliverable Manifest (17 Deliverables)

All 17 deliverables mandated in the Master Master Prompt are completed, verified against the Phase 5 PostgreSQL baseline, and cross-referenced below:

| # | Deliverable Title | Specification Document | Primary Focus & Domain Coverage |
|:---:|:---|:---|:---|
| **1** | **BE-WS10 Detailed Engineering Specification** | [`be_ws10_detailed_engineering_specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/be_ws10_detailed_engineering_specification.md) | Comprehensive engineering specification for financial obligations, payment initiation, M-Pesa adapter, state machines, allocation, and refunds. |
| **2** | **BE-WS11 Detailed Engineering Specification** | [`be_ws11_detailed_engineering_specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/be_ws11_detailed_engineering_specification.md) | Comprehensive engineering specification for subscription plans, billing cycles, commission rules, double-entry ledger, earnings, and payouts. |
| **3** | **Payment Lifecycle Diagram** | [`payment_lifecycle_diagram.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/payment_lifecycle_diagram.md) | Decoupled payment finite state machine (`initiated`, `pending`, `completed`, `failed`, `cancelled`, `refunded`), timeouts, and polling sequence flows. |
| **4** | **M-Pesa Integration Architecture** | [`mpesa_integration_architecture.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/mpesa_integration_architecture.md) | Safaricom Daraja 2.0 REST API architecture: STK Push, C2B Paybill, B2C disbursements, OAuth token caching, and CIDR IP whitelisting. |
| **5** | **Callback Verification & Idempotency Design** | [`callback_verification_and_idempotency_design.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/callback_verification_and_idempotency_design.md) | Sub-3000ms SLA webhook ingress, 4-tier idempotency defense, row-level pessimistic locking, and `provider_events` audit trail. |
| **6** | **Financial Obligation & Allocation Model** | [`financial_obligation_and_allocation_model.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/financial_obligation_and_allocation_model.md) | Pre-payment liabilities, 1:1, 1:N, and N:1 allocation topologies, underpayment/overpayment rules, TTL expiry, and fulfilment signals. |
| **7** | **Subscription Lifecycle Diagram** | [`subscription_lifecycle_diagram.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/subscription_lifecycle_diagram.md) | Practitioner subscription state machine (`active`, `past_due`, `cancelled`, `expired`), 7-day dunning workflow, proration, and upgrade paths. |
| **8** | **Commission Calculation Specification** | [`commission_calculation_specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/commission_calculation_specification.md) | Platform commission rules (10% sessions, 15% programmes, 7% premium), net earning formula, fee absorption, and decimal precision standards. |
| **9** | **Ledger Posting Architecture** | [`ledger_posting_architecture.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/ledger_posting_architecture.md) | 8 canonical chart-of-accounts, zero-sum balancing trigger (`trg_ledger_transaction_balance`), posted entry immutability, and 6 journal templates. |
| **10** | **Professional Earnings & Payout Lifecycle** | [`professional_earnings_and_payout_lifecycle.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/professional_earnings_and_payout_lifecycle.md) | Earning accruals, KES 1,000 minimum payout floor (`ck_payout_minimum_amount`), Maker-Checker dual authorization, and B2C disbursement. |
| **11** | **Reconciliation Architecture** | [`reconciliation_architecture.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/reconciliation_architecture.md) | Three-way automated reconciliation (Safaricom statement vs internal payments vs GL Account 1000), discrepancy taxonomy, and resolution playbook. |
| **12** | **API & Event Contract Catalogue** | [`api_and_event_contract_catalogue.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md) | Stable OpenAPI 3.1 REST schemas, RFC 7807 problem details error envelopes, CloudEvents v1.0 domain event schemas, and cross-group contracts. |
| **13** | **Database Entity Mapping to Phase 5** | [`database_entity_mapping_to_phase5.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/database_entity_mapping_to_phase5.md) | Physical-to-logical mapping of all 16 tables across `payments` and `finance`, column types, constraints, triggers, and dynamic invoice synthesis. |
| **14** | **Financial Invariants & Test Matrix** | [`financial_invariants_and_test_matrix.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/financial_invariants_and_test_matrix.md) | Formal definitions of 10 financial invariants (INV-01 to INV-10), comprehensive QA verification test cases, failure injection, and pytest commands. |
| **15** | **Commercial Discrepancy Register** | [`commercial_discrepancy_register.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/commercial_discrepancy_register.md) | Forensic reconciliation of 8 discrepancies between Phase 3 working proposals and Phase 5 seeds (subscription pricing, commissions, fee treatment). |
| **16** | **Unresolved Decision Register** | [`unresolved_decision_register.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/unresolved_decision_register.md) | Six actionable decision packages (DEC-COMM-01 to DEC-COMM-06) detailing options, trade-offs, and recommendations for PO/CFO sign-off. |
| **17** | **Acceptance Criteria & QA Sign-Off** | [`acceptance_criteria.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/acceptance_criteria.md) | Formal compliance checklist covering all Master Requirements (R1-R5), Mandatory Financial Controls (FC-01-09), and Agent E07 sign-off rubric. |

---

## 3. Cross-Group Integration Contract Matrix

| Peer Group | Integration Boundary | Governing Contract Artifact | Key Contract Envelopes & Data Flows |
|:---|:---|:---|:---|
| **Group A (Foundation)** | Database Sessions, RLS, RFC 7807, Background Jobs | [`api_and_event_contract_catalogue.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md) §2 | `AsyncSession` scoping (`autoflush=False`, `expire_on_commit=False`), RFC 7807 error responses, Redis/ARQ async job payloads. |
| **Group B (Identity)** | Payer & Practitioner Identity, Phone Normalization | [`api_and_event_contract_catalogue.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md) §1 | `payer_user_id` $\rightarrow$ `users.id`, `professional_profile_id` $\rightarrow$ `professional_profiles.id`, Safaricom canonical phone format `2547XXXXXXXX`. |
| **Group C (Programmes)** | Course Purchase Obligations & Enrolment Fulfilment | [`financial_obligation_and_allocation_model.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/financial_obligation_and_allocation_model.md) §6 | `POST /payments/obligations` (`programme_purchase`), CloudEvents `payment.fulfilled` triggers `enrolments.status = 'ACTIVE'`. |
| **Group D (Bookings)** | Appointment Obligations & Slot Fulfilment | [`financial_obligation_and_allocation_model.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/financial_obligation_and_allocation_model.md) §6 | 15-minute slot reservation TTL, CloudEvents `payment.fulfilled` triggers `bookings.status = 'CONFIRMED'`. |
| **Group F (Admin/Notif)** | Receipts, Financial Alerts & Clinical Redaction | [`api_and_event_contract_catalogue.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md) §5 | Strict clinical redaction (zero diagnoses or session notes in receipts), PII masking (`2547****1234`), admin review queues for reconciliation variances. |

---

## 4. Compliance with Wave 1 Restrictions

Group E has strictly complied with all Wave 1 operational restrictions:
1. **Zero Runtime Application Implementation**: Specifications, sequence diagrams, and mathematical formulations provided in full; no live payment checkout runtime code created.
2. **Zero Database Schema Modifications**: Consumed Phase 5 standalone package `psychhub_db` directly; zero Alembic migrations or DDL modifications created.
3. **Card Provider Selection Deferred**: Safaricom M-Pesa specified as initial mobile rail; international card gateway selection documented and deferred to Wave 3 under DEC-COMM-06.
4. **Disputed Policies Parameterized**: Discrepancies between Phase 3 proposals and Phase 5 seeds documented in DEC-COMM-01 through DEC-COMM-06 without encoding unapproved tariffs as binding rules.
5. **Mandatory Financial Controls**: Enforced zero-sum double-entry balancing (`trg_ledger_transaction_balance`), posted entry immutability (`trg_ledger_entry_immutable`), zero-browser-redirect fulfilment, sub-3000ms webhook ingestion, and provider secret segregation.
