from datetime import date, timedelta
from services.site_execution_service import check_deviation, generate_weekly_summary
from models.site_execution import ActivityStatus, ActivityCategory


def test_check_deviation_behind():
    assert check_deviation(50.0, 35.0, 10.0) is True


def test_check_deviation_on_track():
    assert check_deviation(50.0, 45.0, 10.0) is False


def test_check_deviation_exactly_threshold():
    # exactly at threshold is NOT behind (must be greater than)
    assert check_deviation(50.0, 40.0, 10.0) is False


def test_check_deviation_ahead_of_plan():
    assert check_deviation(40.0, 60.0, 10.0) is False


def test_activity_status_enum():
    assert ActivityStatus.not_started == "not_started"
    assert ActivityStatus.in_progress == "in_progress"
    assert ActivityStatus.completed == "completed"
    assert ActivityStatus.delayed == "delayed"


def test_activity_category_enum():
    categories = [
        ActivityCategory.supports,
        ActivityCategory.piping_copper,
        ActivityCategory.piping_chw,
        ActivityCategory.nitrogen_pressure,
        ActivityCategory.ducting,
        ActivityCategory.ac_installation,
        ActivityCategory.air_terminals,
        ActivityCategory.cabling,
        ActivityCategory.commissioning,
    ]
    assert len(categories) == 9


def test_check_deviation_zero_threshold():
    # any gap triggers when threshold = 0
    assert check_deviation(10.0, 9.9, 0.0) is True
    assert check_deviation(10.0, 10.0, 0.0) is False
