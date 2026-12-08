"""Validate and import one selected Ministry Implementing Agency scope.

Example (dry-run): python -m scripts.import_ministry_fpos --workbook ..\"All 10k FPOs data.xlsx\"
An apply requires an explicit --apply, expected database/host guards, a migrated
schema, and a conflict-free plan. The agency filter is generic and required.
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
from app.models.organization import Organization
from app.models.user import User
from app.services.ministry_fpo_import_service import MinistryFpoImportService


def main(argv=None):
    import app.main  # register mapped relationships before ORM queries
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Validate and import one selected Ministry agency's geography and FPO Organizations")
    parser.add_argument("--workbook", required=True, help="Path to the unmodified Ministry workbook")
    parser.add_argument("--ia-name", required=True, help="Exact Implementing Agency value to import")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Read and report; never write (default)")
    mode.add_argument("--apply", action="store_true", help="Apply the validated geography and Organization plan transactionally")
    parser.add_argument("--expected-database", help="Required target database name for --apply")
    parser.add_argument("--expected-host", help="Required configured database host for --apply")
    parser.add_argument("--report-json", help="Write the full row-level reconciliation and validation report")
    parser.add_argument("--summary-only", action="store_true", help="Print counts and a bounded sample of issues")
    args = parser.parse_args(argv)

    all_rows, provenance = MinistryFpoImportService.read_workbook(args.workbook)
    rows = [row for row in all_rows if row.get("IA Name") == args.ia_name]
    if not rows:
        parser.error(f"No rows match the exact IA Name {args.ia_name!r}")
    db = SessionLocal()
    try:
        if not args.apply:
            db.execute(text("SET TRANSACTION READ ONLY"))
        if args.apply:
            if not args.expected_database or not args.expected_host:
                parser.error("--apply requires --expected-database and --expected-host")
            url = db.get_bind().url
            if url.get_backend_name() != "postgresql" or url.database != args.expected_database or (url.host or "").casefold() != args.expected_host.casefold():
                raise RuntimeError("Configured PostgreSQL target does not match the explicit expected host/database")
            target = db.execute(text("SELECT current_database(), inet_server_addr()::text, inet_server_port(), version()")).one()
            if target[0] != args.expected_database:
                raise RuntimeError("Connected PostgreSQL database does not match --expected-database")
        inspector = inspect(db.get_bind())
        state_columns = {item["name"] for item in inspector.get_columns("master_states")}
        district_columns = {item["name"] for item in inspector.get_columns("master_districts")}
        block_columns = {item["name"] for item in inspector.get_columns("master_blocks")}
        states = [SimpleNamespace(id=row.id, state_name=row.state_name, state_code=row.state_code,
                                  ministry_state_code=getattr(row, "ministry_state_code", None))
                  for row in db.query(MasterState.id, MasterState.state_name, MasterState.state_code).all()]
        if "ministry_state_code" in state_columns:
            codes = {row.id: row.ministry_state_code for row in db.query(MasterState.id, MasterState.ministry_state_code).all()}
            for row in states:
                row.ministry_state_code = codes.get(row.id)
        districts = [SimpleNamespace(id=row.id, district_name=row.district_name, state_id=row.state_id,
                                     ministry_district_code=None)
                     for row in db.query(MasterDistrict.id, MasterDistrict.district_name, MasterDistrict.state_id).all()]
        if "ministry_district_code" in district_columns:
            codes = {row.id: row.ministry_district_code for row in db.query(MasterDistrict.id, MasterDistrict.ministry_district_code).all()}
            for row in districts:
                row.ministry_district_code = codes.get(row.id)
        block_fields = {"lgd_block_code", "source_archive", "source_file", "source_sha256"}
        selected_fields = sorted(block_fields & block_columns)
        block_query = db.query(MasterBlock.id, MasterBlock.block_name, MasterBlock.district_id,
                               *[getattr(MasterBlock, name) for name in selected_fields])
        blocks = []
        for row in block_query.all():
            blocks.append(SimpleNamespace(id=row.id, block_name=row.block_name, district_id=row.district_id,
                                          **{name: getattr(row, name, None) for name in selected_fields}))
        schema_ready = {"ministry_state_code"}.issubset(state_columns) and {"ministry_district_code"}.issubset(district_columns) and {"lgd_block_code", "source_archive", "source_file", "source_sha256"}.issubset(block_columns)
        organization_columns = {item["name"] for item in inspector.get_columns("organizations")}
        selected_org_fields = ["id", "organization_name", "registration_number", "state", "district", "pan_number", "gst_number"]
        selected_org_fields.extend(name for name in ("state_id", "district_id", "block_id") if name in organization_columns)
        organizations = [SimpleNamespace(**row._mapping)
                         for row in db.query(*[getattr(Organization, name) for name in selected_org_fields])
                         .order_by(Organization.id).all()]
        users = [SimpleNamespace(organization_id=row.organization_id, email=row.email)
                 for row in db.query(User.organization_id, User.email).all()]
        crosswalk_path = Path(__file__).resolve().parents[1] / "data" / "ministry_district_crosswalk.json"
        crosswalk = json.loads(crosswalk_path.read_text(encoding="utf-8"))
        district_aliases = {}
        for alias in crosswalk.get("aliases", []):
            key = (str(alias["state_code"]).strip().casefold(), str(alias["district_code"]).strip().casefold())
            if key in district_aliases:
                raise ValueError(f"Duplicate District crosswalk key: {key}")
            district_aliases[key] = alias
        plan = MinistryFpoImportService.build_plan(
            rows, provenance, states, districts, blocks, organizations, users=users, schema_ready=schema_ready,
            district_aliases=district_aliases,
        )
        report = plan.report
        report["mode"] = "apply-requested" if args.apply else "dry-run"
        report["scope"] = {"ia_name_exact": args.ia_name, "source_workbook_rows": len(all_rows),
                           "selected_rows": len(rows), "unselected_rows": len(all_rows) - len(rows)}
        report["can_apply"] = plan.can_apply
        if args.apply:
            if not plan.can_apply:
                print(json.dumps(report, ensure_ascii=False, indent=2))
                print("Apply refused: resolve all validation errors and conflicts first; no rows were written.")
                return 2
            try:
                db.rollback()
                with db.begin():
                    report["applied"] = MinistryFpoImportService.apply_import(db, plan)
                report["target_database"] = {"database": target[0], "server_address": target[1],
                                              "port": target[2], "version": target[3]}
            except Exception:
                db.rollback()
                raise
        else:
            db.rollback()

        if args.summary_only:
            report = {
                "mode": report["mode"], "provenance": report["provenance"],
                "scope": report["scope"],
                "quality": {key: value for key, value in report["quality"].items()
                            if key not in ("duplicate_identifiers", "suspicious_registration_values", "geography_code_name_conflicts", "codes_reused_across_parent_geographies", "same_parent_name_with_multiple_codes")},
                "geography": {"summary": report["geography"]["summary"],
                              "district_alias_matches": report["geography"]["district_alias_matches"],
                              "errors_sample": report["geography"]["errors"][:25],
                              "conflicts_sample": report["geography"]["conflicts"][:25]},
                "fpo_reconciliation": {key: value for key, value in report["fpo_reconciliation"].items()
                                       if key in ("existing_fpo_count", "matched_by_registration_number", "unmatched_existing_fpos", "multiple_possible_matches", "name_match_used", "login_match_used", "note")},
                "organization_import": {key: (len(value) if isinstance(value, list) else value)
                                         for key, value in report["organization_import"].items()},
                "applied": report.get("applied"), "target_database": report.get("target_database"),
                "can_apply": report["can_apply"],
            }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if args.report_json:
            Path(args.report_json).write_text(json.dumps(plan.report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0 if not args.apply or plan.can_apply else 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
