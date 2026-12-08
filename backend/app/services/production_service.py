from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.domain.item_catalogue import BaseUnit, ItemType
from app.models.crop_master import CropMaster
from app.models.inventory import InventoryBalance, InventoryLedger
from app.models.production import ProductionInput, ProductionRecord
from app.repositories.item_repository import ItemRepository
from app.schemas.production import (
    ProductionCreate,
    ProductionDraftCreate,
    ProductionKind,
    ProductionReverse,
)
from app.services.inventory_service import InventoryService
from app.services.inventory_posting_service import InventoryPostingService, StockEvent
from app.services.request_idempotency_service import RequestIdempotencyService


WRITE_ROLES = ("FPO Admin", "Manager")
READ_ROLES = ("FPO Admin", "Manager", "Accountant", "Viewer")

RAW_MATERIAL_TYPES = (ItemType.RAW_MATERIAL.value, ItemType.AGRICULTURAL_COMMODITY.value)
BULK_PRODUCT_TYPES = (ItemType.FINISHED_GOOD.value, ItemType.PURCHASED_PRODUCT.value)


@dataclass
class _Line:
    item_id: int
    quantity: Decimal
    unit: BaseUnit


@dataclass
class _Validated:
    finished: CropMaster
    output_base: Decimal
    wastage_base: Decimal
    # (line, item, base_quantity, input_type)
    inputs: list


