from decimal import Decimal
from fastapi import HTTPException

from app.models.account import Account
from app.schemas.journal import FinanceVoucherCreate, JournalCreate, JournalLineIn
from app.services.finance_service_base import FinanceServiceBase
from app.services.journal_service import JournalService


class FinanceVoucherService(FinanceServiceBase):
    def create(self, user, payload: FinanceVoucherCreate):
        organization_id = self._org(user)
        if payload.voucher_type == "CONTRA":
            if not payload.source_account_id or not payload.destination_account_id:
                raise HTTPException(400, "Select both source and destination cash/bank accounts")
            account_ids = {payload.source_account_id, payload.destination_account_id}
            if len(account_ids) != 2:
                raise HTTPException(400, "Source and destination accounts must differ")
        else:
            if not payload.cash_bank_account_id or not payload.counter_account_id:
                raise HTTPException(400, "Select a cash/bank account and a counter-account")
            account_ids = {payload.cash_bank_account_id, payload.counter_account_id}

        accounts = self.db.query(Account).filter(
            Account.organization_id == organization_id,
            Account.id.in_(account_ids),
        ).with_for_update(read=True).all()
        by_id = {account.id: account for account in accounts}
        if len(by_id) != len(account_ids) or any(not account.is_active for account in by_id.values()):
            raise HTTPException(400, "One or more selected accounts are invalid or inactive")

        amount = Decimal(payload.amount).quantize(Decimal("0.01"))
        lines: list[JournalLineIn]
        if payload.voucher_type == "CONTRA":
            source = by_id[payload.source_account_id]
            destination = by_id[payload.destination_account_id]
            if any(a.account_type != "Asset" or a.account_subtype not in ("CASH", "BANK") for a in (source, destination)):
                raise HTTPException(400, "Contra transfers require Cash/Bank asset accounts")
            lines = [
                JournalLineIn(account_id=destination.id, debit=amount),
                JournalLineIn(account_id=source.id, credit=amount),
            ]
        else:
            cash = by_id[payload.cash_bank_account_id]
            counter = by_id[payload.counter_account_id]
            if cash.account_type != "Asset" or cash.account_subtype not in ("CASH", "BANK"):
                raise HTTPException(400, "Select an active Cash or Bank asset account")
            if counter.account_subtype in ("CASH", "BANK"):
                raise HTTPException(400, "Cash and bank transfers must use a Contra Voucher")
            party_type = payload.party_type
            party_id = payload.party_id
            if payload.voucher_type == "RECEIPT":
                lines = [
                    JournalLineIn(account_id=cash.id, debit=amount),
                    JournalLineIn(account_id=counter.id, credit=amount, party_type=party_type, party_id=party_id),
                ]
            else:
                if counter.system_key == "ACCOUNTS_PAYABLE_FARMERS":
                    raise HTTPException(400, "Record farmer procurement settlements through the canonical Procurement Payment workflow")
                if counter.account_type == "Income":
                    raise HTTPException(400, "A payment cannot debit an Income account")
                lines = [
                    JournalLineIn(account_id=counter.id, debit=amount, party_type=party_type, party_id=party_id),
                    JournalLineIn(account_id=cash.id, credit=amount),
                ]

        try:
            return JournalService(self.db).create_journal(user, JournalCreate(
                entry_date=payload.entry_date,
                financial_year_id=payload.financial_year_id,
                narration=payload.narration.strip(),
                voucher_type=payload.voucher_type,
                payment_method=payload.payment_method,
                reference_number=payload.reference_number,
                idempotency_key=payload.idempotency_key,
                lines=lines,
            ))
        except Exception:
            self.db.rollback()
            raise
