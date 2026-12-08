from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.auth.dependencies import get_current_user
from app.services.master_location_service import MasterLocationService
from app.schemas.master_location import (
    MasterStateResponse,
    MasterDistrictResponse,
    MasterBlockResponse,
    MasterGramPanchayatResponse,
    MasterGramPanchayatCreate,
    MasterGramPanchayatUpdate,
)
from app.auth.dependencies import require_roles

router = APIRouter(
    prefix="/masters",
    tags=["Master Locations"]
)


@router.get("/states", response_model=list[MasterStateResponse])
def get_states(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    service = MasterLocationService(db)
    return service.get_all_states()


@router.get("/districts", response_model=list[MasterDistrictResponse])
def get_districts(
    state_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    service = MasterLocationService(db)
    return service.get_districts_by_state(state_id)


@router.get("/blocks", response_model=list[MasterBlockResponse])
def get_blocks(
    district_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    service = MasterLocationService(db)
    return service.get_blocks_by_district(district_id)


@router.get("/gram-panchayats", response_model=list[MasterGramPanchayatResponse])
def get_gram_panchayats(
    block_id: int,
    organization_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    service = MasterLocationService(db)
    return service.get_gram_panchayats_by_block(block_id, current_user, organization_id)


@router.post("/gram-panchayats", response_model=MasterGramPanchayatResponse, status_code=status.HTTP_201_CREATED)
def create_gram_panchayat(
    payload: MasterGramPanchayatCreate,
    organization_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Super Admin", "FPO Admin", "Manager")),
):
    service = MasterLocationService(db)
    return service.create_gram_panchayat(payload, current_user, organization_id)


@router.put("/gram-panchayats/{gp_id}", response_model=MasterGramPanchayatResponse)
def update_gram_panchayat(
    gp_id: int,
    payload: MasterGramPanchayatUpdate,
    organization_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Super Admin", "FPO Admin", "Manager")),
):
    service = MasterLocationService(db)
    return service.update_gram_panchayat(gp_id, payload, current_user, organization_id)


@router.patch("/gram-panchayats/{gp_id}/status", response_model=MasterGramPanchayatResponse)
def toggle_gram_panchayat_status(
    gp_id: int,
    is_active: bool,
    organization_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Super Admin", "FPO Admin", "Manager")),
):
    service = MasterLocationService(db)
    return service.toggle_gram_panchayat_status(gp_id, is_active, current_user, organization_id)
