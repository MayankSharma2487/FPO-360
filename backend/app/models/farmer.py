from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Float, Numeric, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.database import Base


class Farmer(Base):
    __tablename__ = "farmers"

    id = Column(Integer, primary_key=True, index=True)
    farmer_code = Column(String(50), unique=True, nullable=False, index=True)
    farmer_name = Column(String(150), nullable=False)
    father_husband_name = Column(String(150), nullable=True)
    mobile_number = Column(String(15), nullable=False, index=True)
    gender = Column(String(20), nullable=True)
    date_of_birth = Column(DateTime(timezone=True), nullable=True)
    aadhaar_number = Column(String(12), nullable=True, unique=True)
    photo_url = Column(String(500), nullable=True)
    shareholder_no = Column(String(50), nullable=True)
    land_holding_acres = Column(Float, nullable=True)
    land_ownership_type = Column(String(20), nullable=True)
    owned_land_acres = Column(Numeric(12, 4), nullable=True)
    leased_land_acres = Column(Numeric(12, 4), nullable=True)
    total_cultivated_area_acres = Column(Numeric(12, 4), nullable=True)
    land_area_explanation = Column(Text, nullable=True)
    farmer_category = Column(String(50), nullable=True)
    is_shareholder = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    village_id = Column(Integer, ForeignKey("villages.id", ondelete="RESTRICT"), nullable=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    village = relationship("Village", back_populates="farmers")
    organization = relationship("Organization", back_populates="farmers")
    # Historical and dependent records survive, and block physical Farmer deletion.
    shareholder = relationship("Shareholder", back_populates="farmer", uselist=False, passive_deletes="all")
    farmer_crops = relationship("FarmerCrop", back_populates="farmer", passive_deletes="all")
    procurements = relationship("Procurement", back_populates="farmer", passive_deletes="all")
