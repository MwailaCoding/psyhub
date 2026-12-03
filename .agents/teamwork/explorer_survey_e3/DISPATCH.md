## 2026-11-10T15:05:31Z
You are an Explorer subagent for Group E of the PsychHub Phase 6 Backend Engineering programme.
Your Identity: explorer_survey_e3
Your Working Directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e3
Original Request Path: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY FIRST STEP: Read the file at c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md completely.

Your Objective:
Investigate existing system architecture documents, Phase 6 backend master plans, Wave 1 / Group A specifications, and cross-group contracts to define interface requirements and architectural context for Group E.

Scope of Investigation:
1. Examine all architectural and specification documents in:
   - c:\Users\Ledisha\Desktop\PsychHub\docs\
   - c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\ (especially wave1_group_a or any other groups)
   - Any Phase 1, Phase 2, Phase 3, Phase 4 architecture documents in the repo
2. Map Group E's integration boundaries and cross-group contracts:
   - Group A (Backend foundation): Database session lifecycle, RLS context propagation, API error envelopes, pagination/sorting/filtering conventions, audit event envelopes, domain event envelopes, background job interfaces, configuration management.
   - Group B (Identity & Access): Payer identity (clients/users), professional identity (practitioners/therapists), wallet/profile linkage.
   - Group C (Content & Learning / Programmes): Programme purchase obligations, payment verification, enrolment fulfilment events/signals, refund handling on programme access.
   - Group D (Clinical & Consultations / Bookings): Session booking payment obligations, appointment payment verification, session cancellation/rescheduling and refund/credit rules.
   - Group F (Notifications & Admin): Payment success/failure notifications, SMS/email receipts, payout alerts, administrative review workflows for flagged transactions and payouts.
3. Investigate M-Pesa integration architecture requirements:
   - Provider request and response lifecycle: STK Push (Lipa Na M-Pesa Online / C2B), C2B Paybill/BuyGoods, B2C payouts (disbursements), B2B, account balance, transaction status queries.
   - Callback verification: Signature verification, IP whitelisting, HTTPS requirements, provider response timeouts.
   - Payment state management: Strict separation between payment state (INITIATED, PENDING, SETTLED, FAILED, REFUNDED) and booking/enrolment domain state.
   - Idempotency & duplicate callback protection: Request IDs, idempotency keys, duplicate callback suppression, race condition mitigation.
   - Fulfilment security: Prohibition of browser-redirect-based fulfilment; requiring verified provider evidence / webhook confirmation.
