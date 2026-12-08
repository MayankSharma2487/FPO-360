from datetime import datetime

from pydantic import AliasPath, BaseModel, ConfigDict, Field


class VillageCreate(BaseModel):
    village_name: str = Field(min_length=2, max_length=150)
    state_id: int
    district_id: int
    block_id: int
    gram_panchayat_id: int
    pin_code: str = Field(pattern=r"^[0-9]{6}$")
    organization_id: int | None = None


class VillageUpdate(BaseModel):
    village_name: str = Field(min_length=2, max_length=150)
    state_id: int
    district_id: int
    block_id: int
    gram_panchayat_id: int
    pin_code: str = Field(pattern=r"^[0-9]{6}$")


class VillageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    village_code: str
    village_name: str
    # Legacy labels remain in responses for existing consumers and records.
    block: str | None = None
    district: str
    state: str
    state_id: int | None = None
    district_id: int | None = None
    block_id: int | None = None
    gram_panchayat_id: int | None = None
    gram_panchayat_name: str | None = Field(None, validation_alias=AliasPath("gram_panchayat", "gram_panchayat_name"))
    pin_code: str | None = None
    organization_id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None
