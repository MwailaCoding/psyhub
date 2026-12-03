## 2026-11-10T15:53:08Z
You are Agent G04/G06 — Financial Integrity, Concurrency, Performance & Reliability Specialist (role: teamwork_worker).
Your working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g_m3\
Authoritative user request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Context and Inputs:
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_db\analysis.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_specs\analysis.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_g_workflows\analysis.md

Task:
You exclusively own and must author the following 3 comprehensive deliverables in `docs/qa/`:
1. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\08_financial_integrity_test_matrix.md`
2. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\09_concurrency_test_matrix.md`
3. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\10_performance_and_reliability_test_strategy.md`

Detailed Requirements for Each Deliverable:
- `08_financial_integrity_test_matrix.md`:
  - Duplicate payment callbacks: testing Safaricom Daraja duplicate callback replay, verifying 4-tier idempotency (Redis lock, unique checkout_request_id, payment state check, atomic outbox).
  - Duplicate fulfilment prevention: verifying that a second payment callback cannot re-grant access or double-book.
  - Financial ledger invariants:
    - Double-entry balance: every ledger transaction MUST have >= 2 entries where sum(debits) = sum(credits).
    - Immutability: trigger `trg_ledger_entry_immutable` blocking any UPDATE or DELETE on posted entries. Reversals must be executed via offsetting transactions.
    - Entry amount positivity: amount > 0.
    - Canonical 8 accounts: 1000 M-Pesa Clearing, 1010 Operating Bank, 1020 Escrow, 2000 Professional Payable, 2010 Client Refund Payable, 4000 Platform Commission, 4010 Processing Fees, 5000 Referral Expense.
  - Commission calculations: platform fee percentage, processing fees, net earnings calculation constraint (`net = gross - commission - fees`).
  - Refund accounting: partial refunds, full refunds, refund ceiling constraint (`sum(refunds) <= payment`), reversal ledger entries.
  - Payout reconciliation: minimum payout threshold (KES 1,000), balance verification, B2C callback reconciliation, ledger balance adjustments.
- `09_concurrency_test_matrix.md`:
  - Double-booking prevention: simultaneous slot reservation races testing the `btree_gist` temporal exclusion constraint `ex_slot_reservations_no_overlap`.
  - Race condition test harness: 10 concurrent requests for the exact same slot; assert exactly 1 succeeds and 9 receive HTTP 409 / exclusion constraint violation.
  - Simultaneous wallet/account debits: concurrent deduction tests preventing negative balances.
  - Database row-level locking (`SELECT ... FOR UPDATE`), transaction isolation levels, deadlock detection and handling.
  - Distributed locks (Redis Redlock / atomic SETNX with TTL) for payment callback processing and job workers.
  - Outbox message publishing races: concurrent outbox dispatchers with row-level locking (`FOR UPDATE SKIP LOCKED`).
- `10_performance_and_reliability_test_strategy.md`:
  - Request latency measurement: SLA benchmarks (p95 < 200ms, p99 < 500ms for read APIs; p95 < 500ms, p99 < 1200ms for write APIs; callback ACK < 3000ms).
  - Load and stress testing profiles using Locust / k6 (normal load, peak load, spike load, soak/endurance testing).
  - Database connection pool behavior: pool exhaustion under heavy concurrency, checkout timeout, connection recycling, max overflow limits, leak detection.
  - Background job retry and failure recovery: ARQ/Redis worker failure, jittered exponential backoff, dead letter queue (DLQ) processing.
  - Dependency outage handling: simulated network partitions, outages of Safaricom Daraja M-Pesa, Cloudflare R2, Twilio/Resend email, Redis; circuit breakers and graceful degradation.
  - Health and readiness behavior: `/health/live`, `/health/ready` probe semantics, degraded state reporting, Kubernetes lifecycle integration.
  - Observability evidence: Prometheus metrics, OpenTelemetry distributed tracing, structured logging with correlation IDs.

Write all 3 files completely, with deep technical rigor, concrete SQL and pytest-asyncio/locust test examples, and clear pass/fail criteria. NO placeholders or TODOs.
Write your handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g_m3\handoff.md`.
Use `send_message` to notify the orchestrator when completed.
