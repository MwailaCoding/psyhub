"""Adversarial stress-test probes for Milestone 1."""

import sys
from decimal import Decimal
import pytest
from datetime import datetime, timezone, timedelta
from psycopg.types.range import Range

from psychhub_db.core.types import (
    StrictNumeric, Money, CurrencyCode, make_booking_range, DateTimeRange, UTCDateTime
)
from psychhub_db.core.base import Base, UUIDPrimaryKeyMixin, TimestampMixin
from psychhub_db.core.config import DatabaseSettings
from psychhub_db.core.session import set_transaction_rls_context

print("=== STARTING ADVERSARIAL STRESS-TESTS ===")

# 1. StrictNumeric Adversarial Probes
sn = StrictNumeric()

# Test float rejection
try:
    sn.process_bind_param(1.0, None)
    assert False, "Failed to reject float 1.0"
except TypeError:
    print("[PASS] Float 1.0 rejected with TypeError")

try:
    sn.process_bind_param(float("nan"), None)
    assert False, "Failed to reject float nan"
except TypeError:
    print("[PASS] Float NaN rejected with TypeError")

try:
    sn.process_bind_param(float("inf"), None)
    assert False, "Failed to reject float inf"
except TypeError:
    print("[PASS] Float Inf rejected with TypeError")

# Test boolean input (bool is subclass of int in Python)
try:
    sn.process_bind_param(True, None)
    assert False, "Failed to reject boolean True"
except ValueError:
    print("[PASS] Boolean True rejected with ValueError")

# Test scientific notation string
res_sci = sn.process_bind_param("1e2", None)
assert res_sci == Decimal("100.00"), f"Scientific notation handling failed: {res_sci}"
print(f"[PASS] Scientific notation parsed to {res_sci}")

# Test banker rounding
r1 = sn.process_bind_param(Decimal("2.505"), None)
r2 = sn.process_bind_param(Decimal("2.515"), None)
assert r1 == Decimal("2.50"), f"Expected 2.50 got {r1}" # rounds to nearest even
assert r2 == Decimal("2.52"), f"Expected 2.52 got {r2}" # rounds to nearest even
print(f"[PASS] Banker rounding confirmed: 2.505 -> {r1}, 2.515 -> {r2}")

# 2. Money Value Object Adversarial Probes
try:
    Money(10.5, "KES")
    assert False, "Failed to reject float in Money"
except TypeError:
    print("[PASS] Float rejected in Money constructor")

m1 = Money(Decimal("100.00"), "kes")
assert m1.currency == "KES", "Currency uppercase normalization failed"
print("[PASS] Currency lowercase normalized to uppercase KES")

try:
    Money(Decimal("100.00"), "K1S")
    assert False, "Failed to reject non-alpha currency"
except ValueError:
    print("[PASS] Non-alphabetic currency K1S rejected")

try:
    Money(Decimal("100.00"), "KE")
    assert False, "Failed to reject 2-letter currency"
except ValueError:
    print("[PASS] 2-letter currency KE rejected")

# 3. Booking Range & Interval Probes
t1 = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
t2 = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)
t3 = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)

rng1 = make_booking_range(t1, t2)
rng2 = make_booking_range(t2, t3)

assert rng1.bounds == "[)", f"Incorrect bounds: {rng1.bounds}"
assert rng2.bounds == "[)", f"Incorrect bounds: {rng2.bounds}"
# Adjacent check
overlap = (rng1.lower < rng2.upper and rng2.lower < rng1.upper)
assert not overlap, "Adjacent booking ranges [10, 11) and [11, 12) must not overlap!"
print("[PASS] Adjacent booking ranges [10, 11) and [11, 12) strictly disjoint")

# Naive timezone auto-localization
naive_start = datetime(2026, 11, 10, 8, 0, 0)
naive_end = datetime(2026, 11, 10, 9, 0, 0)
rng_naive = make_booking_range(naive_start, naive_end)
assert rng_naive.lower.tzinfo == timezone.utc
assert rng_naive.upper.tzinfo == timezone.utc
print("[PASS] Naive datetimes localized to UTC")

# Negative duration
try:
    make_booking_range(t2, t1)
    assert False, "Negative duration allowed!"
except ValueError:
    print("[PASS] Inverted/negative duration rejected")

# Zero duration
try:
    make_booking_range(t1, t1)
    assert False, "Zero duration allowed!"
except ValueError:
    print("[PASS] Zero duration rejected")

print("=== ALL ADVERSARIAL CHECKS PASSED ===")
