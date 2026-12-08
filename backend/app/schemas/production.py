from datetime import date, datetime
from enum import Enum
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.item_catalogue import BaseUnit


class ProductionInputCreate(BaseModel):
    item_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=6)
    unit: BaseUnit


class ProductionCreate(BaseModel):
    production_date: date
    finished_item_id: int = Field(gt=0)
    output_quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=6)
    output_unit: BaseUnit
    inputs: list[ProductionInputCreate] = Field(min_length=1, max_length=100)
    wastage_quantity: Decimal = Field(default=Decimal("0"), ge=0, max_digits=20, decimal_places=6)
    wastage_unit: BaseUnit
    # Required when wastage_quantity > 0 (same rule as the draft lifecycle).
    wastage_reason: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = Field(None, max_length=1000)


class ProductionInputResponse(BaseModel):
    id: int
    item_id: int
    item_name: str
    item_type: str
    quantity: Decimal
    unit: BaseUnit
    base_quantity: Decimal
    base_unit: BaseUnit


class ProductionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference_no: str
    production_date: date
    finished_item_id: int
    finished_item_name: str
    output_quantity: Decimal
    output_unit: BaseUnit
    output_base_quantity: Decimal
    base_unit: BaseUnit
    wastage_quantity: Decimal
    wastage_unit: BaseUnit
    wastage_base_quantity: Decimal
    total_input_consumption: list[dict]
    inputs: list[ProductionInputResponse]
    status: str
    notes: Optional[str]
    created_by: Optional[int]
    created_at: datetime


class ProductionListResponse(ProductionResponse):
    pass


# --- Draft lifecycle (Processing & Packing) ---------------------------------

class ProductionKind(str, Enum):
    PROCESSING = "PROCESSING"
    PACKING = "PACKING"


class ProductionDraftCreate(BaseModel):
    kind: ProductionKind
    production_date: date
    finished_item_id: int = Field(gt=0)
    output_quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=6)
    output_unit: BaseUnit
    inputs: list[ProductionInputCreate] = Field(min_length=1, max_length=100)
    # Wastage is mandatory; zero is a valid explicit value.
    wastage_quantity: Decimal = Field(ge=0, max_digits=20, decimal_places=6)
    wastage_unit: BaseUnit
    wastage_reason: Optional[str] = Field(None, max_length=500)
    source_production_id: Optional[int] = Field(None, gt=0)
    notes: Optional[str] = Field(None, max_length=1000)

    @model_validator(mode="after")
    def wastage_reason_when_wastage(self):
        reason = (self.wastage_reason or "").strip()
        if self.wastage_quantity > 0 and not reason:
            raise ValueError("wastage_reason is required when wastage_quantity is greater than 0")
        self.wastage_reason = reason or None
        if self.kind == ProductionKind.PROCESSING and self.source_production_id is not None:
            raise ValueError("source_production_id applies only to packing records")
        return self


class ProductionReverse(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("reason must be at least 3 characters")
        return value


class ProductionLinkResponse(BaseModel):
    id: int
    reference_no: str
    status: str
    production_date: date
    output_quantity: Decimal
    output_unit: BaseUnit
    finished_item_name: str


class ProductionMovementResponse(BaseModel):
    id: int
    item_id: int
    item_name: str
    transaction_type: str
    quantity: Decimal
    idempotency_key: Optional[str] = None
    reverses_id: Optional[int] = None
    created_at: datetime


class ProductionDetailResponse(ProductionResponse):
    kind: str = "PROCESSING"
    wastage_reason: Optional[str] = None
    source_production_id: Optional[int] = None
    source_reference_no: Optional[str] = None
    posted_at: Optional[datetime] = None
    posted_by: Optional[int] = None
    cancelled_at: Optional[datetime] = None
    cancelled_by: Optional[int] = None
    reversed_at: Optional[datetime] = None
    reversed_by: Optional[int] = None
    reversal_reason: Optional[str] = None
    linked_packing: Optional[list[ProductionLinkResponse]] = None
    movements: Optional[list[ProductionMovementResponse]] = None


class PaginatedProduction(BaseModel):
    items: list[ProductionDetailResponse]
    total: int
    page: int
    page_size: int
