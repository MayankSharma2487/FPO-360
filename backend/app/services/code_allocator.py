"""Globally unique human-readable code allocation for legacy unique columns."""
from sqlalchemy import text


def next_global_code(db, code_column, prefix: str, lock_key: int) -> str:
    """Allocate a prefix + sequence while respecting table-wide unique constraints.

    The PostgreSQL transaction lock protects concurrent inserts from different
    organizations. The database's unique constraint remains the final guard.
    """
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})
    values = db.query(code_column).filter(code_column.like(f"{prefix}%")).all()
    maximum = 0
    for (value,) in values:
        suffix = value[len(prefix):]
        if suffix.isdigit():
            maximum = max(maximum, int(suffix))
    return f"{prefix}{maximum + 1:05d}"
