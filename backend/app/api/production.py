from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database.database import get_db
from app.models.user import User
from app.schemas.production import (
    PaginatedProduction,
    ProductionCreate,
    ProductionDetailResponse,
    ProductionDraftCreate,
    ProductionKind,
    ProductionResponse,
    ProductionReverse,
)
from app.services.production_service import ProductionService


router = APIRouter(prefix="/production", tags=["Production & Packing"])

READ = ("FPO Admin", "Manager", "Accountant", "Viewer")
WRITE = ("FPO Admin", "Manager")
STATUS_PATTERN = "^(DRAFT|POSTED|CANCELLED|REVERSED)$"


@router.post("/", response_model=ProductionResponse, status_code=status.HTTP_201_CREATED, deprecated=True)
def create_production(
    payload: ProductionCreate,
    response: Response,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    """Deprecated: use POST /production/drafts then POST /production/{id}/post.

    Kept for compatibility only. It no longer bypasses the lifecycle: the
    record is created as a processing DRAFT and posted through the same
    service path in one transaction.
    """
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</production/drafts>; rel="successor-version"'
    return ProductionService(db).create(payload, current_user, idempotency_key)


@router.post("/drafts", response_model=ProductionDetailResponse, status_code=status.HTTP_201_CREATED)
def create_production_draft(
    payload: ProductionDraftCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    return ProductionService(db).create_draft(payload, current_user, idempotency_key)


@router.get("/", response_model=list[ProductionResponse])
def list_production(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ)),
):
    return ProductionService(db).list(current_user)


@router.get("/paginated", response_model=PaginatedProduction)
def list_production_paginated(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    kind: ProductionKind | None = None,
    status_filter: str | None = Query(None, alias="status", pattern=STATUS_PATTERN),
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ)),
):
    return ProductionService(db).paginated(
        current_user, page, page_size, kind, status_filter, date_from, date_to, search
    )


@router.get("/{production_id}", response_model=ProductionDetailResponse)
def get_production(
    production_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*READ)),
):
    return ProductionService(db).get(production_id, current_user)


@router.put("/{production_id}", response_model=ProductionDetailResponse)
def update_production_draft(
    production_id: int,
    payload: ProductionDraftCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    return ProductionService(db).update_draft(production_id, payload, current_user)


@router.post("/{production_id}/post", response_model=ProductionDetailResponse)
def post_production(
    production_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    return ProductionService(db).post(production_id, current_user)


@router.post("/{production_id}/cancel", response_model=ProductionDetailResponse)
def cancel_production(
    production_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    return ProductionService(db).cancel(production_id, current_user)


@router.post("/{production_id}/reverse", response_model=ProductionDetailResponse)
def reverse_production(
    production_id: int,
    payload: ProductionReverse,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    return ProductionService(db).reverse(production_id, payload, current_user)
