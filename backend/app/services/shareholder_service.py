from datetime import date, datetime, time
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.farmer import Farmer
from app.models.shareholder import Shareholder
from app.repositories.farmer_repository import FarmerRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.shareholder_repository import ShareholderRepository
from app.schemas.shareholder import ShareholderCreate, ShareholderUpdate
from app.services.code_allocator import next_global_code

SHAREHOLDER_NO_PREFIX = "SH-"
SHAREHOLDER_NO_LOCK_KEY = 0x46504F0000000002
# shareholders.total_share_capital is Numeric(12, 2).
MAX_SHARE_CAPITAL = Decimal("9999999999.99")
WRITE_ROLES = ("FPO Admin", "Manager")


def _as_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min)


def _as_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    return value


class ShareholderService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ShareholderRepository(db)
        self.farmer_repo = FarmerRepository(db)
        self.org_repo = OrganizationRepository(db)

    # ---------------------------------------------------------------- scoping
    @staticmethod
    def _is_super_admin(current_user) -> bool:
        return current_user.role.name == "Super Admin"

    def _read_scope(self, current_user, requested_org_id=None):
        """Organization filter for reads. Only Super Admin may choose one."""
        if self._is_super_admin(current_user):
            return requested_org_id
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="Shareholder access requires an organization assignment")
        return current_user.organization_id

    def _check_permission(self, current_user, target_org_id: int):
        if self._is_super_admin(current_user):
            return
        if current_user.organization_id is None or current_user.organization_id != target_org_id:
            raise HTTPException(status_code=403, detail="Access denied to other organization")
        if current_user.role.name not in WRITE_ROLES:
            raise HTTPException(status_code=403, detail="Insufficient permissions")

    @staticmethod
    def _ensure_consistent(shareholder: Shareholder, farmer):
        if not farmer or farmer.organization_id != shareholder.organization_id:
            raise HTTPException(
                status_code=409,
                detail="Shareholder and Farmer organization relationship is inconsistent",
            )

    @staticmethod
    def _capital(share_count, share_value) -> Decimal:
        total = (Decimal(share_count) * Decimal(share_value)).quantize(Decimal("0.01"))
        if total > MAX_SHARE_CAPITAL:
            raise HTTPException(status_code=400, detail="Total share capital exceeds the supported limit")
        return total

    def _ensure_certificate_available(self, certificate_no, exclude_id=None):
        if certificate_no and self.repo.certificate_exists(certificate_no, exclude_id=exclude_id):
            raise HTTPException(status_code=409, detail="Share certificate number already exists")

    def _commit(self, conflict_detail: str):
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise HTTPException(status_code=409, detail=conflict_detail)
        except Exception:
            self.db.rollback()
            raise

    # ----------------------------------------------------------- presentation
    @staticmethod
    def serialize(sh: Shareholder) -> dict:
        farmer = sh.farmer
        village = farmer.village if farmer is not None else None
        return {
            "id": sh.id,
            "shareholder_no": sh.shareholder_no,
            "share_certificate_no": sh.share_certificate_no,
            "share_count": sh.share_count,
            "share_value": sh.share_value,
            "total_share_capital": sh.total_share_capital,
            "joining_date": _as_date(sh.joining_date),
            "is_active": sh.is_active,
            "farmer_id": sh.farmer_id,
            "organization_id": sh.organization_id,
            "created_at": sh.created_at,
            "updated_at": sh.updated_at,
            "farmer_name": farmer.farmer_name if farmer else "—",
            "farmer_mobile": farmer.mobile_number if farmer else None,
            "farmer_code": farmer.farmer_code if farmer else None,
            "farmer_is_active": farmer.is_active if farmer else None,
            "village_id": farmer.village_id if farmer else None,
            "village_name": village.village_name if village else None,
        }

    def _reload(self, shareholder_id: int) -> dict:
        self.db.expire_all()
        return self.serialize(self.repo.get_with_farmer(shareholder_id))

    # ------------------------------------------------------------------ writes
    def create_shareholder(self, payload: ShareholderCreate, current_user) -> dict:
        # Lock the Farmer row (PostgreSQL) so two registrations for the same
        # Farmer serialize; the unique farmer_id constraint is the final guard.
        farmer = (
            self.db.query(Farmer)
            .filter(Farmer.id == payload.farmer_id)
            .with_for_update()
            .first()
        )
        if self._is_super_admin(current_user):
            if not farmer:
                raise HTTPException(status_code=400, detail="Invalid farmer for this organization")
            organization_id = farmer.organization_id
        else:
            organization_id = current_user.organization_id
            if organization_id is None:
                raise HTTPException(status_code=403, detail="Shareholder access requires an organization assignment")
            if not farmer or farmer.organization_id != organization_id:
                raise HTTPException(status_code=400, detail="Invalid farmer for this organization")

        if not farmer.is_active:
            raise HTTPException(status_code=400, detail="Inactive farmers cannot be registered as shareholders")
        if self.repo.get_by_farmer(farmer.id):
            raise HTTPException(status_code=400, detail="This farmer is already a shareholder")

        self._ensure_certificate_available(payload.share_certificate_no)
        total_capital = self._capital(payload.share_count, payload.share_value)
        joining_date = payload.joining_date or date.today()

        shareholder_no = next_global_code(
            self.db, Shareholder.shareholder_no, SHAREHOLDER_NO_PREFIX, SHAREHOLDER_NO_LOCK_KEY
        )
        shareholder = Shareholder(
            shareholder_no=shareholder_no,
            share_certificate_no=payload.share_certificate_no,
            share_count=payload.share_count,
            share_value=payload.share_value,
            total_share_capital=total_capital,
            joining_date=_as_datetime(joining_date),
            is_active=payload.is_active,
            farmer_id=farmer.id,
            organization_id=organization_id,
        )
        try:
            self.repo.create(shareholder, commit=False)
            farmer.is_shareholder = bool(payload.is_active)
            farmer.shareholder_no = shareholder.shareholder_no
        except IntegrityError:
            self.db.rollback()
            raise HTTPException(status_code=409, detail="Shareholder registration conflicts with an existing record")
        except Exception:
            self.db.rollback()
            raise
        self._commit("Shareholder registration conflicts with an existing record")
        return self._reload(shareholder.id)

    def update_shareholder(self, shareholder_id: int, payload: ShareholderUpdate, current_user) -> dict:
        shareholder = self.repo.get_by_id(shareholder_id)
        if not shareholder:
            raise HTTPException(status_code=404, detail="Shareholder not found")
        self._check_permission(current_user, shareholder.organization_id)

        farmer = self.farmer_repo.get_by_id(shareholder.farmer_id)
        self._ensure_consistent(shareholder, farmer)

        data = payload.model_dump(exclude_unset=True)
        for required in ("share_count", "share_value", "joining_date", "is_active"):
            if required in data and data[required] is None:
                raise HTTPException(status_code=400, detail=f"{required.replace('_', ' ').capitalize()} is required")

        if "share_certificate_no" in data:
            self._ensure_certificate_available(data["share_certificate_no"], exclude_id=shareholder.id)
            shareholder.share_certificate_no = data["share_certificate_no"]
        if "share_count" in data or "share_value" in data:
            share_count = data.get("share_count", shareholder.share_count)
            share_value = data.get("share_value", shareholder.share_value)
            shareholder.total_share_capital = self._capital(share_count, share_value)
            shareholder.share_count = share_count
            shareholder.share_value = share_value
        if "joining_date" in data:
            shareholder.joining_date = _as_datetime(data["joining_date"])
        if "is_active" in data and data["is_active"] != shareholder.is_active:
            self._apply_status(shareholder, farmer, data["is_active"])

        self._commit("Shareholder update conflicts with an existing record")
        return self._reload(shareholder.id)

    @staticmethod
    def _apply_status(shareholder: Shareholder, farmer, is_active: bool):
        if is_active and not farmer.is_active:
            raise HTTPException(status_code=400, detail="Activate the Farmer before activating the shareholder")
        shareholder.is_active = is_active
        farmer.is_shareholder = is_active
        farmer.shareholder_no = shareholder.shareholder_no

    def toggle_status(self, shareholder_id: int, is_active: bool, current_user) -> dict:
        shareholder = self.repo.get_by_id(shareholder_id)
        if not shareholder:
            raise HTTPException(status_code=404, detail="Shareholder not found")
        self._check_permission(current_user, shareholder.organization_id)
        farmer = self.farmer_repo.get_by_id(shareholder.farmer_id)
        self._ensure_consistent(shareholder, farmer)
        self._apply_status(shareholder, farmer, is_active)
        self._commit("Shareholder status update conflicts with an existing record")
        return self._reload(shareholder.id)

    # ------------------------------------------------------------------- reads
    def get_shareholder(self, shareholder_id: int, current_user) -> dict:
        shareholder = self.repo.get_with_farmer(shareholder_id)
        if not shareholder:
            raise HTTPException(status_code=404, detail="Shareholder not found")
        if not self._is_super_admin(current_user):
            org_id = self._read_scope(current_user)
            if shareholder.organization_id != org_id:
                raise HTTPException(status_code=403, detail="Access denied")
        self._ensure_consistent(shareholder, shareholder.farmer)
        return self.serialize(shareholder)

    def list_shareholders(self, current_user):
        shareholders = self.repo.list_all(self._read_scope(current_user))
        result = []
        for sh in shareholders:
            if sh.farmer and sh.farmer.organization_id != sh.organization_id:
                raise HTTPException(status_code=409, detail="Shareholder and Farmer organization relationship is inconsistent")
            result.append(self.serialize(sh))
        return result

    def paginated_shareholders(self, current_user, *, page, page_size, search=None,
                               is_active=None, village_id=None, organization_id=None):
        org_id = self._read_scope(current_user, organization_id)
        rows, total = self.repo.search_page(
            org_id, page=page, page_size=page_size, search=search,
            is_active=is_active, village_id=village_id,
        )
        items = []
        for sh in rows:
            self._ensure_consistent(sh, sh.farmer)
            items.append(self.serialize(sh))
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def summary(self, current_user, organization_id=None) -> dict:
        return self.repo.summary(self._read_scope(current_user, organization_id))

    def eligible_farmers(self, current_user, organization_id=None):
        org_id = self._read_scope(current_user, organization_id)
        if org_id is None:
            org_id = current_user.organization_id
        if org_id is None:
            raise HTTPException(status_code=400, detail="Select an organization to list eligible farmers")
        return [
            {
                "id": farmer.id,
                "farmer_code": farmer.farmer_code,
                "farmer_name": farmer.farmer_name,
                "mobile_number": farmer.mobile_number,
                "village_id": farmer.village_id,
                "village_name": farmer.village.village_name if farmer.village else None,
            }
            for farmer in self.repo.eligible_farmers(org_id)
        ]
