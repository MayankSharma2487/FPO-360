"""Add guided voucher metadata and canonical payment-to-journal links.

Revision ID: 0018
Revises: 0017
"""
from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("journal_entries", sa.Column("voucher_type", sa.String(20), nullable=False, server_default="MANUAL"))
    op.add_column("journal_entries", sa.Column("payment_method", sa.String(30), nullable=True))
    op.add_column("journal_entries", sa.Column("reference_number", sa.String(100), nullable=True))
    op.add_column("journal_entries", sa.Column("idempotency_key", sa.String(128), nullable=True))
    op.add_column("journal_entries", sa.Column("idempotency_hash", sa.String(64), nullable=True))
    op.create_check_constraint(
        "ck_journal_voucher_type", "journal_entries",
        "voucher_type IN ('MANUAL','RECEIPT','PAYMENT','CONTRA','OPENING')",
    )
    op.create_unique_constraint(
        "uq_journal_org_idempotency", "journal_entries", ["organization_id", "idempotency_key"]
    )
    op.create_index(
        "ix_journal_org_voucher_date", "journal_entries",
        ["organization_id", "voucher_type", "entry_date"],
    )

    op.add_column("payments", sa.Column("debit_account_id", sa.Integer(), nullable=True))
    op.add_column("payments", sa.Column("cash_bank_account_id", sa.Integer(), nullable=True))
    op.add_column("payments", sa.Column("journal_entry_id", sa.Integer(), nullable=True))
    op.add_column("payments", sa.Column("idempotency_key", sa.String(128), nullable=True))
    op.add_column("payments", sa.Column("idempotency_hash", sa.String(64), nullable=True))
    op.create_unique_constraint(
        "uq_payment_org_idempotency", "payments", ["organization_id", "idempotency_key"]
    )
    op.create_unique_constraint("uq_payment_journal_entry", "payments", ["journal_entry_id"])
    op.create_foreign_key(
        "fk_payment_debit_account_org", "payments", "accounts",
        ["debit_account_id", "organization_id"], ["id", "organization_id"],
    )
    op.create_foreign_key(
        "fk_payment_cash_bank_account_org", "payments", "accounts",
        ["cash_bank_account_id", "organization_id"], ["id", "organization_id"],
    )
    op.create_foreign_key(
        "fk_payment_journal_org", "payments", "journal_entries",
        ["journal_entry_id", "organization_id"], ["id", "organization_id"],
    )
    op.create_index("ix_payments_org_status", "payments", ["organization_id", "status", "is_active"])


def downgrade():
    bind = op.get_bind()
    journal_data = bind.execute(sa.text(
        "SELECT count(*) FROM journal_entries WHERE voucher_type <> 'MANUAL' "
        "OR payment_method IS NOT NULL OR reference_number IS NOT NULL "
        "OR idempotency_key IS NOT NULL OR idempotency_hash IS NOT NULL"
    )).scalar_one()
    payment_data = bind.execute(sa.text(
        "SELECT count(*) FROM payments WHERE debit_account_id IS NOT NULL "
        "OR cash_bank_account_id IS NOT NULL OR journal_entry_id IS NOT NULL "
        "OR idempotency_key IS NOT NULL OR idempotency_hash IS NOT NULL"
    )).scalar_one()
    if journal_data or payment_data:
        raise RuntimeError(
            "Migration 0018 cannot be downgraded after voucher metadata or payment links have been recorded"
        )

    op.drop_index("ix_payments_org_status", table_name="payments")
    op.drop_constraint("fk_payment_journal_org", "payments", type_="foreignkey")
    op.drop_constraint("fk_payment_cash_bank_account_org", "payments", type_="foreignkey")
    op.drop_constraint("fk_payment_debit_account_org", "payments", type_="foreignkey")
    op.drop_constraint("uq_payment_journal_entry", "payments", type_="unique")
    op.drop_constraint("uq_payment_org_idempotency", "payments", type_="unique")
    op.drop_column("payments", "idempotency_hash")
    op.drop_column("payments", "idempotency_key")
    op.drop_column("payments", "journal_entry_id")
    op.drop_column("payments", "cash_bank_account_id")
    op.drop_column("payments", "debit_account_id")

    op.drop_index("ix_journal_org_voucher_date", table_name="journal_entries")
    op.drop_constraint("uq_journal_org_idempotency", "journal_entries", type_="unique")
    op.drop_constraint("ck_journal_voucher_type", "journal_entries", type_="check")
    op.drop_column("journal_entries", "idempotency_hash")
    op.drop_column("journal_entries", "idempotency_key")
    op.drop_column("journal_entries", "reference_number")
    op.drop_column("journal_entries", "payment_method")
    op.drop_column("journal_entries", "voucher_type")
