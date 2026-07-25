from services.handover_service import compute_variance
from models.handover import HandoverDocType


def test_compute_variance_balanced():
    items = [{"qty_received": 100, "qty_used": 80, "qty_returned": 20}]
    result = compute_variance(items)
    assert result[0]["variance"] == 0


def test_compute_variance_surplus():
    items = [{"qty_received": 100, "qty_used": 60, "qty_returned": 20}]
    result = compute_variance(items)
    assert result[0]["variance"] == 20


def test_compute_variance_deficit():
    items = [{"qty_received": 50, "qty_used": 60, "qty_returned": 0}]
    result = compute_variance(items)
    assert result[0]["variance"] == -10


def test_compute_variance_preserves_fields():
    items = [{"description": "Copper pipe", "unit": "m", "qty_received": 10, "qty_used": 8, "qty_returned": 2}]
    result = compute_variance(items)
    assert result[0]["description"] == "Copper pipe"
    assert result[0]["unit"] == "m"
    assert result[0]["variance"] == 0


def test_compute_variance_multiple_items():
    items = [
        {"qty_received": 100, "qty_used": 90, "qty_returned": 5},
        {"qty_received": 50, "qty_used": 50, "qty_returned": 0},
    ]
    result = compute_variance(items)
    assert result[0]["variance"] == 5
    assert result[1]["variance"] == 0


def test_compute_variance_empty():
    result = compute_variance([])
    assert result == []


def test_handover_doc_type_enum():
    types = [
        HandoverDocType.as_built_drawing,
        HandoverDocType.equipment_manual,
        HandoverDocType.warranty_cert,
        HandoverDocType.test_report,
        HandoverDocType.commissioning_report,
        HandoverDocType.other,
    ]
    assert len(types) == 6
