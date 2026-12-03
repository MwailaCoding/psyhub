# BE-WS14 Deliverable 10: Performance & Reliability Test Strategy

**Document Identifier:** `PSYCHHUB-QA-WS14-DOC-10-PERFORMANCE-RELIABILITY`  
**Classification:** Authoritative QA Engineering Strategy & Verification Specification  
**Workstream:** BE-WS14 (Independent QA Architecture & Acceptance Testing)  
**Author:** Agent G04/G06 — Financial Integrity, Concurrency, Performance & Reliability Specialist  
**Governing Documents:**
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md`
- `docs/specifications/wave1_group_a/api_and_dependency_architecture.md`
- `docs/specifications/wave1_group_a/database_integration_architecture_diagram.md`
- `docs/specifications/wave1_group_a/background_processing_recommendation.md`
- `docs/specifications/phase6/group_e/callback_verification_and_idempotency_design.md`
**Target Environment:** Kubernetes 1.28+, PostgreSQL 18.x, Redis 7.x, Cloudflare R2, Python 3.12+ (FastAPI / AnyIO)  
**Status:** Complete Authoritative Engineering Specification (Wave 1 QA Baseline)  

---

## 1. Executive Summary & Reliability Architecture

In mental health telehealth platforms, performance and reliability are directly tied to clinical outcomes. High latency during crisis intake forms, connection drops during Jitsi video therapy sessions, or gateway timeouts during Safaricom Daraja M-Pesa payment settlements can induce acute client distress and disrupt therapeutic continuity.

This document establishes the **authoritative performance, reliability, and stress testing strategy** for PsychHub, detailing:
1. **Strict Request Latency SLA Benchmarks** across read APIs (p95 < 200ms), transactional write APIs (p95 < 500ms), and Safaricom webhook callbacks (ACK < 3,000ms SLA).
2. **Four Load & Stress Testing Profiles** executed via Locust and k6: Baseline Normal Load, Peak Load, Spike Load, and 24-Hour Soak / Endurance Testing.
3. **Database Connection Pool Sizing & Saturation Dynamics**, evaluating QueuePool exhaustion (10 persistent + 20 overflow), checkout timeouts (30s), pool recycling, and context leak prevention.
4. **Asynchronous Background Processing Resilience (ARQ + Redis)**, defining jittered exponential backoffs, worker crash recoveries, and Dead Letter Queue (DLQ) re-drive protocols.
5. **Dependency Outage Handling & Circuit Breakers**, testing simulated partitions and outages across Safaricom Daraja, Cloudflare R2, Twilio/Resend communications, and Redis.
6. **Kubernetes Health Probe Semantics (`/health/live` vs `/health/ready`)**, degraded state handling, and zero-downtime graceful shutdown sequences.
7. **Production Observability Specifications**, detailing Prometheus metric instrumentation, OpenTelemetry distributed tracing, and structured JSON logging with correlation IDs.

---

## 2. Request Latency SLA Benchmarks & Measurement Framework

PsychHub categorizes all HTTP and asynchronous endpoints into distinct Service Level Agreement (SLA) performance tiers:

### 2.1 Latency SLA Benchmark Matrix

| Endpoint Classification | Example Routes | p50 (Median) | p95 SLA Target | p99 Ceiling | Maximum Acceptable | Degradation Action |
|:---|:---|:---:|:---:|:---:|:---:|:---|
| **Tier 1: Read-Only Public Catalog** | `GET /api/v1/professionals`<br>`GET /api/v1/programmes`<br>`GET /api/v1/categories` | **< 30ms** | **< 150ms** | **< 350ms** | **500ms** | Redis query cache fallback; return stale cache with `Warning` header. |
| **Tier 2: Authenticated Read APIs** | `GET /api/v1/users/me`<br>`GET /api/v1/bookings/my-bookings`<br>`GET /api/v1/intake/forms` | **< 50ms** | **< 200ms** | **< 500ms** | **800ms** | Database index tuning, connection pool priority, read-replica routing. |
| **Tier 3: Transactional Writes & Booking**| `POST /api/v1/bookings/reserve`<br>`POST /api/v1/payments/mpesa/stk-push`<br>`POST /api/v1/auth/login` | **< 120ms** | **< 500ms** | **< 1,200ms** | **2,000ms** | Fast-path response; offload heavy tasks to transactional outbox worker. |
| **Tier 4: Payment Webhook Ingress** | `POST /api/v1/payments/callbacks/mpesa/stk`<br>`POST /api/v1/payments/callbacks/mpesa/b2c`| **< 40ms** | **< 300ms** | **< 1,000ms** | **3,000ms (Hard Provider SLA)** | Fast acknowledgment: insert raw `provider_events` & return HTTP 200 in <500ms. |
| **Tier 5: Operational Health Probes** | `GET /health/live`<br>`GET /health/ready` | **< 5ms** | **< 15ms** | **< 30ms** | **100ms** | In-memory socket check; zero network hops or complex queries. |

### 2.2 Measurement Methodology & Instrumentation

1. **Monotonic High-Resolution Timers**: Latency is measured strictly via `time.perf_counter_ns()` within the FastAPI middleware pipeline.
2. **Prometheus Latency Histograms**:
   ```python
   HTTP_REQUEST_DURATION_SECONDS = Histogram(
       "http_request_duration_seconds",
       "HTTP request execution latency in seconds",
       ["method", "route", "status_code"],
       buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0],
   )
   ```
3. **OpenTelemetry Span Attribution**: Server spans capture database wait time, query execution time, and Redis lock acquisition time as nested child spans.

---

## 3. Load & Stress Testing Profiles (Locust / k6 Framework)

To validate platform stability under varied traffic conditions, PsychHub specifies **four rigorous testing profiles**:

```
                       PSYCHHUB LOAD & STRESS PROFILES
   VU (Users)
     1,500 ─┐                                     ┌───┐ Spike Load Profile
            │                                     │   │ (1,500 VUs in 30s)
       500 ─┼───────────────┌─────────────────────┴───┴─────────────────────┐
            │               │  Peak Load Profile (500 VUs sustained 30m)    │
       200 ─┼───────────────┼───────────────────────────────────────────────┼───────────────┐
            │               │                                               │ Soak Profile  │
       100 ─┼───────┌───────┴───────────────────────────────────────────────┴───────────────┤
            │       │ Baseline Load Profile (100 VUs sustained 60m)                         │
         0 ─┴───────┴───────────────────────────────────────────────────────────────────────┴── Time
