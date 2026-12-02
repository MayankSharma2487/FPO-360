from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
class JournalLineIn(BaseModel):
    account_id: int; debit: Decimal = Decimal("0"); credit: Decimal = Decimal("0"); party_type: Literal["FARMER", "CUSTOMER"] | None = None; party_id: int | None = None; line_narration: str | None = None
    @field_validator("debit", "credit")
    @classmethod
    def precision(cls, v):
        if v < 0 or v.as_tuple().exponent < -2 or (v != 0 and v.adjusted() >= 12): raise ValueError("Amounts must fit a positive monetary value with at most 2 decimal places")
        return v
class JournalCreate(BaseModel):
    entry_date: date; financial_year_id: int; narration: str = Field(min_length=1); source_type: Literal["MANUAL", "OPENING"] = "MANUAL"; lines: list[JournalLineIn]
    voucher_type: Literal["MANUAL", "RECEIPT", "PAYMENT", "CONTRA", "OPENING"] = "MANUAL"
    payment_method: str | None = Field(default=None, max_length=30)
    reference_number: str | None = Field(default=None, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    @field_validator("lines")
    @classmethod
    def valid_lines(cls, lines):
        if any((line.debit > 0) == (line.credit > 0) for line in lines):
            raise ValueError("Each line must have exactly one positive debit or credit")
        return lines
class JournalVoid(BaseModel): void_reason: str = Field(min_length=1, max_length=1000)

class JournalReverse(BaseModel):
    reversal_reason: str = Field(min_length=1, max_length=1000)
    reversal_date: date | None = None
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
class JournalLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; line_no: int; account_id: int; debit: Decimal; credit: Decimal; party_type: str | None; party_id: int | None; line_narration: str | None
class JournalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; organization_id: int; journal_no: str; entry_date: date; financial_year_id: int; narration: str; source_type: str; source_id: int | None; status: str; created_at: datetime; voided_by: int | None = None; voided_at: datetime | None = None; void_reason: str | None = None; lines: list[JournalLineOut]
    voucher_type: str = "MANUAL"
    payment_method: str | None = None
    reference_number: str | None = None


class FinanceVoucherCreate(BaseModel):
    voucher_type: Literal["RECEIPT", "PAYMENT", "CONTRA"]
    entry_date: date
    financial_year_id: int
    amount: Decimal = Field(gt=0)
    cash_bank_account_id: int | None = None
    source_account_id: int | None = None
    destination_account_id: int | None = None
    counter_account_id: int | None = None
    party_type: Literal["FARMER", "CUSTOMER"] | None = None
    party_id: int | None = None
    payment_method: str | None = Field(default=None, max_length=30)
    reference_number: str | None = Field(default=None, max_length=100)
    narration: str = Field(min_length=1, max_length=1000)
    idempotency_key: str = Field(min_length=1, max_length=128)

    @field_validator("amount")
    @classmethod
    def amount_precision(cls, value):
        if value.as_tuple().exponent < -2 or value.adjusted() >= 12:
            raise ValueError("Amount must fit a monetary value with at most 2 decimal places")
        return value

    @model_validator(mode="after")
    def party_pair(self):
        if (self.party_id is None) != (self.party_type is None):
            raise ValueError("Party type and party id must both be supplied")
        return self
