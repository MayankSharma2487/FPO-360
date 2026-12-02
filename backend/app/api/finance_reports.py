from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.auth.dependencies import require_roles
from app.database.database import get_db
from app.models.user import User
from app.schemas.finance_report import GeneralLedgerOut, TrialBalanceOut
from app.services.finance_report_service import FinanceReportService

router = APIRouter(prefix="/finance/reports", tags=["Finance Reports"])
READ = ("Super Admin", "FPO Admin", "Accountant", "Manager", "Viewer")


@router.get("/general-ledger", response_model=GeneralLedgerOut)
def general_ledger(account_id: int, start_date: date | None = None, end_date: date | None = None,
                   db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).general_ledger(user, account_id, start_date, end_date)


@router.get("/trial-balance", response_model=TrialBalanceOut)
def trial_balance(financial_year_id: int, as_on_date: date, include_zero: bool = False,
                  db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).trial_balance(user, financial_year_id, as_on_date, include_zero)


@router.get("/income-expenditure")
def income_expenditure(financial_year_id: int, start_date: date | None = None, end_date: date | None = None,
                       db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).income_expenditure(user, financial_year_id, start_date, end_date)


@router.get("/party-outstandings")
def party_outstandings(as_on_date: date | None = None, db: Session = Depends(get_db),
                       user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).party_outstandings(user, as_on_date)


@router.get("/cash-bank-summary")
def cash_bank_summary(as_on_date: date | None = None, db: Session = Depends(get_db),
                      user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).cash_bank_summary(user, as_on_date)


@router.get("/dashboard")
def financial_dashboard(financial_year_id: int, start_date: date | None = None,
                        end_date: date | None = None, as_on_date: date | None = None,
                        db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).financial_dashboard(
        user, financial_year_id, start_date, end_date, as_on_date
    )


@router.get("/cash-book", response_model=GeneralLedgerOut)
def cash_book(account_id: int, start_date: date | None = None, end_date: date | None = None,
              db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).cash_bank_book(user, account_id, start_date, end_date, expected_subtype="CASH")


@router.get("/bank-book", response_model=GeneralLedgerOut)
def bank_book(account_id: int, start_date: date | None = None, end_date: date | None = None,
              db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return FinanceReportService(db).cash_bank_book(user, account_id, start_date, end_date, expected_subtype="BANK")
