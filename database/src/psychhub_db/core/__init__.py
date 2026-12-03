"""PsychHub Core Database Architecture and Session Management."""

from psychhub_db.core.base import (
    Base,
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    POSTGRES_NAMING_CONVENTION,
)
from psychhub_db.core.config import (
    DatabaseSettings,
    get_settings,
    ensure_windows_libpq,
)
from psychhub_db.core.engine import (
    create_db_engine,
    get_engine,
    dispose_engine,
    register_pool_listeners,
)
from psychhub_db.core.session import (
    SessionLocal,
    get_session_factory,
    transaction_context,
    set_transaction_rls_context,
    get_db,
    get_rls_db,
)
from psychhub_db.core.types import (
    StrictNumeric,
    CurrencyCode,
    Money,
    DateTimeRange,
    UTCDateTime,
    make_booking_range,
)

__all__ = [
    # Base and Mixins
    "Base",
    "UUIDPrimaryKeyMixin",
    "TimestampMixin",
    "POSTGRES_NAMING_CONVENTION",
    # Configuration
    "DatabaseSettings",
    "get_settings",
    "ensure_windows_libpq",
    # Engine & Pool
    "create_db_engine",
    "get_engine",
    "dispose_engine",
    "register_pool_listeners",
    # Session & RLS Context
    "SessionLocal",
    "get_session_factory",
    "transaction_context",
    "set_transaction_rls_context",
    "get_db",
    "get_rls_db",
    # Custom Types
    "StrictNumeric",
    "CurrencyCode",
    "Money",
    "DateTimeRange",
    "UTCDateTime",
    "make_booking_range",
]
