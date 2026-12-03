"""DeclarativeBase, constraint naming conventions, and common model mixins."""

from datetime import datetime
import uuid

from typing import Any
from sqlalchemy import DateTime, MetaData, func, event
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Standardized PostgreSQL constraint naming conventions for deterministic migrations
POSTGRES_NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Authoritative base class for all PsychHub SQLAlchemy 2.x declarative models."""

    metadata = MetaData(naming_convention=POSTGRES_NAMING_CONVENTION)

    def __repr__(self) -> str:
        """Informative string representation showing table and primary key."""
        primary_keys = [
            f"{key}={getattr(self, key)!r}"
            for key in self.__table__.primary_key.columns.keys()
            if hasattr(self, key)
        ]
        return f"<{self.__class__.__name__}({', '.join(primary_keys)})>"


class UUIDPrimaryKeyMixin:
    """Mixin providing an RFC 4122 compliant UUID v4 primary key.

    Generates UUID v4 on client-side if unset and guarantees server-side default
    using PostgreSQL native gen_random_uuid() for direct SQL inserts.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
        doc="RFC 4122 UUID v4 primary key.",
    )


@event.listens_for(UUIDPrimaryKeyMixin, "init", propagate=True)
def _init_uuid_pk(target: Any, args: Any, kwargs: Any) -> None:
    """Ensure UUID primary key is generated immediately upon Python instantiation."""
    if "id" not in kwargs or kwargs["id"] is None:
        kwargs["id"] = uuid.uuid4()



class TimestampMixin:
    """Mixin providing timezone-aware created_at and updated_at timestamps.

    Uses PostgreSQL TIMESTAMPTZ (timestamp with time zone) ensuring all stored
    points in time are normalized to UTC.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        doc="UTC timestamp when the entity was created.",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        doc="UTC timestamp when the entity was last updated.",
    )
