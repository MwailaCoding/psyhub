"""harden_ledger_immutability_trigger

Revision ID: c3f20a6b1c03
Revises: b2e19f5a0b02
Create Date: 2026-11-25 10:30:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c3f20a6b1c03"
down_revision: Union[str, None] = "b2e19f5a0b02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Harden enforce_posted_ledger_immutability() to explicitly block PK (id) updates."""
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
                    IF NEW.id IS DISTINCT FROM OLD.id
                        OR NEW.is_posted IS DISTINCT FROM OLD.is_posted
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
    """Revert enforce_posted_ledger_immutability() to the exact b2e19f5a0b02 state."""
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
