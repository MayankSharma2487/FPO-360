from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.master_state import MasterState
from app.models.master_district import MasterDistrict
from app.models.master_block import MasterBlock
from app.models.master_gram_panchayat import MasterGramPanchayat


class MasterLocationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all_states(self) -> List[MasterState]:
        return self.db.query(MasterState).order_by(MasterState.state_name).all()

    def get_state(self, state_id: int):
        return self.db.query(MasterState).filter(MasterState.id == state_id).first()

    def get_districts_by_state(self, state_id: int) -> List[MasterDistrict]:
        return self.db.query(MasterDistrict).filter(
            MasterDistrict.state_id == state_id
        ).order_by(MasterDistrict.district_name).all()

    def get_district(self, district_id: int):
        return self.db.query(MasterDistrict).filter(MasterDistrict.id == district_id).first()

    def get_blocks_by_district(self, district_id: int) -> List[MasterBlock]:
        return self.db.query(MasterBlock).options(joinedload(MasterBlock.district)).filter(
            MasterBlock.district_id == district_id
        ).order_by(MasterBlock.block_name).all()

    def get_block(self, block_id: int):
        return self.db.query(MasterBlock).filter(MasterBlock.id == block_id).first()

    def get_gram_panchayats_by_block(self, block_id: int, organization_id: int, *, include_inactive=False):
        query = self.db.query(MasterGramPanchayat).filter(
            MasterGramPanchayat.block_id == block_id,
            MasterGramPanchayat.organization_id == organization_id,
        )
        if not include_inactive:
            query = query.filter(MasterGramPanchayat.is_active.is_(True))
        return query.order_by(func.lower(MasterGramPanchayat.gram_panchayat_name)).all()

    def get_gram_panchayat(self, gram_panchayat_id: int, organization_id: int | None = None):
        query = self.db.query(MasterGramPanchayat).filter(MasterGramPanchayat.id == gram_panchayat_id)
        if organization_id is not None:
            query = query.filter(MasterGramPanchayat.organization_id == organization_id)
        return query.first()

    def get_duplicate_gram_panchayat(self, block_id: int, organization_id: int, name: str, exclude_id=None):
        query = self.db.query(MasterGramPanchayat).filter(
            MasterGramPanchayat.block_id == block_id,
            MasterGramPanchayat.organization_id == organization_id,
            func.lower(func.trim(MasterGramPanchayat.gram_panchayat_name)) == name.strip().casefold(),
        )
        if exclude_id is not None:
            query = query.filter(MasterGramPanchayat.id != exclude_id)
        return query.first()

    def has_villages(self, gram_panchayat_id: int) -> bool:
        from app.models.village import Village
        return self.db.query(Village.id).filter(Village.gram_panchayat_id == gram_panchayat_id).first() is not None