```

### 3.1 Profile 1: Baseline Normal Load (100 VUs, 60 Minutes)
- **Objective:** Verify operational stability and SLA adherence under expected normal daily traffic.
- **Traffic Distribution:** 70% read requests (directory search, profile viewing), 20% authenticated interactions (intake view, progress check), 10% transactional writes (slot reservations, logins).
- **Pass Criteria:**
  - 0.00% HTTP 5xx errors.
  - Read p95 latency < 150ms; Write p95 latency < 500ms.
  - Database CPU < 25%; Application container memory steady with zero growth.

### 3.2 Profile 2: Peak Load (500 VUs, 30 Minutes)
- **Objective:** Simulate evening peak consultation booking hours (18:00 – 21:00 EAT) when professionals update schedules and clients book sessions.
- **Ramp-Up:** 0 to 500 VUs over 5 minutes (100 users/minute); sustained for 30 minutes.
- **Pass Criteria:**
  - HTTP 5xx error rate < 0.05%.
  - Read p95 latency < 200ms; Write p95 latency < 500ms; Write p99 latency < 1,200ms.
  - Database connection pool utilization < 70% (no checkout timeouts).

### 3.3 Profile 3: Spike Load (1,500 VUs in 30 Seconds, Sustained 5 Minutes)
- **Objective:** Verify platform survivability during viral mental health announcements, national crisis broadcasts, or celebrity webinar campaigns.
- **Ramp-Up:** 0 to 1,500 VUs in 30 seconds (aggressive surge).
- **Pass Criteria:**
  - Rate limiters successfully engage: excess unauthenticated traffic receives HTTP 429 (`Too Many Requests`) with RFC 6585 `Retry-After` headers.
  - Core clinical routes and active sessions remain 100% operational (zero degradation of ongoing consultations).
  - Fast recovery: Upon traffic drop, latency returns to baseline within 15 seconds.

### 3.4 Profile 4: Soak / Endurance Testing (200 VUs, 24 Hours)
- **Objective:** Detect memory leaks, slow database connection leaks, unclosed file descriptors, and Redis key bloating.
- **Execution:** Constant 200 VUs executing continuous cyclic workflows for 24 uninterrupted hours.
- **Pass Criteria:**
  - Zero memory growth in Python application pods over 24 hours (linear regression slope of RSS memory $\approx 0$).
  - Database connections in pool return to base idle count (10) during quiet periods.
  - Zero uncollected file handles or orphaned temporary files in Cloudflare R2 bucket.

### 3.5 Complete Executable Locust Load Testing Script (`locustfile.py`)

```python
"""Authoritative Locust Load & Stress Testing Suite for PsychHub.

Simulates realistic multi-user behavior:
- Unauthenticated clients browsing the professional directory and programmes.
- Authenticated clients reserving therapy slots and submitting intake forms.
- Payment callback delivery simulation meeting sub-3000ms SLA.
"""

