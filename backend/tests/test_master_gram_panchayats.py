"""API tests for organization-managed operational Gram Panchayats."""
import unittest
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.database.database import Base, get_db
from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_state import MasterState
from app.models.organization import Organization


class GramPanchayatApiTests(unittest.TestCase):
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
                Organization(id=1, organization_name="FPO One", registration_number="GP-ONE"),
                Organization(id=2, organization_name="FPO Two", registration_number="GP-TWO"),
            ])
            db.add(MasterState(id=1, state_name="State")); db.flush()
            db.add(MasterDistrict(id=1, district_name="District", state_id=1)); db.flush()
            db.add_all([
                MasterBlock(id=1, block_name="Block One", district_id=1),
                MasterBlock(id=2, block_name="Block Two", district_id=1),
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

    def _login(self, org_id, role="FPO Admin"):
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=100 + org_id, organization_id=org_id, role=SimpleNamespace(name=role),
        )

    def _create(self, name="GP Central", block_id=1, **query):
        return self.client.post("/masters/gram-panchayats", json={
            "block_id": block_id, "gram_panchayat_name": name,
        }, params=query)

    def test_create_and_list_are_scoped_to_current_organization(self):
        one = self._create().json()
        self.assertEqual(1, one["organization_id"])
        self.assertTrue(one["is_active"])
        self.assertEqual([one["id"]], [item["id"] for item in self.client.get(
            "/masters/gram-panchayats", params={"block_id": 1}
        ).json()])
        self._login(2)
        same_name_other_fpo = self._create().json()
        self.assertEqual(2, same_name_other_fpo["organization_id"])
        self.assertNotEqual(one["id"], same_name_other_fpo["id"])
        self.assertEqual([same_name_other_fpo["id"]], [item["id"] for item in self.client.get(
            "/masters/gram-panchayats", params={"block_id": 1, "organization_id": 1}
        ).json()])

    def test_duplicate_within_fpo_block_rejected_but_other_block_allowed(self):
        self.assertEqual(201, self._create("North GP").status_code)
        duplicate = self._create("  north   gp  ")
        self.assertEqual(409, duplicate.status_code, duplicate.text)
        other_block = self._create("North GP", block_id=2)
        self.assertEqual(201, other_block.status_code, other_block.text)

    def test_fpo_cannot_spoof_organization_or_manage_another_fpos_gp(self):
        created = self._create("Owner GP", organization_id=2).json()
        self.assertEqual(1, created["organization_id"])
        self._login(2)
        self.assertEqual([], self.client.get("/masters/gram-panchayats", params={"block_id": 1}).json())
        self.assertEqual(404, self.client.put(
            f"/masters/gram-panchayats/{created['id']}", json={"gram_panchayat_name": "Tampered"}
        ).status_code)
        self.assertEqual(404, self.client.patch(
            f"/masters/gram-panchayats/{created['id']}/status", params={"is_active": "false"}
        ).status_code)

    def test_block_validation_and_read_only_role(self):
        self.assertEqual(404, self._create("Invalid Block", block_id=999).status_code)
        self._login(1, "Viewer")
        self.assertEqual(403, self._create("Viewer GP").status_code)
        self.assertEqual(200, self.client.get("/masters/gram-panchayats", params={"block_id": 1}).status_code)

    def test_update_and_deactivate_are_supported_without_physical_delete(self):
        gp = self._create("Rename Me").json()
        updated = self.client.put(f"/masters/gram-panchayats/{gp['id']}", json={"gram_panchayat_name": "Renamed GP"})
        self.assertEqual(200, updated.status_code, updated.text)
        disabled = self.client.patch(f"/masters/gram-panchayats/{gp['id']}/status", params={"is_active": "false"})
        self.assertEqual(200, disabled.status_code, disabled.text)
        self.assertFalse(disabled.json()["is_active"])
        self.assertEqual([], self.client.get("/masters/gram-panchayats", params={"block_id": 1}).json())


if __name__ == "__main__":
    unittest.main()
