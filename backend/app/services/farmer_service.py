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
from sqlalchemy.orm.attributes import set_committed_value
from app.services.farmer_classification import classify_area_acres
from app.services.code_allocator import next_global_code


class FarmerService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = FarmerRepository(db)
        self.org_repo = OrganizationRepository(db)
        self.village_repo = VillageRepository(db)
        self.shareholder_repo = ShareholderRepository(db)

    @staticmethod
    def _present_category(farmer):
        set_committed_value(farmer, "farmer_category", classify_area_acres(farmer.total_cultivated_area_acres))
        return farmer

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

    def _organization_id(self, current_user):
        if current_user.role.name == "Super Admin":
            return None
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="Farmer access requires an organization assignment")
        return current_user.organization_id

    def _validate_village(self, village_id, organization_id):
        village = self.village_repo.get_by_id(village_id, organization_id=organization_id)
        if not village or not village.is_active:
            raise HTTPException(status_code=400, detail="Select an active village in this organization")

    @staticmethod
    def _validate_land_values(ownership, owned, leased, cultivated, explanation):
        if ownership not in {"OWNED", "LEASED", "BOTH", "NO_LAND"}:
            raise HTTPException(status_code=400, detail="Land ownership type is required")
        owned = Decimal(owned) if owned is not None else None
        leased = Decimal(leased) if leased is not None else None
        cultivated = Decimal(cultivated) if cultivated is not None else None
        if cultivated is None:
            raise HTTPException(status_code=400, detail="Total cultivated area is required")
        if ownership == "NO_LAND":
            owned = leased = Decimal(0)
        elif ownership == "OWNED":
            if owned is None or (leased not in (None, Decimal(0))):
                raise HTTPException(status_code=400, detail="Owned land requires an owned area and zero leased area")
            leased = Decimal(0)
        elif ownership == "LEASED":
            if leased is None or (owned not in (None, Decimal(0))):
                raise HTTPException(status_code=400, detail="Leased land requires a leased area and zero owned area")
            owned = Decimal(0)
        elif owned is None or leased is None:
            raise HTTPException(status_code=400, detail="Both owned and leased areas are required for Both")

        differs = cultivated != owned + leased
        explanation = (explanation or "").strip()
        if differs and not explanation:
            raise HTTPException(status_code=400, detail="Explain why cultivated area differs from owned plus leased area")
        return {
            "land_ownership_type": ownership,
            "owned_land_acres": owned,
            "leased_land_acres": leased,
            "total_cultivated_area_acres": cultivated,
            "land_area_explanation": explanation or None,
        }

    def create_farmer(self, payload: FarmerCreate, current_user) -> Farmer:
        if current_user.role.name != "Super Admin":
            payload.organization_id = current_user.organization_id

        if not payload.organization_id:
            raise HTTPException(status_code=400, detail="Organization ID required")

        org = self.org_repo.get_by_id(payload.organization_id)
        if not org:
            raise HTTPException(status_code=404, detail="Organization not found")

        if not payload.village_id:
            raise HTTPException(status_code=400, detail="Village is required")
        self._validate_village(payload.village_id, payload.organization_id)

        land_values = self._validate_land_values(
            payload.land_ownership_type,
            payload.owned_land_acres,
            payload.leased_land_acres,
            payload.total_cultivated_area_acres,
            payload.land_area_explanation,
        )

        # Auto-generate farmer code
        if not payload.farmer_code or payload.farmer_code.strip() == "":
            payload.farmer_code = next_global_code(
                self.db, Farmer.farmer_code, "FARM-", 0x46504F0000000001
            )

        values = payload.model_dump(exclude={"share_count", "share_value", "joining_date", "shareholder_no"})
        values.update(land_values)
        values.pop("farmer_category", None)
        values["farmer_category"] = classify_area_acres(land_values["total_cultivated_area_acres"])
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
        organization_id = self._organization_id(current_user)
        farmer = self.repo.get_by_id(farmer_id, organization_id=organization_id)
        if not farmer:
            raise HTTPException(status_code=404, detail="Farmer not found")

        self._check_permission(current_user, farmer.organization_id)

        update_data = payload.model_dump(exclude_unset=True)
        update_data.pop("farmer_category", None)
        share_count = update_data.pop("share_count", None)
        share_value = update_data.pop("share_value", None)
        joining_date = update_data.pop("joining_date", None)
        land_fields = {
            "land_ownership_type", "owned_land_acres", "leased_land_acres",
            "total_cultivated_area_acres", "land_area_explanation",
        }
        if land_fields.intersection(update_data):
            merged_land = self._validate_land_values(
                update_data.get("land_ownership_type", farmer.land_ownership_type),
                update_data.get("owned_land_acres", farmer.owned_land_acres),
                update_data.get("leased_land_acres", farmer.leased_land_acres),
                update_data.get("total_cultivated_area_acres", farmer.total_cultivated_area_acres),
                update_data.get("land_area_explanation", farmer.land_area_explanation),
            )
            update_data.update(merged_land)
            update_data["farmer_category"] = classify_area_acres(merged_land["total_cultivated_area_acres"])
        if "village_id" in update_data:
            if update_data["village_id"] is None:
                raise HTTPException(status_code=400, detail="Village is required")
            self._validate_village(update_data["village_id"], farmer.organization_id)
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
            return self._present_category(farmer)
        except Exception:
            self.db.rollback()
            raise

    def toggle_farmer_status(self, farmer_id: int, is_active: bool, current_user) -> Farmer:
        farmer = self.repo.get_by_id(farmer_id, organization_id=self._organization_id(current_user))
        if not farmer:
            raise HTTPException(status_code=404, detail="Farmer not found")
        self._check_permission(current_user, farmer.organization_id)
        return self._present_category(self.repo.toggle_active(farmer, is_active))

    def list_farmers(self, current_user):
        farmers = self.repo.list_all(self._organization_id(current_user))
        for farmer in farmers:
            farmer.village_name = farmer.village.village_name if farmer.village else None
            self._present_category(farmer)
        return farmers

    def paginated_farmers(self, current_user, *, page, page_size, search=None, village_id=None,
                          is_active=None, gender=None, is_shareholder=None, farmer_category=None,
                          organization_id=None):
        org_id = self._organization_id(current_user)
        if org_id is None:
            org_id = organization_id
        rows, total = self.repo.search_page(
            org_id, page=page, page_size=page_size, search=search,
            village_id=village_id, is_active=is_active, gender=gender,
            is_shareholder=is_shareholder, farmer_category=farmer_category,
        )
        for farmer in rows:
            farmer.village_name = farmer.village.village_name if farmer.village else None
            self._present_category(farmer)
        return {"items": rows, "total": total, "page": page, "page_size": page_size}

    def farmer_details(self, farmer_id: int, current_user):
        farmer = self.repo.get_by_id(
            farmer_id, organization_id=self._organization_id(current_user), details=True
        )
        if not farmer:
            raise HTTPException(status_code=404, detail="Farmer not found")
        farmer.village_name = farmer.village.village_name if farmer.village else None
        return self._present_category(farmer)