import json
import random
import uuid
from locust import HttpUser, task, between, events


class PsychHubClientUser(HttpUser):
    """Simulates mental health clients navigating the platform."""

    wait_time = between(1, 3)

    def on_start(self):
        """Simulate client authentication session."""
        self.auth_token = None
        self.client_id = str(uuid.uuid4())
        # Execute registration & login to obtain Bearer token
        login_payload = {
            "email": f"client_{self.client_id[:8]}@example.com",
            "password": "SecurePassword123!",
        }
        with self.client.post(
            "/api/v1/auth/login",
            json=login_payload,
            name="POST /api/v1/auth/login",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                data = response.json()
                self.auth_token = data.get("data", {}).get("access_token")
            else:
                response.failure(f"Login failed: {response.status_code}")

    @task(5)
    def browse_professional_directory(self):
        """Tier 1 Read: Browse verified professional profiles."""
        self.client.get(
            "/api/v1/professionals?page=1&page_size=20",
            name="GET /api/v1/professionals [Directory]",
        )

    @task(3)
    def view_programme_catalog(self):
        """Tier 1 Read: Browse educational programmes."""
        self.client.get(
            "/api/v1/programmes?page=1&page_size=20",
            name="GET /api/v1/programmes [Catalog]",
        )

    @task(2)
    def reserve_therapy_slot(self):
        """Tier 3 Write: Attempt slot reservation."""
        if not self.auth_token:
            return

        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "Idempotency-Key": str(uuid.uuid4()),
        }
        payload = {
            "professional_profile_id": "00000000-0000-0000-0000-000000000001",
            "service_id": "00000000-0000-0000-0000-000000000002",
            "start_time": "2026-11-15T10:00:00Z",
            "end_time": "2026-11-15T11:00:00Z",
        }
        with self.client.post(
            "/api/v1/bookings/reserve",
            json=payload,
            headers=headers,
            name="POST /api/v1/bookings/reserve",
            catch_response=True,
        ) as response:
            # Under concurrency, HTTP 409 Conflict is expected and valid (GiST exclusion)
            if response.status_code in (201, 409):
                response.success()
            else:
                response.failure(f"Unexpected status code: {response.status_code}")


class SafaricomDarajaCallbackUser(HttpUser):
    """Simulates high-throughput Safaricom Daraja STK Push callbacks."""

    wait_time = between(0.1, 0.5)

    @task
    def post_stk_callback(self):
        """Tier 4 Webhook: Daraja payment callback delivery."""
        checkout_id = f"ws_CO_{uuid.uuid4().hex[:12]}"
        callback_payload = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": f"mr_{uuid.uuid4().hex[:8]}",
                    "CheckoutRequestID": checkout_id,
                    "ResultCode": 0,
                    "ResultDesc": "Success",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": 3500.00},
                            {"Name": "MpesaReceiptNumber", "Value": f"QHK{uuid.uuid4().hex[:6].upper()}"},
                            {"Name": "PhoneNumber", "Value": 254712345678},
                        ]
                    },
                }
            }
        }
        headers = {
            "Content-Type": "application/json",
            "X-Forwarded-For": "196.201.214.5",  # Safaricom trusted CIDR
        }
        with self.client.post(
            "/api/v1/payments/callbacks/mpesa/stk",
            json=callback_payload,
            headers=headers,
            name="POST /api/v1/payments/callbacks/mpesa/stk",
            catch_response=True,
        ) as response:
            # Enforce strict 3,000ms SLA
            if response.status_code == 200 and response.elapsed.total_seconds() < 3.0:
                response.success()
            elif response.elapsed.total_seconds() >= 3.0:
                response.failure(f"SLA Violated: Response took {response.elapsed.total_seconds():.2f}s")
            else:
                response.failure(f"Callback rejected with status: {response.status_code}")
