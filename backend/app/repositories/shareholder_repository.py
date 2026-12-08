from decimal import Decimal
from typing import List, Optional

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.farmer import Farmer
from app.models.shareholder import Shareholder


class ShareholderRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, shareholder: Shareholder, commit: bool = True) -> Shareholder:
        self.db.add(shareholder)
        self.db.flush()
        if commit:
            self.db.commit()
            self.db.refresh(shareholder)
        return shareholder

    def get_by_id(self, shareholder_id: int) -> Optional[Shareholder]:
        return self.db.query(Shareholder).filter(Shareholder.id == shareholder_id).first()

    def get_with_farmer(self, shareholder_id: int) -> Optional[Shareholder]:
        return (
            self.db.query(Shareholder)
            .options(joinedload(Shareholder.farmer).joinedload(Farmer.village))
            .filter(Shareholder.id == shareholder_id)
            .first()
        )

    def certificate_exists(self, certificate_no: str, exclude_id: Optional[int] = None) -> bool:
        # Case-insensitive across the table: the database unique constraint on
        # share_certificate_no is table-wide, so the application check is too.
        query = self.db.query(Shareholder.id).filter(
            func.lower(Shareholder.share_certificate_no) == certificate_no.lower()
        )
        if exclude_id is not None:
            query = query.filter(Shareholder.id != exclude_id)
        return query.first() is not None

    def search_page(self, organization_id: Optional[int], *, page: int, page_size: int,
                    search: Optional[str] = None, is_active: Optional[bool] = None,
                    village_id: Optional[int] = None):
        query = (
            self.db.query(Shareholder)
            .join(Farmer, Shareholder.farmer_id == Farmer.id)
            .options(joinedload(Shareholder.farmer).joinedload(Farmer.village))
        )
        if organization_id is not None:
            query = query.filter(Shareholder.organization_id == organization_id)
        if is_active is not None:
            query = query.filter(Shareholder.is_active.is_(is_active))
        if village_id is not None:
            query = query.filter(Farmer.village_id == village_id)
        term = (search or "").strip()
        if term:
            like = f"%{term.lower()}%"
            query = query.filter(or_(
                func.lower(Shareholder.shareholder_no).like(like),
                func.lower(func.coalesce(Shareholder.share_certificate_no, "")).like(like),
                func.lower(Farmer.farmer_name).like(like),
                func.lower(Farmer.farmer_code).like(like),
                Farmer.mobile_number.like(f"%{term}%"),
            ))
        total = query.order_by(None).count()
        rows = (
            query.order_by(Shareholder.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return rows, total

    def summary(self, organization_id: Optional[int]) -> dict:
        query = self.db.query(
            func.count(Shareholder.id),
            func.coalesce(func.sum(case((Shareholder.is_active.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(Shareholder.share_count), 0),
            func.coalesce(func.sum(Shareholder.total_share_capital), 0),
        )
        if organization_id is not None:
            query = query.filter(Shareholder.organization_id == organization_id)
        total, active, shares, capital = query.one()
        total = int(total or 0)
        active = int(active or 0)
        return {
            "total_shareholders": total,
            "active_shareholders": active,
            "inactive_shareholders": total - active,
            "total_shares": int(shares or 0),
            "total_share_capital": Decimal(str(capital or 0)).quantize(Decimal("0.01")),
        }

    def eligible_farmers(self, organization_id: int) -> List[Farmer]:
        """Active Farmers of the organization without any Shareholder record."""
        return (
            self.db.query(Farmer)
            .outerjoin(Shareholder, Shareholder.farmer_id == Farmer.id)
            .options(joinedload(Farmer.village))
            .filter(
                Farmer.organization_id == organization_id,
                Farmer.is_active.is_(True),
                Shareholder.id.is_(None),
            )
            .order_by(func.lower(Farmer.farmer_name), Farmer.id)
            .all()
        )

    def get_by_farmer(self, farmer_id: int) -> Optional[Shareholder]:
        return self.db.query(Shareholder).filter(Shareholder.farmer_id == farmer_id).first()
    
    def list_all(self, organization_id: Optional[int] = None) -> List[Shareholder]:
        query = self.db.query(Shareholder).options(
            joinedload(Shareholder.farmer)
        )
        if organization_id is not None:
            query = query.filter(Shareholder.organization_id == organization_id)
        return query.all()

    def count_all(self) -> int:
        return self.db.query(Shareholder).count()

    def count_active(self) -> int:
        return self.db.query(Shareholder).filter(Shareholder.is_active == True).count()

    def count_by_organization(self, organization_id: int) -> int:
        return self.db.query(Shareholder).filter(
            Shareholder.organization_id == organization_id
        ).count()

    def count_active_by_organization(self, organization_id: int) -> int:
        return self.db.query(Shareholder).filter(
            Shareholder.organization_id == organization_id,
            Shareholder.is_active.is_(True),
        ).count()

    def update(self, shareholder: Shareholder, data: dict) -> Shareholder:
        for key, value in data.items():
            if value is not None:
                setattr(shareholder, key, value)
        self.db.commit()
        self.db.refresh(shareholder)
        return shareholder

    def toggle_active(self, shareholder: Shareholder, is_active: bool, commit: bool = True) -> Shareholder:
        shareholder.is_active = is_active
        self.db.flush()
        if commit:
            self.db.commit()
            self.db.refresh(shareholder)
        return shareholder
