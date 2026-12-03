"""wave2_batch_a_commercial_foundation

Revision ID: a1d08e4f9a01
Revises: f2c06b2e8d00
Create Date: 2026-11-24 21:30:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1d08e4f9a01"
down_revision: Union[str, None] = "f2c06b2e8d00"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Update check constraint on professional_subscriptions to include 'pending'
    op.drop_constraint(
        "ck_subscription_status",
        "professional_subscriptions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_subscription_status",
        "professional_subscriptions",
        "status IN ('pending', 'active', 'past_due', 'cancelled', 'expired')",
    )

    # 2. Add payment_allocation_id column and foreign key to professional_subscriptions
    op.add_column(
        "professional_subscriptions",
        sa.Column("payment_allocation_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_professional_subscriptions_payment_allocation_id_payment_allocations"),
        "professional_subscriptions",
        "payment_allocations",
        ["payment_allocation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_prof_subscriptions_allocation",
        "professional_subscriptions",
        ["payment_allocation_id"],
        unique=False,
    )


def downgrade() -> None:
    # 1. Drop foreign key, index and column
    op.drop_index("ix_prof_subscriptions_allocation", table_name="professional_subscriptions")
    op.drop_constraint(
        op.f("fk_professional_subscriptions_payment_allocation_id_payment_allocations"),
        "professional_subscriptions",
        type_="foreignkey",
    )
    op.drop_column("professional_subscriptions", "payment_allocation_id")

    # 2. Revert check constraint on professional_subscriptions
    op.drop_constraint(
        "ck_subscription_status",
        "professional_subscriptions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_subscription_status",
        "professional_subscriptions",
        "status IN ('active', 'past_due', 'cancelled', 'expired')",
    )
