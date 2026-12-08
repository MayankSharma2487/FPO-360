from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.master_gram_panchayat import MasterGramPanchayat
from app.schemas.master_location import MasterGramPanchayatCreate, MasterGramPanchayatUpdate
from app.repositories.master_location_repository import MasterLocationRepository


class MasterLocationService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = MasterLocationRepository(db)

    def get_all_states(self):
        return self.repo.get_all_states()

    def get_districts_by_state(self, state_id: int):
        return self.repo.get_districts_by_state(state_id)

    def get_blocks_by_district(self, district_id: int):
        return self.repo.get_blocks_by_district(district_id)

    @staticmethod
    def _organization_id(current_user, requested_org_id=None, *, write=False):
        role = current_user.role.name
        if write and role not in ("Super Admin", "FPO Admin", "Manager"):
            raise HTTPException(status_code=403, detail="Insufficient permissions to manage Gram Panchayats")
        if role == "Super Admin":
            if requested_org_id is None:
                raise HTTPException(status_code=400, detail="Organization context is required")
            return requested_org_id
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="Gram Panchayat access requires an organization assignment")
        return current_user.organization_id

    @staticmethod
    def _normalized_name(value: str):
        return " ".join(value.split())

    def get_gram_panchayats_by_block(self, block_id: int, current_user, organization_id=None):
        org_id = self._organization_id(current_user, organization_id)
        if not self.repo.get_block(block_id):
            raise HTTPException(status_code=404, detail="Block not found")
        return self.repo.get_gram_panchayats_by_block(block_id, org_id)

    def create_gram_panchayat(self, payload: MasterGramPanchayatCreate, current_user, organization_id=None):
        org_id = self._organization_id(current_user, organization_id, write=True)
        if not self.repo.get_block(payload.block_id):
            raise HTTPException(status_code=404, detail="Block not found")
        name = self._normalized_name(payload.gram_panchayat_name)
        if len(name) < 2:
            raise HTTPException(status_code=422, detail="Gram Panchayat name must contain at least two non-space characters")
        if self.repo.get_duplicate_gram_panchayat(payload.block_id, org_id, name):
            raise HTTPException(status_code=409, detail="Gram Panchayat already exists in this organization and Block")
        item = MasterGramPanchayat(
            gram_panchayat_name=name, block_id=payload.block_id,
            organization_id=org_id, is_active=True,
        )
        try:
            self.db.add(item)
            self.db.commit()
            self.db.refresh(item)
            return item
        except IntegrityError as exc:
            self.db.rollback()
            if "uq_gp_org_block_name_lower" in str(exc.orig):
                raise HTTPException(status_code=409, detail="Gram Panchayat already exists in this organization and Block") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

    def update_gram_panchayat(self, gp_id: int, payload: MasterGramPanchayatUpdate, current_user, organization_id=None):
        org_id = self._organization_id(current_user, organization_id, write=True)
        item = self.repo.get_gram_panchayat(gp_id, org_id)
        if not item:
            raise HTTPException(status_code=404, detail="Gram Panchayat not found")
        name = self._normalized_name(payload.gram_panchayat_name)
        if len(name) < 2:
            raise HTTPException(status_code=422, detail="Gram Panchayat name must contain at least two non-space characters")
        if self.repo.get_duplicate_gram_panchayat(item.block_id, org_id, name, exclude_id=item.id):
            raise HTTPException(status_code=409, detail="Gram Panchayat already exists in this organization and Block")
        item.gram_panchayat_name = name
        try:
            self.db.commit()
            self.db.refresh(item)
            return item
        except IntegrityError as exc:
            self.db.rollback()
            if "uq_gp_org_block_name_lower" in str(exc.orig):
                raise HTTPException(status_code=409, detail="Gram Panchayat already exists in this organization and Block") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

    def toggle_gram_panchayat_status(self, gp_id: int, is_active: bool, current_user, organization_id=None):
        org_id = self._organization_id(current_user, organization_id, write=True)
        item = self.repo.get_gram_panchayat(gp_id, org_id)
        if not item:
            raise HTTPException(status_code=404, detail="Gram Panchayat not found")
        if not is_active and self.repo.has_villages(item.id):
            raise HTTPException(status_code=409, detail="Gram Panchayat is referenced by villages and cannot be deactivated")
        item.is_active = is_active
        self.db.commit()
        self.db.refresh(item)
        return item
