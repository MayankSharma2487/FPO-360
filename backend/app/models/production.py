from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.database import Base


class ProductionRecord(Base):
    __tablename__ = "production_records"

    id = Column(Integer, primary_key=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reference_no = Column(String(32), nullable=False)
    idempotency_key = Column(String(128), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    production_date = Column(Date, nullable=False, index=True)
    finished_item_id = Column(
        Integer, ForeignKey("crop_masters.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    output_quantity = Column(Numeric(20, 6), nullable=False)
    output_unit = Column(String(20), nullable=False)
    output_base_quantity = Column(Numeric(20, 6), nullable=False)
    wastage_quantity = Column(Numeric(20, 6), nullable=False, default=0)
    wastage_unit = Column(String(20), nullable=False)
    wastage_base_quantity = Column(Numeric(20, 6), nullable=False, default=0)
    status = Column(String(16), nullable=False, default="POSTED", server_default="POSTED", index=True)
    # PROCESSING converts raw material into a product; PACKING converts a bulk
    # product (processed or purchased) plus packaging into a packed product.
    kind = Column(String(16), nullable=False, default="PROCESSING", server_default="PROCESSING")
    wastage_reason = Column(Text, nullable=True)
    # Optional link from a packing record to the processing record that produced its bulk input.
    source_production_id = Column(
        Integer, ForeignKey("production_records.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    posted_at = Column(DateTime(timezone=True), nullable=True)
    posted_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reversed_at = Column(DateTime(timezone=True), nullable=True)
    reversed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reversal_reason = Column(Text, nullable=True)

    finished_item = relationship("CropMaster", foreign_keys=[finished_item_id])
    creator = relationship("User", foreign_keys=[created_by])
    source = relationship("ProductionRecord", remote_side=[id], foreign_keys=[source_production_id])
    inputs = relationship(
        "ProductionInput", back_populates="production", order_by="ProductionInput.id"
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "reference_no", name="uq_production_org_reference"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_production_org_idempotency"),
        CheckConstraint("output_quantity > 0", name="ck_production_output_positive"),
        CheckConstraint("output_base_quantity > 0", name="ck_production_output_base_positive"),
        CheckConstraint("wastage_quantity >= 0", name="ck_production_wastage_nonnegative"),
        CheckConstraint("wastage_base_quantity >= 0", name="ck_production_wastage_base_nonnegative"),
        CheckConstraint(
            "status IN ('DRAFT','POSTED','CANCELLED','REVERSED')", name="ck_production_status"
        ),
        CheckConstraint("kind IN ('PROCESSING','PACKING')", name="ck_production_kind"),
    )


class ProductionInput(Base):
    __tablename__ = "production_inputs"

    id = Column(Integer, primary_key=True)
    production_id = Column(
        Integer, ForeignKey("production_records.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_id = Column(
        Integer, ForeignKey("crop_masters.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    input_type = Column(String(20), nullable=False)
    quantity = Column(Numeric(20, 6), nullable=False)
    unit = Column(String(20), nullable=False)
    base_quantity = Column(Numeric(20, 6), nullable=False)

    production = relationship("ProductionRecord", back_populates="inputs")
    item = relationship("CropMaster", foreign_keys=[item_id])

    __table_args__ = (
        CheckConstraint("input_type IN ('RAW_MATERIAL','PACKAGING_MATERIAL','BULK_PRODUCT')",
            name="ck_production_input_type",),
        CheckConstraint("quantity > 0", name="ck_production_input_quantity_positive"),
        CheckConstraint("base_quantity > 0", name="ck_production_input_base_positive"),
    )
