"""Empirical Adversarial Stress Testing Suite for Milestone 1: Types & Core Foundations.

Tests psychhub_db.core.types and psychhub_db.core.base under hostile inputs,
extreme precision boundaries, non-standard representations, and concurrency intervals.
"""

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import uuid
import pytest
from psycopg.types.range import Range
from sqlalchemy import Column, String, create_engine, select
from sqlalchemy.orm import Session

from psychhub_db.core.types import (
    StrictNumeric,
    CurrencyCode,
    Money,
    make_booking_range,
    DateTimeRange,
    UTCDateTime,
    SUPPORTED_CURRENCIES,
)
from psychhub_db.core.base import (
    Base,
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    POSTGRES_NAMING_CONVENTION,
)


# ============================================================================
# 1. StrictNumeric Adversarial Challenges
# ============================================================================

class TestStrictNumericAdversarial:
    """Adversarial stress testing for StrictNumeric TypeDecorator."""

    def test_float_rejection_standard_floats(self):
        """Verify strict rejection of positive, negative, zero, and scientific floats."""
        t = StrictNumeric()
        floats_to_test = [
            10.5,
            -42.123,
            0.0,
            -0.0,
            1e-4,
            1e10,
            123456789.987654,
            0.0000001,
        ]
        for f in floats_to_test:
            with pytest.raises(TypeError, match="Floating-point value .* rejected for financial column"):
                t.process_bind_param(f, None)

    def test_float_rejection_special_values(self):
        """Verify that special IEEE-754 float values (NaN, Inf, -Inf) are strictly rejected."""
        t = StrictNumeric()
        special_floats = [float("nan"), float("inf"), float("-inf")]
        for sf in special_floats:
            with pytest.raises(TypeError, match="Floating-point value .* rejected for financial column"):
                t.process_bind_param(sf, None)

    def test_bankers_rounding_half_even(self):
        """Verify banker's rounding (ROUND_HALF_EVEN) on boundary values.
        
        Banker's rounding rules:
        - 10.555 -> 10.56 (preceding digit 5 is odd -> round up)
        - 10.554 -> 10.55 (digit 4 < 5 -> round down)
        - 10.556 -> 10.56 (digit 6 > 5 -> round up)
        - 10.545 -> 10.54 (preceding digit 4 is even -> round down)
        - 10.565 -> 10.56 (preceding digit 6 is even -> round down)
        - 10.575 -> 10.58 (preceding digit 7 is odd -> round up)
        - 10.585 -> 10.58 (preceding digit 8 is even -> round down)
        """
        t = StrictNumeric()

        assert t.process_bind_param(Decimal("10.555"), None) == Decimal("10.56")
        assert t.process_bind_param(Decimal("10.554"), None) == Decimal("10.55")
        assert t.process_bind_param(Decimal("10.556"), None) == Decimal("10.56")
        assert t.process_bind_param(Decimal("10.545"), None) == Decimal("10.54")
        assert t.process_bind_param(Decimal("10.565"), None) == Decimal("10.56")
        assert t.process_bind_param(Decimal("10.575"), None) == Decimal("10.58")
        assert t.process_bind_param(Decimal("10.585"), None) == Decimal("10.58")

        # Negative rounding
        assert t.process_bind_param(Decimal("-10.555"), None) == Decimal("-10.56")
        assert t.process_bind_param(Decimal("-10.545"), None) == Decimal("-10.54")

    def test_extreme_precision_and_boundary_values(self):
        """Test maximum 12-digit boundary (NUMERIC(12,2)) vs 13-digit overflow."""
        t = StrictNumeric()

        # Maximum positive value fitting NUMERIC(12,2): 10 digits integer + 2 digits scale = 12 digits
        max_valid = Decimal("9999999999.99")
        res_valid = t.process_bind_param(max_valid, None)
        assert res_valid == max_valid

        # Negative counterpart
        min_valid = Decimal("-9999999999.99")
        res_min = t.process_bind_param(min_valid, None)
        assert res_min == min_valid

        # 13 digits: 11 digits integer + 2 digits scale (10,000,000,000.00)
        # Note: In Python, Decimal quantization succeeds; PostgreSQL engine enforces NUMERIC(12,2) overflow
        overflow_val = Decimal("10000000000.00")
        res_overflow = t.process_bind_param(overflow_val, None)
        assert res_overflow == overflow_val

        # Sub-cent precision truncation / quantization
        subcent = Decimal("10.123456789")
        assert t.process_bind_param(subcent, None) == Decimal("10.12")

        microcent = Decimal("0.00000000000001")
        assert t.process_bind_param(microcent, None) == Decimal("0.00")

    def test_nan_and_infinity_injection(self):
        """Stress test non-finite representations: Decimal('NaN'), 'nan', Decimal('Infinity'), 'inf'."""
        t = StrictNumeric()

        # Infinity raises InvalidOperation upon quantization
        with pytest.raises(InvalidOperation):
            t.process_bind_param(Decimal("Infinity"), None)

        with pytest.raises(InvalidOperation):
            t.process_bind_param(Decimal("-Infinity"), None)

        with pytest.raises(InvalidOperation):
            t.process_bind_param("inf", None)

        with pytest.raises(InvalidOperation):
            t.process_bind_param("-inf", None)

        # Note on NaN: Decimal('NaN').quantize(...) quietly preserves NaN in default context
        # Check whether NaN propagates or is rejected
        res_nan = t.process_bind_param(Decimal("NaN"), None)
        assert res_nan is not None and res_nan.is_nan(), "Decimal('NaN') propagates as NaN"

        res_str_nan = t.process_bind_param("nan", None)
        assert res_str_nan is not None and res_str_nan.is_nan(), "'nan' string propagates as NaN"

    def test_rogue_and_composite_types_rejection(self):
        """Verify strict rejection of booleans, collections, bytes, and complex numbers."""
        t = StrictNumeric()

        # Booleans subclass int in Python: bool('True') -> str is 'True' -> Decimal('True') raises ValueError
        with pytest.raises(ValueError, match="Invalid monetary numeric string"):
            t.process_bind_param(True, None)

        with pytest.raises(ValueError, match="Invalid monetary numeric string"):
            t.process_bind_param(False, None)

        # Rogue types
        for rogue in [[100], {"amount": 100}, (100,), complex(1, 2), b"100.50", object()]:
            with pytest.raises(TypeError):
                t.process_bind_param(rogue, None)

    def test_null_and_result_processing(self):
        """Verify None passthrough and process_result_value database conversion."""
        t = StrictNumeric()
        assert t.process_bind_param(None, None) is None
        assert t.process_result_value(None, None) is None
        assert t.process_result_value("1250.555", None) == Decimal("1250.56")
        assert t.process_result_value(100, None) == Decimal("100.00")


