import pytest
from pydantic import ValidationError
from schemas.service import FeedbackCreate
from models.service import ServiceCallStatus, ServiceCallType, AMCStatus, ServiceReportStatus


def test_feedback_rating_valid():
    for rating in range(1, 6):
        f = FeedbackCreate(rating=rating)
        assert f.rating == rating


def test_feedback_rating_too_low():
    with pytest.raises(ValidationError):
        FeedbackCreate(rating=0)


def test_feedback_rating_too_high():
    with pytest.raises(ValidationError):
        FeedbackCreate(rating=6)


def test_feedback_optional_comments():
    f = FeedbackCreate(rating=3)
    assert f.comments is None


def test_service_call_status_enum():
    assert ServiceCallStatus.registered == "registered"
    assert ServiceCallStatus.scheduled == "scheduled"
    assert ServiceCallStatus.in_progress == "in_progress"
    assert ServiceCallStatus.completed == "completed"
    assert ServiceCallStatus.closed == "closed"


def test_service_call_type_enum():
    types = [
        ServiceCallType.warranty,
        ServiceCallType.amc,
        ServiceCallType.breakdown,
        ServiceCallType.paid_visit,
    ]
    assert len(types) == 4


def test_amc_status_enum():
    assert AMCStatus.active == "active"
    assert AMCStatus.expired == "expired"
    assert AMCStatus.cancelled == "cancelled"


def test_service_report_status_enum():
    assert ServiceReportStatus.draft == "draft"
    assert ServiceReportStatus.submitted == "submitted"
    assert ServiceReportStatus.acknowledged == "acknowledged"
