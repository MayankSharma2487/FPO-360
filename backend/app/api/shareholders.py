from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.schemas.shareholder import (
    EligibleFarmer,
    PaginatedShareholders,
    ShareholderCreate,
    ShareholderResponse,
    ShareholderSummary,
    ShareholderUpdate,
)
from app.services.shareholder_service import ShareholderService
from app.auth.dependencies import require_roles
from app.models.user import User

router = APIRouter(
    prefix="/shareholders",
    tags=["Shareholders"]
)

WRITE_ROLES = ("Super Admin", "FPO Admin", "Manager")
READ_ROLES = ("Super Admin", "FPO Admin", "Manager", "Accountant", "Viewer")


@router.post("/", response_model=ShareholderResponse, status_code=status.HTTP_201_CREATED)
def create_shareholder(
    payload: ShareholderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE_ROLES))
):
    return ShareholderService(db).create_shareholder(payload, current_user)


@router.get("/", response_model=list[ShareholderResponse])
def list_shareholders(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ_ROLES))
):
    return ShareholderService(db).list_shareholders(current_user)


# Fixed paths must be declared before "/{shareholder_id}".
@router.get("/paginated", response_model=PaginatedShareholders)
def list_shareholders_paginated(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=100),
    is_active: Optional[bool] = None,
    village_id: Optional[int] = Query(None, gt=0),
    organization_id: Optional[int] = Query(None, gt=0, description="Super Admin only; ignored for other roles"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ_ROLES))
):
    return ShareholderService(db).paginated_shareholders(
        current_user, page=page, page_size=page_size, search=search,
        is_active=is_active, village_id=village_id, organization_id=organization_id,
    )


@router.get("/summary", response_model=ShareholderSummary)
def shareholder_summary(
    organization_id: Optional[int] = Query(None, gt=0, description="Super Admin only; ignored for other roles"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ_ROLES))
):
    return ShareholderService(db).summary(current_user, organization_id)


@router.get("/eligible-farmers", response_model=list[EligibleFarmer])
def eligible_farmers(
    organization_id: Optional[int] = Query(None, gt=0, description="Super Admin only; ignored for other roles"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE_ROLES))
):
    return ShareholderService(db).eligible_farmers(current_user, organization_id)


@router.get("/{shareholder_id}", response_model=ShareholderResponse)
def get_shareholder(
    shareholder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ_ROLES))
):
    return ShareholderService(db).get_shareholder(shareholder_id, current_user)


@router.put("/{shareholder_id}", response_model=ShareholderResponse)
def update_shareholder(
    shareholder_id: int,
    payload: ShareholderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE_ROLES))
):
    return ShareholderService(db).update_shareholder(shareholder_id, payload, current_user)


@router.patch("/{shareholder_id}/status", response_model=ShareholderResponse)
def toggle_shareholder_status(
    shareholder_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE_ROLES))
):
    return ShareholderService(db).toggle_status(shareholder_id, is_active, current_user)
