from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from app.models.financial_year import FinancialYear
from app.models.journal import JournalEntry
from app.services.finance_service_base import FinanceServiceBase

class FinanceReportService(FinanceServiceBase):
    def general_ledger(self,user,account_id,start_date,end_date):
        if start_date and end_date and start_date > end_date:
            raise HTTPException(400, "start_date must be on or before end_date")
        org = self._org(user)
        account = self.account_repository.get(org, account_id)
        if not account:
            raise HTTPException(404, "Account not found")
        nominal = account.account_type in ("Income", "Expense")
        years = self.financial_year_repository.list_for_organization(org) if nominal else []
        anchor = start_date or end_date
        starting_year = next((year for year in years if anchor and year.start_date <= anchor <= year.end_date), None)
        if nominal and starting_year is None and anchor is None:
            starting_year = next((year for year in years if year.is_current), None)
        if nominal and start_date is None and starting_year:
            start_date = starting_year.start_date

        normal = -1 if account.account_type in ("Liability", "Equity", "Income") else 1
        opening = Decimal("0.00")
        if start_date:
            if nominal and starting_year:
                sums = self.report_repository.account_totals_between(org, account_id, starting_year.start_date, start_date)
            elif not nominal:
                sums = self.report_repository.account_totals_before(org, account_id, start_date)
            else:
                sums = (0, 0)
            opening = normal * (Decimal(sums[0]) - Decimal(sums[1]))

        rows = self.journal_repository.lines_for_account(org, account_id, start_date, end_date)
        balance = opening
        lines = []
        active_year = starting_year.id if starting_year else None

        def balance_side(value):
            if value == 0:
                return "—"
            return ("Debit" if value > 0 else "Credit") if normal == 1 else ("Credit" if value > 0 else "Debit")

        for entry, line in rows:
            if nominal:
                row_year = next((year for year in years if year.start_date <= entry.entry_date <= year.end_date), None)
                if row_year and active_year is not None and row_year.id != active_year:
                    balance = Decimal(0)
                if row_year:
                    active_year = row_year.id
            balance += normal * (Decimal(line.debit) - Decimal(line.credit))
            lines.append({"date": entry.entry_date, "journal_no": entry.journal_no,
                "narration": line.line_narration or entry.narration, "debit": line.debit,
                "credit": line.credit, "running_balance": abs(balance), "balance_side": balance_side(balance)})

        return {"account_id": account.id, "account_code": account.account_code, "account_name": account.account_name,
            "opening_balance": abs(opening), "opening_balance_side": balance_side(opening), "lines": lines,
            "debit_total": sum((line.debit for _, line in rows), Decimal(0)),
            "credit_total": sum((line.credit for _, line in rows), Decimal(0)),
            "closing_balance": abs(balance), "closing_balance_side": balance_side(balance)}

    def trial_balance(self,user,financial_year_id,as_on_date,include_zero):
      org=self._org(user); fy=self.financial_year_repository.get(org,financial_year_id)
      if not fy: raise HTTPException(404,"Financial year not found")
      if as_on_date < fy.start_date or as_on_date > fy.end_date: raise HTTPException(400,"Report date is outside the financial year")
      agg=self.report_repository.trial_balance_rows(org,as_on_date,fy.start_date)
      historical_profit=self.report_repository.prior_retained_profit(org,fy.start_date)
      retained_transfer=self.report_repository.prior_retained_transfer(org,fy.start_date)
      opening_transfer=self.report_repository.opening_retained_transfer(org,fy.id)
      prior=Decimal(historical_profit or 0)-Decimal(retained_transfer or 0)-Decimal(opening_transfer or 0)
      prior_retained=Decimal(prior or 0); result=[]
      for aid,code,name,typ,key,dr,cr in agg:
       net=Decimal(dr)-Decimal(cr)
       if key=="RETAINED_EARNINGS": net-=prior_retained
       if typ in ("Income","Expense") and as_on_date<fy.start_date: net=Decimal(0)
       if not include_zero and net==0: continue
       result.append({"account_id":aid,"account_code":code,"account_name":name,"debit":net if net>0 else Decimal(0),"credit":-net if net<0 else Decimal(0)})
      return {"financial_year_id":fy.id,"as_on_date":as_on_date,"accounts":result,"debit_total":sum((r["debit"] for r in result),Decimal(0)),"credit_total":sum((r["credit"] for r in result),Decimal(0))}

    def income_expenditure(self, user, financial_year_id, start_date=None, end_date=None):
        org = self._org(user)
        year = self.financial_year_repository.get(org, financial_year_id)
        if not year:
            raise HTTPException(404, "Financial year not found")
        start = start_date or year.start_date
        end = end_date or year.end_date
        if start > end:
            raise HTTPException(400, "start_date must be on or before end_date")
        if start < year.start_date or end > year.end_date:
            raise HTTPException(400, "Report dates must fall within the selected financial year")

        rows = self.report_repository.income_expense_rows(org, start, end)
        accounts = []
        income_total = Decimal("0.00")
        expense_total = Decimal("0.00")
        for account_id, code, name, account_type, group, debit, credit in rows:
            debit, credit = Decimal(debit), Decimal(credit)
            amount = credit - debit if account_type == "Income" else debit - credit
            if account_type == "Income":
                income_total += amount
            else:
                expense_total += amount
            accounts.append({
                "account_id": account_id, "account_code": code, "account_name": name,
                "account_group": group, "account_type": account_type,
                "debit": debit, "credit": credit, "amount": amount,
            })

        daily = self.report_repository.income_expense_daily_rows(org, start, end)
        monthly_map = {}
        for entry_date, account_type, debit, credit in daily:
            key = entry_date.strftime("%Y-%m")
            bucket = monthly_map.setdefault(key, {"income": Decimal("0.00"), "expenditure": Decimal("0.00")})
            if account_type == "Income":
                bucket["income"] += Decimal(credit) - Decimal(debit)
            else:
                bucket["expenditure"] += Decimal(debit) - Decimal(credit)
        months = []
        current_month = date(start.year, start.month, 1)
        while current_month <= end:
            key = current_month.strftime("%Y-%m")
            bucket = monthly_map.get(key, {"income": Decimal("0.00"), "expenditure": Decimal("0.00")})
            months.append({"month": key, **bucket, "surplus_deficit": bucket["income"] - bucket["expenditure"]})
            if current_month.month == 12:
                current_month = date(current_month.year + 1, 1, 1)
            else:
                current_month = date(current_month.year, current_month.month + 1, 1)
        return {
            "financial_year_id": year.id, "financial_year": year.name,
            "start_date": start, "end_date": end, "accounts": accounts,
            "income_total": income_total, "expenditure_total": expense_total,
            "surplus_deficit": income_total - expense_total, "monthly": months,
        }

    def party_outstandings(self, user, as_on_date=None):
        org = self._org(user)
        report_date = as_on_date or date.today()
        items = []
        for party_type, party_id, system_key, debit, credit in self.report_repository.party_outstanding_rows(org, report_date):
            debit, credit = Decimal(debit), Decimal(credit)
            is_receivable = system_key == "ACCOUNTS_RECEIVABLE"
            balance = debit - credit if is_receivable else credit - debit
            items.append({
                "party_type": party_type, "party_id": party_id,
                "party_name": self.report_repository.party_name(org, party_type, party_id) or "Unknown party",
                "account_type": "Receivable" if is_receivable else "Payable",
                "balance": balance,
            })
        items.sort(key=lambda item: (item["account_type"], item["party_name"].casefold()))
        return {
            "as_on_date": report_date,
            "receivables": sum((item["balance"] for item in items if item["account_type"] == "Receivable"), Decimal("0.00")),
            "payables": sum((item["balance"] for item in items if item["account_type"] == "Payable"), Decimal("0.00")),
            "items": items,
        }

    def cash_bank_book(self, user, account_id, start_date=None, end_date=None, *, expected_subtype=None):
        org = self._org(user)
        account = self.account_repository.get(org, account_id)
        if not account:
            raise HTTPException(404, "Account not found")
        if account.account_type != "Asset" or account.account_subtype not in ("CASH", "BANK"):
            raise HTTPException(400, "Select a Cash or Bank account")
        if expected_subtype and account.account_subtype != expected_subtype:
            raise HTTPException(400, f"Selected account is not a {expected_subtype.title()} account")
        return self.general_ledger(user, account_id, start_date, end_date)

    def cash_bank_summary(self, user, as_on_date=None):
        org = self._org(user)
        report_date = as_on_date or date.today()
        rows = self.report_repository.cash_bank_balances(org, report_date)
        accounts = []
        for account_id, code, name, subtype, debit, credit in rows:
            accounts.append({
                "account_id": account_id, "account_code": code, "account_name": name,
                "account_subtype": subtype, "balance": Decimal(debit) - Decimal(credit),
            })
        return {
            "as_on_date": report_date,
            "cash_balance": sum((r["balance"] for r in accounts if r["account_subtype"] == "CASH"), Decimal("0.00")),
            "bank_balance": sum((r["balance"] for r in accounts if r["account_subtype"] == "BANK"), Decimal("0.00")),
            "accounts": accounts,
        }

    def financial_dashboard(self, user, financial_year_id, start_date=None, end_date=None, as_on_date=None):
        org = self._org(user)
        pnl = self.income_expenditure(user, financial_year_id, start_date, end_date)
        report_date = as_on_date or pnl["end_date"]
        cash_bank = self.cash_bank_summary(user, report_date)
        outstanding = self.party_outstandings(user, report_date)
        recent = self.db.query(JournalEntry).filter(
            JournalEntry.organization_id == org,
            JournalEntry.status == "Posted",
            JournalEntry.entry_date <= report_date,
        ).order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc()).limit(10).all()
        return {
            "financial_year_id": pnl["financial_year_id"], "start_date": pnl["start_date"],
            "end_date": pnl["end_date"], "as_on_date": report_date,
            "income": pnl["income_total"], "expenditure": pnl["expenditure_total"],
            "surplus_deficit": pnl["surplus_deficit"],
            "cash_balance": cash_bank["cash_balance"], "bank_balance": cash_bank["bank_balance"],
            "bank_accounts": [row for row in cash_bank["accounts"] if row["account_subtype"] == "BANK"],
            "receivables": outstanding["receivables"], "payables": outstanding["payables"],
            "monthly": pnl["monthly"], "income_expenditure_accounts": pnl["accounts"],
            "party_outstanding_items": outstanding["items"],
            "recent_transactions": [{
                "journal_id": row.id, "journal_no": row.journal_no,
                "date": row.entry_date, "voucher_type": row.voucher_type,
                "narration": row.narration,
            } for row in recent],
        }
