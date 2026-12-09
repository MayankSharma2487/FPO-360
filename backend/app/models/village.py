from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint, Index, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class Village(Base):
    __tablename__ = "villages"
    __table_args__ = (
        UniqueConstraint("gram_panchayat_id", "village_name", name="uq_village_gp_name"),
        Index("ix_villages_hierarchy", "state_id", "district_id", "block_id", "gram_panchayat_id"),
        Index(
            "uq_villages_gp_lower_name", "gram_panchayat_id", text("lower(trim(village_name))"),
            unique=True, postgresql_where=text("gram_panchayat_id IS NOT NULL"),
            sqlite_where=text("gram_panchayat_id IS NOT NULL"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    village_code = Column(String(50), unique=True, nullable=False, index=True)
    village_name = Column(String(150), nullable=False)

    # Old text-based location fields
    block = Column(String(100), nullable=True)
    district = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)

    # Nullable master references preserve villages recorded before hierarchy
    # masters were available. Existing text values are never backfilled.
    state_id = Column(Integer, ForeignKey("master_states.id"), nullable=True)
    district_id = Column(Integer, ForeignKey("master_districts.id"), nullable=True)
    block_id = Column(Integer, ForeignKey("master_blocks.id"), nullable=True)
    gram_panchayat_id = Column(Integer, ForeignKey("master_gram_panchayats.id"), nullable=True)
    pin_code = Column(String(6), nullable=True)

    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    organization = relationship("Organization", back_populates="villages")
    state_master = relationship("MasterState")
    district_master = relationship("MasterDistrict")
    block_master = relationship("MasterBlock")
    gram_panchayat = relationship("MasterGramPanchayat")

    # A village must never delete linked farmer records through ORM cascade.
    farmers = relationship("Farmer", back_populates="village", passive_deletes="all")
