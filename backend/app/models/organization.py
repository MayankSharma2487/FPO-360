from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship

from app.database.database import Base


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)

    organization_name = Column(String(255), nullable=False)
    registration_number = Column(String(100), unique=True, nullable=False)

    pan_number = Column(String(20), nullable=True)
    gst_number = Column(String(20), nullable=True)
    fssai_number = Column(String(20), nullable=True)

    state = Column(String(100), nullable=True)
    district = Column(String(100), nullable=True)
    state_id = Column(Integer, ForeignKey("master_states.id", ondelete="RESTRICT"), nullable=True, index=True)
    district_id = Column(Integer, ForeignKey("master_districts.id", ondelete="RESTRICT"), nullable=True, index=True)
    block_id = Column(Integer, ForeignKey("master_blocks.id", ondelete="RESTRICT"), nullable=True, index=True)

    users = relationship(
        "User",
        back_populates="organization",
        cascade="all, delete-orphan"
    )

    settings = relationship(
        "OrganizationSettings",
        back_populates="organization",
        uselist=False,
        cascade="all, delete-orphan"
    )
    villages = relationship(
        "Village",
        back_populates="organization",
        cascade="all, delete-orphan"
    )
    gram_panchayats = relationship("MasterGramPanchayat", back_populates="organization")
        # ... existing code ...

    farmers = relationship(
        "Farmer",
        back_populates="organization",
        cascade="all, delete-orphan"
    )
    shareholders = relationship(
        "Shareholder",
        back_populates="organization",
        cascade="all, delete-orphan"
    )
    farmer_crops = relationship(
        "FarmerCrop",
        back_populates="organization",
        cascade="all, delete-orphan"
    )
    procurements = relationship(
        "Procurement",
        back_populates="organization",
        cascade="all, delete-orphan"
    )
