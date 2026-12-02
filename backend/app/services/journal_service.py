from datetime import datetime, timezone, date
from decimal import Decimal
import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import func, Integer, case, text
from sqlalchemy.orm import joinedload
from app.models.financial_year import FinancialYear
from app.models.account import Account
from app.models.journal import JournalEntry, JournalLine
from app.models.customer import Customer
from app.models.farmer import Farmer
from app.models.payment import Payment
from app.services.finance_service_base import FinanceServiceBase
from app.schemas.journal import JournalLineIn, JournalCreate

class JournalService(FinanceServiceBase):
    def journals(self,user): return self.journal_repository.list_for_organization(self._org(user))

    def journal(self,user,id):
      j=self.journal_repository.get(self._org(user),id)
      if not j: raise HTTPException(404,"Journal not found")
      return j

    def create_journal(self,user,p, *, commit=True):
        org = self._org(user)
        if len(p.lines) < 2:
            raise HTTPException(400, "Journal must contain at least two lines")
        if any((line.debit > 0) == (line.credit > 0) for line in p.lines):
            raise HTTPException(400, "Each line must have exactly one positive debit or credit")
        if sum((line.debit for line in p.lines), Decimal(0)) != sum((line.credit for line in p.lines), Decimal(0)):
            raise HTTPException(400, "Journal debits and credits must balance")
        try:
            payload_hash = hashlib.sha256(json.dumps(
                p.model_dump(exclude={"idempotency_key"}), sort_keys=True, default=str
            ).encode("utf-8")).hexdigest()
            if p.idempotency_key:
                # A transaction-scoped advisory lock serializes only this key.
                # It avoids an organization-row lock that could invert the
                # financial-year trigger's lock order. The unique constraint is
                # still the final safeguard if a caller races outside PostgreSQL.
                if self.db.get_bind().dialect.name == "postgresql":
                    lock_key = int.from_bytes(
                        hashlib.blake2b(f"{org}:{p.idempotency_key}".encode("utf-8"), digest_size=8).digest(),
                        byteorder="big", signed=True,
                    )
                    self.db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})
                existing = self.journal_repository.get_by_idempotency_key(org, p.idempotency_key)
                if existing:
                    if existing.idempotency_hash != payload_hash:
                        raise HTTPException(409, "Idempotency key was already used with a different journal")
                    return existing
            fy = self.financial_year_repository.get(org, p.financial_year_id, for_update=True)
            if not fy:
                raise HTTPException(400, "Invalid financial year")
            if fy.is_locked:
                raise HTTPException(400, "Financial year is locked")
            if not fy.start_date <= p.entry_date <= fy.end_date:
                raise HTTPException(400, "Entry date is outside the financial year")
            ids = {line.account_id for line in p.lines}
            accounts = {account.id: account for account in self.journal_repository.active_accounts(org, ids)}
            if len(accounts) != len(ids) or any(not account.is_active for account in accounts.values()):
                raise HTTPException(400, "Invalid or inactive account")
            for line in p.lines:
                account = accounts[line.account_id]
                if (line.party_type is None) != (line.party_id is None):
                    raise HTTPException(400, "Party type and party id must both be supplied")
                expected = "CUSTOMER" if account.system_key == "ACCOUNTS_RECEIVABLE" else "FARMER" if account.system_key == "ACCOUNTS_PAYABLE_FARMERS" else None
                if expected and line.party_type != expected:
                    raise HTTPException(400, "This account requires a matching party")
                if line.party_type and line.party_type != expected:
                    raise HTTPException(400, "Party information is not allowed on this account")
                if line.party_type:
                    model = Customer if line.party_type == "CUSTOMER" else Farmer
                    if not self.journal_repository.party_exists(model, line.party_id, org):
                        raise HTTPException(400, "Invalid party for organization")
            prefix = f"JV-{fy.start_date.year}-{str(fy.end_date.year)[-2:]}-"
            sequence = self.journal_repository.next_number(org, fy.id, prefix)
            entry = JournalEntry(organization_id=org, journal_no=f"{prefix}{sequence:05d}",
                entry_date=p.entry_date, financial_year_id=fy.id, narration=p.narration,
                source_type=p.source_type, source_id=None,
                voucher_type="OPENING" if p.source_type == "OPENING" else p.voucher_type,
                payment_method=p.payment_method, reference_number=p.reference_number,
                idempotency_key=p.idempotency_key, idempotency_hash=payload_hash if p.idempotency_key else None,
                status="Draft", created_by=user.id)
            entry.lines = [JournalLine(organization_id=org, line_no=i, account_id=line.account_id,
                debit=line.debit, credit=line.credit, party_type=line.party_type,
                party_id=line.party_id, line_narration=line.line_narration)
                for i, line in enumerate(p.lines, 1)]
            self.journal_repository.add_draft(entry)
            entry.status = "Posted"
            # Flush the status change before commit so deferred constraint trigger sees "Posted"
            self.db.flush()
            if commit:
                self.db.commit()
                self.db.refresh(entry)
            return entry
        except Exception as exc:
            self.db.rollback()
            if isinstance(exc, HTTPException):
                raise
            raise HTTPException(409, "Journal could not be posted")

    def void(self,user,id,reason):
      j=self.journal_repository.get(self._org(user),id,for_update=True)
      if not j: raise HTTPException(404,"Journal not found")
      if j.source_type not in ("MANUAL","OPENING"): raise HTTPException(400,"Only manual and opening journals can be voided")
      if j.status=="Void": raise HTTPException(400,"Journal is already void")
      fy=self.financial_year_repository.get(self._org(user),j.financial_year_id,for_update=True)
      if fy.is_locked: raise HTTPException(400,"Financial year is locked")
      if j.status!="Posted": raise HTTPException(400,"Only posted journals can be voided")
      if not reason or not reason.strip(): raise HTTPException(400,"A void reason is required")
      journal_id=j.id
      linked_payment = self.db.query(Payment).filter_by(
          organization_id=self._org(user), journal_entry_id=journal_id
      ).with_for_update().first()
      if linked_payment:
          linked_payment.status = "Voided"
      j.status="Void"; j.voided_by=user.id; j.voided_at=datetime.now(timezone.utc); j.void_reason=reason.strip(); self.db.commit()
      return self.journal_repository.get(self._org(user), journal_id)

    def reverse(self, user, id, reversal_reason: str, reversal_date: date | None = None, idempotency_key: str | None = None, *, commit=True):
        """Create a reversal journal entry with mirrored debit/credit lines.

        Posts a NEW journal entry — does not mutate the original posted journal,
        respecting the finance_protect_journal trigger constraint.
        """
        if not reversal_reason or not reversal_reason.strip():
            raise HTTPException(400, "A reversal reason is required")
        src = self.journal_repository.get(self._org(user), id, for_update=True)
        if not src: raise HTTPException(404, "Journal not found")
        if src.status != "Posted": raise HTTPException(400, "Only posted journals can be reversed")
        fy = self.financial_year_repository.get(self._org(user), src.financial_year_id, for_update=True)
        if not fy: raise HTTPException(400, "Financial year not found")
        if fy.is_locked: raise HTTPException(400, "Financial year is locked")
        # Reversal date must be in an open FY (could be the next one); if not supplied, use today
        date_to_use = reversal_date or date.today()
        target_fy = self.financial_year_repository.by_date(self._org(user), date_to_use)
        if not target_fy: raise HTTPException(400, "Specified reversal date is outside any financial year")
        if target_fy.is_locked: raise HTTPException(400, "Financial year is locked; reversal date must be in an open FY")
        # Build mirrored lines: swap debit<->credit, keep account_ids, preserve party info
        mirrored_lines = []
        for i, line in enumerate(src.lines, 1):
            mirrored_lines.append(
                JournalLine(
                    organization_id=self._org(user), line_no=i, account_id=line.account_id,
                    debit=line.credit, credit=line.debit,
                    party_type=line.party_type, party_id=line.party_id,
                    line_narration=line.line_narration
                )
            )
        # Route through create_journal so reversal idempotency uses the same
        # canonical payload hash, advisory lock, posting validation, and commit.
        reversal_payload = JournalCreate(
            entry_date=date_to_use,
            financial_year_id=target_fy.id,
            narration=f"Reversal of journal {src.journal_no} ({src.narration}): {reversal_reason.strip()}",
            source_type="MANUAL",
            lines=[JournalLineIn(
                account_id=l.account_id,
                debit=l.credit,
                credit=l.debit,
                party_type=l.party_type,
                party_id=l.party_id,
                line_narration=l.line_narration
            ) for l in mirrored_lines],
            voucher_type="MANUAL",
            idempotency_key=idempotency_key,
        )
        return self.create_journal(user, reversal_payload, commit=commit)
