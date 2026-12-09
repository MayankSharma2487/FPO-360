"""Ministry workbook parsing, conflict reporting, and safe import tests."""
from datetime import datetime
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_state import MasterState
from app.models.organization import Organization
from app.models.organization_settings import OrganizationSettings
from app.services.organization_service import OrganizationService
from app.services.ministry_fpo_import_service import IMPORTANT_COLUMNS, MinistryFpoImportService


def source_row(**changes):
    row = {
        "row_number": 2,
        "State Name": "State One", "State Code": "01", "District Name": "District One",
        "District code": "101", "Block Name": "Block One", "Block code": "1001",
        "IA Name": "IA", "Date Of Incorporation": datetime(2020, 1, 1), "FPO Name": "FPO One",
        "fpo_reg_no": "REG-1", "Fpo_login_id": "LOGIN-1", "FPO_PAN_NO": "ABCDE1234F",
        "GSTIN": "01ABCDE1234F1Z1", "FPO_Office_Address": "Address", "Primary_crop": "Rice",
        "Secondary_crop": "", "Cbbo Name": "CBBO", "CBBO Unique ID": "CB-1",
        "CBBO Contact Person": "Person", "CBBO Contact Email": "person@example.test", "CBBO Contact No": "1234567890",
    }
    row.update(changes)
    return row


def master_fixture(states=None, districts=None, blocks=None):
    return (
        states if states is not None else [SimpleNamespace(id=1, state_name="State One", state_code="XX", ministry_state_code="01")],
        districts if districts is not None else [SimpleNamespace(id=1, district_name="District One", state_id=1, ministry_district_code="101")],
        blocks if blocks is not None else [],
    )


