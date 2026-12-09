"""Add Farmer land details and Village hierarchy references.

Revision ID: 0019
Revises: 0018

The live database already contains nullable villages.state_id, district_id, and
block_id columns outside Alembic history. This revision detects and reuses those
columns rather than attempting to add them a second time. It does not backfill
legacy location text or farmer land values.
"""
from alembic import op
import sqlalchemy as sa


revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


FARMER_COLUMNS = {
    "father_husband_name": sa.String(150),
    "land_ownership_type": sa.String(20),
    "owned_land_acres": sa.Numeric(12, 4),
    "leased_land_acres": sa.Numeric(12, 4),
    "total_cultivated_area_acres": sa.Numeric(12, 4),
    "land_area_explanation": sa.Text(),
}


def _columns(bind, table_name):
    return {column["name"] for column in sa.inspect(bind).get_columns(table_name)}


def _foreign_keys(bind, table_name):
    return sa.inspect(bind).get_foreign_keys(table_name)


def _ensure_village_reference(bind, column, target_table, constraint_name):
    columns = _columns(bind, "villages")
    if column not in columns:
        op.add_column("villages", sa.Column(column, sa.Integer(), nullable=True))
    existing = _foreign_keys(bind, "villages")
    if not any(
        key.get("constrained_columns") == [column]
        and key.get("referred_table") == target_table
        for key in existing
    ):
        op.create_foreign_key(
            constraint_name, "villages", target_table, [column], ["id"],
            ondelete="RESTRICT",
        )


def upgrade():
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())
    if "master_gram_panchayats" not in existing_tables:
        op.create_table(
            "master_gram_panchayats",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("gram_panchayat_name", sa.String(150), nullable=False),
            sa.Column("block_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.ForeignKeyConstraint(
                ["block_id"], ["master_blocks.id"],
                name="fk_gram_panchayat_block", ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("block_id", "gram_panchayat_name", name="uq_gp_block_name"),
        )
        op.create_index("ix_master_gram_panchayats_block_id", "master_gram_panchayats", ["block_id"])

    for name, type_ in FARMER_COLUMNS.items():
        if name not in _columns(bind, "farmers"):
            op.add_column("farmers", sa.Column(name, type_, nullable=True))

    farmer_constraints = {item.get("name") for item in sa.inspect(bind).get_check_constraints("farmers")}
    if "ck_farmer_land_ownership_type" not in farmer_constraints:
        op.create_check_constraint(
            "ck_farmer_land_ownership_type", "farmers",
            "land_ownership_type IS NULL OR land_ownership_type IN ('OWNED','LEASED','BOTH','NO_LAND')",
        )
    if "ck_farmer_owned_land_nonnegative" not in farmer_constraints:
        op.create_check_constraint(
            "ck_farmer_owned_land_nonnegative", "farmers",
            "owned_land_acres IS NULL OR owned_land_acres >= 0",
        )
    if "ck_farmer_leased_land_nonnegative" not in farmer_constraints:
        op.create_check_constraint(
            "ck_farmer_leased_land_nonnegative", "farmers",
            "leased_land_acres IS NULL OR leased_land_acres >= 0",
        )
    if "ck_farmer_cultivated_area_nonnegative" not in farmer_constraints:
        op.create_check_constraint(
            "ck_farmer_cultivated_area_nonnegative", "farmers",
            "total_cultivated_area_acres IS NULL OR total_cultivated_area_acres >= 0",
        )

    # Existing deployments may have these columns from untracked schema drift.
    # Reuse them and add nullable references only where they are absent.
    for column, target, constraint in (
        ("state_id", "master_states", "fk_village_state_master"),
        ("district_id", "master_districts", "fk_village_district_master"),
        ("block_id", "master_blocks", "fk_village_block_master"),
        ("gram_panchayat_id", "master_gram_panchayats", "fk_village_gram_panchayat_master"),
    ):
        _ensure_village_reference(bind, column, target, constraint)

    if "pin_code" not in _columns(bind, "villages"):
        op.add_column("villages", sa.Column("pin_code", sa.String(6), nullable=True))

    village_constraints = {item.get("name") for item in sa.inspect(bind).get_unique_constraints("villages")}
    if "uq_village_gp_name" not in village_constraints:
        op.create_unique_constraint(
            "uq_village_gp_name", "villages", ["gram_panchayat_id", "village_name"]
        )
    existing_indexes = {item["name"] for item in sa.inspect(bind).get_indexes("villages")}
    if "ix_villages_hierarchy" not in existing_indexes:
        op.create_index(
            "ix_villages_hierarchy", "villages",
            ["state_id", "district_id", "block_id", "gram_panchayat_id"],
        )


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM villages WHERE gram_panchayat_id IS NOT NULL OR pin_code IS NOT NULL)"
    )).scalar_one():
        raise RuntimeError("Village hierarchy and PIN data exists; refusing destructive downgrade")
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM master_gram_panchayats)"
    )).scalar_one():
        raise RuntimeError("Gram Panchayat master data exists; refusing destructive downgrade")
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM farmers WHERE father_husband_name IS NOT NULL "
        "OR land_ownership_type IS NOT NULL OR owned_land_acres IS NOT NULL "
        "OR leased_land_acres IS NOT NULL OR total_cultivated_area_acres IS NOT NULL "
        "OR land_area_explanation IS NOT NULL)"
    )).scalar_one():
        raise RuntimeError("Farmer details use new fields; refusing destructive downgrade")

    op.drop_index("ix_villages_hierarchy", table_name="villages")
    op.drop_constraint("uq_village_gp_name", "villages", type_="unique")
    for name in (
        "fk_village_gram_panchayat_master", "fk_village_block_master",
        "fk_village_district_master", "fk_village_state_master",
    ):
        try:
            op.drop_constraint(name, "villages", type_="foreignkey")
        except Exception:
            pass
    op.drop_column("villages", "pin_code")
    op.drop_column("villages", "gram_panchayat_id")
    for name in (
        "ck_farmer_cultivated_area_nonnegative", "ck_farmer_leased_land_nonnegative",
        "ck_farmer_owned_land_nonnegative", "ck_farmer_land_ownership_type",
    ):
        op.drop_constraint(name, "farmers", type_="check")
    for name in reversed(tuple(FARMER_COLUMNS)):
        if name in _columns(bind, "farmers"):
            op.drop_column("farmers", name)
    op.drop_index("ix_master_gram_panchayats_block_id", table_name="master_gram_panchayats")
    op.drop_table("master_gram_panchayats")
