"""wave2_commercial_lifecycle_and_integrity

Revision ID: b2e19f5a0b02
Revises: a1d08e4f9a01
Create Date: 2026-11-25 00:35:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b2e19f5a0b02"
down_revision: Union[str, None] = "a1d08e4f9a01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Payments: obligation binding & Daraja STK correlation/receipt columns
    op.add_column("payments", sa.Column("obligation_id", sa.UUID(), nullable=True))
    op.add_column("payments", sa.Column("checkout_request_id", sa.String(length=128), nullable=True))
    op.add_column("payments", sa.Column("merchant_request_id", sa.String(length=128), nullable=True))
    op.add_column("payments", sa.Column("provider_receipt_number", sa.String(length=128), nullable=True))
    op.create_foreign_key(
        op.f("fk_payments_obligation_id_financial_obligations"),
        "payments",
        "financial_obligations",
        ["obligation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_payments_obligation", "payments", ["obligation_id"], unique=False)
    op.create_index(
        "uq_payments_checkout_request_id",
        "payments",
        ["checkout_request_id"],
        unique=True,
        postgresql_where=sa.text("checkout_request_id IS NOT NULL"),
    )
    op.create_index(
        "uq_payments_provider_receipt_number",
        "payments",
        ["provider_receipt_number"],
        unique=True,
        postgresql_where=sa.text("provider_receipt_number IS NOT NULL"),
    )

    # 2. FinancialObligations: target lookup index
    op.create_index(
        "ix_obligations_target",
        "financial_obligations",
        ["target_type", "target_id"],
        unique=False,
    )

    # 3. ProfessionalSubscriptions: eligibility index & uniqueness invariants
    op.create_index(
        "ix_prof_subscriptions_eligibility",
        "professional_subscriptions",
        ["professional_profile_id", "status", "current_period_end"],
        unique=False,
    )
    op.create_index(
        "uq_prof_sub_one_active",
        "professional_subscriptions",
        ["professional_profile_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "uq_prof_sub_payment_allocation",
        "professional_subscriptions",
        ["payment_allocation_id"],
        unique=True,
        postgresql_where=sa.text("payment_allocation_id IS NOT NULL"),
    )

    # 4. SubscriptionEvents: immutable lifecycle audit trail
    op.create_table(
        "subscription_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("subscription_id", sa.UUID(), nullable=False),
        sa.Column("professional_profile_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("old_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("old_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("old_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_allocation_id", sa.UUID(), nullable=True),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('created_pending', 'activated', 'renewed', "
            "'cancelled', 'expired', 'marked_past_due', 'payment_linked')",
            name="ck_sub_event_type",
        ),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["professional_subscriptions.id"],
            name=op.f("fk_subscription_events_subscription_id_professional_subscriptions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["professional_profile_id"],
            ["professional_profiles.id"],
            name=op.f("fk_subscription_events_professional_profile_id_professional_profiles"),
        ),
        sa.ForeignKeyConstraint(
            ["payment_allocation_id"],
            ["payment_allocations.id"],
            name=op.f("fk_subscription_events_payment_allocation_id_payment_allocations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_subscription_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscription_events")),
    )
    op.create_index(
        "ix_subscription_events_sub_created",
        "subscription_events",
        ["subscription_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_subscription_events_profile",
        "subscription_events",
        ["professional_profile_id"],
        unique=False,
    )

    # 5. Payouts: maker-checker distinctness & provider payout reference uniqueness
    op.add_column("payouts", sa.Column("created_by_user_id", sa.UUID(), nullable=True))
    op.add_column("payouts", sa.Column("approved_by_user_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_payouts_created_by_user_id_users"),
        "payouts",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_payouts_approved_by_user_id_users"),
        "payouts",
        "users",
        ["approved_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_payout_maker_checker_distinct",
        "payouts",
        "approved_by_user_id IS NULL OR created_by_user_id IS NULL OR approved_by_user_id <> created_by_user_id",
    )
    op.create_index(
        "uq_payouts_provider_ref",
        "payouts",
        ["provider_payout_reference"],
        unique=True,
        postgresql_where=sa.text("provider_payout_reference IS NOT NULL"),
    )

    # 6. Enrolments: payment_allocation_id FK
    op.create_foreign_key(
        op.f("fk_enrolments_payment_allocation_id_payment_allocations"),
        "enrolments",
        "payment_allocations",
        ["payment_allocation_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # 7. Hardened PostgreSQL Ledger Triggers:
    # - Per-currency balance verification on INSERT OR UPDATE when is_posted = TRUE
    # - Immutability enforcement on BOTH ledger_transactions and ledger_entries (including DELETE)
    op.execute("""
        DROP TRIGGER IF EXISTS trg_ledger_transaction_balance ON ledger_transactions;

        CREATE OR REPLACE FUNCTION check_ledger_transaction_balance()
        RETURNS TRIGGER AS $$
        DECLARE
            v_count INTEGER;
            v_unbalanced BOOLEAN;
        BEGIN
            IF NEW.is_posted = TRUE AND (TG_OP = 'INSERT' OR OLD.is_posted IS NULL OR OLD.is_posted = FALSE) THEN
                SELECT COUNT(*)
                INTO v_count
                FROM ledger_entries
                WHERE transaction_id = NEW.id;

                IF v_count < 2 THEN
                    RAISE EXCEPTION 'Posted ledger transaction % must have at least 2 entries (found %)', NEW.id, v_count;
                END IF;

                SELECT EXISTS (
                    SELECT 1
                    FROM ledger_entries
                    WHERE transaction_id = NEW.id
                    GROUP BY currency
                    HAVING COALESCE(SUM(CASE WHEN entry_type = 'debit' THEN amount ELSE 0 END), 0)
                        <> COALESCE(SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END), 0)
                )
                INTO v_unbalanced;

                IF v_unbalanced THEN
                    RAISE EXCEPTION 'Ledger transaction % does not balance per currency', NEW.id;
                END IF;

                NEW.posted_at := COALESCE(NEW.posted_at, clock_timestamp());
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_ledger_transaction_balance
        BEFORE INSERT OR UPDATE ON ledger_transactions
        FOR EACH ROW
        EXECUTE FUNCTION check_ledger_transaction_balance();
    """)

    op.execute("""
        DROP TRIGGER IF EXISTS trg_ledger_transaction_immutable ON ledger_transactions;
        DROP TRIGGER IF EXISTS trg_ledger_entry_immutable ON ledger_entries;

        CREATE OR REPLACE FUNCTION enforce_posted_ledger_immutability()
        RETURNS TRIGGER AS $$
        DECLARE
            v_posted BOOLEAN;
        BEGIN
            IF TG_TABLE_NAME = 'ledger_transactions' THEN
                IF TG_OP = 'DELETE' THEN
                    IF OLD.is_posted = TRUE THEN
                        RAISE EXCEPTION 'Cannot delete posted ledger transaction %', OLD.id;
                    END IF;
                    RETURN OLD;
                END IF;
                IF TG_OP = 'UPDATE' AND OLD.is_posted = TRUE THEN
                    IF NEW.is_posted IS DISTINCT FROM OLD.is_posted
                        OR NEW.transaction_reference IS DISTINCT FROM OLD.transaction_reference
                        OR NEW.transaction_type IS DISTINCT FROM OLD.transaction_type
                        OR NEW.source_document_type IS DISTINCT FROM OLD.source_document_type
                        OR NEW.source_document_id IS DISTINCT FROM OLD.source_document_id
                        OR NEW.description IS DISTINCT FROM OLD.description
                        OR NEW.posted_at IS DISTINCT FROM OLD.posted_at
                        OR NEW.created_at IS DISTINCT FROM OLD.created_at
                        OR (OLD.voided_at IS NOT NULL AND NEW.voided_at IS DISTINCT FROM OLD.voided_at)
                        OR (OLD.voided_by_transaction_id IS NOT NULL AND NEW.voided_by_transaction_id IS DISTINCT FROM OLD.voided_by_transaction_id) THEN
                        RAISE EXCEPTION 'Cannot modify core fields of a posted ledger transaction %', OLD.id;
                    END IF;
                END IF;
                RETURN NEW;
            ELSIF TG_TABLE_NAME = 'ledger_entries' THEN
                IF TG_OP IN ('UPDATE', 'DELETE') THEN
                    SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = OLD.transaction_id;
                    IF v_posted = TRUE THEN
                        RAISE EXCEPTION 'Cannot insert, update, or delete ledger entry % belonging to posted transaction %', OLD.id, OLD.transaction_id;
                    END IF;
                END IF;
                IF TG_OP IN ('INSERT', 'UPDATE') THEN
                    SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = NEW.transaction_id;
                    IF v_posted = TRUE THEN
                        RAISE EXCEPTION 'Cannot insert, update, or delete ledger entry % belonging to posted transaction %', NEW.id, NEW.transaction_id;
                    END IF;
                END IF;
                IF TG_OP = 'DELETE' THEN
                    RETURN OLD;
                END IF;
                RETURN NEW;
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_ledger_transaction_immutable
        BEFORE UPDATE OR DELETE ON ledger_transactions
        FOR EACH ROW
        EXECUTE FUNCTION enforce_posted_ledger_immutability();

        CREATE TRIGGER trg_ledger_entry_immutable
        BEFORE INSERT OR UPDATE OR DELETE ON ledger_entries
        FOR EACH ROW
        EXECUTE FUNCTION enforce_posted_ledger_immutability();
    """)


def downgrade() -> None:
    # Revert triggers to 031e6e8c762e baseline
    op.execute("""
        DROP TRIGGER IF EXISTS trg_ledger_entry_immutable ON ledger_entries;
        DROP TRIGGER IF EXISTS trg_ledger_transaction_immutable ON ledger_transactions;
        DROP TRIGGER IF EXISTS trg_ledger_transaction_balance ON ledger_transactions;

        CREATE OR REPLACE FUNCTION check_ledger_transaction_balance()
        RETURNS TRIGGER AS $$
        DECLARE
            v_debits NUMERIC(12, 2);
            v_credits NUMERIC(12, 2);
            v_count INTEGER;
        BEGIN
            IF NEW.is_posted = TRUE AND (OLD.is_posted IS NULL OR OLD.is_posted = FALSE) THEN
                SELECT
                    COALESCE(SUM(CASE WHEN entry_type = 'debit' THEN amount ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END), 0),
                    COUNT(*)
                INTO v_debits, v_credits, v_count
                FROM ledger_entries
                WHERE transaction_id = NEW.id;

                IF v_count < 2 THEN
                    RAISE EXCEPTION 'Posted ledger transaction % must have at least 2 entries (found %)', NEW.id, v_count;
                END IF;

                IF v_debits <> v_credits THEN
                    RAISE EXCEPTION 'Ledger transaction % does not balance: total debits (%) <> total credits (%)',
                        NEW.id, v_debits, v_credits;
                END IF;

                NEW.posted_at := COALESCE(NEW.posted_at, clock_timestamp());
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_ledger_transaction_balance
        BEFORE UPDATE ON ledger_transactions
        FOR EACH ROW
        EXECUTE FUNCTION check_ledger_transaction_balance();

        CREATE OR REPLACE FUNCTION enforce_posted_ledger_immutability()
        RETURNS TRIGGER AS $$
        DECLARE
            v_posted BOOLEAN;
        BEGIN
            IF TG_TABLE_NAME = 'ledger_transactions' THEN
                IF OLD.is_posted = TRUE THEN
                    IF NEW.is_posted <> OLD.is_posted OR NEW.transaction_reference <> OLD.transaction_reference OR NEW.transaction_type <> OLD.transaction_type THEN
                        RAISE EXCEPTION 'Cannot modify core fields of a posted ledger transaction %', OLD.id;
                    END IF;
                END IF;
            ELSIF TG_TABLE_NAME = 'ledger_entries' THEN
                SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = OLD.transaction_id;
                IF v_posted = TRUE THEN
                    RAISE EXCEPTION 'Cannot update or delete ledger entry % belonging to posted transaction %', OLD.id, OLD.transaction_id;
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_ledger_entry_immutable
        BEFORE UPDATE OR DELETE ON ledger_entries
        FOR EACH ROW
        EXECUTE FUNCTION enforce_posted_ledger_immutability();
    """)

    op.drop_constraint(
        op.f("fk_enrolments_payment_allocation_id_payment_allocations"),
        "enrolments",
        type_="foreignkey",
    )

    op.drop_index("uq_payouts_provider_ref", table_name="payouts")
    op.drop_constraint("ck_payout_maker_checker_distinct", "payouts", type_="check")
    op.drop_constraint(op.f("fk_payouts_approved_by_user_id_users"), "payouts", type_="foreignkey")
    op.drop_constraint(op.f("fk_payouts_created_by_user_id_users"), "payouts", type_="foreignkey")
    op.drop_column("payouts", "approved_by_user_id")
    op.drop_column("payouts", "created_by_user_id")

    op.drop_index("ix_subscription_events_profile", table_name="subscription_events")
    op.drop_index("ix_subscription_events_sub_created", table_name="subscription_events")
    op.drop_table("subscription_events")

    op.drop_index("uq_prof_sub_payment_allocation", table_name="professional_subscriptions")
    op.drop_index("uq_prof_sub_one_active", table_name="professional_subscriptions")
    op.drop_index("ix_prof_subscriptions_eligibility", table_name="professional_subscriptions")

    op.drop_index("ix_obligations_target", table_name="financial_obligations")

    op.drop_index("uq_payments_provider_receipt_number", table_name="payments")
    op.drop_index("uq_payments_checkout_request_id", table_name="payments")
    op.drop_index("ix_payments_obligation", table_name="payments")
    op.drop_constraint(op.f("fk_payments_obligation_id_financial_obligations"), "payments", type_="foreignkey")
    op.drop_column("payments", "provider_receipt_number")
    op.drop_column("payments", "merchant_request_id")
    op.drop_column("payments", "checkout_request_id")
    op.drop_column("payments", "obligation_id")
