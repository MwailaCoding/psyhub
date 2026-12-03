"""remove_payout_minimum_floor

Revision ID: f2c06b2e8d00
Revises: e1a06b1e7c00
Create Date: 2026-11-24 12:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f2c06b2e8d00"
down_revision: Union[str, None] = "e1a06b1e7c00"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the >= 1000.00 floor constraint
    op.drop_constraint(
        "ck_payout_minimum_amount",
        "payouts",
        type_="check",
    )
    # Add positive amount check constraint (> 0.00)
    op.create_check_constraint(
        "ck_payout_positive_amount",
        "payouts",
        "total_amount > 0.00",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_payout_positive_amount",
        "payouts",
        type_="check",
    )
    op.create_check_constraint(
        "ck_payout_minimum_amount",
        "payouts",
        "total_amount >= 1000.00",
    )
