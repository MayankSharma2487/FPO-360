from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.organization import Organization
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.organization import OrganizationCreate, OrganizationUpdate
from app.models.master_state import MasterState
from app.models.master_district import MasterDistrict
from app.models.master_block import MasterBlock


class OrganizationService:

    def __init__(self, db: Session):
        self.db = db
        self.repo = OrganizationRepository(db)

    def _apply_location(self, values: dict, current=None):
        location_keys = {"state_id", "district_id", "block_id"}
        if not location_keys.intersection(values):
            if current is not None and "state" in values and values["state"] != current.state:
                values.update(state_id=None, district_id=None, block_id=None)
            elif current is not None and "district" in values and values["district"] != current.district:
                values.update(district_id=None, block_id=None)
            return values
        if current is None and all(values.get(key) is None for key in location_keys):
            return values
        state_id = values.get("state_id", getattr(current, "state_id", None))
        district_id = values.get("district_id", getattr(current, "district_id", None))
        block_id = values.get("block_id", getattr(current, "block_id", None))
        if "state_id" in values and values["state_id"] != getattr(current, "state_id", None):
            if "district_id" not in values:
                district_id = None
                values["district_id"] = None
            if "block_id" not in values:
                block_id = None
                values["block_id"] = None
        elif "district_id" in values and values["district_id"] != getattr(current, "district_id", None) and "block_id" not in values:
            block_id = None
            values["block_id"] = None
        state = self.db.query(MasterState).filter(MasterState.id == state_id).first() if state_id is not None else None
        district = self.db.query(MasterDistrict).filter(MasterDistrict.id == district_id).first() if district_id is not None else None
        block = self.db.query(MasterBlock).filter(MasterBlock.id == block_id).first() if block_id is not None else None
        if state_id is not None and state is None:
            raise HTTPException(status_code=422, detail="Selected State does not exist")
        if district_id is not None and (district is None or district.state_id != state_id):
            raise HTTPException(status_code=422, detail="Selected District does not belong to the selected State")
        if block_id is not None and (block is None or block.district_id != district_id):
            raise HTTPException(status_code=422, detail="Selected Block does not belong to the selected District")
        if "state_id" in values:
            values["state"] = state.state_name if state else None
        if "district_id" in values:
            values["district"] = district.district_name if district else None
        return values

    def create_organization(self, payload: OrganizationCreate) -> Organization:

        existing = self.repo.get_by_registration_number(
            payload.registration_number
        )

        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization with this registration number already exists"
            )

        data = self._apply_location(payload.model_dump())
        organization = Organization(**data)

        return self.repo.create(organization)

    def get_organization(self, organization_id: int) -> Organization:

        organization = self.repo.get_by_id(organization_id)

        if not organization:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found"
            )

        return organization

    def list_organizations(self):
        return self.repo.list_all()

    def update_organization(
        self,
        organization_id: int,
        payload: OrganizationUpdate
    ) -> Organization:

        organization = self.get_organization(organization_id)

        update_data = payload.model_dump(exclude_unset=True)

        if "registration_number" in update_data:
            existing = self.repo.get_by_registration_number(
                update_data["registration_number"]
            )

            if existing and existing.id != organization_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Organization with this registration number already exists"
                )

        if not update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields provided for update"
            )

        update_data = self._apply_location(update_data, organization)
        return self.repo.update(organization, update_data)
