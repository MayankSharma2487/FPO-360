from typing import Optional
from pydantic import AliasPath, BaseModel, ConfigDict, Field
from datetime import datetime


class MasterStateResponse(BaseModel):
    id: int
    state_name: str
    state_code: Optional[str] = None

    class Config:
        from_attributes = True


class MasterDistrictResponse(BaseModel):
    id: int
    district_name: str
    state_id: int

    class Config:
        from_attributes = True


class MasterBlockResponse(BaseModel):
    id: int
    block_name: str
    district_id: int
    district_name: str | None = Field(None, validation_alias=AliasPath("district", "district_name"))
    block_name_local: str | None = None
    lgd_district_code: str | None = None
    lgd_block_code: str | None = None
    lgd_block_version: str | None = None

    class Config:
        from_attributes = True


class MasterGramPanchayatCreate(BaseModel):
    block_id: int
    gram_panchayat_name: str = Field(min_length=2, max_length=150)


class MasterGramPanchayatUpdate(BaseModel):
    gram_panchayat_name: str = Field(min_length=2, max_length=150)


class MasterGramPanchayatResponse(BaseModel):
    id: int
    gram_panchayat_name: str
    block_id: int
    organization_id: int | None = None
    is_active: bool = True
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
