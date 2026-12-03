"""Unit tests verifying DeclarativeBase, UUIDPrimaryKeyMixin, and TimestampMixin."""

from datetime import datetime, timezone
import uuid
import pytest
from sqlalchemy import Column, String, create_engine, select, DateTime
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import UUID

from psychhub_db.core.base import Base, UUIDPrimaryKeyMixin, TimestampMixin, POSTGRES_NAMING_CONVENTION


class MockEntity(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "test_mock_entities"
    name = Column(String(50), nullable=False)


@pytest.fixture
def in_memory_session():
    """Provides an in-memory SQLite session for fast unit verification of mixins & attributes."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_naming_convention_structure():
    """Verifies that constraint naming conventions are configured on Base.metadata."""
    convention = Base.metadata.naming_convention
    assert convention is not None
    assert convention["ix"] == "ix_%(column_0_label)s"
    assert convention["uq"] == "uq_%(table_name)s_%(column_0_name)s"
    assert convention["ck"] == "ck_%(table_name)s_%(constraint_name)s"
    assert convention["fk"] == "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"
    assert convention["pk"] == "pk_%(table_name)s"


def test_uuid_primary_key_mixin_attributes():
    """Verifies that UUIDPrimaryKeyMixin sets appropriate column configurations."""
    col = MockEntity.__table__.c.id
    assert col.primary_key is True
    assert isinstance(col.type, UUID)
    assert col.type.as_uuid is True
    assert col.default is not None
    assert col.server_default is not None
    assert "gen_random_uuid" in str(col.server_default.arg).lower()
    # Redundant index=True must not be set on primary key
    assert not col.index
    index_names = [idx.name for idx in MockEntity.__table__.indexes]
    assert "ix_mock_entities_id" not in index_names


def test_timestamp_mixin_attributes():
    """Verifies that TimestampMixin sets timezone-aware columns with server defaults."""
    c_created = MockEntity.__table__.c.created_at
    c_updated = MockEntity.__table__.c.updated_at

    assert isinstance(c_created.type, DateTime)
    assert c_created.type.timezone is True
    assert c_created.nullable is False
    assert c_created.server_default is not None

    assert isinstance(c_updated.type, DateTime)
    assert c_updated.type.timezone is True
    assert c_updated.nullable is False
    assert c_updated.server_default is not None
    assert c_updated.onupdate is not None


def test_uuid_generation_and_persistence(in_memory_session: Session):
    """Verifies that entity instances automatically generate a UUID client-side and persist correctly."""
    entity = MockEntity(name="Mental Wellness Diagnostic")
    assert entity.id is not None
    assert isinstance(entity.id, uuid.UUID)

    in_memory_session.add(entity)
    in_memory_session.commit()
    in_memory_session.refresh(entity)

    assert entity.id is not None
    assert entity.name == "Mental Wellness Diagnostic"

    retrieved = in_memory_session.scalar(
        select(MockEntity).where(MockEntity.id == entity.id)
    )
    assert retrieved is not None
    assert retrieved.name == "Mental Wellness Diagnostic"


def test_repr_method():
    """Verifies the informative string representation of Base entities."""
    test_id = uuid.uuid4()
    entity = MockEntity(id=test_id, name="Session Record")
    rep = repr(entity)
    assert "MockEntity" in rep
    assert str(test_id) in rep


def test_explicit_uuid_retained():
    """Verifies that an explicitly provided UUID is preserved and not overwritten."""
    explicit_id = uuid.UUID("12345678-1234-5678-1234-567812345678")
    entity = MockEntity(id=explicit_id, name="Explicit ID Entity")
    assert entity.id == explicit_id