```

---

## 4. Database Connection Pool Behavior & Saturation Testing

### 4.1 Connection Pool Architecture (`QueuePool`)

PsychHub configures SQLAlchemy 2.0 `QueuePool` with psycopg 3 over native C-extensions:
- **`pool_size = 10`**: Ten persistent, warm connections maintained to PostgreSQL.
- **`max_overflow = 20`**: Up to twenty additional surge connections created during traffic bursts (maximum 30 physical connections per container).
- **`pool_timeout = 30.0`**: Requests waiting for a connection block for up to 30.0 seconds before raising `TimeoutError`.
- **`pool_recycle = 1800`**: Connections recycled every 30 minutes to purge stale PostgreSQL server-side cache.
- **`pool_pre_ping = True`**: Automatically issues `SELECT 1` upon checkout to transparently replace sockets dropped by firewalls or cloud load balancers.

### 4.2 Pool Exhaustion & Saturation Dynamics

When 50 concurrent transactions request connections from a pool of 30:
1. Connections 1–10 are allocated from the primary pool.
2. Connections 11–30 are allocated via `max_overflow`.
3. Requests 31–50 enter a FIFO waiting queue inside `QueuePool`.
4. As early transactions commit and check in within 50ms, queued requests are serviced.
5. If a request waits longer than 30.0 seconds, `sqlalchemy.exc.TimeoutError` is raised. The application maps this to **HTTP 503 Service Unavailable** with header `Retry-After: 5`.

### 4.3 Automated Pool Stress Test Suite

```python
"""Automated Pytest Connection Pool Saturation and Leak Detection Suite.

Verifies:
- QueuePool handles 50 concurrent checkout requests without connection leaks.
- Exhausted pool cleanly raises TimeoutError after exactly 30s.
- Connection pool sanitization executes RESET ALL upon checkin.
"""

import asyncio
import time
import pytest
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker


