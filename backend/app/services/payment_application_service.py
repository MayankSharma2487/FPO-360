import hashlib
import json
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.financial_year import FinancialYear
from app.models.farmer import Farmer
from app.models.payment import Payment
from app.models.procurement import Procurement
from app.repositories.payment_repository import PaymentRepository
from app.schemas.journal import JournalCreate, JournalLineIn
from app.schemas.payment import PaymentCreate, PaymentUpdate
from app.services.journal_service import JournalService


class PaymentApplicationService:
    """Canonical application service for procurement/farmer payments."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = PaymentRepository(db)

    @staticmethod
    def _payload_hash(payload) -> str:
        values = payload.model_dump(exclude={"idempotency_key"}, mode="json")
        return hashlib.sha256(json.dumps(values, sort_keys=True).encode("utf-8")).hexdigest()

    def _organization(self, user) -> int:
        organization_id = getattr(user, "organization_id", None)
        if organization_id is None:
            raise HTTPException(403, "Payments require an organization assignment")
        return organization_id

    def _relations(self, payload, organization_id: int, *, lock=True):
        procurement_query = self.db.query(Procurement).filter_by(
            id=payload.procurement_id, organization_id=organization_id
        )
        procurement = (procurement_query.with_for_update() if lock else procurement_query).first()
        if not procurement or not procurement.is_active:
            raise HTTPException(404, "Active procurement not found")
        farmer = self.db.query(Farmer).filter_by(
            id=payload.farmer_id, organization_id=organization_id
        ).first()
        if not farmer or procurement.farmer_id != farmer.id:
            raise HTTPException(400, "Procurement does not belong to the selected farmer")
        amount = Decimal(str(payload.amount))
        if amount <= 0 or amount > Decimal(str(procurement.total_amount)):
            raise HTTPException(400, "Payment amount must be positive and cannot exceed procurement total")
        return procurement, farmer

    def _post(self, payment: Payment, user):
        if payment.journal_entry_id is not None:
            return
        if not payment.debit_account_id or not payment.cash_bank_account_id:
            raise HTTPException(400, "Choose the debit account and cash/bank account before marking payment Paid")
        accounts = self.db.query(Account).filter(
            Account.organization_id == payment.organization_id,
            Account.id.in_((payment.debit_account_id, payment.cash_bank_account_id)),
        ).with_for_update(read=True).all()
        account_map = {account.id: account for account in accounts}
        debit_account = account_map.get(payment.debit_account_id)
        cash_account = account_map.get(payment.cash_bank_account_id)
        if not debit_account or not debit_account.is_active:
            raise HTTPException(400, "Debit account is invalid or inactive")
        if not cash_account or not cash_account.is_active or cash_account.account_type != "Asset" or cash_account.account_subtype not in ("CASH", "BANK"):
            raise HTTPException(400, "Payment source must be an active Cash or Bank asset account")
        if debit_account.id == cash_account.id or debit_account.account_subtype in ("CASH", "BANK"):
            raise HTTPException(400, "Choose a non-cash/bank debit account for this payment")
        if debit_account.account_type == "Income":
            raise HTTPException(400, "A payment cannot debit an Income account")

        entry_date = payment.payment_date.date()
        year = self.db.query(FinancialYear).filter(
            FinancialYear.organization_id == payment.organization_id,
            FinancialYear.start_date <= entry_date,
            FinancialYear.end_date >= entry_date,
        ).first()
        if not year:
            raise HTTPException(400, "No financial year covers this payment date")
        amount = Decimal(str(payment.amount)).quantize(Decimal("0.01"))
        party_type = "FARMER" if debit_account.system_key == "ACCOUNTS_PAYABLE_FARMERS" else None
        lines = [
            JournalLineIn(
                account_id=debit_account.id, debit=amount, party_type=party_type,
                party_id=payment.farmer_id if party_type else None,
                line_narration=f"Farmer payment {payment.payment_no}",
            ),
            JournalLineIn(
                account_id=cash_account.id, credit=amount,
                line_narration=f"Paid to farmer {payment.farmer_id}",
            ),
        ]
        journal = JournalService(self.db).create_journal(
            user,
            JournalCreate(
                entry_date=entry_date,
                financial_year_id=year.id,
                narration=f"Farmer payment {payment.payment_no}",
                voucher_type="PAYMENT",
                payment_method=payment.payment_method[:30],
                reference_number=payment.reference_no,
                idempotency_key=f"farmer-payment-{payment.organization_id}-{payment.id}",
                lines=lines,
            ),
            commit=False,
        )
        payment.journal_entry_id = journal.id
        self.db.flush()

    def create(self, payload: PaymentCreate, user, idempotency_key: str | None = None):
        organization_id = self._organization(user)
        key = idempotency_key or payload.idempotency_key
        payload_hash = self._payload_hash(payload)
        try:
            if key:
                existing = self.repo.by_idempotency_key(organization_id, key)
                if existing:
                    if existing.idempotency_hash != payload_hash:
                        raise HTTPException(409, "Idempotency key was used with a different payment")
                    return existing
            procurement, _ = self._relations(payload, organization_id)
            existing = self.repo.active_for_procurement(organization_id, procurement.id)
            if existing:
                if existing.idempotency_hash == payload_hash:
                    return existing
                raise HTTPException(409, "An active payment already exists for this procurement")
            payment = Payment(
                organization_id=organization_id,
                farmer_id=payload.farmer_id,
                procurement_id=payload.procurement_id,
                amount=float(payload.amount),
                payment_date=payload.payment_date,
                payment_method=payload.payment_method,
                reference_no=payload.reference_no,
                status=payload.status,
                remarks=payload.remarks,
                debit_account_id=payload.debit_account_id,
                cash_bank_account_id=payload.cash_bank_account_id,
                idempotency_key=key,
                idempotency_hash=payload_hash,
                is_active=True,
            )
            self.db.add(payment)
            self.db.flush()
            payment.payment_no = f"PAY-{payment.id:06d}"
            if payment.status == "Paid":
                self._post(payment, user)
            self.db.commit()
            self.db.refresh(payment)
            return payment
        except HTTPException:
            self.db.rollback()
            raise
        except Exception as exc:
            self.db.rollback()
            raise HTTPException(409, "Payment could not be saved") from exc

    def update(self, payment_id: int, payload: PaymentUpdate, user):
        organization_id = self._organization(user)
        payment = self.repo.get(organization_id, payment_id, for_update=True)
        if not payment:
            raise HTTPException(404, "Payment not found")
        if payment.journal_entry_id is not None:
            raise HTTPException(409, "A posted payment cannot be edited; void it with a reason and create a replacement")
        values = payload.model_dump(exclude_unset=True)
        for key, value in values.items():
            if key == "amount" and value is not None:
                value = float(value)
            setattr(payment, key, value)
        if payment.amount > 0:
            procurement = self.db.query(Procurement).filter_by(
                id=payment.procurement_id, organization_id=organization_id
            ).first()
            if not procurement or Decimal(str(payment.amount)) > Decimal(str(procurement.total_amount)):
                raise HTTPException(400, "Payment amount cannot exceed procurement total")
        try:
            if payment.status == "Paid":
                self._post(payment, user)
            self.db.commit()
            self.db.refresh(payment)
            return payment
        except HTTPException:
            self.db.rollback()
            raise
        except Exception as exc:
            self.db.rollback()
            raise HTTPException(409, "Payment could not be updated") from exc

    def set_active(self, payment_id: int, is_active: bool, user):
        organization_id = self._organization(user)
        payment = self.repo.get(organization_id, payment_id, for_update=True)
        if not payment:
            raise HTTPException(404, "Payment not found")
        if payment.journal_entry_id is not None and not is_active:
            raise HTTPException(409, "Posted payments must be voided through the accounting workflow")
        payment.is_active = is_active
        self.db.commit()
        self.db.refresh(payment)
        return payment
