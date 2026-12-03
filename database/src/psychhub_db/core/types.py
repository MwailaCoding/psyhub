"""Custom SQLAlchemy types and value objects enforcing PsychHub domain integrity."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN, InvalidOperation
from typing import Any, Tuple, Union

from psycopg.types.range import Range
from sqlalchemy import String, Numeric, DateTime, TypeDecorator
from sqlalchemy.dialects.postgresql import TSTZRANGE


# ============================================================================
# 1. Financial Precision & Money Types
# ============================================================================

SUPPORTED_CURRENCIES = frozenset({"KES", "USD", "EUR", "GBP", "UGX", "TZS", "RWF", "ZAR"})


class StrictNumeric(TypeDecorator):
    """Fixed-precision numeric column rejecting binary floating-point values.

    Enforces exact 2 decimal places and mandates decimal.Decimal or integer inputs.
    Rejects any Python float to eliminate binary rounding discrepancies.
    """

    impl = Numeric(12, 2)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, float):
            raise TypeError(
                f"Floating-point value {value!r} rejected for financial column. "
                "Floating-point arithmetic introduces precision loss. "
                "Use decimal.Decimal or integer amounts."
            )
        if isinstance(value, (int, str)):
            try:
                value = Decimal(str(value))
            except (InvalidOperation, ValueError) as err:
                raise ValueError(f"Invalid monetary numeric string {value!r}") from err
        elif not isinstance(value, Decimal):
            raise TypeError(f"Expected decimal.Decimal, got {type(value).__name__}: {value!r}")

        if not value.is_finite():
            raise ValueError("Monetary amount must be a finite number (NaN and Infinity are prohibited)")

        # Quantize to 2 decimal places with banker's rounding
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)

    def process_result_value(self, value: Any, dialect: Any) -> Decimal | None:
        if value is None:
            return None
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


class CurrencyCode(TypeDecorator):
    """ISO 4217 three-letter currency code type with uppercase normalization."""

    impl = String(3)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError(f"Currency must be a string, got {type(value).__name__}")
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError(f"Invalid ISO 4217 currency code: {value!r}. Must be 3 alphabetic characters.")
        return normalized

    def process_result_value(self, value: Any, dialect: Any) -> str | None:
        return value


@dataclass(frozen=True)
class Money:
    """Immutable composite value object representing a monetary amount and currency."""

    amount: Decimal
    currency: str = "KES"

    def __post_init__(self) -> None:
        if isinstance(self.amount, float):
            raise TypeError(
                f"Float {self.amount!r} forbidden in Money. Use decimal.Decimal."
            )
        dec_amount = Decimal(str(self.amount))
        if not dec_amount.is_finite():
            raise ValueError("Monetary amount must be a finite number (NaN and Infinity are prohibited)")
        object.__setattr__(
            self,
            "amount",
            dec_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN),
        )
        norm_curr = str(self.currency).strip().upper()
        if len(norm_curr) != 3 or not norm_curr.isalpha():
            raise ValueError(f"Invalid currency code: {self.currency!r}")
        object.__setattr__(self, "currency", norm_curr)

    def __composite_values__(self) -> Tuple[Decimal, str]:
        return self.amount, self.currency

    def __add__(self, other: "Money") -> "Money":
        if not isinstance(other, Money) or self.currency != other.currency:
            raise ValueError(
                f"Cannot add money of differing currencies: {self.currency} vs {getattr(other, 'currency', None)}"
            )
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        if not isinstance(other, Money) or self.currency != other.currency:
            raise ValueError(
                f"Cannot subtract money of differing currencies: {self.currency} vs {getattr(other, 'currency', None)}"
            )
        return Money(self.amount - other.amount, self.currency)


# ============================================================================
# 2. Temporal & Concurrency Range Types
# ============================================================================

def make_booking_range(start: datetime, end: datetime) -> Range[datetime]:
    """Constructs a validated half-open '[)' UTC timestamp range for slot reservations."""
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        raise TypeError("start and end must be datetime instances")

    # Ensure timezone awareness (defaulting to UTC if naive)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    else:
        start = start.astimezone(timezone.utc)

    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    else:
        end = end.astimezone(timezone.utc)

    if start >= end:
        raise ValueError(f"Range start ({start}) must be strictly earlier than end ({end})")

    return Range(lower=start, upper=end, bounds="[)")


class DateTimeRange(TypeDecorator):
    """PostgreSQL TSTZRANGE wrapper enforcing half-open '[)' intervals and UTC normalization."""

    impl = TSTZRANGE
    cache_ok = True

    def process_bind_param(
        self, value: Union[Range[datetime], Tuple[datetime, datetime], None], dialect: Any
    ) -> Range[datetime] | None:
        if value is None:
            return None
        if isinstance(value, tuple) and len(value) == 2:
            return make_booking_range(value[0], value[1])
        if isinstance(value, Range):
            if value.lower is None or value.upper is None:
                raise ValueError("Booking ranges must be bounded on both ends")
            return make_booking_range(value.lower, value.upper)
        raise TypeError(f"Invalid range value: {value!r}. Expected psycopg Range or (start, end) tuple.")

    def process_result_value(self, value: Any, dialect: Any) -> Range[datetime] | None:
        return value


# ============================================================================
# 3. Timezone-Aware UTC Timestamp Type
# ============================================================================

class UTCDateTime(TypeDecorator):
    """DateTime type that guarantees timezone-aware UTC datetime instances in Python."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError(f"Expected datetime object, got {type(value).__name__}")
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Any, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
