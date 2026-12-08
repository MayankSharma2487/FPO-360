"""Protect linked Farmer/Village history and enforce case-insensitive GP Village names.

Revision ID: 0021
Revises: 0020
"""
from alembic import op
import sqlalchemy as sa


revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


FARMER_REFERENCES = (
    ("farmers", "farmers_village_id_fkey", "villages", "village_id", "SET NULL"),
    ("shareholders", "shareholders_farmer_id_fkey", "farmers", "farmer_id", "CASCADE"),
    ("farmer_crops", "farmer_crops_farmer_id_fkey", "farmers", "farmer_id", "CASCADE"),
    ("procurements", "fk_procurement_farmer", "farmers", "farmer_id", "CASCADE"),
    ("payments", "fk_payment_farmer", "farmers", "farmer_id", "CASCADE"),
)


def _foreign_keys(bind, table):
    return sa.inspect(bind).get_foreign_keys(table)


def _set_delete_rule(bind, table, constraint_name, target, column, rule):
    matches = [fk for fk in _foreign_keys(bind, table)
               if fk.get("constrained_columns") == [column]
               and fk.get("referred_table") == target]
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one {table}.{column} reference to {target}; found {len(matches)}")
    current = (matches[0].get("options") or {}).get("ondelete", "").upper()
    if current == rule:
        return
    actual_name = matches[0].get("name") or constraint_name
    op.drop_constraint(actual_name, table, type_="foreignkey")
    op.create_foreign_key(constraint_name, table, target, [column], ["id"], ondelete=rule)


def upgrade():
    bind = op.get_bind()
    for table, name, target, column, _old_rule in FARMER_REFERENCES:
        _set_delete_rule(bind, table, name, target, column, "RESTRICT")
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("villages")}
    if "uq_villages_gp_lower_name" not in indexes:
        op.create_index(
            "uq_villages_gp_lower_name", "villages",
            ["gram_panchayat_id", sa.text("lower(trim(village_name))")],
            unique=True,
            postgresql_where=sa.text("gram_panchayat_id IS NOT NULL"),
            sqlite_where=sa.text("gram_panchayat_id IS NOT NULL"),
        )


def downgrade():
    bind = op.get_bind()
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("villages")}
    if "uq_villages_gp_lower_name" in indexes:
        op.drop_index("uq_villages_gp_lower_name", table_name="villages")
    for table, name, target, column, old_rule in FARMER_REFERENCES:
        _set_delete_rule(bind, table, name, target, column, old_rule)
