"""Shareholder registry API contract tests.

Covers the confirmed defect where GET /shareholders/ returned HTTP 500 for the
whole organisation because the response schema required fields that the model
and migration 0005 define as nullable.
"""
import unittest
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.database.database import Base, get_db
from app.models.farmer import Farmer
from app.models.organization import Organization
from app.models.shareholder import Shareholder
from app.models.village import Village


class ShareholderApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.main import app  # imports every router/model so metadata is complete

        cls.app = app
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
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
                Organization(id=1, organization_name="First FPO", registration_number="SH-FPO-1"),
                Organization(id=2, organization_name="Second FPO", registration_number="SH-FPO-2"),
                Organization(id=3, organization_name="Empty FPO", registration_number="SH-FPO-3"),
            ])
            db.flush()
            db.add_all([
                Village(id=1, village_code="V-1", village_name="Rampur", district="D", state="S",
                        organization_id=1),
            ])
            db.flush()
            db.add_all([
                Farmer(id=1, farmer_code="F-1", farmer_name="Ramesh Kumar", mobile_number="9876500001",
                       organization_id=1, village_id=1),
                Farmer(id=2, farmer_code="F-2", farmer_name="Sunita Devi", mobile_number="9876500002",
                       organization_id=1),
                Farmer(id=3, farmer_code="F-3", farmer_name="Inactive Person", mobile_number="9876500003",
                       organization_id=1),
                Farmer(id=4, farmer_code="F-4", farmer_name="Other Org Farmer", mobile_number="9876500004",
                       organization_id=2),
                Farmer(id=5, farmer_code="F-5", farmer_name="New Shareholder", mobile_number="9876500005",
                       organization_id=1, village_id=1),
                Farmer(id=6, farmer_code="F-6", farmer_name="Asha Eligible", mobile_number="9876500006",
                       organization_id=1),
                Farmer(id=7, farmer_code="F-7", farmer_name="Dormant Farmer", mobile_number="9876500007",
                       organization_id=1, is_active=False),
                Farmer(id=8, farmer_code="F-8", farmer_name="Other Org Eligible", mobile_number="9876500008",
                       organization_id=2),
            ])
            db.flush()
            db.add_all([
                Shareholder(id=1, shareholder_no="SH-00001", share_certificate_no="CERT-1",
                            share_count=10, share_value=Decimal("100.00"),
                            total_share_capital=Decimal("1000.00"),
                            joining_date=datetime(2026, 6, 18), is_active=True,
                            farmer_id=1, organization_id=1),
                # Nullable certificate and joining date, exactly like live record id=13.
                Shareholder(id=2, shareholder_no="SH-00002", share_certificate_no=None,
                            share_count=5, share_value=Decimal("100.00"),
                            total_share_capital=Decimal("500.00"),
                            joining_date=None, is_active=True,
                            farmer_id=2, organization_id=1),
                Shareholder(id=3, shareholder_no="SH-00003", share_certificate_no="CERT-3",
                            share_count=2, share_value=Decimal("50.00"),
                            total_share_capital=Decimal("100.00"),
                            joining_date=datetime(2026, 7, 1), is_active=False,
                            farmer_id=3, organization_id=1),
                Shareholder(id=4, shareholder_no="SH-00004", share_certificate_no="CERT-9",
                            share_count=7, share_value=Decimal("10.00"),
                            total_share_capital=Decimal("70.00"),
                            joining_date=datetime(2026, 8, 1), is_active=True,
                            farmer_id=4, organization_id=2),
            ])
            db.commit()

        def override_db():
            with Session(self.engine) as db:
                yield db

        self.app.dependency_overrides[get_db] = override_db
        self.user = SimpleNamespace(id=10, organization_id=1,
                                    role=SimpleNamespace(name="FPO Admin"))
        self.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()

    def _login_as(self, organization_id, role="FPO Admin"):
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=10, organization_id=organization_id, role=SimpleNamespace(name=role)
        )

    def test_fpo_admin_lists_own_organization_including_nullable_fields(self):
        response = self.client.get("/shareholders/")

        self.assertEqual(200, response.status_code, response.text)
        rows = response.json()
        self.assertEqual([1, 2, 3], sorted(row["id"] for row in rows))

        without_certificate = next(row for row in rows if row["id"] == 2)
        self.assertIsNone(without_certificate["share_certificate_no"])
        self.assertIsNone(without_certificate["joining_date"])
        self.assertEqual("SH-00002", without_certificate["shareholder_no"])
        self.assertEqual(1, without_certificate["organization_id"])

    def test_farmer_details_serialize_for_search(self):
        rows = self.client.get("/shareholders/").json()

        by_id = {row["id"]: row for row in rows}
        self.assertEqual("Ramesh Kumar", by_id[1]["farmer_name"])
        self.assertEqual("9876500001", by_id[1]["farmer_mobile"])
        for row in rows:
            self.assertIn("farmer_name", row)
            self.assertIn("farmer_mobile", row)
            self.assertIsNotNone(row["farmer_name"])

    def test_active_and_inactive_status_is_preserved(self):
        rows = self.client.get("/shareholders/").json()

        statuses = {row["id"]: row["is_active"] for row in rows}
        self.assertEqual({1: True, 2: True, 3: False}, statuses)

    def test_other_organization_records_are_not_exposed(self):
        self._login_as(2)

        rows = self.client.get("/shareholders/").json()

        self.assertEqual([4], [row["id"] for row in rows])
        self.assertTrue(all(row["organization_id"] == 2 for row in rows))

    def test_empty_organization_returns_valid_empty_list(self):
        self._login_as(3)

        response = self.client.get("/shareholders/")

        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual([], response.json())

    def test_cross_organization_shareholder_detail_is_forbidden(self):
        response = self.client.get("/shareholders/4")

        self.assertEqual(403, response.status_code)

    def test_own_shareholder_detail_returns_200(self):
        response = self.client.get("/shareholders/2")

        self.assertEqual(200, response.status_code, response.text)
        self.assertIsNone(response.json()["share_certificate_no"])

    def test_unauthenticated_request_is_rejected(self):
        self.app.dependency_overrides.pop(get_current_user, None)
        client = TestClient(self.app)
        try:
            response = client.get("/shareholders/")
        finally:
            client.close()

        self.assertEqual(401, response.status_code)

    def test_create_without_certificate_returns_201_and_links_farmer(self):
        response = self.client.post("/shareholders/", json={
            "farmer_id": 5,
            "share_count": 3,
            "share_value": "100.00",
            "is_active": True,
        })

        self.assertEqual(201, response.status_code, response.text)
        body = response.json()
        self.assertIsNone(body["share_certificate_no"])
        # Joining date is mandatory and defaults to today when omitted.
        self.assertEqual(date.today().isoformat(), body["joining_date"])
        self.assertEqual("300.00", body["total_share_capital"])
        self.assertEqual(1, body["organization_id"])
        self.assertTrue(body["shareholder_no"].startswith("SH-"))

        with Session(self.engine) as db:
            farmer = db.get(Farmer, 5)
            self.assertTrue(farmer.is_shareholder)
            self.assertEqual(body["shareholder_no"], farmer.shareholder_no)

    def test_create_rejects_invalid_payload(self):
        response = self.client.post("/shareholders/", json={
            "farmer_id": 5,
            "share_count": 0,
            "share_value": "100.00",
        })

        self.assertEqual(422, response.status_code)

    def test_create_rejects_farmer_from_another_organization(self):
        response = self.client.post("/shareholders/", json={
            "farmer_id": 4,
            "share_count": 1,
            "share_value": "10.00",
        })

        self.assertEqual(400, response.status_code)

    def test_create_rejects_duplicate_shareholder_for_farmer(self):
        response = self.client.post("/shareholders/", json={
            "farmer_id": 1,
            "share_count": 1,
            "share_value": "10.00",
        })

        self.assertEqual(400, response.status_code)

    def test_update_recalculates_capital_and_keeps_optional_fields_nullable(self):
        response = self.client.put("/shareholders/2", json={
            "share_count": 8,
            "share_value": "125.00",
        })

        self.assertEqual(200, response.status_code, response.text)
        body = response.json()
        self.assertEqual("1000.00", body["total_share_capital"])
        self.assertIsNone(body["share_certificate_no"])

    def test_toggle_status_keeps_farmer_link_consistent(self):
        response = self.client.patch("/shareholders/1/status?is_active=false")

        self.assertEqual(200, response.status_code, response.text)
        self.assertFalse(response.json()["is_active"])

        with Session(self.engine) as db:
            self.assertFalse(db.get(Farmer, 1).is_shareholder)

    def test_viewer_cannot_write_shareholders(self):
        self._login_as(1, role="Viewer")

        response = self.client.post("/shareholders/", json={
            "farmer_id": 5,
            "share_count": 1,
            "share_value": "10.00",
        })

        self.assertEqual(403, response.status_code)


    # ------------------------------------------------------------ registration
    def _create(self, **overrides):
        payload = {"farmer_id": 5, "share_count": 4, "share_value": "25.50",
                   "joining_date": "2026-11-01", "is_active": True}
        payload.update(overrides)
        return self.client.post("/shareholders/", json=payload)

    def test_create_generates_unique_number_and_ignores_client_authority_fields(self):
        response = self._create(shareholder_no="SH-HACK", organization_id=2,
                                total_share_capital="1.00")

        self.assertEqual(201, response.status_code, response.text)
        body = response.json()
        self.assertEqual("SH-00005", body["shareholder_no"])
        self.assertEqual(1, body["organization_id"])
        self.assertEqual("102.00", body["total_share_capital"])
        self.assertEqual("2026-11-01", body["joining_date"])
        self.assertEqual("Rampur", body["village_name"])

    def test_create_rejects_duplicate_certificate_case_insensitively(self):
        response = self._create(share_certificate_no="  cert-9 ")

        self.assertEqual(409, response.status_code, response.text)
        with Session(self.engine) as db:
            self.assertIsNone(db.query(Shareholder).filter_by(farmer_id=5).first())
            self.assertFalse(db.get(Farmer, 5).is_shareholder)

    def test_blank_certificate_is_stored_as_null(self):
        response = self._create(share_certificate_no="   ")

        self.assertEqual(201, response.status_code, response.text)
        self.assertIsNone(response.json()["share_certificate_no"])

    def test_create_rejects_inactive_farmer(self):
        response = self._create(farmer_id=7)

        self.assertEqual(400, response.status_code, response.text)

    def test_create_rejects_non_positive_share_value(self):
        self.assertEqual(422, self._create(share_value="0").status_code)
        self.assertEqual(422, self._create(share_count=-1).status_code)

    def test_create_inactive_shareholder_keeps_farmer_flag_false(self):
        response = self._create(is_active=False)

        self.assertEqual(201, response.status_code, response.text)
        with Session(self.engine) as db:
            farmer = db.get(Farmer, 5)
            self.assertFalse(farmer.is_shareholder)
            self.assertEqual(response.json()["shareholder_no"], farmer.shareholder_no)

    def test_super_admin_create_uses_farmer_organization(self):
        self._login_as(None, role="Super Admin")

        response = self._create(farmer_id=8, organization_id=1)

        self.assertEqual(201, response.status_code, response.text)
        self.assertEqual(2, response.json()["organization_id"])

    # ---------------------------------------------------------- eligible list
    def test_eligible_farmers_are_active_unregistered_and_org_scoped(self):
        response = self.client.get("/shareholders/eligible-farmers?organization_id=2")

        self.assertEqual(200, response.status_code, response.text)
        rows = response.json()
        self.assertEqual([6, 5], [row["id"] for row in rows])
        by_id = {row["id"]: row for row in rows}
        self.assertEqual("Rampur", by_id[5]["village_name"])
        self.assertEqual("9876500005", by_id[5]["mobile_number"])

    def test_eligible_farmers_refresh_after_registration(self):
        self.assertEqual(201, self._create().status_code)

        rows = self.client.get("/shareholders/eligible-farmers").json()

        self.assertEqual([6], [row["id"] for row in rows])

    def test_viewer_cannot_load_eligible_farmers(self):
        self._login_as(1, role="Viewer")

        self.assertEqual(403, self.client.get("/shareholders/eligible-farmers").status_code)

    # --------------------------------------------------- list/search/summary
    def test_paginated_list_search_filters_and_scope(self):
        page = self.client.get("/shareholders/paginated?page=1&page_size=2").json()
        self.assertEqual(3, page["total"])
        self.assertEqual([3, 2], [row["id"] for row in page["items"]])

        page2 = self.client.get("/shareholders/paginated?page=2&page_size=2").json()
        self.assertEqual([1], [row["id"] for row in page2["items"]])

        for term in ("ramesh", "SH-00001", "cert-1", "9876500001", "f-1"):
            found = self.client.get("/shareholders/paginated", params={"search": term}).json()
            self.assertEqual([1], [row["id"] for row in found["items"]], term)

        inactive = self.client.get("/shareholders/paginated?is_active=false").json()
        self.assertEqual([3], [row["id"] for row in inactive["items"]])

        by_village = self.client.get("/shareholders/paginated?village_id=1").json()
        self.assertEqual([1], [row["id"] for row in by_village["items"]])

        # Client-supplied organization_id is ignored for non-Super Admin users.
        scoped = self.client.get("/shareholders/paginated?organization_id=2").json()
        self.assertEqual({1}, {row["organization_id"] for row in scoped["items"]})

    def test_paginated_rejects_oversized_page(self):
        self.assertEqual(422, self.client.get("/shareholders/paginated?page_size=101").status_code)

    def test_summary_counts_shares_and_capital_for_own_organization(self):
        response = self.client.get("/shareholders/summary?organization_id=2")

        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual({
            "total_shareholders": 3,
            "active_shareholders": 2,
            "inactive_shareholders": 1,
            "total_shares": 17,
            "total_share_capital": "1600.00",
        }, response.json())

    def test_super_admin_summary_can_select_organization(self):
        self._login_as(None, role="Super Admin")

        body = self.client.get("/shareholders/summary?organization_id=2").json()

        self.assertEqual(1, body["total_shareholders"])
        self.assertEqual("70.00", body["total_share_capital"])

    def test_accountant_and_viewer_can_read(self):
        for role in ("Accountant", "Viewer"):
            self._login_as(1, role=role)
            self.assertEqual(200, self.client.get("/shareholders/paginated").status_code, role)
            self.assertEqual(200, self.client.get("/shareholders/summary").status_code, role)
            self.assertEqual(200, self.client.get("/shareholders/1").status_code, role)
            self.assertEqual(403, self.client.put("/shareholders/1", json={"share_count": 2}).status_code, role)
            self.assertEqual(403, self.client.patch("/shareholders/1/status?is_active=false").status_code, role)

    def test_user_without_organization_cannot_read(self):
        self._login_as(None, role="Viewer")

        self.assertEqual(403, self.client.get("/shareholders/paginated").status_code)

    # ------------------------------------------------------------------ update
    def test_update_cannot_change_farmer(self):
        response = self.client.put("/shareholders/1", json={"farmer_id": 5})

        self.assertEqual(422, response.status_code)

    def test_update_can_clear_certificate_and_rejects_duplicate(self):
        duplicate = self.client.put("/shareholders/1", json={"share_certificate_no": "CERT-3"})
        self.assertEqual(409, duplicate.status_code, duplicate.text)

        cleared = self.client.put("/shareholders/1", json={"share_certificate_no": None})
        self.assertEqual(200, cleared.status_code, cleared.text)
        self.assertIsNone(cleared.json()["share_certificate_no"])

        same = self.client.put("/shareholders/3", json={"share_certificate_no": "cert-3"})
        self.assertEqual(200, same.status_code, same.text)

    def test_update_rejects_null_required_fields(self):
        for field in ("share_count", "share_value", "joining_date", "is_active"):
            response = self.client.put("/shareholders/1", json={field: None})
            self.assertEqual(400, response.status_code, field)

    def test_update_status_mirrors_farmer_flag(self):
        response = self.client.put("/shareholders/1", json={"is_active": False})

        self.assertEqual(200, response.status_code, response.text)
        with Session(self.engine) as db:
            self.assertFalse(db.get(Farmer, 1).is_shareholder)

    def test_cannot_activate_shareholder_of_inactive_farmer(self):
        with Session(self.engine) as db:
            db.get(Farmer, 3).is_active = False
            db.commit()

        response = self.client.patch("/shareholders/3/status?is_active=true")

        self.assertEqual(400, response.status_code, response.text)

    def test_cross_organization_update_is_forbidden(self):
        self.assertEqual(403, self.client.put("/shareholders/4", json={"share_count": 2}).status_code)
        self.assertEqual(403, self.client.patch("/shareholders/4/status?is_active=false").status_code)

    def test_no_delete_endpoint(self):
        self.assertEqual(405, self.client.delete("/shareholders/1").status_code)

if __name__ == "__main__":
    unittest.main()
