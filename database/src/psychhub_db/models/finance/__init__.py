"""Domain 5 (cont): Double-Entry Financial Ledger, Payouts & Reconciliation Models."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    String,
    Boolean,
    Integer,
    Numeric,
    DateTime,
    Text,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from psychhub_db.core.base import Base


# ---------------------------------------------------------------------------
# Ledger Account
# ---------------------------------------------------------------------------


class LedgerAccount(Base):
    """Chart-of-accounts entry — each account type in the double-entry ledger."""

    __tablename__ = "ledger_accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    account_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    account_name: Mapped[str] = mapped_column(String(128), nullable=False)
    account_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # asset, liability, equity, revenue, expense
    normal_balance: Mapped[str] = mapped_column(
        String(16), default="debit", nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    parent_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ledger_accounts.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')",
            name="ck_ledger_account_type",
        ),
        CheckConstraint(
            "normal_balance IN ('debit', 'credit')",
            name="ck_ledger_normal_balance",
        ),
    )


# ---------------------------------------------------------------------------
# Ledger Transaction
# ---------------------------------------------------------------------------


class LedgerTransaction(Base):
    """A balanced double-entry transaction — debits must equal credits when posted."""

    __tablename__ = "ledger_transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    transaction_reference: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    is_posted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    posted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    voided_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    voided_by_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ledger_transactions.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    entries: Mapped[List["LedgerEntry"]] = relationship(
        "LedgerEntry", back_populates="transaction"
    )

    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('payment_received', 'commission_earned', "
            "'professional_payout', 'refund_issued', 'adjustment', 'reversal')",
            name="ck_ledger_txn_type",
        ),
        Index("ix_ledger_txn_source", "source_document_type", "source_document_id"),
        Index("ix_ledger_txn_posted", "is_posted"),
    )


# ---------------------------------------------------------------------------
# Ledger Entry
# ---------------------------------------------------------------------------


class LedgerEntry(Base):
    """Individual debit or credit line within a ledger transaction."""

    __tablename__ = "ledger_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ledger_transactions.id"),
        nullable=False,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ledger_accounts.id"), nullable=False
    )
    entry_type: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # 'debit' or 'credit'
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sequence_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    transaction: Mapped["LedgerTransaction"] = relationship(
        "LedgerTransaction", back_populates="entries"
    )
    account: Mapped["LedgerAccount"] = relationship("LedgerAccount")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_entry_positive_amount"),
        CheckConstraint(
            "entry_type IN ('debit', 'credit')", name="ck_entry_type"
        ),
        Index("ix_ledger_entry_transaction", "transaction_id"),
        Index("ix_ledger_entry_account", "account_id"),
    )


# ---------------------------------------------------------------------------
# Payout
# ---------------------------------------------------------------------------


class Payout(Base):
    """Payout batch to a professional — aggregates accrued earnings."""

    __tablename__ = "payouts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    payout_reference: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    professional_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professional_profiles.id"),
        nullable=False,
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    payout_provider: Mapped[str] = mapped_column(
        String(32), default="mpesa_b2c", nullable=False
    )
    provider_payout_reference: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="scheduled", nullable=False
    )
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    items: Mapped[List["PayoutItem"]] = relationship(
        "PayoutItem", back_populates="payout"
    )

    __table_args__ = (
        CheckConstraint(
            "total_amount > 0.00", name="ck_payout_positive_amount"
        ),
        CheckConstraint(
            "status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')",
            name="ck_payout_status",
        ),
        CheckConstraint(
            "approved_by_user_id IS NULL OR created_by_user_id IS NULL "
            "OR approved_by_user_id <> created_by_user_id",
            name="ck_payout_maker_checker_distinct",
        ),
        Index("ix_payouts_profile_status", "professional_profile_id", "status"),
        Index(
            "uq_payouts_provider_ref",
            "provider_payout_reference",
            unique=True,
            postgresql_where=text("provider_payout_reference IS NOT NULL"),
            sqlite_where=text("provider_payout_reference IS NOT NULL"),
        ),
    )


# ---------------------------------------------------------------------------
# Payout Item
# ---------------------------------------------------------------------------


class PayoutItem(Base):
    """Individual earning line included in a payout batch."""

    __tablename__ = "payout_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    payout_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payouts.id", ondelete="CASCADE"),
        nullable=False,
    )
    earning_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professional_earnings.id"),
        unique=True,
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)

    payout: Mapped["Payout"] = relationship("Payout", back_populates="items")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payout_item_positive_amount"),
    )


# ---------------------------------------------------------------------------
# Reconciliation Record
# ---------------------------------------------------------------------------


class ReconciliationRecord(Base):
    """Records of periodic financial reconciliation runs."""

    __tablename__ = "reconciliation_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    reconciliation_reference: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    reconciliation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default="KES", nullable=False)
    expected_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    actual_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discrepancy: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending_review", nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    performed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "period_end > period_start",
            name="ck_recon_period_order",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')",
            name="ck_recon_status",
        ),
    )


__all__ = [
    "LedgerAccount",
    "LedgerTransaction",
    "LedgerEntry",
    "Payout",
    "PayoutItem",
    "ReconciliationRecord",
]
