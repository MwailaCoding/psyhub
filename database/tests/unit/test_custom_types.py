"""Unit tests verifying StrictNumeric, Money, CurrencyCode, DateTimeRange, and UTCDateTime."""

from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from psycopg.types.range import Range

from psychhub_db.core.types import (
    StrictNumeric,
    CurrencyCode,
    Money,
    make_booking_range,
    DateTimeRange,
    UTCDateTime,
)


# ============================================================================
# 1. StrictNumeric Tests
# ============================================================================

def test_strict_numeric_rejects_floats():
    """Verifies that StrictNumeric explicitly rejects Python float instances."""
    type_instance = StrictNumeric()

    with pytest.raises(TypeError, match="Floating-point value .* rejected for financial column"):
        type_instance.process_bind_param(100.50, None)

    with pytest.raises(TypeError):
        type_instance.process_bind_param(0.01, None)

    with pytest.raises(TypeError):
        type_instance.process_bind_param(1e-4, None)


def test_strict_numeric_accepts_decimals_and_quantizes():
    """Verifies that StrictNumeric accepts Decimal, integer, string, and quantizes to 2 decimals."""
    type_instance = StrictNumeric()

    # Decimal input with banker's rounding
    result = type_instance.process_bind_param(Decimal("100.555"), None)
    assert result == Decimal("100.56")

    # Integer input
    result_int = type_instance.process_bind_param(500, None)
    assert result_int == Decimal("500.00")

    # String input
    result_str = type_instance.process_bind_param("250.75", None)
    assert result_str == Decimal("250.75")

    # None passthrough
    assert type_instance.process_bind_param(None, None) is None


def test_strict_numeric_rejects_invalid_types():
    """Verifies that StrictNumeric rejects invalid object types and malformed strings."""
    type_instance = StrictNumeric()

    with pytest.raises(ValueError, match="Invalid monetary numeric string"):
        type_instance.process_bind_param("not_a_number", None)

    with pytest.raises(TypeError, match="Expected decimal.Decimal"):
        type_instance.process_bind_param([100], None)


def test_strict_numeric_process_result_value():
    """Verifies that result value from database is converted to quantized Decimal."""
    type_instance = StrictNumeric()
    assert type_instance.process_result_value("499.90", None) == Decimal("499.90")
    assert type_instance.process_result_value(500, None) == Decimal("500.00")
    assert type_instance.process_result_value(None, None) is None


# ============================================================================
# 2. CurrencyCode Tests
# ============================================================================

def test_currency_code_validation():
    """Verifies that CurrencyCode enforces 3 uppercase alphabetic characters."""
    curr_type = CurrencyCode()

    assert curr_type.process_bind_param("kes", None) == "KES"
    assert curr_type.process_bind_param("USD ", None) == "USD"
    assert curr_type.process_bind_param("  eur  ", None) == "EUR"
    assert curr_type.process_bind_param(None, None) is None

    with pytest.raises(ValueError, match="Invalid ISO 4217 currency code"):
        curr_type.process_bind_param("US", None)

    with pytest.raises(ValueError, match="Invalid ISO 4217 currency code"):
        curr_type.process_bind_param("USDT", None)

    with pytest.raises(ValueError, match="Invalid ISO 4217 currency code"):
        curr_type.process_bind_param("US1", None)

    with pytest.raises(TypeError, match="Currency must be a string"):
        curr_type.process_bind_param(123, None)


# ============================================================================
# 3. Money Value Object Tests
# ============================================================================

def test_money_value_object():
    """Verifies that Money composite object operates strictly with Decimals."""
    m1 = Money(Decimal("1000.00"), "KES")
    m2 = Money(Decimal("250.50"), "KES")

    m_sum = m1 + m2
    assert m_sum.amount == Decimal("1250.50")
    assert m_sum.currency == "KES"

    m_diff = m1 - m2
    assert m_diff.amount == Decimal("749.50")
    assert m_diff.currency == "KES"

    assert m1.__composite_values__() == (Decimal("1000.00"), "KES")

    with pytest.raises(TypeError, match="Float .* forbidden in Money"):
        Money(100.50, "KES")

    m_usd = Money(Decimal("100.00"), "USD")
    with pytest.raises(ValueError, match="Cannot add money of differing currencies"):
        _ = m1 + m_usd

    with pytest.raises(ValueError, match="Cannot subtract money of differing currencies"):
        _ = m1 - m_usd


def test_money_currency_normalization():
    """Verifies that Money normalizes currency string and rejects invalid lengths."""
    m = Money(Decimal("50.00"), "usd")
    assert m.currency == "USD"

    with pytest.raises(ValueError, match="Invalid currency code"):
        Money(Decimal("50.00"), "US")


# ============================================================================
# 4. DateTimeRange & make_booking_range Tests
# ============================================================================

def test_booking_range_half_open_bounds():
    """Verifies that make_booking_range produces half-open '[)' UTC ranges."""
    start = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)

    r = make_booking_range(start, end)
    assert r.lower == start
    assert r.upper == end
    assert r.bounds == "[)"

    # Adjacent ranges must not intersect: [10:00, 11:00) and [11:00, 12:00)
    start2 = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)
    end2 = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
    r2 = make_booking_range(start2, end2)

    # Intersection condition: (r.lower < r2.upper and r2.lower < r.upper)
    has_intersection = (r.lower < r2.upper and r2.lower < r.upper)
    assert not has_intersection, "Adjacent half-open intervals must not overlap"


