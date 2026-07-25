import pytest
from services.invoice_service import compute_invoice_status


def test_invoice_status_fully_paid():
    assert compute_invoice_status(amount=1000, amount_paid=1000, due_date_past=False) == "fully_paid"


def test_invoice_status_overpaid_counts_as_fully_paid():
    assert compute_invoice_status(amount=1000, amount_paid=1200, due_date_past=False) == "fully_paid"


def test_invoice_status_overdue():
    assert compute_invoice_status(amount=1000, amount_paid=0, due_date_past=True) == "overdue"


def test_invoice_status_partially_paid():
    assert compute_invoice_status(amount=1000, amount_paid=500, due_date_past=False) == "partially_paid"


def test_invoice_status_partially_paid_takes_priority_over_overdue():
    # Has partial payment + overdue → partially_paid (not overdue)
    assert compute_invoice_status(amount=1000, amount_paid=500, due_date_past=True) == "partially_paid"


def test_invoice_status_draft_when_unpaid_not_overdue():
    assert compute_invoice_status(amount=1000, amount_paid=0, due_date_past=False) == "draft"
