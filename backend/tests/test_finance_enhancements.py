"""Regression checks for the Finance voucher and canonical payment contracts."""
import unittest
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, Session

from app.api.finance_vouchers import WRITE
from app.auth.dependencies import require_roles
from app.models.payment import Payment
from app.schemas.journal import FinanceVoucherCreate
from app.schemas.payment import PaymentCreate
from app.services.code_allocator import next_global_code


class FinanceEnhancementContractTests(unittest.TestCase):
    def test_receipt_voucher_requires_party_type_and_party_id_together(self):
        values = dict(
            voucher_type="RECEIPT", entry_date=date(2026, 5, 1),
            financial_year_id=1, amount=Decimal("100.00"),
            cash_bank_account_id=1, counter_account_id=2,
            party_type="CUSTOMER", narration="Customer collection",
            idempotency_key="receipt-test-1",
        )
        with self.assertRaises(ValueError):
            FinanceVoucherCreate(**values)

    def test_voucher_amount_rejects_fractional_paisa(self):
        with self.assertRaises(ValueError):
            FinanceVoucherCreate(
                voucher_type="PAYMENT", entry_date=date(2026, 5, 1),
                financial_year_id=1, amount=Decimal("10.001"),
                cash_bank_account_id=1, counter_account_id=2,
                narration="Test", idempotency_key="payment-test-1",
            )

    def test_payment_amount_is_positive_and_has_two_decimal_places(self):
        with self.assertRaises(ValueError):
            PaymentCreate(
                farmer_id=1, procurement_id=1, amount=Decimal("1.001"),
                payment_date=datetime(2026, 5, 1), payment_method="Bank", status="Paid",
            )

    def test_guided_voucher_write_roles_are_restricted(self):
        checker = require_roles(*WRITE)
        for role in WRITE:
            self.assertEqual(role, checker(current_user=SimpleNamespace(role=SimpleNamespace(name=role))).role.name)
        for role in ("Manager", "Viewer"):
            with self.assertRaises(HTTPException) as error:
                checker(current_user=SimpleNamespace(role=SimpleNamespace(name=role)))
            self.assertEqual(403, error.exception.status_code)

    def test_payment_posting_links_are_tenant_scoped_and_single_use(self):
        constraints = {constraint.name: constraint for constraint in Payment.__table__.constraints}
        self.assertIn("uq_payment_journal_entry", constraints)
        for name in ("fk_payment_debit_account_org", "fk_payment_cash_bank_account_org", "fk_payment_journal_org"):
            self.assertIn("organization_id", constraints[name].column_keys)
            self.assertEqual(2, len(constraints[name].column_keys))

    def test_journal_reverse_schema_validation(self):
        from app.schemas.journal import JournalReverse
        vr = JournalReverse(reversal_reason="Reversing entry for test")
        self.assertEqual("Reversing entry for test", vr.reversal_reason)
        with self.assertRaises(ValueError):
            JournalReverse(reversal_reason="")

    def test_reverse_api_forwards_idempotency_key(self):
        from app.api.finance_journals import reverse_journal
        from app.schemas.journal import JournalReverse

        user = SimpleNamespace(id=12, organization_id=3)
        payload = JournalReverse(
            reversal_reason="Correction",
            reversal_date=date(2026, 12, 1),
            idempotency_key="reverse-api-key",
        )
        with patch("app.api.finance_journals.JournalService") as service_class:
            expected = object()
            service_class.return_value.reverse.return_value = expected
            result = reverse_journal(7, payload, object(), user)

        self.assertIs(expected, result)
        service_class.return_value.reverse.assert_called_once_with(
            user, 7, "Correction", date(2026, 12, 1),
            idempotency_key="reverse-api-key", commit=True,
        )

    def test_reverse_api_rejects_unauthenticated_and_unauthorized_requests(self):
        from app.auth.dependencies import get_current_user
        from app.main import app

        payload = {
            "reversal_reason": "Correction",
            "idempotency_key": "reverse-auth-test",
        }
        app.dependency_overrides.clear()
        try:
            with TestClient(app) as client:
                unauthenticated = client.post("/finance/journals/1/reverse", json=payload)
                self.assertEqual(401, unauthenticated.status_code)

                app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
                    id=13, organization_id=3, role=SimpleNamespace(name="Manager")
                )
                unauthorized = client.post("/finance/journals/1/reverse", json=payload)
                self.assertEqual(403, unauthorized.status_code)
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
