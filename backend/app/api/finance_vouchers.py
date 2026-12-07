from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database.database import get_db
from app.models.user import User
from app.schemas.journal import FinanceVoucherCreate, JournalOut
from app.schemas.payment import PaymentCreate, PaymentResponse
from app.services.finance_voucher_service import FinanceVoucherService
from app.services.payment_application_service import PaymentApplicationService

router = APIRouter(prefix="/finance/vouchers", tags=["Finance Vouchers"])
WRITE = ("Super Admin", "FPO Admin", "Accountant")


@router.post("", response_model=JournalOut, status_code=status.HTTP_201_CREATED)
def create_voucher(
    payload: FinanceVoucherCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*WRITE)),
):
    return FinanceVoucherService(db).create(user, payload)


@router.post("/procurement-payment", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_procurement_payment(
    payload: PaymentCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*WRITE)),
):
    """Finance entry point to the canonical operational procurement payment."""
    return PaymentApplicationService(db).create(payload, user, idempotency_key)
