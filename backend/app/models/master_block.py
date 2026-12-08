from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.database import Base
from app.models.master_gram_panchayat import MasterGramPanchayat  # register dependent master model


class MasterBlock(Base):
    __tablename__ = "master_blocks"
    __table_args__ = (UniqueConstraint("district_id", "lgd_block_code", name="uq_master_blocks_district_lgd_code"),)

    id = Column(Integer, primary_key=True, index=True)
    block_name = Column(String(150), nullable=False)
    block_name_local = Column(String(150), nullable=True)
    district_id = Column(Integer, ForeignKey("master_districts.id"), nullable=False, index=True)
    lgd_district_code = Column(String(20), nullable=True)
    lgd_block_code = Column(String(20), nullable=True)
    lgd_block_version = Column(String(20), nullable=True)
    source_archive = Column(String(100), nullable=True)
    source_file = Column(String(255), nullable=True)
    source_sha256 = Column(String(64), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    district = relationship("MasterDistrict", back_populates="blocks")
    gram_panchayats = relationship("MasterGramPanchayat", back_populates="block")
