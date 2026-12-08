from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.database import Base


class MasterDistrict(Base):
    __tablename__ = "master_districts"
    __table_args__ = (UniqueConstraint("state_id", "ministry_district_code", name="uq_master_districts_state_ministry_code"),)

    id = Column(Integer, primary_key=True, index=True)
    district_name = Column(String(150), nullable=False)
    state_id = Column(Integer, ForeignKey("master_states.id"), nullable=False)
    ministry_district_code = Column(String(20), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    state = relationship("MasterState", back_populates="districts")
    blocks = relationship("MasterBlock", back_populates="district")
