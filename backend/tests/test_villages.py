"""Isolated Village hierarchy API tests; SQLite does not establish PostgreSQL constraint behavior."""
import unittest
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.database.database import Base, get_db
from app.models.farmer import Farmer
from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_gram_panchayat import MasterGramPanchayat
from app.models.master_state import MasterState
from app.models.organization import Organization
from app.models.village import Village


class VillageApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.main import app
        cls.app = app
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.app.dependency_overrides.clear()
        cls.engine.dispose()

    def setUp(self):
        with Session(self.engine) as db:
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.add_all([
                Organization(id=1, organization_name="One", registration_number="V-ONE"),
                Organization(id=2, organization_name="Two", registration_number="V-TWO"),
            ]); db.flush()
            db.add_all([
                MasterState(id=1, state_name="State One"), MasterState(id=2, state_name="State Two"),
            ]); db.flush()
            db.add_all([
                MasterDistrict(id=1, district_name="District One", state_id=1),
                MasterDistrict(id=2, district_name="District Two", state_id=2),
            ]); db.flush()
            db.add_all([
                MasterBlock(id=1, block_name="Block One", district_id=1),
                MasterBlock(id=2, block_name="Block Two", district_id=2),
            ]); db.flush()
            db.add_all([
                MasterGramPanchayat(id=1, gram_panchayat_name="GP One", block_id=1, organization_id=1),
                MasterGramPanchayat(id=2, gram_panchayat_name="GP Two", block_id=1, organization_id=1),
                MasterGramPanchayat(id=3, gram_panchayat_name="Other FPO GP", block_id=1, organization_id=2),
            ])
            db.commit()

        self._login(1)
        def override_db():
            with Session(self.engine) as db:
                yield db
        self.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()

    def _login(self, organization_id, role="FPO Admin"):
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=organization_id + 20, organization_id=organization_id,
            role=SimpleNamespace(name=role),
        )

    def _payload(self, **overrides):
        values = {
            "village_name": "Village Alpha", "state_id": 1, "district_id": 1,
            "block_id": 1, "gram_panchayat_id": 1, "pin_code": "123456",
        }
        values.update(overrides)
        return values

    def _create(self, **overrides):
        response = self.client.post("/villages/", json=self._payload(**overrides))
        self.assertEqual(201, response.status_code, response.text)
        return response.json()

    def test_creates_valid_state_district_block_gp_hierarchy_and_code(self):
        village = self._create()
        self.assertEqual("State One", village["state"])
        self.assertEqual("District One", village["district"])
        self.assertEqual("Block One", village["block"])
        self.assertEqual("GP One", village["gram_panchayat_name"])
        self.assertTrue(village["village_code"].startswith("VIL-"))
        self.assertEqual("123456", village["pin_code"])
        self.assertEqual(1, village["organization_id"])

    def test_rejects_missing_hierarchy_and_invalid_pin(self):
        self.assertEqual(422, self.client.post("/villages/", json={"village_name": "Village"}).status_code)
        self.assertEqual(422, self.client.post("/villages/", json=self._payload(pin_code="12345")).status_code)
        self.assertEqual(422, self.client.post("/villages/", json=self._payload(pin_code="12A456")).status_code)

    def test_rejects_mismatched_state_district_block_or_gp(self):
        for invalid in (
            {"state_id": 2}, {"block_id": 2}, {"gram_panchayat_id": 2, "block_id": 2},
            {"gram_panchayat_id": 3},
        ):
            with self.subTest(invalid=invalid):
                self.assertEqual(400, self.client.post("/villages/", json=self._payload(**invalid)).status_code)

    def test_duplicate_name_in_same_gp_rejected_but_other_gp_allowed(self):
        self._create(village_name="Duplicate Name")
        duplicate = self.client.post("/villages/", json=self._payload(village_name="duplicate name"))
        self.assertEqual(409, duplicate.status_code, duplicate.text)
        other_gp = self.client.post("/villages/", json=self._payload(village_name="Duplicate Name", gram_panchayat_id=2))
        self.assertEqual(201, other_gp.status_code, other_gp.text)

    def test_database_blocks_case_insensitive_duplicate_even_outside_api_precheck(self):
        self._create(village_name="North Settlement")
        with Session(self.engine) as db:
            db.add(Village(village_code="VIL-DUP", village_name=" north settlement ",
                           state="State One", district="District One", block="Block One",
                           state_id=1, district_id=1, block_id=1, gram_panchayat_id=1,
                           pin_code="123456", organization_id=1))
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

    def test_edit_and_deactivate_preserve_farmer_relationship(self):
        village = self._create()
        with Session(self.engine) as db:
            db.add(Farmer(id=1, farmer_code="F-1", farmer_name="Linked Farmer", mobile_number="9876500001",
                          village_id=village["id"], organization_id=1, is_shareholder=False))
            db.commit()
        updated = self.client.put(f"/villages/{village['id']}", json=self._payload(village_name="Village Updated"))
        self.assertEqual(200, updated.status_code, updated.text)
        disabled = self.client.patch(f"/villages/{village['id']}/status", params={"is_active": "false"})
        self.assertEqual(200, disabled.status_code, disabled.text)
        with Session(self.engine) as db:
            linked_farmer = db.get(Farmer, 1)
            self.assertEqual(village["id"], linked_farmer.village_id)
            self.assertEqual("Village Updated", linked_farmer.village.village_name)

    def test_tenant_scope_covers_list_detail_and_mutation(self):
        village = self._create()
        self._login(2)
        self.assertEqual([], self.client.get("/villages/").json())
        self.assertEqual(404, self.client.get(f"/villages/{village['id']}").status_code)
        self.assertEqual(404, self.client.put(f"/villages/{village['id']}", json=self._payload()).status_code)
        self.assertEqual(404, self.client.patch(f"/villages/{village['id']}/status", params={"is_active": "false"}).status_code)

    def test_unassigned_non_super_admin_cannot_read_all_villages(self):
        village = self._create()
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=999, organization_id=None, role=SimpleNamespace(name="Manager"),
        )
        self.assertEqual(403, self.client.get(f"/villages/{village['id']}").status_code)

    def test_legacy_village_text_and_relationship_rows_are_preserved(self):
        with Session(self.engine) as db:
            db.add(Village(id=9, village_code="LEGACY-V9", village_name="Legacy Name", state="Typed State",
                           district="Typed District", block="Typed Block", organization_id=1, is_active=True))
            db.add(Farmer(id=9, farmer_code="LEGACY-F9", farmer_name="Legacy Farmer", mobile_number="9876500009",
                          village_id=9, organization_id=1, is_shareholder=False))
            db.commit()
        row = next(item for item in self.client.get("/villages/").json() if item["id"] == 9)
        self.assertEqual("Typed State", row["state"])
        self.assertEqual("Typed District", row["district"])
        self.assertEqual("Typed Block", row["block"])
        self.assertIsNone(row["state_id"])
        self.assertIsNone(row["gram_panchayat_id"])
        with Session(self.engine) as db:
            self.assertEqual(9, db.get(Farmer, 9).village_id)


if __name__ == "__main__":
    unittest.main()
