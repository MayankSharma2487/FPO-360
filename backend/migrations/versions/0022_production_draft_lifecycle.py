"""Production & Packing lifecycle: drafts, cancellation, reversal, packing kind.

Additive only. Existing production rows are POSTED PROCESSING records and keep
their values; the new columns are nullable or carry a server default.

Rollback limit: the downgrade refuses (before any DDL) once lifecycle data
exists, so in practice this migration is forward-only on any database that has
used drafts, cancellation, reversal, packing or wastage reasons.

Revision ID: 0022
Revises: 0021
"""
from alembic import op
import sqlalchemy as sa


revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


NEW_COLUMNS = (
    ("kind", lambda: sa.Column("kind", sa.String(16), nullable=False, server_default="PROCESSING")),
    ("wastage_reason", lambda: sa.Column("wastage_reason", sa.Text(), nullable=True)),
    ("source_production_id", lambda: sa.Column(
        "source_production_id", sa.Integer(),
        sa.ForeignKey("production_records.id", name="fk_production_source", ondelete="RESTRICT"),
        nullable=True,
    )),
    ("posted_at", lambda: sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True)),
    ("posted_by", lambda: sa.Column(
        "posted_by", sa.Integer(),
        sa.ForeignKey("users.id", name="fk_production_posted_by", ondelete="SET NULL"), nullable=True,
    )),
    ("cancelled_at", lambda: sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True)),
    ("cancelled_by", lambda: sa.Column(
        "cancelled_by", sa.Integer(),
        sa.ForeignKey("users.id", name="fk_production_cancelled_by", ondelete="SET NULL"), nullable=True,
    )),
    ("reversed_at", lambda: sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True)),
    ("reversed_by", lambda: sa.Column(
        "reversed_by", sa.Integer(),
        sa.ForeignKey("users.id", name="fk_production_reversed_by", ondelete="SET NULL"), nullable=True,
    )),
    ("reversal_reason", lambda: sa.Column("reversal_reason", sa.Text(), nullable=True)),
)


def _columns(bind, table):
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def _checks(bind, table):
    return {check.get("name") for check in sa.inspect(bind).get_check_constraints(table)}


def _indexes(bind, table):
    return {index.get("name") for index in sa.inspect(bind).get_indexes(table)}


def upgrade():
    bind = op.get_bind()
    existing = _columns(bind, "production_records")
    checks = _checks(bind, "production_records")
    with op.batch_alter_table("production_records") as batch:
        for name, factory in NEW_COLUMNS:
            if name not in existing:
                batch.add_column(factory())
        if "ck_production_status_posted" in checks:
            batch.drop_constraint("ck_production_status_posted", type_="check")
        if "ck_production_status" not in checks:
            batch.create_check_constraint(
                "ck_production_status", "status IN ('DRAFT','POSTED','CANCELLED','REVERSED')"
            )
        if "ck_production_kind" not in checks:
            batch.create_check_constraint("ck_production_kind", "kind IN ('PROCESSING','PACKING')")
    if "ix_production_records_source_production_id" not in _indexes(bind, "production_records"):
        op.create_index(
            "ix_production_records_source_production_id", "production_records", ["source_production_id"]
        )
    if "ix_production_records_status" not in _indexes(bind, "production_records"):
        op.create_index("ix_production_records_status", "production_records", ["status"])

    input_checks = _checks(bind, "production_inputs")
    with op.batch_alter_table("production_inputs") as batch:
        if "ck_production_input_type" in input_checks:
            batch.drop_constraint("ck_production_input_type", type_="check")
        batch.create_check_constraint(
            "ck_production_input_type",
            "input_type IN ('RAW_MATERIAL','PACKAGING_MATERIAL','BULK_PRODUCT')",
        )


LIFECYCLE_DATA_COLUMNS = (
    "wastage_reason", "source_production_id", "posted_at", "posted_by",
    "cancelled_at", "cancelled_by", "reversed_at", "reversed_by", "reversal_reason",
)


def downgrade():
    """Forward-only once lifecycle data exists.

    Dropping the 0022 columns would silently discard audit data (who posted,
    cancelled or reversed a record and why), and the restored
    ``status = 'POSTED'`` check cannot hold draft, cancelled or reversed rows.
    The downgrade therefore refuses, before any DDL, whenever such data exists.
    It only succeeds on a database where every production record is a legacy
    POSTED PROCESSING row with all lifecycle columns empty.
    """
    bind = op.get_bind()
    populated = " OR ".join(f"{name} IS NOT NULL" for name in LIFECYCLE_DATA_COLUMNS)
    blocking = bind.execute(sa.text(
        "SELECT COUNT(*) FROM production_records "
        f"WHERE status <> 'POSTED' OR kind <> 'PROCESSING' OR {populated}"
    )).scalar()
    blocking += bind.execute(sa.text(
        "SELECT COUNT(*) FROM production_inputs WHERE input_type = 'BULK_PRODUCT'"
    )).scalar()
    if blocking:
        raise RuntimeError(
            "Cannot downgrade 0022: production lifecycle data exists (draft, cancelled, reversed "
            "or packing records, or posting/cancellation/reversal audit or wastage-reason values). "
            "Downgrading would discard it; 0022 is forward-only for this database."
        )

    with op.batch_alter_table("production_inputs") as batch:
        batch.drop_constraint("ck_production_input_type", type_="check")
        batch.create_check_constraint(
            "ck_production_input_type", "input_type IN ('RAW_MATERIAL','PACKAGING_MATERIAL')"
        )

    op.drop_index("ix_production_records_status", table_name="production_records")
    op.drop_index("ix_production_records_source_production_id", table_name="production_records")
    with op.batch_alter_table("production_records") as batch:
        batch.drop_constraint("ck_production_kind", type_="check")
        batch.drop_constraint("ck_production_status", type_="check")
        batch.create_check_constraint("ck_production_status_posted", "status = 'POSTED'")
        for name, _factory in reversed(NEW_COLUMNS):
            batch.drop_column(name)