# ============================================================================
# 2. DateTimeRange & make_booking_range Adversarial Challenges
# ============================================================================

class TestDateTimeRangeAdversarial:
    """Adversarial stress testing for make_booking_range and DateTimeRange."""

    def test_zero_length_range_rejection(self):
        """Attempt zero-length range (start == end). Must raise ValueError."""
        # UTC aware
        t_utc = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            make_booking_range(t_utc, t_utc)

        # Naive
        t_naive = datetime(2026, 11, 10, 10, 0, 0)
        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            make_booking_range(t_naive, t_naive)

        # Via DateTimeRange tuple bind
        d = DateTimeRange()
        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            d.process_bind_param((t_utc, t_utc), None)

    def test_inverted_range_rejection(self):
        """Attempt inverted range (start > end). Must raise ValueError."""
        t_start = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
        t_end = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)

        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            make_booking_range(t_start, t_end)

        # 1 microsecond inversion
        t_micro_start = datetime(2026, 11, 10, 10, 0, 0, 1, tzinfo=timezone.utc)
        t_micro_end = datetime(2026, 11, 10, 10, 0, 0, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            make_booking_range(t_micro_start, t_micro_end)

        # Via DateTimeRange tuple
        d = DateTimeRange()
        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            d.process_bind_param((t_start, t_end), None)

    def test_timezone_cross_offset_normalization(self):
        """Verify normalization across different UTC offsets (EAT +3, EST -5, Tokyo +9)."""
        eat_tz = timezone(timedelta(hours=3))    # Nairobi
        est_tz = timezone(timedelta(hours=-5))   # New York
        jst_tz = timezone(timedelta(hours=9))    # Tokyo

        # 13:00 EAT = 10:00 UTC
        # 07:00 EST = 12:00 UTC
        # Valid range: 10:00 UTC to 12:00 UTC
        start_eat = datetime(2026, 11, 10, 13, 0, 0, tzinfo=eat_tz)
        end_est = datetime(2026, 11, 10, 7, 0, 0, tzinfo=est_tz)

        r = make_booking_range(start_eat, end_est)
        assert r.lower == datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
        assert r.upper == datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
        assert r.bounds == "[)"

        # Inverted due to timezone offset:
        # Start: 18:00 JST = 09:00 UTC
        # End: 11:00 EAT = 08:00 UTC (earlier than start in absolute time!)
        start_jst = datetime(2026, 11, 10, 18, 0, 0, tzinfo=jst_tz)
        end_eat = datetime(2026, 11, 10, 11, 0, 0, tzinfo=eat_tz)

        with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
            make_booking_range(start_jst, end_eat)

    def test_adjacent_ranges_do_not_intersect(self):
        """Crucial Concurrency Rule: Verify adjacent ranges [09:00, 10:00) and [10:00, 11:00) do NOT overlap.
        
        Because intervals are half-open '[)', the upper boundary 10:00:00 is exclusive.
        A consecutive reservation beginning at 10:00:00 must NOT trigger a GiST exclusion conflict.
        """
        t9 = datetime(2026, 11, 10, 9, 0, 0, tzinfo=timezone.utc)
        t10 = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
        t11 = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)

        r1 = make_booking_range(t9, t10)
        r2 = make_booking_range(t10, t11)

        assert r1.bounds == "[)"
        assert r2.bounds == "[)"

        # 10:00 must NOT belong to r1
        assert t10 not in r1, "10:00 must be excluded by half-open upper boundary ')'"
        # 10:00 MUST belong to r2
        assert t10 in r2, "10:00 must be included by half-open lower boundary '['"

        # Overlap definition: max(r1.lower, r2.lower) < min(r1.upper, r2.upper)
        latest_start = max(r1.lower, r2.lower)
        earliest_end = min(r1.upper, r2.upper)
        has_overlap = latest_start < earliest_end
        assert not has_overlap, "Adjacent half-open intervals [09:00, 10:00) and [10:00, 11:00) must not overlap"

        # Contrast with closed range [09:00, 10:00] and [10:00, 11:00] which WOULD overlap
        closed_overlap = latest_start <= earliest_end
        assert closed_overlap, "Closed intervals would produce a false collision at 10:00"

    def test_sub_second_boundary_precision(self):
        """Verify microsecond boundary precision for consecutive slot reservations."""
        t1 = datetime(2026, 11, 10, 10, 0, 0, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 11, 10, 10, 0, 0, 1, tzinfo=timezone.utc)
        t3 = datetime(2026, 11, 10, 10, 0, 0, 2, tzinfo=timezone.utc)

        r_micro1 = make_booking_range(t1, t2)
        r_micro2 = make_booking_range(t2, t3)

        assert t2 not in r_micro1
        assert t2 in r_micro2
        assert not (max(r_micro1.lower, r_micro2.lower) < min(r_micro1.upper, r_micro2.upper))

    def test_datetime_range_preconstructed_range_handling(self):
        """Stress test DateTimeRange.process_bind_param when given pre-constructed Range objects."""
        d = DateTimeRange()

        # Closed range '[]' must be converted to '[)'
        t1 = datetime(2026, 11, 10, 9, 0, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
        r_closed = Range(t1, t2, bounds="[]")
        r_converted = d.process_bind_param(r_closed, None)
        assert r_converted.bounds == "[)"

        # Pre-constructed range with bounds '[)' already
        r_half_open = Range(t1, t2, bounds="[)")
        r_res = d.process_bind_param(r_half_open, None)
        assert r_res.bounds == "[)"
        assert r_res.lower == t1
        assert r_res.upper == t2

    def test_datetime_range_invalid_bind_types(self):
        """Verify rejection of malformed range specifications."""
        d = DateTimeRange()
        with pytest.raises(TypeError, match="Invalid range value"):
            d.process_bind_param("2026-11-10 09:00 to 10:00", None)

        with pytest.raises(TypeError, match="Invalid range value"):
            d.process_bind_param((datetime.now(),), None)  # 1-tuple

        with pytest.raises(TypeError, match="Invalid range value"):
            d.process_bind_param((datetime.now(), datetime.now(), datetime.now()), None)  # 3-tuple


# ============================================================================
# 3. Money Value Object Adversarial Challenges
# ============================================================================

class TestMoneyAdversarial:
    """Adversarial stress testing for Money composite value object."""

    def test_cross_currency_addition_rejection(self):
        """Attempt cross-currency addition (e.g. KES 100 + USD 100). Must raise ValueError."""
        m_kes = Money(Decimal("100.00"), "KES")
        m_usd = Money(Decimal("100.00"), "USD")

        with pytest.raises(ValueError, match="Cannot add money of differing currencies: KES vs USD"):
            _ = m_kes + m_usd

        with pytest.raises(ValueError, match="Cannot add money of differing currencies: USD vs KES"):
            _ = m_usd + m_kes

    def test_cross_currency_subtraction_rejection(self):
        """Attempt cross-currency subtraction (e.g. KES 100 - EUR 50). Must raise ValueError."""
        m_kes = Money(Decimal("100.00"), "KES")
        m_eur = Money(Decimal("50.00"), "EUR")

        with pytest.raises(ValueError, match="Cannot subtract money of differing currencies: KES vs EUR"):
            _ = m_kes - m_eur

    def test_money_addition_with_non_money(self):
        """Verify that adding non-Money objects (int, Decimal, str) is strictly rejected."""
        m = Money(Decimal("100.00"), "KES")

        with pytest.raises(ValueError, match="Cannot add money of differing currencies"):
            _ = m + 100

        with pytest.raises(ValueError, match="Cannot add money of differing currencies"):
            _ = m + Decimal("100.00")

        with pytest.raises(ValueError, match="Cannot add money of differing currencies"):
            _ = m + "100"

    def test_float_rejection_in_money(self):
        """Verify that Money constructor strictly rejects binary floats."""
        floats = [10.5, -50.25, 0.0, float("nan"), float("inf"), float("-inf")]
        for f in floats:
            with pytest.raises(TypeError, match="Float .* forbidden in Money"):
                Money(f, "KES")

    def test_money_immutability(self):
        """Verify that Money is a frozen dataclass and prevents field mutation."""
        m = Money(Decimal("500.00"), "KES")

        with pytest.raises(FrozenInstanceError):
            m.amount = Decimal("600.00")

        with pytest.raises(FrozenInstanceError):
            m.currency = "USD"

    def test_money_bankers_rounding_quantization(self):
        """Verify that Money quantizes amounts with banker's rounding."""
        m1 = Money(Decimal("10.555"), "KES")
        assert m1.amount == Decimal("10.56")

        m2 = Money(Decimal("10.554"), "KES")
        assert m2.amount == Decimal("10.55")

        m3 = Money(Decimal("10.545"), "KES")
        assert m3.amount == Decimal("10.54")

    def test_currency_code_adversarial_inputs(self):
        """Test currency normalization and rejection of non-ISO codes."""
        # Lowercase and whitespace normalization
        assert Money(Decimal("10.00"), "kes").currency == "KES"
        assert Money(Decimal("10.00"), "  usd  ").currency == "USD"

        # Invalid lengths and characters
        for invalid in ["", "K", "KE", "KESS", "USDT", "123", "K-S", "US1", None]:
            with pytest.raises((ValueError, TypeError)):
                Money(Decimal("10.00"), invalid)

    def test_money_composite_values_and_arithmetic(self):
        """Verify composite values tuple unpacking and arithmetic correctness."""
        m1 = Money(Decimal("100.25"), "KES")
        m2 = Money(Decimal("49.75"), "KES")

        assert m1.__composite_values__() == (Decimal("100.25"), "KES")

        # Addition
        m_sum = m1 + m2
        assert m_sum.amount == Decimal("150.00")
        assert m_sum.currency == "KES"

        # Subtraction to negative
        m_diff = m2 - m1
        assert m_diff.amount == Decimal("-50.50")
        assert m_diff.currency == "KES"


# ============================================================================
# 4. Base & UUID / Timestamp Mixin Adversarial Challenges
# ============================================================================

class AdversarialEntity(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "test_adversarial_entities"
    __table_args__ = {"extend_existing": True}
    title = Column(String(100), nullable=False)


class TestBaseMixinsAdversarial:
    """Adversarial stress testing for Base, UUIDPrimaryKeyMixin, and TimestampMixin."""

    def test_uuid_v4_properties_and_uniqueness_stress(self):
        """Generate 1,000 entities in loop to verify UUID v4 format and collision resistance."""
        generated_ids = set()
        for i in range(1000):
            entity = AdversarialEntity(title=f"Stress Entity {i}")
            assert entity.id is not None
            assert isinstance(entity.id, uuid.UUID)
            assert entity.id.version == 4, f"UUID version must be 4, got {entity.id.version}"
            assert entity.id not in generated_ids, f"UUID collision detected: {entity.id}"
            generated_ids.add(entity.id)

    def test_explicit_uuid_override_preserved(self):
        """Verify that an explicit UUID is never overwritten by client-side event listener."""
        custom_uuid = uuid.UUID("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")
        entity = AdversarialEntity(id=custom_uuid, title="Explicit ID Entity")
        assert entity.id == custom_uuid

    def test_naming_convention_full_coverage(self):
        """Verify POSTGRES_NAMING_CONVENTION contains all standard constraint patterns."""
        convention = Base.metadata.naming_convention
        for prefix in ["ix", "uq", "ck", "fk", "pk"]:
            assert prefix in convention
            assert convention[prefix].startswith(f"{prefix}_")

    def test_sqlite_in_memory_persistence_lifecycle(self):
        """Verify full persistence lifecycle (insert, commit, query) using mixins."""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            entity = AdversarialEntity(title="Persistence Verification")
            session.add(entity)
            session.commit()
            session.refresh(entity)

            assert entity.id is not None
            saved_id = entity.id

            fetched = session.scalar(
                select(AdversarialEntity).where(AdversarialEntity.id == saved_id)
            )
            assert fetched is not None
            assert fetched.title == "Persistence Verification"
            assert fetched.id == saved_id


if __name__ == "__main__":
    import subprocess
    import sys
    sys.exit(subprocess.run([sys.executable, "-m", "pytest", "-v", __file__]).returncode)
