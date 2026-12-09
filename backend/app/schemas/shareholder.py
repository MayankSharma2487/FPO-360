from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_certificate(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Share certificate number must be text")
    value = value.strip()
    return value or None


class ShareholderCreate(BaseModel):
    """Registration payload.

    Shareholder number, organization and total capital are always derived on
    the server; any client-supplied values for them are ignored.
    """
    model_config = ConfigDict(extra="ignore")

    farmer_id: int = Field(..., gt=0)
    share_certificate_no: Optional[str] = Field(None, max_length=100)
    share_count: int = Field(..., gt=0)
    share_value: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    joining_date: Optional[date] = None
    is_active: bool = True

    @field_validator("share_certificate_no", mode="before")
    @classmethod
    def _normalize_certificate(cls, value):
        return _clean_certificate(value)


class ShareholderUpdate(BaseModel):
    """Editable fields. The linked Farmer cannot be changed."""
    model_config = ConfigDict(extra="forbid")

    share_certificate_no: Optional[str] = Field(None, max_length=100)
    share_count: Optional[int] = Field(None, gt=0)
    share_value: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=2)
    joining_date: Optional[date] = None
    is_active: Optional[bool] = None

    @field_validator("share_certificate_no", mode="before")
    @classmethod
    def _normalize_certificate(cls, value):
        return _clean_certificate(value)


class ShareholderResponse(BaseModel):
    id: int
    shareholder_no: str
    # Both columns are nullable in the model and in migration 0005; a shareholder
    # without a certificate number or joining date must still serialize.
    share_certificate_no: Optional[str] = None
    share_count: int
    share_value: Decimal
    total_share_capital: Decimal
    joining_date: Optional[date] = None
    is_active: bool

    farmer_id: int
    organization_id: int

    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    farmer_name: Optional[str] = None
    farmer_mobile: Optional[str] = None
    farmer_code: Optional[str] = None
    farmer_is_active: Optional[bool] = None
    village_id: Optional[int] = None
    village_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedShareholders(BaseModel):
    items: list[ShareholderResponse]
    total: int
    page: int
    page_size: int


class ShareholderSummary(BaseModel):
    total_shareholders: int
    active_shareholders: int
    inactive_shareholders: int
    total_shares: int
    total_share_capital: Decimal


class EligibleFarmer(BaseModel):
    id: int
    farmer_code: str
    farmer_name: str
    mobile_number: str
    village_id: Optional[int] = None
    village_name: Optional[str] = None