def test_booking_range_rejects_negative_duration():
    """Verifies that range start >= end is rejected."""
    start = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
        make_booking_range(start, end)

    equal_time = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
        make_booking_range(equal_time, equal_time)


def test_booking_range_timezone_normalization():
    """Verifies that naive datetimes are localized to UTC."""
    start = datetime(2026, 11, 10, 10, 0, 0)
    end = datetime(2026, 11, 10, 11, 0, 0)

    r = make_booking_range(start, end)
    assert r.lower.tzinfo == timezone.utc
    assert r.upper.tzinfo == timezone.utc


def test_datetime_range_type_decorator():
    """Verifies that DateTimeRange handles bind params properly."""
    type_decorator = DateTimeRange()

    start = datetime(2026, 11, 10, 9, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)

    # Tuple input
    r_tuple = type_decorator.process_bind_param((start, end), None)
    assert isinstance(r_tuple, Range)
    assert r_tuple.bounds == "[)"

    # Existing Range input
    r_existing = Range(start, end, bounds="[]")
    r_converted = type_decorator.process_bind_param(r_existing, None)
    assert r_converted.bounds == "[)"

    # None
    assert type_decorator.process_bind_param(None, None) is None

    # Invalid input
    with pytest.raises(TypeError, match="Invalid range value"):
        type_decorator.process_bind_param("invalid_range", None)


# ============================================================================
# 5. UTCDateTime Tests
# ============================================================================

def test_utc_datetime_normalization():
    """Verifies that UTCDateTime normalizes naive and offset-aware datetimes to UTC."""
    utc_type = UTCDateTime()

    # Naive datetime
    naive_dt = datetime(2026, 11, 10, 14, 0, 0)
    bound_dt = utc_type.process_bind_param(naive_dt, None)
    assert bound_dt.tzinfo == timezone.utc

    # Offset-aware datetime (+3 hours)
    eat_tz = timezone(timedelta(hours=3))
    eat_dt = datetime(2026, 11, 10, 17, 0, 0, tzinfo=eat_tz)
    bound_eat = utc_type.process_bind_param(eat_dt, None)
    assert bound_eat.tzinfo == timezone.utc
    assert bound_eat.hour == 14

    assert utc_type.process_bind_param(None, None) is None
    assert utc_type.process_result_value(None, None) is None

    with pytest.raises(TypeError, match="Expected datetime object"):
        utc_type.process_bind_param("2026-11-10", None)


# ============================================================================
# 6. Hardening & Edge-Case Probes (M1 Remediation)
# ============================================================================

def test_strict_numeric_rejects_nan_and_inf():
    """Verifies that StrictNumeric explicitly rejects NaN and Infinity."""
    sn = StrictNumeric()

    with pytest.raises(ValueError, match="finite number"):
        sn.process_bind_param(Decimal("NaN"), None)

    with pytest.raises(ValueError, match="finite number"):
        sn.process_bind_param(Decimal("Infinity"), None)

    with pytest.raises(ValueError, match="finite number"):
        sn.process_bind_param(Decimal("-Infinity"), None)


def test_money_rejects_nan_and_inf():
    """Verifies that Money value object rejects NaN and Infinity amounts."""
    with pytest.raises(ValueError, match="finite number"):
        Money(Decimal("NaN"), "KES")

    with pytest.raises(ValueError, match="finite number"):
        Money(Decimal("Infinity"), "USD")

    with pytest.raises(ValueError, match="finite number"):
        Money(Decimal("-Infinity"), "EUR")


def test_datetime_range_validates_preexisting_range():
    """Verifies that DateTimeRange does not bypass UTC normalization or duration checks on Range inputs."""
    dtr = DateTimeRange()

    # Inverted range with '[)' bounds must be rejected
    bad_inverted = Range(
        datetime(2026, 11, 10, 15, 0),
        datetime(2026, 11, 10, 14, 0),
        bounds="[)",
    )
    with pytest.raises(ValueError, match="strictly earlier than end"):
        dtr.process_bind_param(bad_inverted, None)

    # Equal start and end (zero duration) must be rejected
    zero_duration = Range(
        datetime(2026, 11, 10, 14, 0),
        datetime(2026, 11, 10, 14, 0),
        bounds="[)",
    )
    with pytest.raises(ValueError, match="strictly earlier than end"):
        dtr.process_bind_param(zero_duration, None)

    # Naive datetimes in Range must be normalized to UTC
    naive_range = Range(
        datetime(2026, 11, 10, 10, 0),
        datetime(2026, 11, 10, 11, 0),
        bounds="[)",
    )
    processed = dtr.process_bind_param(naive_range, None)
    assert processed.lower.tzinfo == timezone.utc
    assert processed.upper.tzinfo == timezone.utc
    assert processed.bounds == "[)"

    # Unbounded ranges must be rejected
    unbounded_lower = Range(None, datetime(2026, 11, 10, 11, 0), bounds="[)")
    with pytest.raises(ValueError, match="bounded on both ends"):
        dtr.process_bind_param(unbounded_lower, None)

    unbounded_upper = Range(datetime(2026, 11, 10, 10, 0), None, bounds="[)")
    with pytest.raises(ValueError, match="bounded on both ends"):
        dtr.process_bind_param(unbounded_upper, None)

