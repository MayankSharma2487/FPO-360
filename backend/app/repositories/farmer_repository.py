from typing import List, Optional
from decimal import Decimal
from sqlalchemy import or_, func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.farmer import Farmer
from app.models.village import Village
from app.models.farmer_crop import FarmerCrop
from app.services.farmer_classification import hectares_to_acres


class FarmerRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, farmer: Farmer, commit: bool = True) -> Farmer:
        self.db.add(farmer)
        self.db.flush()
        if commit:
            self.db.commit()
            self.db.refresh(farmer)
        return farmer

    def get_by_id(self, farmer_id: int, organization_id: int | None = None, *, details=False) -> Optional[Farmer]:
        query = self.db.query(Farmer).options(joinedload(Farmer.village))
        if details:
            query = query.options(
                joinedload(Farmer.shareholder),
                selectinload(Farmer.farmer_crops).joinedload(FarmerCrop.crop),
            )
        query = query.filter(Farmer.id == farmer_id)
        if organization_id is not None:
            query = query.filter(Farmer.organization_id == organization_id)
        return query.first()

    def get_by_code(self, farmer_code: str) -> Optional[Farmer]:
        return self.db.query(Farmer).filter(Farmer.farmer_code == farmer_code).first()

    def list_all(self, organization_id: Optional[int] = None) -> List[Farmer]:
        query = self.db.query(Farmer).options(joinedload(Farmer.village))
        if organization_id is not None:
            query = query.filter(Farmer.organization_id == organization_id)
        return query.all()

    def search_page(self, organization_id, *, page, page_size, search=None, village_id=None,
                    is_active=None, gender=None, is_shareholder=None, farmer_category=None):
        query = self.db.query(Farmer).options(joinedload(Farmer.village))
        if organization_id is not None:
            query = query.filter(Farmer.organization_id == organization_id)
        if search:
            term = f"%{search.strip()}%"
            query = query.outerjoin(Village, (Village.id == Farmer.village_id) & (Village.organization_id == Farmer.organization_id)).filter(
                or_(Farmer.farmer_name.ilike(term), Farmer.farmer_code.ilike(term),
                    Farmer.mobile_number.ilike(term), Village.village_name.ilike(term))
            )
        if village_id is not None:
            query = query.filter(Farmer.village_id == village_id)
        if is_active is not None:
            query = query.filter(Farmer.is_active.is_(is_active))
        if gender:
            query = query.filter(func.lower(Farmer.gender) == gender.strip().lower())
        if is_shareholder is not None:
            query = query.filter(Farmer.is_shareholder.is_(is_shareholder))
        if farmer_category:
            bands = {
                "Marginal": (None, Decimal("1")),
                "Small": (Decimal("1"), Decimal("2")),
                "Semi-Medium": (Decimal("2"), Decimal("4")),
                "Medium": (Decimal("4"), Decimal("10")),
                "Large": (Decimal("10"), None),
            }
            band = bands.get(farmer_category)
            if band is None:
                query = query.filter(False)
            else:
                lower, upper = band
                if lower is not None:
                    query = query.filter(
                        Farmer.total_cultivated_area_acres >= hectares_to_acres(lower)
                    )
                if upper is not None:
                    query = query.filter(
                        Farmer.total_cultivated_area_acres < hectares_to_acres(upper)
                    )
                query = query.filter(Farmer.total_cultivated_area_acres.is_not(None))
        total = query.order_by(None).count()
        rows = query.order_by(Farmer.farmer_name, Farmer.id).offset((page - 1) * page_size).limit(page_size).all()
        return rows, total

    def count_all(self) -> int:
        return self.db.query(Farmer).count()

    def count_active(self) -> int:
        return self.db.query(Farmer).filter(Farmer.is_active == True).count()

    def count_by_organization(self, organization_id: int) -> int:
        return self.db.query(Farmer).filter(
            Farmer.organization_id == organization_id
        ).count()

    def count_active_by_organization(self, organization_id: int) -> int:
        return self.db.query(Farmer).filter(
            Farmer.organization_id == organization_id,
            Farmer.is_active == True
        ).count()

    def count_shareholders(self) -> int:
        return self.db.query(Farmer).filter(
            Farmer.is_shareholder == True,
            Farmer.is_active == True
        ).count()

    def update(self, farmer: Farmer, data: dict, commit: bool = True) -> Farmer:
        nullable_fields = {
            "father_husband_name", "gender", "date_of_birth", "aadhaar_number", "photo_url",
            "land_holding_acres", "farmer_category", "owned_land_acres", "leased_land_acres",
            "total_cultivated_area_acres", "land_area_explanation",
        }
        for key, value in data.items():
            if value is not None or key in nullable_fields:
                setattr(farmer, key, value)
        self.db.flush()
        if commit:
            self.db.commit()
            self.db.refresh(farmer)
        return farmer

    def toggle_active(self, farmer: Farmer, is_active: bool) -> Farmer:
        farmer.is_active = is_active
        self.db.commit()
        self.db.refresh(farmer)
        return farmer
