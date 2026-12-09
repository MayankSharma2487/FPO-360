from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.village import Village
from app.repositories.village_repository import VillageRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.master_location_repository import MasterLocationRepository
from app.schemas.village import VillageCreate, VillageUpdate
from app.services.code_allocator import next_global_code


class VillageService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = VillageRepository(db)
        self.org_repo = OrganizationRepository(db)
        self.location_repo = MasterLocationRepository(db)

    def _check_permission(self, current_user, target_org_id: int):
        if current_user.role.name == "Super Admin":
            return
        if current_user.organization_id != target_org_id:
            raise HTTPException(status_code=403, detail="Access denied to other organization")
        if current_user.role.name not in ["FPO Admin", "Manager"]:
            raise HTTPException(status_code=403, detail="Insufficient permissions")

    @staticmethod
    def _organization_id(current_user):
        if current_user.role.name == "Super Admin":
            return None
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="Village access requires an organization assignment")
        return current_user.organization_id

    @staticmethod
    def _village_name(value):
        name = " ".join(value.split())
        if len(name) < 2:
            raise HTTPException(status_code=422, detail="Village name must contain at least two non-space characters")
        return name

    @staticmethod
    def _duplicate_error(exc):
        message = str(getattr(exc, "orig", exc))
        if "uq_villages_gp_lower_name" in message or "uq_village_gp_name" in message:
            return HTTPException(status_code=409, detail="Village already exists in this Gram Panchayat")
        return None

    @staticmethod
    def _location_labels(state_id, district_id, block_id, gram_panchayat_id, locations, organization_id):
        state = locations.get_state(state_id)
        district = locations.get_district(district_id)
        block = locations.get_block(block_id)
        gram_panchayat = locations.get_gram_panchayat(gram_panchayat_id, organization_id)
        if not state or not district or district.state_id != state.id:
            raise HTTPException(status_code=400, detail="District does not belong to the selected state")
        if not block or block.district_id != district.id:
            raise HTTPException(status_code=400, detail="Block does not belong to the selected district")
        if (not gram_panchayat or gram_panchayat.organization_id != organization_id
                or not gram_panchayat.is_active or gram_panchayat.block_id != block.id):
            raise HTTPException(status_code=400, detail="Select an active Gram Panchayat in this organization and Block")
        return state, district, block, gram_panchayat

    def create_village(self, payload: VillageCreate, current_user) -> Village:
        if current_user.role.name != "Super Admin":
            payload.organization_id = current_user.organization_id

        if not payload.organization_id:
            raise HTTPException(status_code=400, detail="Organization ID required")

        org = self.org_repo.get_by_id(payload.organization_id)
        if not org:
            raise HTTPException(status_code=404, detail="Organization not found")

        state, district, block, gram_panchayat = self._location_labels(
            payload.state_id, payload.district_id, payload.block_id,
            payload.gram_panchayat_id, self.location_repo, payload.organization_id,
        )
        village_name = self._village_name(payload.village_name)
        if self.repo.get_duplicate(gram_panchayat.id, village_name):
            raise HTTPException(status_code=409, detail="Village already exists in this Gram Panchayat")
        village_code = next_global_code(
            self.db, Village.village_code, "VIL-", 0x46504F0000000003
        )
        new_village = Village(
            village_code=village_code,
            village_name=village_name,
            state=state.state_name,
            district=district.district_name,
            block=block.block_name,
            state_id=state.id,
            district_id=district.id,
            block_id=block.id,
            gram_panchayat_id=gram_panchayat.id,
            pin_code=payload.pin_code,
            organization_id=payload.organization_id,
        )
        try:
            self.db.add(new_village)
            self.db.commit()
            self.db.refresh(new_village)
            return new_village
        except IntegrityError as exc:
            self.db.rollback()
            duplicate_error = self._duplicate_error(exc)
            if duplicate_error:
                raise duplicate_error from exc
            raise
        except Exception:
            self.db.rollback()
            raise

    def update_village(self, village_id: int, payload: VillageUpdate, current_user) -> Village:
        organization_id = self._organization_id(current_user)
        village = self.repo.get_by_id(village_id, organization_id=organization_id)
        if not village:
            raise HTTPException(status_code=404, detail="Village not found")

        self._check_permission(current_user, village.organization_id)
        state, district, block, gram_panchayat = self._location_labels(
            payload.state_id, payload.district_id, payload.block_id,
            payload.gram_panchayat_id, self.location_repo, village.organization_id,
        )
        village_name = self._village_name(payload.village_name)
        if self.repo.get_duplicate(gram_panchayat.id, village_name, exclude_id=village.id):
            raise HTTPException(status_code=409, detail="Village already exists in this Gram Panchayat")
        update_data = {
            "village_name": village_name,
            "state": state.state_name,
            "district": district.district_name,
            "block": block.block_name,
            "state_id": state.id,
            "district_id": district.id,
            "block_id": block.id,
            "gram_panchayat_id": gram_panchayat.id,
            "pin_code": payload.pin_code,
        }
        try:
            return self.repo.update(village, update_data)
        except IntegrityError as exc:
            self.db.rollback()
            duplicate_error = self._duplicate_error(exc)
            if duplicate_error:
                raise duplicate_error from exc
            raise

    def toggle_village_status(self, village_id: int, is_active: bool, current_user) -> Village:
        organization_id = self._organization_id(current_user)
        village = self.repo.get_by_id(village_id, organization_id=organization_id)
        if not village:
            raise HTTPException(status_code=404, detail="Village not found")
        self._check_permission(current_user, village.organization_id)
        return self.repo.toggle_active(village, is_active)

    def list_villages(self, current_user):
        return self.repo.list_all(self._organization_id(current_user))

    def get_village(self, village_id: int, current_user):
        organization_id = self._organization_id(current_user)
        village = self.repo.get_by_id(village_id, organization_id=organization_id)
        if not village:
            raise HTTPException(status_code=404, detail="Village not found")
        return village