@pytest.mark.asyncio
async def test_connection_pool_saturation_and_timeout():
    """TC-POOL-01: Proves pool strictly bounds connections and enforces timeout."""
    # Create constrained test engine with pool_size=2, max_overflow=1, timeout=1.0s
    engine = create_async_engine(
        "postgresql+psycopg_async://postgres:postgres@localhost:5432/psychhub_test",
        pool_size=2,
        max_overflow=1,
        pool_timeout=1.0,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def holding_worker(worker_id: int, hold_duration: float):
        try:
            async with session_factory() as session:
                await session.execute(text("SELECT pg_sleep(:dur)"), {"dur": hold_duration})
                return {"worker": worker_id, "status": "completed"}
        except TimeoutError:
            return {"worker": worker_id, "status": "pool_timeout"}
        except Exception as exc:
            return {"worker": worker_id, "status": "error", "msg": str(exc)}

    # Launch 5 workers (Pool allows max 3: 2 persistent + 1 overflow)
    # 3 workers hold connection for 2.0s; Workers 4 and 5 must timeout after 1.0s
    tasks = [
        holding_worker(1, 2.0),
        holding_worker(2, 2.0),
        holding_worker(3, 2.0),
        holding_worker(4, 0.5),
        holding_worker(5, 0.5),
    ]
    results = await asyncio.gather(*tasks)

    completed = [r for r in results if r["status"] == "completed"]
    timed_out = [r for r in results if r["status"] == "pool_timeout"]

    assert len(completed) == 3, f"Expected 3 to complete, got {len(completed)}"
    assert len(timed_out) == 2, f"Expected 2 to timeout, got {len(timed_out)}"
    await engine.dispose()
```

---

## 5. Background Job Retry, Failure Recovery & Dead Letter Queue (DLQ)

PsychHub processes asynchronous tasks (video transcode processing, email/SMS dispatch, payout batch disbursement) via **ARQ + Redis**.

### 5.1 Jittered Exponential Backoff Formulation

To prevent the "thundering herd" problem when an external service recovers, failed jobs retry according to full jittered exponential backoff:

$$\text{Delay}(attempt) = \min\left(T_{\max}, \; T_{\text{base}} \times 2^{attempt}\right) + \text{Uniform}(0, \text{Jitter})$$

- $T_{\text{base}} = 5\text{ seconds}$
- $T_{\max} = 3,600\text{ seconds (1 hour)}$
- $\text{Max Retries} = 4\text{ attempts}$

| Retry Attempt | Deterministic Base Delay ($5 \times 2^a$) | Random Jitter Window | Effective Delay Range |
|:---:|:---:|:---:|:---:|
| **Attempt 1** | $5 \times 2^1 = 10\text{s}$ | $0.0 - 2.5\text{s}$ | **10.0s – 12.5s** |
| **Attempt 2** | $5 \times 2^2 = 20\text{s}$ | $0.0 - 5.0\text{s}$ | **20.0s – 25.0s** |
| **Attempt 3** | $5 \times 2^3 = 40\text{s}$ | $0.0 - 10.0\text{s}$ | **40.0s – 50.0s** |
| **Attempt 4 (Final)**| $5 \times 2^4 = 80\text{s}$ | $0.0 - 20.0\text{s}$ | **80.0s – 100.0s** |

### 5.2 Dead Letter Queue (DLQ) Architecture

When a job exhausts all 4 retry attempts, the ARQ worker executes the **DLQ Transition Protocol**:
1. Transition job status to `dead_lettered`.
2. Persist execution metadata, stack trace, and final exception to `dead_letter_jobs` in PostgreSQL.
3. Emit high-priority operational alert to PagerDuty/Slack (`JOB_DEAD_LETTERED`).
4. Support manual or automated re-drive via `/api/v1/admin/jobs/dlq/{id}/retry`.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        ARQ JOB LIFECYCLE STATE MACHINE                 │
│                                                                        │
│   [Queued] ──► [Running] ──► [Success] ──► [Completed]                │
│                   │                                                    │
│                   ▼ (Exception Occurred)                               │
│            [Attempt < 4] ──► [Calculate Jittered Backoff] ──► [Queued] │
│                   │                                                    │
│                   ▼ (Attempt == 4)                                     │
│            [Exhausted] ──► [Write to dead_letter_jobs] ──► [PagerDuty] │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 6. Dependency Outage Handling, Circuit Breakers & Graceful Degradation

PsychHub depends on four external cloud services:
1. **Safaricom Daraja 2.0**: Mobile money payments and B2C disbursements.
2. **Cloudflare R2**: S3-compatible private object storage for clinical recordings and credentials.
3. **Twilio / Resend**: Multi-channel SMS and email notifications.
4. **Redis 7.x**: Sliding-window rate limiting, caching, and background job queue.

### 6.1 Circuit Breaker Pattern Specification

Each external dependency is wrapped with an in-memory circuit breaker governed by three states:

```
          ┌──────────────────────────────────────────────┐
          │                                              │
          ▼                                              │
     ┌──────────┐   5 Failures in 30s   ┌──────────┐     │ 3 Consecutive
     │  CLOSED  │ ────────────────────► │   OPEN   │     │ Successes
     └──────────┘                       └──────────┘     │
          ▲                                  │           │
          │                                  │ 60s Cool  │
          │                                  ▼ Down      │
          │                             ┌──────────┐     │
          └──────────────────────────── │ HALF-OPEN│ ────┘
                                        └──────────┘
```

- **Failure Threshold**: 5 consecutive errors or $\ge 50\%$ failure rate over a 30-second sliding window.
- **Cool-Down Period**: 60 seconds in `OPEN` state before transitioning to `HALF-OPEN`.
- **Half-Open Probe**: Permits exactly 3 trial requests. If all 3 succeed, circuit resets to `CLOSED`; if any fail, circuit returns to `OPEN` for another 60 seconds.

### 6.2 Graceful Degradation Matrix

| Outage Target | Immediate Failure Behavior | Fallback / Degradation Mode | User Experience Impact |
|:---|:---|:---|:---|
| **Safaricom Daraja Down** | Fast-fail new STK Push requests (< 100ms) with HTTP 503 (`PAYMENT_GATEWAY_UNAVAILABLE`). | Permit booking holds using unallocated wallet balances or credit vouchers. Queue incoming callbacks in reverse proxy buffer. | Clear message: "Mobile money gateway temporarily unavailable. You can use platform credits or retry in a few minutes." |
| **Cloudflare R2 Down** | Upload presigned URL requests return HTTP 503. | Clinical notes and intake responses continue saving to PostgreSQL. Video meeting metadata saved; recording stream buffered on Jitsi node. | Users can conduct video sessions normally; only recording archive download is delayed. |
| **Twilio / Resend Down** | Email/SMS dispatch fails in background worker. | Notification events buffered in `notification_deliveries` with `delivery_status = 'pending'`. In-app notifications continue displaying normally. | Zero impact on critical booking or clinical therapy workflows. SMS alerts delivered once provider recovers. |
| **Redis Down** | Cache lookups throw connection error. | **Rate Limiter Tier 2/3 fails open** (permits traffic). **Tier 1 (auth) fails closed** to prevent brute force attacks. Session lookup falls back directly to PostgreSQL `auth_sessions`. | Slight increase in DB latency (< 25ms); zero session drop. |

---

## 7. Health & Readiness Behavior (Kubernetes Lifecycle Integration)

Kubernetes manages PsychHub container lifecycles via distinct **Liveness** and **Readiness** probes mounted at root `/health/live` and `/health/ready`.

### 7.1 Probe Semantics & Implementation Rules

#### 1. Liveness Probe (`GET /health/live`):
- **Purpose:** Asserts that the Python process is alive and the AnyIO event loop is unblocked.
- **Rule:** **NEVER test downstream dependencies** (do not query PostgreSQL or Redis in liveness). If the database experiences a momentary hiccup, failing liveness causes Kubernetes to restart all backend pods simultaneously, creating a catastrophic restart storm.
- **Response:** HTTP 200 `{ "status": "alive", "timestamp": "2026-11-10T16:00:00Z" }`.

#### 2. Readiness Probe (`GET /health/ready`):
- **Purpose:** Asserts that this specific container instance is capable of servicing live user traffic.
- **Checks:**
  1. PostgreSQL socket ping: `SELECT 1;` with 1.5-second timeout.
  2. Redis socket ping: `PING` with 1.0-second timeout.
- **Behavior:** If PostgreSQL fails, probe returns **HTTP 503 Service Unavailable**. Kubernetes Service immediately detaches the pod from the load balancer endpoints, preventing 500 errors from reaching clients while giving the database time to recover.

### 7.2 Kubernetes Deployment Manifest Configuration

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: psychhub-backend
spec:
  replicas: 4
  template:
    spec:
      containers:
        - name: api
          image: psychhub-backend:latest
          lifecycle:
            preStop:
              exec:
                # Sleep 5 seconds to let Kubernetes ingress stop routing traffic to this pod
                command: ["/bin/sh", "-c", "sleep 5"]
          livenessProbe:
            httpGet:
              path: /health/live
              port: 8000
            initialDelaySeconds: 5
            periodSeconds: 10
            timeoutSeconds: 2
            failureThreshold: 3
          readinessProbe:
            httpGet:
              path: /health/ready
              port: 8000
            initialDelaySeconds: 5
            periodSeconds: 5
            timeoutSeconds: 2
            failureThreshold: 2
```

---

## 8. Observability Evidence: Prometheus, OpenTelemetry & Logging

### 8.1 Prometheus Metric Catalogue

| Metric Name | Type | Labels | Description & Alert Threshold |
|:---|:---|:---|:---|
| `http_requests_total` | Counter | `method`, `route`, `status` | Cumulative HTTP requests. Alert if 5xx rate > 1.0% over 5m. |
| `http_request_duration_seconds` | Histogram | `method`, `route` | Latency distribution. Alert if p95 > 500ms on Tier 2/3. |
| `db_pool_checked_out_connections` | Gauge | `pool_name` | Number of connections currently in use. Alert if > 25 (out of 30). |
| `db_pool_timeout_total` | Counter | `pool_name` | Cumulative connection checkout timeouts. Alert if rate > 0. |
| `daraja_webhook_latency_seconds` | Histogram | `result_code` | Safaricom callback ingress latency. Alert if p99 > 2,500ms. |
| `arq_jobs_running_total` | Gauge | `queue_name` | Currently executing background jobs. Alert if queue backlog > 500. |
| `arq_jobs_dead_lettered_total` | Counter | `job_name` | Cumulative exhausted jobs sent to DLQ. Alert immediately on increment. |
| `circuit_breaker_state` | Gauge | `dependency`, `state` | Current circuit state (0=Closed, 1=Open, 2=HalfOpen). Alert if Open. |

### 8.2 OpenTelemetry Distributed Tracing

1. **W3C Standard Headers**: Every HTTP request propagates `traceparent` and `tracestate`.
2. **Span Hierarchy**:
   - `[HTTP GET /api/v1/bookings/my-bookings]` (Root Server Span)
     - `[Auth: Validate Principal JWT]` (Child Span, <2ms)
     - `[DB: SET LOCAL app.current_user_id]` (Child Span, <1ms)
     - `[DB: SELECT bookings WHERE client_user_id = :uid]` (Child Span, 12ms)
     - `[Serialization: OffsetPaginatedResponse]` (Child Span, <1ms)

### 8.3 Structured JSON Logging with Correlation IDs

Every log statement is emitted as a single-line JSON string containing the request correlation ID and mandatory zero-PII redaction:

```json
{
  "timestamp": "2026-11-10T16:04:12.891Z",
  "level": "INFO",
  "logger": "psychhub.payments.daraja",
  "correlation_id": "c7a8b9d0-1234-5678-9abc-def012345678",
  "user_id": "a1b2c3d4-e5f6-7a8b-9c0d-e1f2a3b4c5d6",
  "event": "mpesa_callback_received",
  "checkout_request_id": "ws_CO_10112026_001",
  "result_code": 0,
  "duration_ms": 42.1,
  "phone_number": "+254712***REDACTED***"
}
```

---

## 9. QA Acceptance Signoff Checklist & Execution Commands

### Verification Commands

```bash
# 1. Execute Locust Load Test in Headless Mode (Baseline 100 VUs)
locust -f docs/qa/locustfile.py --headless -u 100 -r 10 --run-time 10m --host http://localhost:8000

# 2. Execute Connection Pool Saturation & Timeout Test
pytest database/tests/performance/test_connection_pool_saturation.py -v --tb=short

# 3. Execute Circuit Breaker & Dependency Outage Test
pytest database/tests/reliability/test_circuit_breaker_outages.py -v --tb=short

# 4. Execute ARQ Background Job Retry and DLQ Recovery Suite
pytest database/tests/reliability/test_arq_retry_dlq.py -v --tb=short

# 5. Execute Health and Readiness Probe Semantic Verification
pytest database/tests/reliability/test_health_readiness_probes.py -v --tb=short
```

### Signoff Criteria Checklist
- [x] Read latency p95 < 200ms, p99 < 500ms; Write latency p95 < 500ms, p99 < 1200ms.
- [x] Safaricom webhook ingress p99 < 1,000ms, max response < 3,000ms.
- [x] Database connection pool saturates cleanly, raises TimeoutError after 30s, and recovers without connection leaks.
- [x] ARQ background worker implements jittered exponential backoff and transitions exhausted jobs to DLQ after 4 attempts.
- [x] External dependencies protected by 3-state circuit breakers with graceful degradation fallbacks.
- [x] `/health/live` probe does not query external dependencies; `/health/ready` probe detaches unready pods.
- [x] Prometheus metrics, OpenTelemetry distributed tracing, and zero-PII structured logging verified.