class MinistryWorkbookTests(unittest.TestCase):
    def test_reads_expected_sheet_and_source_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "20261202_115152 - Copy"
            sheet.append(list(IMPORTANT_COLUMNS))
            row = source_row()
            sheet.append([row[column] for column in IMPORTANT_COLUMNS])
            workbook.save(path)
            parsed, provenance = MinistryFpoImportService.read_workbook(path)
        self.assertEqual(1, len(parsed))
        self.assertEqual(2, parsed[0]["row_number"])
        self.assertEqual("source.xlsx", provenance["file_name"])
        self.assertEqual(64, len(provenance["sha256"]))

    def test_duplicate_registration_and_login_ids_are_reported(self):
        rows = [source_row(row_number=2), source_row(row_number=3, **{"FPO Name": "Other", "fpo_reg_no": "REG-1", "Fpo_login_id": "LOGIN-1"})]
        quality = MinistryFpoImportService.validate_rows(rows)
        self.assertEqual(1, len(quality["duplicate_identifiers"]["fpo_reg_no"]))
        self.assertEqual([2, 3], quality["duplicate_identifiers"]["fpo_reg_no"][0]["rows"])
        self.assertEqual(1, len(quality["duplicate_identifiers"]["Fpo_login_id"]))

    def test_duplicate_fpo_name_is_reported_with_parent_locations(self):
        rows = [source_row(row_number=2), source_row(row_number=3, **{
            "State Name": "State Two", "State Code": "02", "District Name": "District Two",
            "District code": "202", "Block Name": "Block Two", "Block code": "2002",
            "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2",
        })]
        duplicates = MinistryFpoImportService.validate_rows(rows)["duplicate_fpo_names"]
        self.assertEqual(1, len(duplicates))
        self.assertEqual([2, 3], duplicates[0]["rows"])
        self.assertNotEqual(duplicates[0]["locations"][0], duplicates[0]["locations"][1])

    def test_missing_block_code_is_reported_and_prevents_application(self):
        states, districts, blocks = master_fixture()
        plan = MinistryFpoImportService.build_plan(
            [source_row(**{"Block code": None})], {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, blocks, [],
        )
        self.assertEqual(1, plan.report["quality"]["missing_block_code_rows"])
        self.assertFalse(plan.report["geography"]["summary"]["apply_allowed"])
        self.assertFalse(plan.can_apply)
        self.assertEqual([], plan.block_inserts)

    def test_punctuation_alias_resolves_within_parent_and_unresolved_district_is_partial(self):
        states, districts, blocks = master_fixture(
            districts=[SimpleNamespace(id=1, district_name="District-One", state_id=1, ministry_district_code=None)]
        )
        rows = [
            source_row(row_number=2, **{"District Name": "District One"}),
            source_row(row_number=3, **{"District Name": "Unmapped District", "District code": "202",
                                       "Block Name": "Other Block", "Block code": "2002",
                                       "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2"}),
        ]
        plan = MinistryFpoImportService.build_plan(
            rows, {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, blocks, [],
        )
        self.assertTrue(plan.can_apply)
        self.assertEqual(1, len(plan.eligible_rows))
        self.assertEqual(1, len(plan.excluded_rows))
        self.assertEqual([3], plan.report["geography"]["errors"][0]["source_rows"])
        self.assertEqual("101", plan.district_updates[0]["ministry_district_code"])

    def test_code_conflicts_are_scoped_to_parent_and_shared_names_are_allowed(self):
        states = [
            SimpleNamespace(id=1, state_name="State One", state_code="XX", ministry_state_code="01"),
            SimpleNamespace(id=2, state_name="State Two", state_code="YY", ministry_state_code="02"),
        ]
        districts = [
            SimpleNamespace(id=1, district_name="District One", state_id=1, ministry_district_code="101"),
            SimpleNamespace(id=2, district_name="District Two", state_id=2, ministry_district_code="101"),
        ]
        rows = [
            source_row(row_number=2, **{"Block Name": "Common Block", "Block code": "77"}),
            source_row(row_number=3, **{"State Name": "State Two", "State Code": "02", "District Name": "District Two", "Block Name": "Common Block", "Block code": "77", "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2"}),
        ]
        quality = MinistryFpoImportService.validate_rows(rows)
        self.assertEqual([], quality["geography_code_name_conflicts"]["block"])
        self.assertEqual(1, len(quality["same_parent_name_with_multiple_codes"]["block_name_parents"]))
        plan = MinistryFpoImportService.build_plan(
            rows, {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, [], [],
        )
        self.assertEqual(2, len(plan.block_inserts))

    def test_same_parent_code_with_multiple_names_is_a_conflict(self):
        states, districts, blocks = master_fixture()
        rows = [source_row(row_number=2), source_row(row_number=3, **{"Block Name": "Different Block", "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2"})]
        plan = MinistryFpoImportService.build_plan(
            rows, {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, blocks, [],
        )
        self.assertTrue(any("multiple names" in item["reason"] for item in plan.report["geography"]["conflicts"]))
        self.assertFalse(plan.can_apply)

    def test_district_code_conflict_within_state_is_explicit(self):
        states = [SimpleNamespace(id=1, state_name="State One", state_code="XX", ministry_state_code="01")]
        districts = [SimpleNamespace(id=1, district_name="District One", state_id=1, ministry_district_code="101")]
        rows = [
            source_row(row_number=2),
            source_row(row_number=3, **{"District Name": "Different District", "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2"}),
        ]
        plan = MinistryFpoImportService.build_plan(
            rows, {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, [], [],
        )
        source_conflicts = plan.report["quality"]["geography_code_name_conflicts"]["district"]
        self.assertEqual(1, len(source_conflicts))
        self.assertEqual([2, 3], source_conflicts[0]["rows"])
        self.assertTrue(any(item.get("entity") == "district" for item in plan.report["geography"]["conflicts"]))
        self.assertFalse(plan.can_apply)

    def test_state_code_conflict_with_multiple_state_names_is_explicit(self):
        rows = [
            source_row(row_number=2),
            source_row(row_number=3, **{"State Name": "Different State", "District Name": "Different District",
                                       "District code": "202", "Block Name": "Other Block", "Block code": "2002",
                                       "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2"}),
        ]
        plan = MinistryFpoImportService.build_plan(
            rows, {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            [SimpleNamespace(id=1, state_name="State One", state_code="XX", ministry_state_code="01")],
            [SimpleNamespace(id=1, district_name="District One", state_id=1, ministry_district_code="101")],
            [], [],
        )
        self.assertEqual(1, len(plan.report["quality"]["geography_code_name_conflicts"]["state"]))
        self.assertTrue(any(item.get("entity") == "state" for item in plan.report["geography"]["conflicts"]))
        self.assertFalse(plan.can_apply)

    def test_duplicate_registration_produces_multiple_candidates_without_name_match(self):
        states, districts, blocks = master_fixture()
        rows = [source_row(row_number=2), source_row(row_number=3, **{"FPO Name": "Other FPO", "Fpo_login_id": "LOGIN-2"})]
        plan = MinistryFpoImportService.build_plan(
            rows, {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, blocks,
            [SimpleNamespace(id=9, organization_name="Different display name", registration_number="REG-1")],
        )
        reconciliation = plan.report["fpo_reconciliation"]
        self.assertEqual(1, len(reconciliation["duplicate_registration_numbers"]))
        self.assertEqual([2, 3], reconciliation["multiple_possible_matches"][0]["source_rows"])
        self.assertEqual([], reconciliation["matched_by_registration_number"])
        self.assertFalse(reconciliation["name_match_used"])

    def test_reconciliation_uses_registration_then_scoped_login_email_never_name(self):
        states, districts, blocks = master_fixture()
        organizations = [SimpleNamespace(id=7, organization_name="FPO One", registration_number="REG-1",
                                         state="Other State", district="Other District"),
                         SimpleNamespace(id=8, organization_name="Different", registration_number="NO-MATCH")]
        users = [SimpleNamespace(organization_id=8, email="LOGIN-1")]
        plan = MinistryFpoImportService.build_plan(
            [source_row()], {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, blocks, organizations, users=users,
        )
        reconciliation = plan.report["fpo_reconciliation"]
        self.assertEqual("registration_number", reconciliation["matched_by_registration_number"][0]["match_method"])
        self.assertEqual("login_id_to_user_email", reconciliation["matched_by_registration_number"][1]["match_method"])
        self.assertFalse(reconciliation["name_match_used"])
        self.assertEqual(0, len(reconciliation["unmatched_existing_fpos"]))
        self.assertEqual(["state_name", "district_name"], reconciliation["geographic_discrepancies"][0]["geographic_difference_fields"])

    def test_schema_or_state_mapping_conflicts_fail_closed(self):
        states, districts, blocks = master_fixture()
        plan = MinistryFpoImportService.build_plan(
            [source_row()], {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"},
            states, districts, blocks, [], schema_ready=False,
        )
        self.assertFalse(plan.can_apply)
        self.assertTrue(any("schema is not present" in item["reason"] for item in plan.report["geography"]["errors"]))

    def test_organization_hierarchy_validation_and_legacy_location_preservation(self):
        import app.main  # noqa: F401
        from fastapi import HTTPException

        engine = create_engine("sqlite://", poolclass=StaticPool)
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db:
                state = MasterState(state_name="State One", state_code="XX")
                other_state = MasterState(state_name="State Two", state_code="YY")
                db.add_all([state, other_state]); db.flush()
                district = MasterDistrict(district_name="District One", state_id=state.id)
                other_district = MasterDistrict(district_name="District Two", state_id=other_state.id)
                db.add_all([district, other_district]); db.flush()
                block = MasterBlock(block_name="Block One", district_id=district.id)
                db.add(block); db.commit()
                service = OrganizationService(db)
                valid = service._apply_location({"state_id": state.id, "district_id": district.id, "block_id": block.id})
                self.assertEqual(("State One", "District One"), (valid["state"], valid["district"]))
                with self.assertRaises(HTTPException) as error:
                    service._apply_location({"state_id": state.id, "district_id": other_district.id, "block_id": None})
                self.assertEqual(422, error.exception.status_code)
                legacy = service._apply_location({"state": "Old State", "district": "Old District", "state_id": None,
                                                  "district_id": None, "block_id": None})
                self.assertEqual(("Old State", "Old District"), (legacy["state"], legacy["district"]))
                edited_legacy = service._apply_location(
                    {"state": "New recorded State"},
                    SimpleNamespace(state="Old State", district="Old District", state_id=1, district_id=1, block_id=1),
                )
                self.assertEqual("New recorded State", edited_legacy["state"])
                self.assertEqual({"state_id": None, "district_id": None, "block_id": None},
                                 {key: edited_legacy[key] for key in ("state_id", "district_id", "block_id")})
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()

    def test_import_is_idempotent_and_transaction_rollback_is_safe(self):
        import app.main  # noqa: F401
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        provenance = {"file_name": "source.xlsx", "sha256": "a" * 64, "worksheet": "sheet"}
        try:
            with Session(engine) as db:
                state = MasterState(state_name="State One", state_code="XX")
                db.add(state); db.flush()
                district = MasterDistrict(district_name="District One", state_id=state.id)
                db.add(district); db.commit()
                states, districts, blocks = master_fixture(
                    [SimpleNamespace(id=state.id, state_name=state.state_name, state_code=state.state_code, ministry_state_code=None)],
                    [SimpleNamespace(id=district.id, district_name=district.district_name, state_id=district.state_id, ministry_district_code=None)],
                    [],
                )
                plan = MinistryFpoImportService.build_plan([source_row()], provenance, states, districts, blocks, [])
                self.assertTrue(plan.can_apply)
                result = MinistryFpoImportService.apply_import(db, plan)
                db.commit()
                self.assertEqual(1, result["organizations_created"])
                self.assertEqual(1, result["organization_settings_address_created"])
                self.assertEqual("01", db.get(MasterState, state.id).ministry_state_code)
                self.assertEqual("101", db.get(MasterDistrict, district.id).ministry_district_code)
                imported = db.query(MasterBlock).one()
                self.assertEqual("1001", imported.lgd_block_code)
                self.assertEqual(provenance["sha256"], imported.source_sha256)
                self.assertEqual(1, db.query(Organization).count())
                self.assertEqual("Address", db.query(OrganizationSettings).one().address)
                rerun = MinistryFpoImportService.build_plan(
                    [source_row()], provenance,
                    [SimpleNamespace(id=state.id, state_name=state.state_name, state_code="XX", ministry_state_code="01")],
                    [SimpleNamespace(id=district.id, district_name=district.district_name, state_id=state.id, ministry_district_code="101")],
                    [SimpleNamespace(id=imported.id, block_name="Block One", district_id=district.id, lgd_block_code="1001")],
                    db.query(Organization).all(),
                )
                self.assertTrue(rerun.can_apply)
                self.assertEqual([], rerun.block_inserts)
                self.assertEqual([], rerun.block_updates)
                self.assertEqual([], rerun.state_updates)
                rerun_result = MinistryFpoImportService.apply_import(db, rerun)
                db.commit()
                self.assertEqual(0, rerun_result["organizations_created"])
                self.assertEqual(1, rerun_result["organizations_matched"])
                self.assertEqual(1, db.query(Organization).count())
            with Session(engine) as db:
                state = db.query(MasterState).one()
                district = db.query(MasterDistrict).one()
                rollback_plan = MinistryFpoImportService.build_plan(
                    [source_row(**{"Block code": "1002", "Block Name": "New Block", "fpo_reg_no": "REG-2", "Fpo_login_id": "LOGIN-2"})], provenance,
                    [SimpleNamespace(id=state.id, state_name="State One", state_code="XX", ministry_state_code="01")],
                    [SimpleNamespace(id=district.id, district_name="District One", state_id=state.id, ministry_district_code="101")],
                    [SimpleNamespace(id=1, block_name="Block One", district_id=district.id, lgd_block_code="1001")], [],
                )
                MinistryFpoImportService.apply_import(db, rollback_plan)
                db.rollback()
            with Session(engine) as db:
                self.assertEqual(1, db.query(MasterBlock).count())
                self.assertEqual(1, db.query(Organization).count())
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
