## 2026-11-10T15:21:27Z
You are Worker E-M1 for Group E of the PsychHub Phase 6 Backend Engineering programme.
Your Identity: worker_e_m1
Your Working Directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m1
Original Request Path: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY FIRST STEP: Read the file at c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md completely.

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Input Reference Artifacts to read:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_e\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e1\survey_models_migrations.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e2\survey_seeds_commercial.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e3\survey_architecture_contracts.md

Your Milestone Scope: Milestone 1 (BE-WS10 Payments & Transaction Processing)
You EXCLUSIVELY own and will author the following 5 deliverable files in `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e\`:
1. `be_ws10_detailed_engineering_specification.md` (Deliverable 1: Comprehensive BE-WS10 Engineering Specification)
2. `payment_lifecycle_diagram.md` (Deliverable 3: Payment Lifecycle Diagram)
3. `mpesa_integration_architecture.md` (Deliverable 4: M-Pesa Integration Architecture)
4. `callback_verification_and_idempotency_design.md` (Deliverable 5: Callback Verification and Idempotency Design)
5. `financial_obligation_and_allocation_model.md` (Deliverable 6: Financial Obligation and Allocation Model)

Key Technical Requirements for your Deliverables:
- Financial Obligations: Pre-payment liability tracking, lifecycle (`PENDING`, `PARTIALLY_PAID`, `PAID`, `CANCELLED`, `EXPIRED`), expiry handling (e.g. 15-min reservation TTL).
- Payment Initiation: Safe payment initiation flow for M-Pesa Express (STK Push) and C2B Paybill/BuyGoods.
- M-Pesa Provider Integration Architecture: Safaricom Daraja API client, OAuth token management/caching, STK Push (Lipa Na M-Pesa Online), C2B (Customer to Business), B2C (Business to Customer payouts/disbursements), B2B, Transaction Status Query, and Account Balance Query.
- Provider Request/Response Lifecycle: Full asynchronous request, synchronous acknowledgment, asynchronous callback handling, retry policies, backoff, and circuit breakers.
- Callback Verification & Ingress Security: IP whitelisting (`196.201.214.0/24` Safaricom CIDR), HTTPS TLS 1.2+, payload signature/passkey validation, sub-3000ms provider ACK response requirement, separate asynchronous processing worker.
- Payment State Management: Decoupled payment state machine (`INITIATED`, `PENDING`, `SETTLED`, `FAILED`, `CANCELLED`, `EXPIRED`, `REFUNDED`). Absolute architectural separation from booking state (Group D) and enrolment state (Group C).
- Idempotency & Duplicate Callback Protection: Multi-tier idempotency defense; `provider_events.idempotency_key` unique constraint; duplicate callback suppression; row-level locking (`SELECT ... FOR UPDATE`).
- Payment Allocation & Fulfilment: Splitting a single payment across multiple obligations (if applicable), full/partial allocation; publishing verified domain events (`payment.fulfilled`). Fulfilment rules prohibit any fulfilment based solely on browser redirects and require verified provider payment evidence.
- Refunds & Reversals: Partial and full refunds, refund ceiling enforcement (`refunded_amount <= settled_amount`), provider reversal requests.
- Failure handling: Failed, timed out, and cancelled payments; notifications to payer; unblocking reservations.
- Reconciliation & Audit: Structured audit trails, transaction logging with PII/secret redaction, reconciliation hooks for daily clearing.
- All diagrams must be rendered using complete, syntactically valid Mermaid diagrams (`stateDiagram-v2`, `sequenceDiagram`, `flowchart TD`).
- No placeholder TODOs or truncated sections. Complete, production-grade text.

Wave 1 Restrictions:
- Do NOT implement live checkout code or modify database migrations/schema.

Deliverables:
- Write the 5 deliverables directly to `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\phase6\group_e\`.
- Write your progress to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m1\progress.md`.
- Write your 5-component completion handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_e_m1\handoff.md`.
- Send a completion message to the orchestrator summarizing your deliverables.
