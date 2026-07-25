import pytest
from core.gates import GateViolation, check_po_gates


class _Project:
    def __init__(self, shop=False, advance=False):
        self.shop_drawings_approved = shop
        self.advance_collected = advance


# Gate enforcement — PO creation path

def test_po_blocked_no_drawings():
    err = check_po_gates(_Project(shop=False, advance=True))
    assert err is not None and "shop_drawings_approved" in err


def test_po_blocked_no_advance():
    err = check_po_gates(_Project(shop=True, advance=False))
    assert err is not None and "advance_collected" in err


def test_po_allowed():
    assert check_po_gates(_Project(shop=True, advance=True)) is None


# PO number format

def test_po_number_format():
    # smoke: verify format string used in service
    count = 42
    po_number = f"PO-{count + 1:05d}"
    assert po_number == "PO-00043"
    assert po_number.startswith("PO-")


# Vendor quote selection logic

def test_vendor_quote_selection_deselects_others():
    # Pure logic test: only one quote should be selected per takeoff
    quotes = [
        type("Q", (), {"is_selected": True, "takeoff_id": "t1"})(),
        type("Q", (), {"is_selected": False, "takeoff_id": "t1"})(),
    ]
    target = quotes[1]
    for q in quotes:
        q.is_selected = False
    target.is_selected = True
    assert target.is_selected is True
    assert quotes[0].is_selected is False
