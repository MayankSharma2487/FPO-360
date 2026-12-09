"""Add LGD Block metadata and FPO-owned operational Gram Panchayats.

Revision ID: 0020
Revises: 0019

Existing central GP rows are retained with a NULL organization_id. Newly managed
GPs are created with an organization_id and are unique within that FPO and Block.
"""
from alembic import op
import sqlalchemy as sa


revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def _columns(bind, table):
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def _indexes(bind, table):
    return {index["name"] for index in sa.inspect(bind).get_indexes(table)}


def _constraints(bind, table):
    return {constraint.get("name") for constraint in sa.inspect(bind).get_unique_constraints(table)}


def upgrade():
    bind = op.get_bind()

    org_columns = _columns(bind, "organizations")
    for name, target in (("state_id", "master_states"), ("district_id", "master_districts"), ("block_id", "master_blocks")):
        if name not in org_columns:
            op.add_column("organizations", sa.Column(name, sa.Integer(), nullable=True))
        foreign_keys = sa.inspect(bind).get_foreign_keys("organizations")
        if not any(fk.get("constrained_columns") == [name] and fk.get("referred_table") == target for fk in foreign_keys):
            op.create_foreign_key(f"fk_organizations_{name}", "organizations", target, [name], ["id"], ondelete="RESTRICT")
        if f"ix_organizations_{name}" not in _indexes(bind, "organizations"):
            op.create_index(f"ix_organizations_{name}", "organizations", [name])

    # Source codes are scoped by their parent geography. The Ministry workbook
    # independently confirms that District and Block codes are reused nationally.
    if "ministry_state_code" not in _columns(bind, "master_states"):
        op.add_column("master_states", sa.Column("ministry_state_code", sa.String(20), nullable=True))
    if "uq_master_states_ministry_code" not in _constraints(bind, "master_states"):
        op.create_unique_constraint("uq_master_states_ministry_code", "master_states", ["ministry_state_code"])
    if "ministry_district_code" not in _columns(bind, "master_districts"):
        op.add_column("master_districts", sa.Column("ministry_district_code", sa.String(20), nullable=True))
    if "uq_master_districts_state_ministry_code" not in _constraints(bind, "master_districts"):
        op.create_unique_constraint(
            "uq_master_districts_state_ministry_code", "master_districts", ["state_id", "ministry_district_code"]
        )

    block_fields = (
        ("block_name_local", sa.String(150)),
        ("lgd_district_code", sa.String(20)),
        ("lgd_block_code", sa.String(20)),
        ("lgd_block_version", sa.String(20)),
        ("source_archive", sa.String(100)),
        ("source_file", sa.String(255)),
        ("source_sha256", sa.String(64)),
    )
    columns = _columns(bind, "master_blocks")
    for name, type_ in block_fields:
        if name not in columns:
            op.add_column("master_blocks", sa.Column(name, type_, nullable=True))
    if "uq_master_blocks_lgd_block_code" in _constraints(bind, "master_blocks"):
        op.drop_constraint("uq_master_blocks_lgd_block_code", "master_blocks", type_="unique")
    if "uq_master_blocks_district_lgd_code" not in _constraints(bind, "master_blocks"):
        op.create_unique_constraint(
            "uq_master_blocks_district_lgd_code", "master_blocks", ["district_id", "lgd_block_code"]
        )
    if "ix_master_blocks_district_id" not in _indexes(bind, "master_blocks"):
        op.create_index("ix_master_blocks_district_id", "master_blocks", ["district_id"])

    gp_columns = _columns(bind, "master_gram_panchayats")
    if "organization_id" not in gp_columns:
        op.add_column(
            "master_gram_panchayats",
            sa.Column("organization_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            "fk_gp_organization", "master_gram_panchayats", "organizations",
            ["organization_id"], ["id"], ondelete="RESTRICT",
        )
    if "is_active" not in gp_columns:
        op.add_column(
            "master_gram_panchayats",
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    if "uq_gp_block_name" in _constraints(bind, "master_gram_panchayats"):
        op.drop_constraint("uq_gp_block_name", "master_gram_panchayats", type_="unique")

    indexes = _indexes(bind, "master_gram_panchayats")
    if "ix_master_gram_panchayats_organization_id" not in indexes:
        op.create_index(
            "ix_master_gram_panchayats_organization_id",
            "master_gram_panchayats", ["organization_id"],
        )
    if "uq_gp_org_block_name_lower" not in indexes:
        op.create_index(
            "uq_gp_org_block_name_lower", "master_gram_panchayats",
            ["organization_id", "block_id", sa.text("lower(gram_panchayat_name)")],
            unique=True, postgresql_where=sa.text("organization_id IS NOT NULL"),
        )
    if "uq_gp_legacy_block_name" not in indexes:
        op.create_index(
            "uq_gp_legacy_block_name", "master_gram_panchayats",
            ["block_id", "gram_panchayat_name"], unique=True,
            postgresql_where=sa.text("organization_id IS NULL"),
        )


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM master_blocks WHERE lgd_block_code IS NOT NULL "
        "OR lgd_block_version IS NOT NULL OR lgd_district_code IS NOT NULL "
        "OR block_name_local IS NOT NULL OR source_archive IS NOT NULL OR source_file IS NOT NULL "
        "OR source_sha256 IS NOT NULL)"
    )).scalar_one():
        raise RuntimeError("LGD Block data exists; refusing destructive downgrade")
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM master_gram_panchayats WHERE organization_id IS NOT NULL "
        "OR is_active IS FALSE)"
    )).scalar_one():
        raise RuntimeError("FPO-managed GP data exists; refusing destructive downgrade")
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM master_states WHERE ministry_state_code IS NOT NULL)"
    )).scalar_one() or bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM master_districts WHERE ministry_district_code IS NOT NULL)"
    )).scalar_one():
        raise RuntimeError("Ministry geography codes exist; refusing destructive downgrade")
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM organizations WHERE state_id IS NOT NULL OR district_id IS NOT NULL OR block_id IS NOT NULL)"
    )).scalar_one():
        raise RuntimeError("Organization geographic references exist; refusing destructive downgrade")

    op.drop_index("uq_gp_legacy_block_name", table_name="master_gram_panchayats")
    op.drop_index("uq_gp_org_block_name_lower", table_name="master_gram_panchayats")
    op.drop_index("ix_master_gram_panchayats_organization_id", table_name="master_gram_panchayats")
    op.create_unique_constraint(
        "uq_gp_block_name", "master_gram_panchayats", ["block_id", "gram_panchayat_name"]
    )
    op.drop_column("master_gram_panchayats", "is_active")
    op.drop_constraint("fk_gp_organization", "master_gram_panchayats", type_="foreignkey")
    op.drop_column("master_gram_panchayats", "organization_id")
    op.drop_constraint("uq_master_blocks_district_lgd_code", "master_blocks", type_="unique")
    op.drop_index("ix_master_blocks_district_id", table_name="master_blocks")
    op.drop_constraint("uq_master_districts_state_ministry_code", "master_districts", type_="unique")
    op.drop_column("master_districts", "ministry_district_code")
    op.drop_constraint("uq_master_states_ministry_code", "master_states", type_="unique")
    op.drop_column("master_states", "ministry_state_code")
    for name in ("block_id", "district_id", "state_id"):
        op.drop_index(f"ix_organizations_{name}", table_name="organizations")
        op.drop_constraint(f"fk_organizations_{name}", "organizations", type_="foreignkey")
        op.drop_column("organizations", name)
    for name, _ in reversed((
        ("source_sha256", None), ("block_name_local", None), ("lgd_district_code", None), ("lgd_block_code", None),
        ("lgd_block_version", None), ("source_archive", None), ("source_file", None),
    )):
        if name in _columns(bind, "master_blocks"):
            op.drop_column("master_blocks", name)
