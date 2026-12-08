import re
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import AliasPath, BaseModel, ConfigDict, Field, field_validator, model_validator


LandOwnershipType = Literal["OWNED", "LEASED", "BOTH", "NO_LAND"]


def _validate_mobile(value: str | None):
    if value is not None and not re.fullmatch(r"[6-9][0-9]{9}", value.strip()):
        raise ValueError("Mobile number must be 10 digits and begin with 6, 7, 8, or 9")
    return value.strip() if value is not None else None


def _validate_aadhaar(value: str | None):
    if value is not None and value != "" and not re.fullmatch(r"[0-9]{12}", value.strip()):
        raise ValueError("Aadhaar number must contain exactly 12 digits")
    return value.strip() if value is not None else None


class FarmerBase(BaseModel):
    farmer_name: str = Field(..., min_length=2, max_length=150)
    father_husband_name: str | None = Field(None, min_length=2, max_length=150)
    mobile_number: str = Field(..., min_length=10, max_length=15)
    gender: str | None = None
    date_of_birth: datetime | None = None
    aadhaar_number: str | None = None
    photo_url: str | None = None
    shareholder_no: str | None = None
    land_holding_acres: float | None = None
    farmer_category: str | None = None
    is_shareholder: bool | None = None
    village_id: int | None = None
    land_ownership_type: LandOwnershipType | None = None
    owned_land_acres: Decimal | None = Field(None, ge=0)
    leased_land_acres: Decimal | None = Field(None, ge=0)
    total_cultivated_area_acres: Decimal | None = Field(None, ge=0)
    land_area_explanation: str | None = None

class FarmerCreate(FarmerBase):
    farmer_name: str = Field(..., min_length=2, max_length=150)
    father_husband_name: str = Field(..., min_length=2, max_length=150)
    mobile_number: str = Field(..., min_length=10, max_length=10)
    gender: str = Field(..., min_length=1, max_length=20)
    village_id: int
    land_ownership_type: LandOwnershipType
    total_cultivated_area_acres: Decimal = Field(..., ge=0)
    is_shareholder: bool
    shareholder_no: None = None

    farmer_code: str | None = None
    organization_id: int | None = None
    share_count: int | None = Field(None, gt=0)
    share_value: Decimal | None = Field(None, gt=0)
    joining_date: datetime | None = None

    @field_validator("mobile_number")
    @classmethod
    def valid_mobile(cls, value):
        return _validate_mobile(value)

    @field_validator("aadhaar_number")
    @classmethod
    def valid_aadhaar(cls, value):
        return _validate_aadhaar(value)

    @model_validator(mode="after")
    def validate_land_details(self):
        owned = self.owned_land_acres
        leased = self.leased_land_acres
        if self.land_ownership_type == "OWNED":
            if owned is None:
                raise ValueError("Owned land area is required for Owned land")
            if leased not in (None, Decimal(0)):
                raise ValueError("Leased land must be zero for Owned land")
            self.leased_land_acres = Decimal(0)
        elif self.land_ownership_type == "LEASED":
            if leased is None:
                raise ValueError("Leased land area is required for Leased land")
            if owned not in (None, Decimal(0)):
                raise ValueError("Owned land must be zero for Leased land")
            self.owned_land_acres = Decimal(0)
        elif self.land_ownership_type == "BOTH":
            if owned is None or leased is None:
                raise ValueError("Owned and leased land areas are required for Both")
        else:
            if owned not in (None, Decimal(0)) or leased not in (None, Decimal(0)):
                raise ValueError("Owned and leased land must be zero for No Land")
            self.owned_land_acres = Decimal(0)
            self.leased_land_acres = Decimal(0)

        owned_total = self.owned_land_acres or Decimal(0)
        leased_total = self.leased_land_acres or Decimal(0)
        differs = self.total_cultivated_area_acres != owned_total + leased_total
        explanation = (self.land_area_explanation or "").strip()
        if differs and not explanation:
            raise ValueError("Explain why cultivated area differs from owned plus leased area")
        self.land_area_explanation = explanation or None
        if self.is_shareholder and (self.share_count is None or self.share_value is None):
            raise ValueError("Share count and share value are required when Is Shareholder is Yes")
        return self


class FarmerUpdate(BaseModel):
    farmer_name: str | None = Field(None, min_length=2, max_length=150)
    father_husband_name: str | None = Field(None, min_length=2, max_length=150)
    mobile_number: str | None = Field(None, min_length=10, max_length=10)
    gender: str | None = Field(None, min_length=1, max_length=20)
    date_of_birth: datetime | None = None
    aadhaar_number: str | None = None
    photo_url: str | None = None
    land_holding_acres: float | None = None
    farmer_category: str | None = None
    is_shareholder: bool | None = None
    village_id: int | None = None
    land_ownership_type: LandOwnershipType | None = None
    owned_land_acres: Decimal | None = Field(None, ge=0)
    leased_land_acres: Decimal | None = Field(None, ge=0)
    total_cultivated_area_acres: Decimal | None = Field(None, ge=0)
    land_area_explanation: str | None = None
    is_active: bool | None = None
    share_count: int | None = Field(None, gt=0)
    share_value: Decimal | None = Field(None, gt=0)
    joining_date: datetime | None = None

    @field_validator("mobile_number")
    @classmethod
    def valid_mobile(cls, value):
        return _validate_mobile(value)

    @field_validator("aadhaar_number")
    @classmethod
    def valid_aadhaar(cls, value):
        return _validate_aadhaar(value)


class FarmerCropSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    crop_id: int
    crop_name: str | None = Field(None, validation_alias=AliasPath("crop", "crop_name"))
    season: str | None = None
    year: int
    area_acres: float | None = None
    sowing_date: datetime | None = None
    harvest_date: datetime | None = None
    expected_yield: float | None = None
    actual_yield: float | None = None
    remarks: str | None = None
    is_active: bool


class ShareholderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    shareholder_no: str
    share_count: int
    share_value: Decimal
    total_share_capital: Decimal
    joining_date: datetime | None = None
    share_certificate_no: str | None = None
    is_active: bool


class FarmerResponse(FarmerBase):
    id: int
    farmer_code: str
    organization_id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None
    village_name: str | None = None

    model_config = ConfigDict(from_attributes=True)


class FarmerDetailResponse(FarmerResponse):
    farmer_crops: list[FarmerCropSummary] = []
    shareholder: ShareholderSummary | None = None


class PaginatedFarmers(BaseModel):
    items: list[FarmerResponse]
    total: int
    page: int
    page_size: int
