from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.farmer import Farmer
from app.repositories.farmer_repository import FarmerRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.village_repository import VillageRepository
from app.schemas.farmer import FarmerCreate, FarmerUpdate
from app.models.shareholder import Shareholder
from app.repositories.shareholder_repository import ShareholderRepository
from decimal import Decimal
from app.services.code_allocator import next_global_code


class FarmerService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = FarmerRepository(db)
        self.org_repo = OrganizationRepository(db)
        self.village_repo = VillageRepository(db)
        self.shareholder_repo = ShareholderRepository(db)

    def _create_shareholder_link(self, farmer: Farmer, share_count, share_value, joining_date=None):
        if not share_count or not share_value:
            raise HTTPException(400, "Share count and share value are required to create a shareholder record")
        existing = self.shareholder_repo.get_by_farmer(farmer.id)
        if existing:
            existing.is_active = True
            existing.share_count = share_count
            existing.share_value = Decimal(share_value)
            existing.total_share_capital = Decimal(share_count) * Decimal(share_value)
            if joining_date is not None:
                existing.joining_date = joining_date
            farmer.shareholder_no = existing.shareholder_no
            return existing
        shareholder_no = farmer.shareholder_no or next_global_code(
            self.db, Shareholder.shareholder_no, "SH-", 0x46504F0000000002
        )
        farmer.shareholder_no = shareholder_no
        shareholder = Shareholder(
            shareholder_no=shareholder_no,
            share_count=share_count,
            share_value=Decimal(share_value),
            total_share_capital=Decimal(share_count) * Decimal(share_value),
            joining_date=joining_date,
            is_active=True,
            farmer_id=farmer.id,
            organization_id=farmer.organization_id,
        )
        self.db.add(shareholder)
        return shareholder

    def _check_permission(self, current_user, target_org_id: int):
        if current_user.role.name == "Super Admin":
            return
        if current_user.organization_id != target_org_id:
            raise HTTPException(status_code=403, detail="Access denied to other organization")
        if current_user.role.name not in ["FPO Admin", "Manager"]:
            raise HTTPException(status_code=403, detail="Insufficient permissions")

    def create_farmer(self, payload: FarmerCreate, current_user) -> Farmer:
        if current_user.role.name != "Super Admin":
            payload.organization_id = current_user.organization_id

        if not payload.organization_id:
            raise HTTPException(status_code=400, detail="Organization ID required")

        org = self.org_repo.get_by_id(payload.organization_id)
        if not org:
            raise HTTPException(status_code=404, detail="Organization not found")

        if payload.village_id:
            village = self.village_repo.get_by_id(payload.village_id)
            if not village or village.organization_id != payload.organization_id:
                raise HTTPException(status_code=400, detail="Invalid village for this organization")

        # Auto-generate farmer code
        if not payload.farmer_code or payload.farmer_code.strip() == "":
            payload.farmer_code = next_global_code(
                self.db, Farmer.farmer_code, "FARM-", 0x46504F0000000001
            )

        values = payload.model_dump(exclude={"share_count", "share_value", "joining_date"})
        try:
            new_farmer = Farmer(**values)
            self.repo.create(new_farmer, commit=False)
            if new_farmer.is_shareholder:
                self._create_shareholder_link(new_farmer, payload.share_count, payload.share_value, payload.joining_date)
            self.db.commit()
            self.db.refresh(new_farmer)
            return new_farmer
        except Exception:
            self.db.rollback()
            raise

    def update_farmer(self, farmer_id: int, payload: FarmerUpdate, current_user) -> Farmer:
        farmer = self.repo.get_by_id(farmer_id)
        if not farmer:
            raise HTTPException(status_code=404, detail="Farmer not found")

        self._check_permission(current_user, farmer.organization_id)

        update_data = payload.model_dump(exclude_unset=True)
        share_count = update_data.pop("share_count", None)
        share_value = update_data.pop("share_value", None)
        joining_date = update_data.pop("joining_date", None)
        try:
            self.repo.update(farmer, update_data, commit=False)
            shareholder = self.shareholder_repo.get_by_farmer(farmer.id)
            if farmer.is_shareholder:
                if shareholder:
                    shareholder.is_active = True
                    if share_count is not None:
                        shareholder.share_count = share_count
                    if share_value is not None:
                        shareholder.share_value = Decimal(share_value)
                    if joining_date is not None:
                        shareholder.joining_date = joining_date
                    shareholder.total_share_capital = Decimal(shareholder.share_count) * Decimal(shareholder.share_value)
                    farmer.shareholder_no = shareholder.shareholder_no
                else:
                    self._create_shareholder_link(farmer, share_count, share_value, joining_date)
            elif shareholder and shareholder.is_active:
                shareholder.is_active = False
            self.db.commit()
            self.db.refresh(farmer)
            return farmer
        except Exception:
            self.db.rollback()
            raise

    def toggle_farmer_status(self, farmer_id: int, is_active: bool, current_user) -> Farmer:
        farmer = self.repo.get_by_id(farmer_id)
        if not farmer:
            raise HTTPException(status_code=404, detail="Farmer not found")
        self._check_permission(current_user, farmer.organization_id)
        return self.repo.toggle_active(farmer, is_active)

    def list_farmers(self, current_user):
        if current_user.role.name == "Super Admin":
            farmers = self.repo.list_all()
        else:
            farmers = self.repo.list_all(current_user.organization_id)
        for farmer in farmers:
            farmer.village_name = farmer.village.village_name if farmer.village else None
        return farmers
