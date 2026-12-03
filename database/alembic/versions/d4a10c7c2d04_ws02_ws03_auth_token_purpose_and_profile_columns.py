"""ws02_ws03_auth_token_purpose_and_profile_columns

Revision ID: d4a10c7c2d04
Revises: c3f20a6b1c03
Create Date: 2026-12-04 01:15:00.000000+00:00

Adds:
- email_verifications.purpose with strict CHECK constraint separating
  email_verification vs password_reset tokens (RISK-03).
- professional_profiles.slug (unique nullable) and avatar_url (nullable) (RISK-02/RISK-18).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4a10c7c2d04"
down_revision: Union[str, None] = "c3f20a6b1c03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "email_verifications",
        sa.Column(
            "purpose",
            sa.String(length=32),
            server_default="email_verification",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_email_verifications_purpose",
        "email_verifications",
        "purpose IN ('email_verification', 'password_reset')",
    )

    op.add_column(
        "professional_profiles",
        sa.Column("slug", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "professional_profiles",
        sa.Column("avatar_url", sa.String(length=512), nullable=True),
    )
    op.create_index(
        "ix_professional_profiles_slug",
        "professional_profiles",
        ["slug"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_professional_profiles_slug", table_name="professional_profiles")
    op.drop_column("professional_profiles", "avatar_url")
    op.drop_column("professional_profiles", "slug")
    op.drop_constraint(
        "ck_email_verifications_purpose",
        "email_verifications",
        type_="check",
    )
    op.drop_column("email_verifications", "purpose")