class ProductionService:
    def __init__(self, db: Session):
        self.db = db
        self.items = ItemRepository(db)
        self.posting = InventoryPostingService(db)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _organization_id(user) -> int:
        if user.organization_id is None or user.role.name == "Super Admin":
            raise HTTPException(403, "Production requires an explicit organization context")
        return user.organization_id

    @staticmethod
    def _require(user, roles, action: str):
        if user.role.name not in roles:
            raise HTTPException(403, f"Not authorized to {action}")

    @staticmethod
    def _clean_key(idempotency_key: str | None) -> str:
        if idempotency_key is None or not idempotency_key.strip() or len(idempotency_key) > 128:
            raise HTTPException(400, "Idempotency-Key header is required (1 to 128 characters)")
        return idempotency_key.strip()

    def _advisory_lock(self, organization_id: int, operation: str, key: str):
        if self.db.get_bind().dialect.name == "postgresql":
            self.db.execute(
                text("SELECT pg_advisory_xact_lock(:namespace, hashtext(:request_key))"),
                {"namespace": 360363, "request_key": f"{organization_id}:{operation}:{key}"},
            )

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _convert(quantity: Decimal, unit: BaseUnit, item: CropMaster) -> Decimal:
        return InventoryService._to_base(Decimal(quantity), unit, BaseUnit(item.base_unit))

    def _item(self, item_id: int, organization_id: int, expected_type: ItemType) -> CropMaster:
        item = self.items.get_visible(item_id, organization_id)
        if not item or not item.is_active:
            raise HTTPException(400, "Selected production item is missing, inactive, or outside this organization")
        if item.item_type != expected_type.value:
            raise HTTPException(400, f"Selected item must be a {expected_type.value.replace('_', ' ').lower()}")
        return item

    def _get_record(self, record_id: int, organization_id: int):
        return (
            self.db.query(ProductionRecord)
            .options(
                joinedload(ProductionRecord.finished_item),
                joinedload(ProductionRecord.source),
                joinedload(ProductionRecord.inputs).joinedload(ProductionInput.item),
            )
            .filter(ProductionRecord.id == record_id, ProductionRecord.organization_id == organization_id)
            .first()
        )

    def _lock_record(self, record_id: int, organization_id: int) -> ProductionRecord:
        record = (
            self.db.query(ProductionRecord)
            .filter(ProductionRecord.id == record_id, ProductionRecord.organization_id == organization_id)
            .with_for_update()
            .populate_existing()
            .first()
        )
        if record is None:
            raise HTTPException(404, "Production record not found")
        return record

    def _wastage_base(self, quantity: Decimal, unit: BaseUnit, item: CropMaster) -> Decimal:
        if quantity == 0:
            # Even a zero wastage quantity must use a unit compatible with the
            # measured item's dimension.
            self._convert(Decimal("1"), unit, item)
            return Decimal("0.000000")
        return self._convert(quantity, unit, item)

    def _validate(
        self,
        kind: ProductionKind,
        organization_id: int,
        finished_item_id: int,
        output_quantity: Decimal,
        output_unit: BaseUnit,
        wastage_quantity: Decimal,
        wastage_unit: BaseUnit,
        inputs: list,
        source_production_id: int | None = None,
    ) -> _Validated:
        if len({line.item_id for line in inputs}) != len(inputs):
            raise HTTPException(400, "Use one input row per catalogue item")

        finished = self._item(finished_item_id, organization_id, ItemType.FINISHED_GOOD)
        output_base = self._convert(output_quantity, output_unit, finished)

        checked = []
        for line in inputs:
            item = self.items.get_visible(line.item_id, organization_id)
            if not item or not item.is_active:
                raise HTTPException(
                    400, "Selected production input is missing, inactive, or outside this organization"
                )
            if kind == ProductionKind.PROCESSING:
                if item.item_type in RAW_MATERIAL_TYPES:
                    input_type = ItemType.RAW_MATERIAL.value
                elif item.item_type == ItemType.PACKAGING_MATERIAL.value:
                    input_type = ItemType.PACKAGING_MATERIAL.value
                else:
                    raise HTTPException(400, "Production inputs must be raw or packaging materials")
            else:
                if item.id == finished.id:
                    raise HTTPException(400, "The packed product cannot also be a packing input")
                if item.item_type in BULK_PRODUCT_TYPES:
                    input_type = "BULK_PRODUCT"
                elif item.item_type == ItemType.PACKAGING_MATERIAL.value:
                    input_type = ItemType.PACKAGING_MATERIAL.value
                else:
                    raise HTTPException(
                        400, "Packing inputs must be one bulk product and packaging materials"
                    )
            base_quantity = self._convert(line.quantity, line.unit, item)
            checked.append((line, item, base_quantity, input_type))

        if kind == ProductionKind.PROCESSING:
            if not any(input_type == ItemType.RAW_MATERIAL.value for *_, input_type in checked):
                raise HTTPException(400, "At least one raw material input is required")
            wastage_item = finished
        else:
            bulk = [item for _, item, _, input_type in checked if input_type == "BULK_PRODUCT"]
            if len(bulk) != 1:
                raise HTTPException(400, "Packing requires exactly one bulk product input")
            bulk_item = bulk[0]
            # Packing wastage is loss of the bulk product being packed.
            wastage_item = bulk_item
            if source_production_id is not None:
                # FOR SHARE serializes with reverse(), which holds FOR UPDATE on
                # the source: a packing record cannot be posted against a
                # processing record that is being reversed concurrently.
                source = self.db.query(ProductionRecord).filter(
                    ProductionRecord.id == source_production_id,
                    ProductionRecord.organization_id == organization_id,
                ).with_for_update(read=True).populate_existing().first()
                if (
                    source is None
                    or source.kind != ProductionKind.PROCESSING.value
                    or source.status != "POSTED"
                ):
                    raise HTTPException(400, "Source must be a posted processing record of this organization")
                if source.finished_item_id != bulk_item.id:
                    raise HTTPException(400, "Source processing output does not match the bulk product input")

        wastage_base = self._wastage_base(wastage_quantity, wastage_unit, wastage_item)
        return _Validated(finished, output_base, wastage_base, checked)

    def _validate_payload(self, payload: ProductionDraftCreate, organization_id: int) -> _Validated:
        return self._validate(
            payload.kind,
            organization_id,
            payload.finished_item_id,
            payload.output_quantity,
            payload.output_unit,
            payload.wastage_quantity,
            payload.wastage_unit,
            list(payload.inputs),
            payload.source_production_id,
        )

    def _add_input_rows(self, record: ProductionRecord, organization_id: int, checked: list):
        rows = []
        for line, item, base_quantity, input_type in checked:
            row = ProductionInput(
                production_id=record.id,
                organization_id=organization_id,
                item_id=item.id,
                input_type=input_type,
                quantity=line.quantity,
                unit=line.unit.value,
                base_quantity=base_quantity,
            )
            self.db.add(row)
            rows.append((row, item))
        self.db.flush()
        return rows

    def _post_movements(self, record: ProductionRecord, organization_id: int, rows, finished, output_base):
        label = "Packing" if record.kind == ProductionKind.PACKING.value else "Production"
        events = [
            StockEvent(
                organization_id=organization_id,
                item_id=item.id,
                transaction_type="OUT",
                quantity=Decimal(row.base_quantity),
                reference_type="PRODUCTION",
                reference_id=record.id,
                idempotency_key=f"PRODUCTION:{record.id}:INPUT:{row.id}",
                remarks=f"{label} {record.reference_no} input",
                expected_base_unit=item.base_unit,
            )
            for row, item in rows
        ]
        events.append(StockEvent(
            organization_id=organization_id,
            item_id=finished.id,
            transaction_type="IN",
            quantity=output_base,
            reference_type="PRODUCTION",
            reference_id=record.id,
            idempotency_key=f"PRODUCTION:{record.id}:OUTPUT",
            remarks=f"{label} {record.reference_no} output",
            expected_base_unit=finished.base_unit,
        ))
        self.posting.post_events(events)

    def _guarded(self, fn):
        try:
            return fn()
        except HTTPException:
            self.db.rollback()
            raise
        except IntegrityError as exc:
            self.db.rollback()
            # Inspect only the driver message: the SQL text always names every column.
            message = str(getattr(exc, "orig", exc))
            if any(token in message for token in (
                "uq_production_org_reference", "uq_production_org_idempotency",
                "production_records.reference_no", "production_records.idempotency_key",
            )):
                raise HTTPException(409, "Production reference or idempotency key already exists") from exc
            if "uq_inventory_single_reversal" in message or "inventory_ledger.reverses_id" in message:
                raise HTTPException(409, "This production movement has already been reversed") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

    # ----------------------------------------------------------------- response

    def _response(self, record: ProductionRecord, detail: bool = False) -> dict:
        grouped = defaultdict(Decimal)
        inputs = []
        for line in record.inputs:
            grouped[line.unit.value if isinstance(line.unit, BaseUnit) else line.unit] += Decimal(line.quantity)
            inputs.append({
                "id": line.id,
                "item_id": line.item_id,
                "item_name": line.item.crop_name,
                "item_type": line.item.item_type,
                "quantity": Decimal(line.quantity),
                "unit": line.unit,
                "base_quantity": Decimal(line.base_quantity),
                "base_unit": line.item.base_unit,
            })
        data = {
            "id": record.id,
            "reference_no": record.reference_no,
            "production_date": record.production_date,
            "finished_item_id": record.finished_item_id,
            "finished_item_name": record.finished_item.crop_name,
            "output_quantity": Decimal(record.output_quantity),
            "output_unit": record.output_unit,
            "output_base_quantity": Decimal(record.output_base_quantity),
            "base_unit": record.finished_item.base_unit,
            "wastage_quantity": Decimal(record.wastage_quantity),
            "wastage_unit": record.wastage_unit,
            "wastage_base_quantity": Decimal(record.wastage_base_quantity),
            "total_input_consumption": [
                {"quantity": quantity, "unit": unit}
                for unit, quantity in sorted(grouped.items())
            ],
            "inputs": inputs,
            "status": record.status,
            "notes": record.notes,
            "created_by": record.created_by,
            "created_at": record.created_at,
            "kind": record.kind or ProductionKind.PROCESSING.value,
            "wastage_reason": record.wastage_reason,
            "source_production_id": record.source_production_id,
            "source_reference_no": record.source.reference_no if record.source is not None else None,
            "posted_at": record.posted_at,
            "posted_by": record.posted_by,
            "cancelled_at": record.cancelled_at,
            "cancelled_by": record.cancelled_by,
            "reversed_at": record.reversed_at,
            "reversed_by": record.reversed_by,
            "reversal_reason": record.reversal_reason,
        }
        if detail:
            linked = (
                self.db.query(ProductionRecord)
                .options(joinedload(ProductionRecord.finished_item))
                .filter(
                    ProductionRecord.organization_id == record.organization_id,
                    ProductionRecord.source_production_id == record.id,
                )
                .order_by(ProductionRecord.production_date.desc(), ProductionRecord.id.desc())
                .all()
            )
            data["linked_packing"] = [
                {
                    "id": row.id,
                    "reference_no": row.reference_no,
                    "status": row.status,
                    "production_date": row.production_date,
                    "output_quantity": Decimal(row.output_quantity),
                    "output_unit": row.output_unit,
                    "finished_item_name": row.finished_item.crop_name,
                }
                for row in linked
            ]
            movements = (
                self.db.query(InventoryLedger, CropMaster)
                .join(CropMaster, CropMaster.id == InventoryLedger.item_id)
                .filter(
                    InventoryLedger.organization_id == record.organization_id,
                    InventoryLedger.reference_type == "PRODUCTION",
                    InventoryLedger.reference_id == record.id,
                )
                .order_by(InventoryLedger.id)
                .all()
            )
            data["movements"] = [
                {
                    "id": entry.id,
                    "item_id": entry.item_id,
                    "item_name": item.crop_name,
                    "transaction_type": entry.transaction_type,
                    "quantity": Decimal(entry.quantity),
                    "idempotency_key": entry.idempotency_key,
                    "reverses_id": entry.reverses_id,
                    "created_at": entry.created_at,
                }
                for entry, item in movements
            ]
        return data

    # ------------------------------------------------------- legacy direct post

    def create(self, payload: ProductionCreate, user, idempotency_key: str | None):
        """Deprecated direct-post processing entry point.

        Routed through the draft lifecycle: the record is created as a DRAFT
        processing record and posted by the same code path as
        ``POST /production/{id}/post``, inside one transaction. It therefore
        enforces every lifecycle rule (wastage reason, revalidation, posted
        metadata) instead of bypassing them.
        """
        self._require(user, WRITE_ROLES, "post production")
        organization_id = self._organization_id(user)
        key = self._clean_key(idempotency_key)
        payload_hash = RequestIdempotencyService.payload_hash(payload, organization_id)
        try:
            draft = ProductionDraftCreate(
                kind=ProductionKind.PROCESSING,
                **payload.model_dump(),
            )
        except ValidationError as exc:
            raise HTTPException(422, "; ".join(err["msg"] for err in exc.errors())) from exc

        def run():
            self._advisory_lock(organization_id, "PRODUCTION_CREATE", key)
            existing = self.db.query(ProductionRecord).filter_by(
                organization_id=organization_id, idempotency_key=key
            ).with_for_update().first()
            if existing:
                if existing.payload_hash != payload_hash:
                    raise HTTPException(409, "Idempotency-Key was already used for a different production payload")
                return self._response(self._get_record(existing.id, organization_id))

            record = self._new_draft(draft, organization_id, key, payload_hash, user)
            self._post_locked(record, organization_id, user)
            self.db.commit()
            return self._response(self._get_record(record.id, organization_id))

        return self._guarded(run)

    # ---------------------------------------------------------- draft lifecycle

    def _new_draft(self, payload: ProductionDraftCreate, organization_id: int, key: str, payload_hash: str, user):
        checked = self._validate_payload(payload, organization_id)
        prefix = "PK" if payload.kind == ProductionKind.PACKING else "PR"
        record = ProductionRecord(
            organization_id=organization_id,
            reference_no=f"{prefix}-{date.today():%Y%m%d}-{uuid4().hex[:8].upper()}",
            idempotency_key=key,
            payload_hash=payload_hash,
            production_date=payload.production_date,
            finished_item_id=checked.finished.id,
            output_quantity=payload.output_quantity,
            output_unit=payload.output_unit.value,
            output_base_quantity=checked.output_base,
            wastage_quantity=payload.wastage_quantity,
            wastage_unit=payload.wastage_unit.value,
            wastage_base_quantity=checked.wastage_base,
            wastage_reason=payload.wastage_reason,
            source_production_id=payload.source_production_id,
            status="DRAFT",
            kind=payload.kind.value,
            notes=payload.notes.strip() if payload.notes else None,
            created_by=getattr(user, "id", None),
        )
        self.db.add(record)
        self.db.flush()
        self._add_input_rows(record, organization_id, checked.inputs)
        return record

    def create_draft(self, payload: ProductionDraftCreate, user, idempotency_key: str | None):
        self._require(user, WRITE_ROLES, "record production")
        organization_id = self._organization_id(user)
        key = self._clean_key(idempotency_key)
        payload_hash = RequestIdempotencyService.payload_hash(payload, organization_id)

        def run():
            self._advisory_lock(organization_id, "PRODUCTION_DRAFT", key)
            existing = self.db.query(ProductionRecord).filter_by(
                organization_id=organization_id, idempotency_key=key
            ).with_for_update().first()
            if existing:
                if existing.payload_hash != payload_hash:
                    raise HTTPException(409, "Idempotency-Key was already used for a different production payload")
                return self._response(self._get_record(existing.id, organization_id), detail=True)

            record = self._new_draft(payload, organization_id, key, payload_hash, user)
            self.db.commit()
            return self._response(self._get_record(record.id, organization_id), detail=True)

        return self._guarded(run)

    def update_draft(self, record_id: int, payload: ProductionDraftCreate, user):
        self._require(user, WRITE_ROLES, "edit production")
        organization_id = self._organization_id(user)

        def run():
            record = self._lock_record(record_id, organization_id)
            if record.status != "DRAFT":
                raise HTTPException(409, f"Only draft records can be edited; this record is {record.status}")
            if record.kind != payload.kind.value:
                raise HTTPException(400, "The record kind cannot be changed")
            checked = self._validate_payload(payload, organization_id)
            record.production_date = payload.production_date
            record.finished_item_id = checked.finished.id
            record.output_quantity = payload.output_quantity
            record.output_unit = payload.output_unit.value
            record.output_base_quantity = checked.output_base
            record.wastage_quantity = payload.wastage_quantity
            record.wastage_unit = payload.wastage_unit.value
            record.wastage_base_quantity = checked.wastage_base
            record.wastage_reason = payload.wastage_reason
            record.source_production_id = payload.source_production_id
            record.notes = payload.notes.strip() if payload.notes else None
            # Draft input rows carry no stock movements, so they can be replaced.
            self.db.query(ProductionInput).filter(
                ProductionInput.production_id == record.id
            ).delete(synchronize_session=False)
            self.db.flush()
            self._add_input_rows(record, organization_id, checked.inputs)
            self.db.commit()
            self.db.expire_all()
            return self._response(self._get_record(record.id, organization_id), detail=True)

        return self._guarded(run)

    def _post_locked(self, record: ProductionRecord, organization_id: int, user):
        """Post a DRAFT record that the caller holds locked; the caller commits."""
        rows = (
            self.db.query(ProductionInput)
            .filter(ProductionInput.production_id == record.id)
            .order_by(ProductionInput.id)
            .all()
        )
        lines = [_Line(row.item_id, Decimal(row.quantity), BaseUnit(row.unit)) for row in rows]
        checked = self._validate(
            ProductionKind(record.kind),
            organization_id,
            record.finished_item_id,
            Decimal(record.output_quantity),
            BaseUnit(record.output_unit),
            Decimal(record.wastage_quantity),
            BaseUnit(record.wastage_unit),
            lines,
            record.source_production_id,
        )
        # Base quantities are recomputed under the record lock so posting
        # always uses the item's current base unit.
        posted_rows = []
        for row, (_, item, base_quantity, input_type) in zip(rows, checked.inputs):
            row.base_quantity = base_quantity
            row.input_type = input_type
            posted_rows.append((row, item))
        record.output_base_quantity = checked.output_base
        record.wastage_base_quantity = checked.wastage_base
        self.db.flush()
        self._post_movements(record, organization_id, posted_rows, checked.finished, checked.output_base)
        record.status = "POSTED"
        record.posted_at = self._now()
        record.posted_by = getattr(user, "id", None)

    def post(self, record_id: int, user):
        self._require(user, WRITE_ROLES, "post production")
        organization_id = self._organization_id(user)

        def run():
            record = self._lock_record(record_id, organization_id)
            if record.status == "POSTED":
                return self._response(self._get_record(record.id, organization_id), detail=True)
            if record.status != "DRAFT":
                raise HTTPException(409, f"A {record.status.lower()} record cannot be posted")
            self._post_locked(record, organization_id, user)
            self.db.commit()
            return self._response(self._get_record(record.id, organization_id), detail=True)

        return self._guarded(run)

    def cancel(self, record_id: int, user):
        self._require(user, WRITE_ROLES, "cancel production")
        organization_id = self._organization_id(user)

        def run():
            record = self._lock_record(record_id, organization_id)
            if record.status == "CANCELLED":
                return self._response(self._get_record(record.id, organization_id), detail=True)
            if record.status != "DRAFT":
                raise HTTPException(
                    409, "Only draft records can be cancelled; reverse a posted record instead"
                )
            record.status = "CANCELLED"
            record.cancelled_at = self._now()
            record.cancelled_by = getattr(user, "id", None)
            self.db.commit()
            return self._response(self._get_record(record.id, organization_id), detail=True)

        return self._guarded(run)

    def reverse(self, record_id: int, payload: ProductionReverse, user):
        self._require(user, WRITE_ROLES, "reverse production")
        organization_id = self._organization_id(user)

        def run():
            record = self._lock_record(record_id, organization_id)
            if record.status == "REVERSED":
                raise HTTPException(409, "This production record has already been reversed")
            if record.status != "POSTED":
                raise HTTPException(409, f"A {record.status.lower()} record cannot be reversed")
            linked = self.db.query(ProductionRecord.reference_no).filter(
                ProductionRecord.organization_id == organization_id,
                ProductionRecord.source_production_id == record.id,
                ProductionRecord.status == "POSTED",
            ).all()
            if linked:
                refs = ", ".join(ref for (ref,) in linked)
                raise HTTPException(409, f"Reverse the linked packing records first: {refs}")

            originals = (
                self.db.query(InventoryLedger)
                .filter(
                    InventoryLedger.organization_id == organization_id,
                    InventoryLedger.reference_type == "PRODUCTION",
                    InventoryLedger.reference_id == record.id,
                    InventoryLedger.reverses_id.is_(None),
                )
                .order_by(InventoryLedger.id)
                .all()
            )
            if not originals:
                raise HTTPException(
                    409, "No stock movements exist for this production record; reconciliation is required"
                )
            already = {
                reverses_id
                for (reverses_id,) in self.db.query(InventoryLedger.reverses_id).filter(
                    InventoryLedger.reverses_id.in_([row.id for row in originals])
                )
            }
            events = [
                StockEvent(
                    organization_id=organization_id,
                    item_id=row.item_id,
                    transaction_type="OUT" if row.transaction_type == "IN" else "IN",
                    quantity=Decimal(row.quantity),
                    reference_type="PRODUCTION",
                    reference_id=record.id,
                    idempotency_key=f"PRODUCTION:{record.id}:REVERSAL:{row.id}",
                    remarks=f"Reversal of {record.reference_no} movement {row.id}",
                    reverses_id=row.id,
                    source_revision=row.source_revision or 1,
                )
                for row in originals
                if row.id not in already
            ]
            if events:
                try:
                    self.posting.post_events(events)
                except HTTPException as exc:
                    if exc.status_code == 400 and str(exc.detail).startswith("Insufficient stock"):
                        raise HTTPException(
                            409,
                            "Cannot reverse: the produced stock has already been consumed or sold",
                        ) from exc
                    raise
            record.status = "REVERSED"
            record.reversed_at = self._now()
            record.reversed_by = getattr(user, "id", None)
            record.reversal_reason = payload.reason
            self.db.commit()
            return self._response(self._get_record(record.id, organization_id), detail=True)

        return self._guarded(run)

    # -------------------------------------------------------------------- reads

    def list(self, user):
        self._require(user, READ_ROLES, "view production")
        organization_id = self._organization_id(user)
        records = (
            self.db.query(ProductionRecord)
            .options(
                joinedload(ProductionRecord.finished_item),
                joinedload(ProductionRecord.source),
                joinedload(ProductionRecord.inputs).joinedload(ProductionInput.item),
            )
            .filter(ProductionRecord.organization_id == organization_id)
            .order_by(ProductionRecord.production_date.desc(), ProductionRecord.id.desc())
            .all()
        )
        return [self._response(record) for record in records]

    def paginated(
        self,
        user,
        page: int = 1,
        page_size: int = 25,
        kind: ProductionKind | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        search: str | None = None,
    ):
        self._require(user, READ_ROLES, "view production")
        organization_id = self._organization_id(user)
        query = (
            self.db.query(ProductionRecord)
            .join(CropMaster, CropMaster.id == ProductionRecord.finished_item_id)
            .filter(ProductionRecord.organization_id == organization_id)
        )
        if kind is not None:
            query = query.filter(ProductionRecord.kind == ProductionKind(kind).value)
        if status:
            query = query.filter(ProductionRecord.status == status)
        if date_from:
            query = query.filter(ProductionRecord.production_date >= date_from)
        if date_to:
            query = query.filter(ProductionRecord.production_date <= date_to)
        term = (search or "").strip()
        if term:
            pattern = f"%{term}%"
            query = query.filter(or_(
                ProductionRecord.reference_no.ilike(pattern),
                CropMaster.crop_name.ilike(pattern),
            ))
        total = query.count()
        records = (
            query.options(
                joinedload(ProductionRecord.finished_item),
                joinedload(ProductionRecord.source),
                selectinload(ProductionRecord.inputs).joinedload(ProductionInput.item),
            )
            .order_by(ProductionRecord.production_date.desc(), ProductionRecord.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return {
            "items": [self._response(record) for record in records],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get(self, record_id: int, user):
        self._require(user, READ_ROLES, "view production")
        record = self._get_record(record_id, self._organization_id(user))
        if not record:
            raise HTTPException(404, "Production record not found")
        return self._response(record, detail=True)
