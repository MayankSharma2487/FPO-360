from datetime import datetime
from typing import Optional, Literal
from decimal import Decimal
from pydantic import Field, field_validator

from pydantic import BaseModel


class PaymentCreate(BaseModel):
    farmer_id: int
    procurement_id: int
    amount: Decimal
    payment_date: datetime
    payment_method: str
    reference_no: Optional[str] = None
    status: Literal["Pending", "Paid"]
    remarks: Optional[str] = None
    debit_account_id: Optional[int] = None
    cash_bank_account_id: Optional[int] = None
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)

    @field_validator("amount")
    @classmethod
    def valid_amount(cls, value):
        if value <= 0 or value.as_tuple().exponent < -2 or value.adjusted() >= 12:
            raise ValueError("Amount must be positive with at most 2 decimal places")
        return value


class PaymentUpdate(BaseModel):
    amount: Optional[Decimal] = None
    payment_date: Optional[datetime] = None
    payment_method: Optional[str] = None
    reference_no: Optional[str] = None
    status: Optional[Literal["Pending", "Paid"]] = None
    remarks: Optional[str] = None
    debit_account_id: Optional[int] = None
    cash_bank_account_id: Optional[int] = None

    @field_validator("amount")
    @classmethod
    def valid_updated_amount(cls, value):
        if value is not None and (value <= 0 or value.as_tuple().exponent < -2 or value.adjusted() >= 12):
            raise ValueError("Amount must be positive with at most 2 decimal places")
        return value


class PaymentResponse(BaseModel):
    id: int
    payment_no: str
    organization_id: int
    farmer_id: int
    procurement_id: int
    amount: float
    payment_date: datetime
    payment_method: str
    reference_no: Optional[str] = None
    status: str
    remarks: Optional[str] = None
    debit_account_id: Optional[int] = None
    cash_bank_account_id: Optional[int] = None
    journal_entry_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    # Display fields populated by the payment router
    farmer_name: Optional[str] = None
    procurement_no: Optional[str] = None
    crop_name: Optional[str] = None
    procurement_total: Optional[float] = None
    procurement_qty: Optional[float] = None

    class Config:
        from_attributes = True
