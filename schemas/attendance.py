from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class AttendanceCheckIn(BaseModel):
    """Employee checks in"""
    pass  # No data needed, user from token

class AttendanceCheckOut(BaseModel):
    """Employee checks out"""
    notes: Optional[str] = None  # Optional notes about the day

class AttendanceResponse(BaseModel):
    id: str
    user_id: str
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    login_time: datetime
    logout_time: Optional[datetime] = None
    total_hours: Optional[float] = None
    date: str
    status: str
    notes: Optional[str] = None

class AttendanceStatusResponse(BaseModel):
    is_checked_in: bool
    current_session: Optional[AttendanceResponse] = None
    today_total_hours: float
    date: str

class AttendanceSummary(BaseModel):
    date: str
    total_employees: int
    checked_in: int
    checked_out: int
    active: int
    average_hours: float
    attendances: List[AttendanceResponse]

class AttendanceHistory(BaseModel):
    user_id: str
    user_name: str
    user_email: str
    total_days: int
    total_hours: float
    average_hours: float
    records: List[AttendanceResponse]