"""Isolated Farmer API tests; SQLite here exercises validation/contracts, not PostgreSQL concurrency."""
import unittest
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.database.database import Base, get_db
from app.models.crop_master import CropMaster
from app.models.farmer import Farmer
from app.models.farmer_crop import FarmerCrop
from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_gram_panchayat import MasterGramPanchayat
from app.models.master_state import MasterState
from app.models.organization import Organization
from app.models.shareholder import Shareholder
from app.models.village import Village


class FarmerApiTests(unittest.TestCase):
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
            orgs = [
                Organization(id=1, organization_name="One", registration_number="F-ONE"),
                Organization(id=2, organization_name="Two", registration_number="F-TWO"),
            ]
            db.add_all(orgs)
            db.flush()
            state = MasterState(id=1, state_name="State One")
            state2 = MasterState(id=2, state_name="State Two")
            db.add_all([state, state2]); db.flush()
            district = MasterDistrict(id=1, district_name="District One", state_id=1)
            district2 = MasterDistrict(id=2, district_name="District Two", state_id=2)
            db.add_all([district, district2]); db.flush()
            block = MasterBlock(id=1, block_name="Block One", district_id=1)
            block2 = MasterBlock(id=2, block_name="Block Two", district_id=2)
            db.add_all([block, block2]); db.flush()
            gp = MasterGramPanchayat(id=1, gram_panchayat_name="GP One", block_id=1)
            db.add(gp); db.flush()
            db.add(Village(id=1, village_code="VIL-OLD", village_name="Village One", state="State One",
                           district="District One", block="Block One", state_id=1, district_id=1,
                           block_id=1, gram_panchayat_id=1, pin_code="123456", organization_id=1))
            db.add(CropMaster(id=1, crop_code="CROP-1", crop_name="Wheat", item_type="AGRICULTURAL_COMMODITY",
                              base_unit="KG", is_active=True))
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
            id=10 + organization_id, organization_id=organization_id,
            role=SimpleNamespace(name=role),
        )

    def _payload(self, **overrides):
        payload = {
            "farmer_name": "Test Farmer", "father_husband_name": "Parent Name",
            "mobile_number": "9876500001", "gender": "Female", "date_of_birth": None,
            "aadhaar_number": None, "village_id": 1, "land_ownership_type": "NO_LAND",
            "owned_land_acres": 0, "leased_land_acres": 0,
            "total_cultivated_area_acres": 0, "is_shareholder": False,
        }
        payload.update(overrides)
        return payload

    def _create(self, **overrides):
        response = self.client.post("/farmers/", json=self._payload(**overrides))
        self.assertEqual(201, response.status_code, response.text)
        return response.json()

    def test_owned_leased_both_and_no_land_classifications(self):
        cases = [
            ({"land_ownership_type": "OWNED", "owned_land_acres": "2.5", "leased_land_acres": 0,
              "total_cultivated_area_acres": "2.5"}, "OWNED"),
            ({"land_ownership_type": "LEASED", "owned_land_acres": 0, "leased_land_acres": "3",
              "total_cultivated_area_acres": "3"}, "LEASED"),
            ({"land_ownership_type": "BOTH", "owned_land_acres": "1.25", "leased_land_acres": "2.75",
              "total_cultivated_area_acres": "4"}, "BOTH"),
            ({"land_ownership_type": "NO_LAND", "owned_land_acres": 0, "leased_land_acres": 0,
              "total_cultivated_area_acres": 0}, "NO_LAND"),
        ]
        for details, expected in cases:
            with self.subTest(expected=expected):
                farmer = self._create(**details)
                self.assertEqual(expected, farmer["land_ownership_type"])

    def test_zero_area_and_documented_difference_are_allowed(self):
        zero = self._create()
        self.assertEqual(Decimal("0.0000"), Decimal(zero["total_cultivated_area_acres"]))
        different = self._create(
            land_ownership_type="BOTH", owned_land_acres=2, leased_land_acres=1,
            total_cultivated_area_acres=5, land_area_explanation="Seasonal sharecropping area",
        )
        self.assertEqual("Seasonal sharecropping area", different["land_area_explanation"])

    def test_difference_requires_explanation_and_negative_area_rejected(self):
        missing_reason = self.client.post("/farmers/", json=self._payload(
            land_ownership_type="OWNED", owned_land_acres=2, leased_land_acres=0,
            total_cultivated_area_acres=3,
        ))
        self.assertEqual(422, missing_reason.status_code)
        negative = self.client.post("/farmers/", json=self._payload(owned_land_acres=-1))
        self.assertEqual(422, negative.status_code)

    def test_mobile_aadhaar_and_mandatory_fields_are_validated_for_new_records(self):
        for override in (
            {"mobile_number": "1234567890"},
            {"mobile_number": "98765432101"},
            {"aadhaar_number": "1234"},
            {"father_husband_name": ""},
            {"gender": ""},
            {"village_id": None},
            {"land_ownership_type": None},
            {"total_cultivated_area_acres": None},
            {"is_shareholder": None},
        ):
            with self.subTest(override=override):
                response = self.client.post("/farmers/", json=self._payload(**override))
                self.assertEqual(422, response.status_code)

    def test_aadhaar_optional_valid_value_and_shareholder_link(self):
        farmer = self._create(
            is_shareholder=True, share_count=4, share_value="25.00", aadhaar_number="123456789012"
        )
        self.assertTrue(farmer["is_shareholder"])
        self.assertTrue(farmer["shareholder_no"].startswith("SH-"))
        with Session(self.engine) as db:
            shares = db.query(Shareholder).filter_by(farmer_id=farmer["id"], organization_id=1).all()
            self.assertEqual(1, len(shares))
        updated = self.client.put(f"/farmers/{farmer['id']}", json={"is_shareholder": True})
        self.assertEqual(200, updated.status_code, updated.text)
        with Session(self.engine) as db:
            self.assertEqual(1, db.query(Shareholder).filter_by(farmer_id=farmer["id"]).count())

    def test_pagination_filters_and_existing_full_list_contract(self):
        first = self._create()
        self._create(farmer_name="Second Farmer", mobile_number="8876500002", gender="Male")
        page = self.client.get("/farmers/paginated", params={"page": 1, "page_size": 1, "gender": "Male"})
        self.assertEqual(200, page.status_code, page.text)
        self.assertEqual(1, page.json()["total"])
        self.assertEqual("Second Farmer", page.json()["items"][0]["farmer_name"])
        full = self.client.get("/farmers/")
        self.assertEqual(200, full.status_code, full.text)
        self.assertEqual(2, len(full.json()))
        self.assertEqual(first["id"], full.json()[0]["id"])

    def test_details_status_and_crop_relationship_are_preserved(self):
        farmer = self._create(is_shareholder=True, share_count=2, share_value="10.00")
        with Session(self.engine) as db:
            db.add(FarmerCrop(farmer_id=farmer["id"], crop_id=1, organization_id=1,
                              year=2026, season="Rabi", area_acres=1.25, is_active=True))
            db.commit()
        detail = self.client.get(f"/farmers/{farmer['id']}")
        self.assertEqual(200, detail.status_code, detail.text)
        self.assertEqual("Parent Name", detail.json()["father_husband_name"])
        self.assertEqual("Wheat", detail.json()["farmer_crops"][0]["crop_name"])
        self.assertEqual(farmer["shareholder_no"], detail.json()["shareholder"]["shareholder_no"])
        toggled = self.client.patch(f"/farmers/{farmer['id']}/status", params={"is_active": "false"})
        self.assertEqual(200, toggled.status_code, toggled.text)
        with Session(self.engine) as db:
            self.assertEqual(1, db.query(FarmerCrop).filter_by(farmer_id=farmer["id"]).count())
            self.assertEqual(1, db.query(Shareholder).filter_by(farmer_id=farmer["id"]).count())
        self.assertEqual(405, self.client.delete(f"/farmers/{farmer['id']}").status_code)
        with Session(self.engine) as db:
            self.assertEqual(1, db.query(FarmerCrop).filter_by(farmer_id=farmer["id"]).count())
            self.assertEqual(1, db.query(Shareholder).filter_by(farmer_id=farmer["id"]).count())

    def test_farmer_crop_create_uses_and_enforces_the_farmer_organization(self):
        farmer = self._create()
        self._login(1, role="Super Admin")
        created = self.client.post("/farmer-crops/", json={
            "farmer_id": farmer["id"], "crop_id": 1, "year": 2026, "season": "Rabi",
        })
        self.assertEqual(201, created.status_code, created.text)
        self.assertEqual(1, created.json()["organization_id"])
        cross_org = self.client.post("/farmer-crops/", json={
            "farmer_id": farmer["id"], "crop_id": 1, "organization_id": 2,
            "year": 2026, "season": "Rabi",
        })
        self.assertEqual(403, cross_org.status_code, cross_org.text)
        self._login(2)
        self.assertEqual([], self.client.get("/farmer-crops/").json())

    def test_legacy_land_data_is_not_reclassified_or_lost_on_edit(self):
        with Session(self.engine) as db:
            farmer = Farmer(id=90, farmer_code="LEGACY-90", farmer_name="Legacy Farmer",
                            mobile_number="123456789012", land_holding_acres=4.5,
                            is_shareholder=False, village_id=1, organization_id=1)
            db.add(farmer); db.commit()
        row = next(item for item in self.client.get("/farmers/").json() if item["id"] == 90)
        self.assertEqual(4.5, row["land_holding_acres"])
        self.assertIsNone(row["owned_land_acres"])
        self.assertIsNone(row["total_cultivated_area_acres"])
        response = self.client.put("/farmers/90", json={"farmer_name": "Legacy Farmer Edited"})
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual(4.5, response.json()["land_holding_acres"])
        self.assertIsNone(response.json()["land_ownership_type"])

    def test_tenant_isolation_for_detail_list_and_mutation(self):
        other = self._create(farmer_name="Org One Farmer")
        self._login(2)
        self.assertEqual([], self.client.get("/farmers/").json())
        self.assertEqual(404, self.client.get(f"/farmers/{other['id']}").status_code)
        self.assertEqual(404, self.client.put(f"/farmers/{other['id']}", json={"farmer_name": "Tamper"}).status_code)
        self.assertEqual(404, self.client.patch(f"/farmers/{other['id']}/status", params={"is_active": "false"}).status_code)

    def test_farmer_register_includes_gram_panchayat(self):
        self._create()
        response = self.client.get("/reports/farmers")
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("GP One", response.json()["items"][0]["gram_panchayat"])


    def test_landholding_category_threshold_boundaries_and_invalid_values(self):
        from app.services.farmer_classification import classify_landholding_hectares
        cases = [
            ("0.50", "Marginal"), ("0.99", "Marginal"),
            ("1.00", "Small"), ("1.50", "Small"), ("1.99", "Small"),
            ("2.00", "Semi-Medium"), ("3.00", "Semi-Medium"), ("3.99", "Semi-Medium"),
            ("4.00", "Medium"), ("7.00", "Medium"), ("9.99", "Medium"),
            ("10.00", "Large"), ("25.50", "Large"),
        ]
        for hectares, expected in cases:
            with self.subTest(hectares=hectares):
                self.assertEqual(expected, classify_landholding_hectares(hectares))
        self.assertIsNone(classify_landholding_hectares(None))
        for invalid in ("-0.01", "NaN", "Infinity", "not a number"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                classify_landholding_hectares(invalid)

    def test_create_edit_detail_listing_and_report_use_authoritative_category(self):
        created = self._create(
            land_ownership_type="NO_LAND", owned_land_acres=0, leased_land_acres=0,
            total_cultivated_area_acres=0, farmer_category="Large",
        )
        self.assertEqual("Marginal", created["farmer_category"])
        updated = self.client.put(f"/farmers/{created['id']}", json={
            "land_ownership_type": "OWNED", "owned_land_acres": "6",
            "leased_land_acres": "0", "total_cultivated_area_acres": "6",
            "land_area_explanation": "Demo classification integration update",
            "farmer_category": "Marginal",
        })
        self.assertEqual(200, updated.status_code, updated.text)
        self.assertEqual("Semi-Medium", updated.json()["farmer_category"])
        detail = self.client.get(f"/farmers/{created['id']}")
        self.assertEqual("Semi-Medium", detail.json()["farmer_category"])
        listing = self.client.get("/farmers/paginated", params={"farmer_category": "Semi-Medium"})
        self.assertEqual(1, listing.json()["total"])
        self.assertEqual("Semi-Medium", listing.json()["items"][0]["farmer_category"])
        report = self.client.get("/reports/farmers")
        report_row = next(row for row in report.json()["items"] if row["id"] == created["id"])
        self.assertEqual("Semi-Medium", report_row["farmer_category"])
        self.assertAlmostEqual(2.4281, report_row["landholding_hectares"], places=3)

    def test_missing_structured_area_has_no_derived_category_and_invalid_create_rejected(self):
        from app.services.farmer_classification import classify_area_acres
        self.assertIsNone(classify_area_acres(None))
        legacy = self._create(farmer_category="Large")
        with Session(self.engine) as db:
            farmer = db.get(Farmer, legacy["id"])
            farmer.total_cultivated_area_acres = None
            db.commit()
        self.assertEqual(422, self.client.post("/farmers/", json=self._payload(
            total_cultivated_area_acres=-1,
        )).status_code)


if __name__ == "__main__":
    unittest.main()
