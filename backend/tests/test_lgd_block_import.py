"""LGD Block SpreadsheetML parsing and import planning tests."""
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_state import MasterState
from app.services.lgd_block_import_service import ARCHIVE_STATE_NAMES, LgdBlockImportService


NS = 'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"'


def _cell(value, index=None):
    index_attr = f' ss:Index="{index}"' if index else ""
    return f'<Cell{index_attr}><Data ss:Type="String">{value}</Data></Cell>'


def workbook(rows, state_name="West Bengal", lgd_state_code="19"):
    header = "".join([
        _cell("S.No.", 2), _cell("District Code"), _cell("District Name"),
        _cell("Block Code"), _cell("Block Version"), _cell("Block Name"), _cell("Block Name"),
    ])
    subheader = "".join([
        _cell("(In English)", 7), _cell("(In Local)", 8),
    ])
    data_rows = []
    for i, record in enumerate(rows, 1):
        data_rows.append("".join([
            _cell(f"{i}.0", 2), _cell(record.get("district_code", "")), _cell(record.get("district_name", "District One")),
            _cell(record.get("block_code", "")), _cell(record.get("version", "1")),
            _cell(record.get("name", "Block One")), _cell(record.get("local", "Local One")),
        ]))
    return (f'<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" {NS}><Worksheet ss:Name="Blocks"><Table>'
            f'<Row>{_cell(f"All Blocks of {state_name}(State Code:{lgd_state_code}) State", 1)}</Row><Row>{header}</Row><Row>{subheader}</Row>'
            + "".join(f"<Row>{value}</Row>" for value in data_rows)
            + "</Table></Worksheet></Workbook>").encode("utf-8")


class LgdBlockImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app.main  # register all ORM relationship targets before standalone model construction

    def test_parses_excel_2003_xml_duplicate_name_headers_and_provenance(self):
        rows, errors = LgdBlockImportService.parse_workbook(
            workbook([{"district_code": "D-1", "block_code": "B-1", "version": "3",
                       "name": "English Block", "local": "Local Block"}]),
            "WB.zip", "nested/blockofspecificState.xls",
        )
        self.assertEqual([], errors)
        self.assertEqual(1, len(rows))
        self.assertEqual("West Bengal", rows[0].state_name)
        self.assertEqual("19", rows[0].lgd_state_code)
        self.assertEqual("D-1", rows[0].district_code)
        self.assertEqual("B-1", rows[0].block_code)
        self.assertEqual("English Block", rows[0].block_name)
        self.assertEqual("Local Block", rows[0].block_name_local)
        self.assertEqual("WB.zip", rows[0].archive)
        self.assertEqual("nested/blockofspecificState.xls", rows[0].source_file)

    def test_reads_all_fifteen_archives_and_plans_against_existing_state_districts(self):
        archive_names = list(ARCHIVE_STATE_NAMES)
        states = [SimpleNamespace(id=index + 1, state_name=ARCHIVE_STATE_NAMES[name])
                  for index, name in enumerate(archive_names)]
        districts = [SimpleNamespace(id=state.id, state_id=state.id, district_name="District One") for state in states]
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            for index, archive_name in enumerate(archive_names):
                with zipfile.ZipFile(source / f"{archive_name}.zip", "w") as archive:
                    archive.writestr(f"folder/blockof{archive_name}.xls", workbook([
                        {"district_code": f"D-{index}", "block_code": f"B-{index}", "name": f"Block {index}"}
                    ], ARCHIVE_STATE_NAMES[archive_name], str(index + 1)))
            plan = LgdBlockImportService.plan_from_directory(source, states, districts, [])
        self.assertEqual(15, plan.summary["archives"])
        self.assertEqual(15, plan.summary["block_files"])
        self.assertEqual(15, plan.summary["rows_parsed"])
        self.assertEqual(15, plan.summary["matched_district_rows"])
        self.assertEqual(15, len(plan.inserts))
        self.assertTrue(plan.can_apply)

    def test_identical_duplicate_code_is_reported_and_deduplicated_idempotently(self):
        rows, errors = LgdBlockImportService.parse_workbook(workbook([
            {"district_code": "D-1", "block_code": "B-1"},
            {"district_code": "D-1", "block_code": "B-1"},
        ]), "WB.zip", "blocks.xls")
        state = SimpleNamespace(id=1, state_name="West Bengal")
        district = SimpleNamespace(id=1, state_id=1, district_name="District One")
        plan = LgdBlockImportService.build_plan(rows, errors, [state], [district], [])
        self.assertEqual(1, plan.summary["duplicate_block_rows"])
        self.assertEqual(1, len(plan.inserts))
        self.assertTrue(plan.can_apply)

    def test_missing_district_code_count_excludes_recognized_export_footer_warnings(self):
        rows, errors = LgdBlockImportService.parse_workbook(workbook([
            {"district_code": "", "block_code": "B-1", "name": "Block One"},
        ]), "WB.zip", "blocks.xls")
        # An export timestamp is diagnostic metadata, not a missing District code.
        errors.append({"severity": "warning", "row_number": 5, "reason": "Recognized export timestamp footer; excluded from Block rows"})
        state = SimpleNamespace(id=1, state_name="West Bengal")
        district = SimpleNamespace(id=1, state_id=1, district_name="District One")
        plan = LgdBlockImportService.build_plan(rows, errors, [state], [district], [])
        self.assertEqual(1, plan.summary["missing_source_district_codes"])
        self.assertEqual(1, plan.summary["recognized_footer_rows"])
        self.assertEqual(2, len(plan.warnings))

    def test_conflicting_duplicate_codes_and_same_name_different_codes_block_apply(self):
        source = workbook([
            {"district_code": "D-1", "block_code": "B-1", "name": "First"},
            {"district_code": "D-1", "block_code": "B-1", "name": "Changed"},
            {"district_code": "D-1", "block_code": "B-2", "name": "Same Name"},
            {"district_code": "D-1", "block_code": "B-3", "name": " same   name "},
        ])
        rows, errors = LgdBlockImportService.parse_workbook(source, "WB.zip", "blocks.xls")
        state = SimpleNamespace(id=1, state_name="West Bengal")
        district = SimpleNamespace(id=1, state_id=1, district_name="District One")
        plan = LgdBlockImportService.build_plan(rows, errors, [state], [district], [])
        self.assertFalse(plan.can_apply)
        self.assertEqual(2, len(plan.conflicts))

    def test_missing_required_block_code_and_ambiguous_district_are_not_skipped(self):
        rows, errors = LgdBlockImportService.parse_workbook(workbook([
            {"district_code": "D-1", "block_code": "", "name": "No Code"},
            {"district_code": "D-2", "block_code": "B-2", "district_name": "Twin District", "name": "Block Two"},
        ]), "WB.zip", "blocks.xls")
        state = SimpleNamespace(id=1, state_name="West Bengal")
        districts = [SimpleNamespace(id=1, state_id=1, district_name="Twin District"),
                     SimpleNamespace(id=2, state_id=1, district_name=" twin  district ")]
        plan = LgdBlockImportService.build_plan(rows, errors, [state], districts, [])
        self.assertEqual(2, len(plan.errors))
        self.assertTrue(any(error["reason"] == "Block Code is missing" for error in plan.errors))
        self.assertFalse(plan.can_apply)
        self.assertTrue(any("no unique match" in error["reason"] for error in plan.errors))

    def test_existing_code_is_idempotent_and_legacy_match_is_enriched_not_duplicated(self):
        rows, errors = LgdBlockImportService.parse_workbook(workbook([
            {"district_code": "D-1", "block_code": "B-1", "name": "Block One"},
            {"district_code": "D-1", "block_code": "B-2", "name": "Legacy Block"},
        ]), "WB.zip", "blocks.xls")
        state = SimpleNamespace(id=1, state_name="West Bengal")
        district = SimpleNamespace(id=1, state_id=1, district_name="District One")
        current = SimpleNamespace(id=1, district_id=1, block_name="Block One", block_name_local="Local One",
                                  lgd_district_code="D-1", lgd_block_code="B-1", lgd_block_version="1",
                                  source_archive="WB.zip", source_file="blocks.xls")
        legacy = SimpleNamespace(id=2, district_id=1, block_name="Legacy Block", block_name_local=None,
                                 lgd_district_code=None, lgd_block_code=None, lgd_block_version=None,
                                 source_archive=None, source_file=None)
        plan = LgdBlockImportService.build_plan(rows, errors, [state], [district], [current, legacy])
        self.assertEqual(1, len(plan.unchanged))
        self.assertEqual(1, len(plan.enrichments))
        self.assertEqual([], plan.inserts)
        self.assertTrue(plan.can_apply)

    def test_apply_is_atomic_and_repeated_import_does_not_duplicate(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        MasterState.__table__.create(engine)
        MasterDistrict.__table__.create(engine)
        MasterBlock.__table__.create(engine)
        try:
            with Session(engine) as db:
                state = MasterState(id=1, state_name="West Bengal", state_code="WB")
                db.add(state); db.flush()
                district = MasterDistrict(id=1, district_name="District One", state_id=1)
                db.add(district); db.commit()
                rows, errors = LgdBlockImportService.parse_workbook(
                    workbook([{"district_code": "D-1", "block_code": "B-1"}]), "WB.zip", "blocks.xls"
                )
                plan = LgdBlockImportService.build_plan(rows, errors, [state], [district], [])
                LgdBlockImportService.apply_plan(db, plan)
                db.rollback()
                self.assertEqual(0, db.query(MasterBlock).count())
                LgdBlockImportService.apply_plan(db, plan)
                db.commit()
                existing = db.query(MasterBlock).all()
                second_plan = LgdBlockImportService.build_plan(rows, errors, [state], [district], existing)
                self.assertEqual(1, len(second_plan.unchanged))
                self.assertEqual(0, len(second_plan.inserts))
                self.assertEqual(1, db.query(MasterBlock).count())
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
