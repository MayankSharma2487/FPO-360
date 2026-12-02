from sqlalchemy.orm import Session

from app.models.payment import Payment


class PaymentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, organization_id: int, payment_id: int, *, for_update=False):
        query = self.db.query(Payment).filter_by(id=payment_id, organization_id=organization_id)
        return (query.with_for_update() if for_update else query).first()

    def by_idempotency_key(self, organization_id: int, key: str):
        return self.db.query(Payment).filter_by(
            organization_id=organization_id, idempotency_key=key
        ).first()

    def active_for_procurement(self, organization_id: int, procurement_id: int):
        return self.db.query(Payment).filter_by(
            organization_id=organization_id, procurement_id=procurement_id, is_active=True
        ).filter(Payment.status != "Voided").with_for_update().first()
