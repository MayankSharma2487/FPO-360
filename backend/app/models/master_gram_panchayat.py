from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Index, func
from sqlalchemy.orm import relationship
from sqlalchemy import text

from app.database.base import Base


class MasterGramPanchayat(Base):
    __tablename__ = "master_gram_panchayats"
    __table_args__ = (
        Index(
            "uq_gp_org_block_name_lower",
            "organization_id",
            "block_id",
            text("lower(gram_panchayat_name)"),
            unique=True,
            postgresql_where=text("organization_id IS NOT NULL"),
            sqlite_where=text("organization_id IS NOT NULL"),
        ),
        Index(
            "uq_gp_legacy_block_name",
            "block_id",
            "gram_panchayat_name",
            unique=True,
            postgresql_where=text("organization_id IS NULL"),
            sqlite_where=text("organization_id IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    gram_panchayat_name = Column(String(150), nullable=False)
    block_id = Column(Integer, ForeignKey("master_blocks.id", ondelete="RESTRICT"), nullable=False, index=True)
    # Null is retained only for legacy central rows created before FPO ownership.
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    block = relationship("MasterBlock", back_populates="gram_panchayats")
    organization = relationship("Organization")
    villages = relationship("Village", back_populates="gram_panchayat")
