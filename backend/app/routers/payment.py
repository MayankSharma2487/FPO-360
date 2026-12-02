from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database.database import get_db
from app.models.crop_master import CropMaster
from app.models.farmer import Farmer
from app.models.payment import Payment
from app.models.procurement import Procurement
from app.models.user import User
from app.schemas.journal import JournalVoid
from app.schemas.payment import PaymentCreate, PaymentResponse, PaymentUpdate
from app.services.journal_service import JournalService
from app.services.payment_application_service import PaymentApplicationService

router = APIRouter(prefix="/payments", tags=["Payments"])
READ = ("Super Admin", "FPO Admin", "Manager", "Accountant", "Viewer")
WRITE = ("Super Admin", "FPO Admin", "Manager", "Accountant")


def _details(db: Session, payment: Payment):
    procurement = db.query(Procurement).filter(
        Procurement.id == payment.procurement_id,
        Procurement.organization_id == payment.organization_id,
    ).first()
    farmer = db.query(Farmer).filter(
        Farmer.id == payment.farmer_id,
        Farmer.organization_id == payment.organization_id,
    ).first()
    if procurement:
        payment.procurement_no = procurement.procurement_no
        payment.procurement_total = procurement.total_amount
        payment.procurement_qty = procurement.quantity
        crop = db.query(CropMaster).filter(CropMaster.id == procurement.crop_id).first()
        payment.crop_name = crop.crop_name if crop else "Unknown"
    if farmer:
        payment.farmer_name = farmer.farmer_name
    return payment


def _get_payment(db: Session, payment_id: int, user: User):
    if user.organization_id is None:
        raise HTTPException(403, "Payments require an organization assignment")
    payment = db.query(Payment).filter_by(
        id=payment_id, organization_id=user.organization_id
    ).first()
    if not payment:
        raise HTTPException(404, "Payment not found")
    return _details(db, payment)


@router.get("/", response_model=list[PaymentResponse])
def get_payments(db: Session = Depends(get_db), current_user: User = Depends(require_roles(*READ))):
    if current_user.organization_id is None:
        raise HTTPException(403, "Payments require an organization assignment")
    records = db.query(Payment).filter(
        Payment.organization_id == current_user.organization_id
    ).order_by(Payment.created_at.desc()).all()
    return [_details(db, payment) for payment in records]


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(payment_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_roles(*READ))):
    return _get_payment(db, payment_id, current_user)


@router.post("/", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(
    payment: PaymentCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    result = PaymentApplicationService(db).create(payment, current_user, idempotency_key)
    return _details(db, result)


@router.put("/{payment_id}", response_model=PaymentResponse)
def update_payment(
    payment_id: int,
    payment: PaymentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    result = PaymentApplicationService(db).update(payment_id, payment, current_user)
    return _details(db, result)


@router.patch("/{payment_id}/status", response_model=PaymentResponse)
def toggle_payment_status(
    payment_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    result = PaymentApplicationService(db).set_active(payment_id, is_active, current_user)
    return _details(db, result)


@router.patch("/{payment_id}/void", response_model=PaymentResponse)
def void_payment(
    payment_id: int,
    payload: JournalVoid,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WRITE)),
):
    payment = PaymentApplicationService(db).repo.get(
        current_user.organization_id, payment_id
    )
    if not payment:
        raise HTTPException(404, "Payment not found")
    if payment.status != "Paid" or not payment.journal_entry_id:
        raise HTTPException(409, "Only posted payments can be voided")
    JournalService(db).void(current_user, payment.journal_entry_id, payload.void_reason)
    db.refresh(payment)
    return _details(db, payment)
