import pytest
from core.gates import GateViolation, check_po_gates


# ── GateViolation class ───────────────────────────────────────────────────────

def test_gate_violation_is_exception():
    with pytest.raises(GateViolation, match="shop_drawings_approved"):
        raise GateViolation("shop_drawings_approved must be true")


def test_gate_violation_message_preserved():
    err = GateViolation("advance_collected must be true")
    assert "advance_collected" in str(err)


def test_gate_violation_subclasses_exception():
    assert issubclass(GateViolation, Exception)


# ── check_po_gates (pure, no DB) ──────────────────────────────────────────────

class _MockProject:
    def __init__(self, shop_drawings_approved: bool, advance_collected: bool):
        self.shop_drawings_approved = shop_drawings_approved
        self.advance_collected = advance_collected


def test_po_gate_fails_no_shop_drawings():
    project = _MockProject(shop_drawings_approved=False, advance_collected=True)
    error = check_po_gates(project)
    assert error is not None
    assert "shop_drawings_approved" in error


def test_po_gate_fails_no_advance():
    project = _MockProject(shop_drawings_approved=True, advance_collected=False)
    error = check_po_gates(project)
    assert error is not None
    assert "advance_collected" in error


def test_po_gate_passes_when_both_true():
    project = _MockProject(shop_drawings_approved=True, advance_collected=True)
    assert check_po_gates(project) is None


def test_po_gate_fails_both_false():
    project = _MockProject(shop_drawings_approved=False, advance_collected=False)
    error = check_po_gates(project)
    # First failing gate reported (shop_drawings_approved checked first)
    assert "shop_drawings_approved" in error
