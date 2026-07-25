import pytest
from decimal import Decimal


# qty_balance formula: qty_received - qty_used - qty_returned

def _balance(received, used, returned):
    return Decimal(str(received)) - Decimal(str(used)) - Decimal(str(returned))


def test_qty_balance_formula():
    assert _balance(80, 30, 5) == Decimal("45")


def test_qty_balance_zero_usage():
    assert _balance(100, 0, 0) == Decimal("100")


def test_qty_balance_all_used():
    assert _balance(50, 50, 0) == Decimal("0")


def test_qty_balance_with_return():
    assert _balance(100, 60, 10) == Decimal("30")


def test_qty_balance_negative_when_overused():
    # Edge case: more used than received (bad data, but formula still works)
    assert _balance(10, 15, 0) == Decimal("-5")


# MIR status progression

def test_mir_status_enum_values():
    from models.inventory import MIRStatus
    assert MIRStatus.pending_acknowledgement == "pending_acknowledgement"
    assert MIRStatus.acknowledged == "acknowledged"


def test_mr_status_enum_values():
    from models.inventory import MRStatus
    assert MRStatus.draft == "draft"
    assert MRStatus.submitted == "submitted"
    assert MRStatus.fulfilled == "fulfilled"
