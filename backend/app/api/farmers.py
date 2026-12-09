from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.schemas.farmer import FarmerCreate, FarmerUpdate, FarmerResponse, FarmerDetailResponse, PaginatedFarmers
from app.services.farmer_service import FarmerService
from app.auth.dependencies import get_current_user, require_roles
from app.models.user import User

router = APIRouter(
    prefix="/farmers",
    tags=["Farmers"]
)


@router.post("/", response_model=FarmerResponse, status_code=status.HTTP_201_CREATED)
def create_farmer(
    payload: FarmerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Super Admin", "FPO Admin", "Manager"))
):
    service = FarmerService(db)
    return service.create_farmer(payload, current_user)


@router.get("/", response_model=list[FarmerResponse])
def list_farmers(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Super Admin", "FPO Admin", "Manager", "Accountant", "Viewer"))
):
    service = FarmerService(db)
    return service.list_farmers(current_user)


@router.get("/paginated", response_model=PaginatedFarmers)
def list_farmers_paginated(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = None,
    village_id: int | None = None,
    is_active: bool | None = None,
    gender: str | None = None,
    is_shareholder: bool | None = None,
    farmer_category: str | None = None,
    organization_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Super Admin", "FPO Admin", "Manager", "Accountant", "Viewer")),
):
    return FarmerService(db).paginated_farmers(
        current_user, page=page, page_size=page_size, search=search,
        village_id=village_id, is_active=is_active, gender=gender,
        is_shareholder=is_shareholder, farmer_category=farmer_category,
        organization_id=organization_id,
    )


@router.get("/{farmer_id}", response_model=FarmerDetailResponse)
def get_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Super Admin", "FPO Admin", "Manager", "Accountant", "Viewer"))
):
    return FarmerService(db).farmer_details(farmer_id, current_user)


@router.put("/{farmer_id}", response_model=FarmerResponse)
def update_farmer(
    farmer_id: int,
    payload: FarmerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Super Admin", "FPO Admin", "Manager"))
):
    service = FarmerService(db)
    return service.update_farmer(farmer_id, payload, current_user)


@router.patch("/{farmer_id}/status", response_model=FarmerResponse)
def toggle_farmer_status(
    farmer_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Super Admin", "FPO Admin", "Manager"))
):
    service = FarmerService(db)
    return service.toggle_farmer_status(farmer_id, is_active, current_user)
