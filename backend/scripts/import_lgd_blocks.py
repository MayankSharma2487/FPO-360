"""Dry-run or explicitly apply LGD Blocks from Excel 2003 XML ZIP archives.

From the backend directory, run:
    python -m scripts.import_lgd_blocks --source-dir ..\\Geographicdata --dry-run

An explicit --apply is required to write, and the entire batch is rejected if
any source validation, District matching, or conflict issue remains.
"""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from sqlalchemy import inspect, text

from app.database.database import SessionLocal
from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_state import MasterState
from app.services.lgd_block_import_service import LgdBlockImportService


def main(argv=None):
    import app.main  # register ORM relationships before resolving the location models
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Import LGD Block masters (dry-run by default)")
    parser.add_argument("--source-dir", required=True, help="Directory containing the 15 LGD ZIP archives")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Plan and report; never write (default)")
    mode.add_argument("--apply", action="store_true", help="Apply the complete conflict-free plan atomically")
    parser.add_argument("--report-json", help="Optional path for the complete row-level JSON report")
    parser.add_argument("--summary-only", action="store_true", help="Print summary and sample issues; keep full report available with --report-json")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        if not args.apply:
            db.execute(text("SET TRANSACTION READ ONLY"))
        states = db.query(MasterState).all()
        districts = db.query(MasterDistrict).all()
        block_columns = {column["name"] for column in inspect(db.get_bind()).get_columns("master_blocks")}
        metadata_fields = ("lgd_block_code", "lgd_block_version", "lgd_district_code", "block_name_local",
                           "source_archive", "source_file")
        selected = [getattr(MasterBlock, name) for name in metadata_fields if name in block_columns]
        block_rows = db.query(MasterBlock.id, MasterBlock.block_name, MasterBlock.district_id, *selected).all()
        blocks = [SimpleNamespace(
            id=row.id, block_name=row.block_name, district_id=row.district_id,
            **{name: getattr(row, name, None) for name in metadata_fields},
        ) for row in block_rows]
        import_schema_ready = {"lgd_block_code", "lgd_block_version", "lgd_district_code", "block_name_local",
                               "source_archive", "source_file"}.issubset(block_columns)
        plan = LgdBlockImportService.plan_from_directory(args.source_dir, states, districts, blocks)
        report = plan.as_dict()
        if args.apply:
            if not import_schema_ready:
                print("Apply refused: migration 0020 has not been applied to this database; no rows were written.")
                return 2
            if not plan.can_apply:
                print(json.dumps(report, ensure_ascii=False, indent=2))
                print("Apply refused: resolve all listed validation errors and conflicts first; no rows were written.")
                return 2
            try:
                result = LgdBlockImportService.apply_plan(db, plan)
                db.commit()
            except Exception:
                db.rollback()
                raise
            report["applied"] = result
        else:
            db.rollback()
            report["mode"] = "dry-run"

        printed_report = report
        if args.summary_only and not args.apply:
            def compact(items):
                return [{key: value for key, value in item.items() if key != "rows"} for item in items[:10]]
            printed_report = {
                "summary": report["summary"],
                "warning_count": len(plan.warnings),
                "validation_errors": compact(plan.errors),
                "conflicts": compact(plan.conflicts),
                "identical_duplicate_rows": compact(plan.duplicate_rows),
            }
        rendered = json.dumps(printed_report, ensure_ascii=False, indent=2)
        print(rendered)
        if args.report_json:
            Path(args.report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0 if plan.can_apply or not args.apply else 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
