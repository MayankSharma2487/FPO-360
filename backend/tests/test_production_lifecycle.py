"""Production & Packing draft lifecycle: draft, edit, post, cancel, reverse, packing links."""
import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.dependencies import get_current_user
from app.database.database import get_db
from app.domain.item_catalogue import BaseUnit, ItemType
from app.models.crop_master import CropMaster
from app.models.inventory import InventoryBalance, InventoryLedger
from app.models.production import ProductionRecord
from app.schemas.production import ProductionDraftCreate, ProductionReverse
from app.services.inventory_posting_service import InventoryPostingService, StockEvent
from tests.test_production import ProductionTests


class ProductionLifecycleTests(unittest.TestCase):
    setUpClass = ProductionTests.__dict__["setUpClass"]
    tearDownClass = ProductionTests.__dict__["tearDownClass"]
    tearDown = ProductionTests.tearDown

    def setUp(self):
        ProductionTests.setUp(self)
        self.db.add_all([
            CropMaster(id=6, crop_code="FG-BULK", crop_name="Flour bulk", item_type=ItemType.FINISHED_GOOD.value,
                       organization_id=1, base_unit="KG", unit="KG", is_active=True),
            CropMaster(id=7, crop_code="FG-PACK", crop_name="Flour 1kg pack", item_type=ItemType.FINISHED_GOOD.value,
                       organization_id=1, base_unit="PCS", unit="PCS", is_active=True),
            CropMaster(id=8, crop_code="PUR-OIL", crop_name="Bought oil", item_type=ItemType.PURCHASED_PRODUCT.value,
                       organization_id=1, base_unit="L", unit="L", is_active=True),
            CropMaster(id=9, crop_code="FG-OIL", crop_name="Oil 1L bottle", item_type=ItemType.FINISHED_GOOD.value,
                       organization_id=1, base_unit="PCS", unit="PCS", is_active=True),
        ])
        self.db.commit()
        self.viewer = SimpleNamespace(id=None, organization_id=1, role=SimpleNamespace(name="Viewer"))
        self.other = SimpleNamespace(id=None, organization_id=2, role=SimpleNamespace(name="FPO Admin"))

    # ------------------------------------------------------------------ helpers
    def processing(self, *, output="20", raw="25", wastage="5", reason="Husk removed"):
        return ProductionDraftCreate(
            kind="PROCESSING", production_date=date(2026, 11, 1), finished_item_id=6,
            output_quantity=Decimal(output), output_unit=BaseUnit.KG,
            inputs=[{"item_id": 1, "quantity": Decimal(raw), "unit": BaseUnit.KG}],
            wastage_quantity=Decimal(wastage), wastage_unit=BaseUnit.KG, wastage_reason=reason,
        )

    def packing(self, *, bulk="10", pouches="10", output="10", source=None, bulk_id=6, finished_id=7,
                bulk_unit=BaseUnit.KG, wastage="0"):
        return ProductionDraftCreate(
            kind="PACKING", production_date=date(2026, 11, 2), finished_item_id=finished_id,
            output_quantity=Decimal(output), output_unit=BaseUnit.PCS,
            inputs=[
                {"item_id": bulk_id, "quantity": Decimal(bulk), "unit": bulk_unit},
                {"item_id": 2, "quantity": Decimal(pouches), "unit": BaseUnit.PCS},
            ],
            wastage_quantity=Decimal(wastage), wastage_unit=bulk_unit, source_production_id=source,
        )

    def balance(self, item_id):
        row = self.db.get(InventoryBalance, (1, item_id))
        return Decimal(row.quantity) if row else Decimal("0")

    def movements(self, production_id):
        return self.db.query(InventoryLedger).filter_by(
            reference_type="PRODUCTION", reference_id=production_id).count()

    # ------------------------------------------------------------------- schema
    def test_wastage_is_mandatory_and_reason_required_when_positive(self):
        data = self.processing().model_dump()
        data.pop("wastage_quantity")
        with self.assertRaises(ValidationError):
            ProductionDraftCreate(**data)
        with self.assertRaises(ValidationError):
            self.processing(reason="  ")
        zero = self.processing(wastage="0", reason="")
        self.assertIsNone(zero.wastage_reason)
        with self.assertRaises(ValidationError):
            ProductionDraftCreate(**{**self.processing().model_dump(), "source_production_id": 1})
        with self.assertRaises(ValidationError):
            ProductionReverse(reason="  x ")

    # ------------------------------------------------------------ draft lifecycle
    def test_draft_does_not_move_stock_and_post_is_atomic_and_idempotent(self):
        draft = self.service.create_draft(self.processing(), self.user, "draft-1")
        self.assertEqual("DRAFT", draft["status"])
        self.assertEqual("PROCESSING", draft["kind"])
        self.assertTrue(draft["reference_no"].startswith("PR-"))
        self.assertEqual(0, self.movements(draft["id"]))
        self.assertEqual(Decimal("100"), self.balance(1))

        replay = self.service.create_draft(self.processing(), self.user, "draft-1")
        self.assertEqual(draft["id"], replay["id"])
        with self.assertRaises(HTTPException) as mismatch:
            self.service.create_draft(self.processing(output="21"), self.user, "draft-1")
        self.assertEqual(409, mismatch.exception.status_code)

        posted = self.service.post(draft["id"], self.user)
        self.assertEqual("POSTED", posted["status"])
        self.assertIsNotNone(posted["posted_at"])
        self.assertEqual(2, self.movements(draft["id"]))
        self.assertEqual(Decimal("75"), self.balance(1))
        self.assertEqual(Decimal("20"), self.balance(6))

        again = self.service.post(draft["id"], self.user)
        self.assertEqual("POSTED", again["status"])
        self.assertEqual(2, self.movements(draft["id"]))

        detail = self.service.get(draft["id"], self.user)
        self.assertEqual(2, len(detail["movements"]))
        self.assertEqual([], detail["linked_packing"])

    def test_draft_edit_replaces_inputs_and_posted_records_are_immutable(self):
        draft = self.service.create_draft(self.processing(), self.user, "edit-1")
        edited = self.service.update_draft(draft["id"], self.processing(raw="30", wastage="10"), self.user)
        self.assertEqual(Decimal("30"), Decimal(edited["inputs"][0]["quantity"]))
        self.assertEqual(Decimal("10"), Decimal(edited["wastage_quantity"]))
        self.assertEqual(1, len(edited["inputs"]))

        with self.assertRaises(HTTPException) as kind_change:
            self.service.update_draft(draft["id"], self.packing(), self.user)
        self.assertEqual(400, kind_change.exception.status_code)

        self.service.post(draft["id"], self.user)
        with self.assertRaises(HTTPException) as locked:
            self.service.update_draft(draft["id"], self.processing(), self.user)
        self.assertEqual(409, locked.exception.status_code)
        with self.assertRaises(HTTPException) as cancel_posted:
            self.service.cancel(draft["id"], self.user)
        self.assertEqual(409, cancel_posted.exception.status_code)

    def test_cancelled_draft_never_affects_stock_and_cannot_be_posted(self):
        draft = self.service.create_draft(self.processing(), self.user, "cancel-1")
        cancelled = self.service.cancel(draft["id"], self.user)
        self.assertEqual("CANCELLED", cancelled["status"])
        self.assertIsNotNone(cancelled["cancelled_at"])
        self.assertEqual("CANCELLED", self.service.cancel(draft["id"], self.user)["status"])
        with self.assertRaises(HTTPException) as post_cancelled:
            self.service.post(draft["id"], self.user)
        self.assertEqual(409, post_cancelled.exception.status_code)
        self.assertEqual(0, self.movements(draft["id"]))
        self.assertEqual(Decimal("100"), self.balance(1))

    def test_post_revalidates_stock_and_rolls_back_on_shortage(self):
        draft = self.service.create_draft(self.processing(raw="150", output="140", wastage="10"), self.user, "short-1")
        with self.assertRaises(HTTPException) as short:
            self.service.post(draft["id"], self.user)
        self.assertEqual(400, short.exception.status_code)
        record = self.db.get(ProductionRecord, draft["id"])
        self.db.refresh(record)
        self.assertEqual("DRAFT", record.status)
        self.assertEqual(0, self.movements(draft["id"]))
        self.assertEqual(Decimal("100"), self.balance(1))

    def test_post_revalidates_items_deactivated_after_drafting(self):
        draft = self.service.create_draft(self.processing(), self.user, "inactive-1")
        self.db.get(CropMaster, 1).is_active = False
        self.db.commit()
        with self.assertRaises(HTTPException) as inactive:
            self.service.post(draft["id"], self.user)
        self.assertEqual(400, inactive.exception.status_code)
        self.assertEqual(0, self.movements(draft["id"]))

    # ------------------------------------------------------------------ reversal
    def test_reversal_keeps_originals_restores_stock_and_cannot_repeat(self):
        draft = self.service.create_draft(self.processing(), self.user, "rev-1")
        self.service.post(draft["id"], self.user)
        reversed_ = self.service.reverse(draft["id"], ProductionReverse(reason="Wrong batch"), self.user)
        self.assertEqual("REVERSED", reversed_["status"])
        self.assertEqual("Wrong batch", reversed_["reversal_reason"])
        self.assertIsNotNone(reversed_["reversed_at"])
        rows = self.db.query(InventoryLedger).filter_by(reference_type="PRODUCTION", reference_id=draft["id"]).all()
        self.assertEqual(4, len(rows))
        self.assertEqual(2, sum(1 for row in rows if row.reverses_id is not None))
        self.assertEqual(Decimal("100"), self.balance(1))
        self.assertEqual(Decimal("0"), self.balance(6))
        with self.assertRaises(HTTPException) as twice:
            self.service.reverse(draft["id"], ProductionReverse(reason="Again"), self.user)
        self.assertEqual(409, twice.exception.status_code)
        self.assertEqual(4, self.movements(draft["id"]))

    def test_reversal_blocked_when_output_already_consumed(self):
        draft = self.service.create_draft(self.processing(), self.user, "consumed-1")
        self.service.post(draft["id"], self.user)
        InventoryPostingService(self.db).post_events([
            StockEvent(1, 6, "OUT", Decimal("15"), "MANUAL", None, "consume-bulk", "Consumed elsewhere"),
        ])
        self.db.commit()
        with self.assertRaises(HTTPException) as consumed:
            self.service.reverse(draft["id"], ProductionReverse(reason="Too late"), self.user)
        self.assertEqual(409, consumed.exception.status_code)
        self.assertEqual("POSTED", self.db.get(ProductionRecord, draft["id"]).status)
        self.assertEqual(2, self.movements(draft["id"]))

    def test_drafts_cannot_be_reversed(self):
        draft = self.service.create_draft(self.processing(), self.user, "draft-rev")
        with self.assertRaises(HTTPException) as error:
            self.service.reverse(draft["id"], ProductionReverse(reason="Not posted"), self.user)
        self.assertEqual(409, error.exception.status_code)

    # ------------------------------------------------------------------- packing
    def test_packing_links_to_processing_and_blocks_source_reversal(self):
        processed = self.service.create_draft(self.processing(), self.user, "src-1")
        self.service.post(processed["id"], self.user)
        pack = self.service.create_draft(self.packing(source=processed["id"]), self.user, "pack-1")
        self.assertEqual("PACKING", pack["kind"])
        self.assertTrue(pack["reference_no"].startswith("PK-"))
        self.assertEqual(processed["reference_no"], pack["source_reference_no"])
        from app.models.production import ProductionInput
        stored = {row.item_id: row.input_type for row in
                  self.db.query(ProductionInput).filter_by(production_id=pack["id"])}
        self.assertEqual({6: "BULK_PRODUCT", 2: "PACKAGING_MATERIAL"}, stored)
        self.service.post(pack["id"], self.user)
        self.assertEqual(Decimal("10"), self.balance(6))
        self.assertEqual(Decimal("10"), self.balance(7))
        self.assertEqual(Decimal("90"), self.balance(2))

        source_detail = self.service.get(processed["id"], self.user)
        self.assertEqual([pack["id"]], [link["id"] for link in source_detail["linked_packing"]])

        with self.assertRaises(HTTPException) as blocked:
            self.service.reverse(processed["id"], ProductionReverse(reason="Undo"), self.user)
        self.assertEqual(409, blocked.exception.status_code)
        self.service.reverse(pack["id"], ProductionReverse(reason="Undo pack"), self.user)
        self.service.reverse(processed["id"], ProductionReverse(reason="Undo"), self.user)
        self.assertEqual(Decimal("0"), self.balance(6))
        self.assertEqual(Decimal("0"), self.balance(7))

    def test_packing_supports_purchased_bulk_without_source(self):
        InventoryPostingService(self.db).post_events([
            StockEvent(1, 8, "IN", Decimal("50"), "MANUAL", None, "oil-stock", "Bought oil"),
        ])
        self.db.commit()
        pack = self.service.create_draft(
            self.packing(bulk_id=8, finished_id=9, bulk="12", pouches="12", output="12", bulk_unit=BaseUnit.L),
            self.user, "pack-oil")
        posted = self.service.post(pack["id"], self.user)
        self.assertEqual("POSTED", posted["status"])
        self.assertIsNone(posted["source_production_id"])
        self.assertEqual(Decimal("38"), self.balance(8))
        self.assertEqual(Decimal("12"), self.balance(9))

    def test_packing_validation_rules(self):
        processed = self.service.create_draft(self.processing(), self.user, "val-src")
        with self.assertRaises(HTTPException) as unposted_source:
            self.service.create_draft(self.packing(source=processed["id"]), self.user, "val-1")
        self.assertEqual(400, unposted_source.exception.status_code)
        with self.assertRaises(HTTPException) as raw_bulk:
            self.service.create_draft(self.packing(bulk_id=1), self.user, "val-2")
        self.assertEqual(400, raw_bulk.exception.status_code)
        with self.assertRaises(HTTPException) as self_input:
            self.service.create_draft(self.packing(bulk_id=6, finished_id=6, bulk_unit=BaseUnit.KG), self.user, "val-3")
        self.assertEqual(400, self_input.exception.status_code)
        only_packaging = ProductionDraftCreate(
            kind="PACKING", production_date=date(2026, 11, 2), finished_item_id=7,
            output_quantity=Decimal("1"), output_unit=BaseUnit.PCS,
            inputs=[{"item_id": 2, "quantity": Decimal("1"), "unit": BaseUnit.PCS}],
            wastage_quantity=Decimal("0"), wastage_unit=BaseUnit.PCS,
        )
        with self.assertRaises(HTTPException) as no_bulk:
            self.service.create_draft(only_packaging, self.user, "val-4")
        self.assertEqual(400, no_bulk.exception.status_code)
        self.assertEqual(1, self.db.query(ProductionRecord).count())

    # ------------------------------------------------------ permissions & tenancy
    def test_roles_and_tenant_scope(self):
        draft = self.service.create_draft(self.processing(), self.user, "scope-1")
        for action in (
            lambda: self.service.create_draft(self.processing(), self.viewer, "viewer-1"),
            lambda: self.service.post(draft["id"], self.viewer),
            lambda: self.service.cancel(draft["id"], self.viewer),
        ):
            with self.assertRaises(HTTPException) as denied:
                action()
            self.assertEqual(403, denied.exception.status_code)
        self.assertEqual(draft["id"], self.service.get(draft["id"], self.viewer)["id"])
        for action in (
            lambda: self.service.get(draft["id"], self.other),
            lambda: self.service.post(draft["id"], self.other),
            lambda: self.service.cancel(draft["id"], self.other),
            lambda: self.service.update_draft(draft["id"], self.processing(), self.other),
        ):
            with self.assertRaises(HTTPException) as hidden:
                action()
            self.assertEqual(404, hidden.exception.status_code)
        self.assertEqual(0, self.service.paginated(self.other, 1, 25, None, None, None, None, None)["total"])

    def test_paginated_filters(self):
        processed = self.service.create_draft(self.processing(), self.user, "page-1")
        self.service.post(processed["id"], self.user)
        self.service.create_draft(self.packing(source=processed["id"]), self.user, "page-2")
        self.service.create_draft(self.processing(), self.user, "page-3")
        everything = self.service.paginated(self.user, 1, 2, None, None, None, None, None)
        self.assertEqual(3, everything["total"])
        self.assertEqual(2, len(everything["items"]))
        self.assertEqual(1, self.service.paginated(self.user, 1, 25, "PACKING", None, None, None, None)["total"])
        self.assertEqual(2, self.service.paginated(self.user, 1, 25, None, "DRAFT", None, None, None)["total"])
        self.assertEqual(1, self.service.paginated(self.user, 1, 25, None, None, date(2026, 11, 2), None, None)["total"])
        self.assertEqual(1, self.service.paginated(self.user, 1, 25, None, None, None, None, "1kg")["total"])
        self.assertEqual(1, self.service.paginated(
            self.user, 1, 25, None, None, None, None, processed["reference_no"])["total"])

    # ----------------------------------------------------------------------- API
    def test_identical_drafts_with_separate_keys_are_separate_records(self):
        first = self.service.create_draft(self.processing(), self.user, "attempt-a")
        second = self.service.create_draft(self.processing(), self.user, "attempt-b")
        self.assertNotEqual(first["id"], second["id"])
        retry = self.service.create_draft(self.processing(), self.user, "attempt-a")
        self.assertEqual(first["id"], retry["id"])
        self.assertEqual(2, self.db.query(ProductionRecord).filter_by(organization_id=1).count())
        # Save succeeded, post failed (insufficient stock), then the same draft is fixed and posted.
        self.service.update_draft(first["id"], self.processing(raw="500", output="490", wastage="10"), self.user)
        with self.assertRaises(HTTPException) as failed_post:
            self.service.post(first["id"], self.user)
        self.assertEqual(400, failed_post.exception.status_code)
        self.assertEqual("DRAFT", self.service.get(first["id"], self.user)["status"])
        self.assertEqual(0, self.movements(first["id"]))
        self.service.update_draft(first["id"], self.processing(), self.user)
        self.assertEqual("POSTED", self.service.post(first["id"], self.user)["status"])
        self.assertEqual(2, self.db.query(ProductionRecord).filter_by(organization_id=1).count())

    def test_api_lifecycle_contract(self):
        from app.main import app

        def use_db():
            yield self.db

        app.dependency_overrides[get_db] = use_db
        app.dependency_overrides[get_current_user] = lambda: self.user
        client = TestClient(app)
        body = {
            "kind": "PROCESSING", "production_date": "2026-11-05", "finished_item_id": 6,
            "output_quantity": "10", "output_unit": "KG",
            "inputs": [{"item_id": 1, "quantity": "12", "unit": "KG"}],
            "wastage_quantity": "2", "wastage_unit": "KG", "wastage_reason": "Dust",
        }
        self.assertEqual(400, client.post("/production/drafts", json=body).status_code)
        missing_reason = client.post("/production/drafts", headers={"Idempotency-Key": "api-x"},
                                     json={**body, "wastage_reason": ""})
        self.assertEqual(422, missing_reason.status_code)
        created = client.post("/production/drafts", headers={"Idempotency-Key": "api-1"}, json=body)
        self.assertEqual(201, created.status_code, created.text)
        production_id = created.json()["id"]
        updated = client.put(f"/production/{production_id}", json={**body, "output_quantity": "9",
                                                                   "wastage_quantity": "3"})
        self.assertEqual(200, updated.status_code, updated.text)
        page = client.get("/production/paginated", params={"status": "DRAFT", "kind": "PROCESSING"})
        self.assertEqual(200, page.status_code, page.text)
        self.assertEqual(1, page.json()["total"])
        self.assertEqual(422, client.get("/production/paginated", params={"status": "BOGUS"}).status_code)
        self.assertEqual(422, client.get("/production/paginated", params={"page_size": 101}).status_code)
        posted = client.post(f"/production/{production_id}/post")
        self.assertEqual(200, posted.status_code, posted.text)
        self.assertEqual(409, client.put(f"/production/{production_id}", json=body).status_code)
        self.assertEqual(409, client.post(f"/production/{production_id}/cancel").status_code)
        self.assertEqual(422, client.post(f"/production/{production_id}/reverse", json={"reason": ""}).status_code)
        reversed_ = client.post(f"/production/{production_id}/reverse", json={"reason": "Entered twice"})
        self.assertEqual(200, reversed_.status_code, reversed_.text)
        self.assertEqual("REVERSED", reversed_.json()["status"])
        detail = client.get(f"/production/{production_id}").json()
        self.assertEqual(4, len(detail["movements"]))
        self.assertEqual(404, client.get("/production/999999").status_code)

        app.dependency_overrides[get_current_user] = lambda: self.viewer
        self.assertEqual(403, client.post("/production/drafts", headers={"Idempotency-Key": "api-2"},
                                          json=body).status_code)
        self.assertEqual(200, client.get("/production/paginated").status_code)


if __name__ == "__main__":
    unittest.main()
