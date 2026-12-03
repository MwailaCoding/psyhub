"""ws04_persistent_scheduling_extensions_prefs

Revision ID: e5b21d8d3e05
Revises: d4a10c7c2d04
Create Date: 2026-12-04 01:16:00.000000+00:00

Replaces in-memory process-local stores and no-op notification preferences (RISK-05, RISK-19) with PostgreSQL tables:
- availability_rules
- idempotency_records
- engagement_objectives
- engagement_session_summaries
- engagement_follow_up_activities
- engagement_shared_resources
- notification_preferences
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5b21d8d3e05"
down_revision: Union[str, None] = "d4a10c7c2d04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "availability_rules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("professional_profile_id", sa.UUID(), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="Africa/Nairobi", nullable=False),
        sa.Column("buffer_minutes", sa.Integer(), server_default="10", nullable=False),
        sa.Column("advance_notice_hours", sa.Integer(), server_default="2", nullable=False),
        sa.Column("max_advance_booking_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("weekly_working_hours_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("calendar_overrides_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["professional_profile_id"],
            ["professional_profiles.id"],
            name=op.f("fk_availability_rules_professional_profile_id_professional_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_availability_rules")),
        sa.UniqueConstraint("professional_profile_id", name="uq_availability_rules_professional_profile"),
    )

    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), server_default="200", nullable=False),
        sa.Column("response_payload", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_idempotency_records_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_records")),
        sa.UniqueConstraint("scope", "idempotency_key", name="uq_idempotency_scope_key"),
    )
    op.create_index("ix_idempotency_expires_at", "idempotency_records", ["expires_at"], unique=False)

    op.create_table(
        "engagement_objectives",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("relationship_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("target_date", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="in_progress", nullable=False),
        sa.Column("milestones_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["relationship_id"],
            ["client_professional_relationships.id"],
            name=op.f("fk_engagement_objectives_relationship_id_client_professional_relationships"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_engagement_objectives")),
    )
    op.create_index(
        "ix_engagement_objectives_relationship_id",
        "engagement_objectives",
        ["relationship_id"],
        unique=False,
    )

    op.create_table(
        "engagement_session_summaries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("relationship_id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("attendance_status", sa.String(length=32), nullable=False),
        sa.Column("administrative_notes", sa.Text(), nullable=False),
        sa.Column("action_items_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("recommended_next_interval_days", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["relationship_id"],
            ["client_professional_relationships.id"],
            name=op.f("fk_engagement_session_summaries_relationship_id_client_professional_relationships"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_engagement_session_summaries_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_engagement_session_summaries")),
        sa.UniqueConstraint("session_id", name="uq_engagement_session_summaries_session_id"),
    )
    op.create_index(
        "ix_engagement_session_summaries_relationship_id",
        "engagement_session_summaries",
        ["relationship_id"],
        unique=False,
    )

    op.create_table(
        "engagement_follow_up_activities",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("relationship_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("due_date", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("client_reflections", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["relationship_id"],
            ["client_professional_relationships.id"],
            name=op.f("fk_engagement_follow_up_activities_relationship_id_client_professional_relationships"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_engagement_follow_up_activities")),
    )
    op.create_index(
        "ix_engagement_follow_up_activities_relationship_id",
        "engagement_follow_up_activities",
        ["relationship_id"],
        unique=False,
    )

    op.create_table(
        "engagement_shared_resources",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("relationship_id", sa.UUID(), nullable=False),
        sa.Column("resource_id", sa.UUID(), nullable=False),
        sa.Column("shared_by_user_id", sa.UUID(), nullable=False),
        sa.Column("therapist_note", sa.Text(), nullable=True),
        sa.Column("shared_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["relationship_id"],
            ["client_professional_relationships.id"],
            name=op.f("fk_engagement_shared_resources_relationship_id_client_professional_relationships"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["shared_by_user_id"],
            ["users.id"],
            name=op.f("fk_engagement_shared_resources_shared_by_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_engagement_shared_resources")),
    )
    op.create_index(
        "ix_engagement_shared_resources_relationship_id",
        "engagement_shared_resources",
        ["relationship_id"],
        unique=False,
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("channels_json", sa.Text(), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notification_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_preferences")),
        sa.UniqueConstraint("user_id", "category", name="uq_notif_pref_user_category"),
    )
    op.create_index("ix_notif_pref_user", "notification_preferences", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_notif_pref_user", table_name="notification_preferences")
    op.drop_table("notification_preferences")
    op.drop_index("ix_engagement_shared_resources_relationship_id", table_name="engagement_shared_resources")
    op.drop_table("engagement_shared_resources")
    op.drop_index("ix_engagement_follow_up_activities_relationship_id", table_name="engagement_follow_up_activities")
    op.drop_table("engagement_follow_up_activities")
    op.drop_index("ix_engagement_session_summaries_relationship_id", table_name="engagement_session_summaries")
    op.drop_table("engagement_session_summaries")
    op.drop_index("ix_engagement_objectives_relationship_id", table_name="engagement_objectives")
    op.drop_table("engagement_objectives")
    op.drop_index("ix_idempotency_expires_at", table_name="idempotency_records")
    op.drop_table("idempotency_records")
    op.drop_table("availability_rules")
