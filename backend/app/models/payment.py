from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean, Text, UniqueConstraint, ForeignKeyConstraint
from sqlalchemy.sql import func
from app.database.database import Base
class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_payment_org_idempotency"),
        UniqueConstraint("journal_entry_id", name="uq_payment_journal_entry"),
        ForeignKeyConstraint(["debit_account_id", "organization_id"], ["accounts.id", "accounts.organization_id"], name="fk_payment_debit_account_org"),
        ForeignKeyConstraint(["cash_bank_account_id", "organization_id"], ["accounts.id", "accounts.organization_id"], name="fk_payment_cash_bank_account_org"),
        ForeignKeyConstraint(["journal_entry_id", "organization_id"], ["journal_entries.id", "journal_entries.organization_id"], name="fk_payment_journal_org"),
    )

    id = Column(Integer, primary_key=True, index=True)
    payment_no = Column(String, unique=True, index=True, nullable=True) # Populated after flush
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    farmer_id = Column(Integer, ForeignKey("farmers.id", ondelete="RESTRICT"), nullable=False)
    procurement_id = Column(Integer, ForeignKey("procurements.id"), nullable=False)
    
    amount = Column(Float, nullable=False)
    payment_date = Column(DateTime(timezone=True), default=func.now())
    payment_method = Column(String, nullable=False)
    reference_no = Column(String, nullable=True)
    status = Column(String, default="Pending")
    remarks = Column(Text, nullable=True)
    debit_account_id = Column(Integer, nullable=True)
    cash_bank_account_id = Column(Integer, nullable=True)
    journal_entry_id = Column(Integer, nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    idempotency_hash = Column(String(64), nullable=True)
    
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
