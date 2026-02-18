# Backend/models/activity.py

"""
Activity Session Model with Daily Cumulative Tracking.
All timestamps in IST (+5:30).
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from bson import ObjectId


class ApplicationActivity(BaseModel):
    """Individual application activity within a session"""
    application: str = Field(..., description="Application name (e.g., 'Code', 'Chrome (youtube.com)')")
    window_title: str = Field(default="", description="Window title")
    url: str = Field(default="", description="URL (if browser)")
    mouse_movements: int = Field(default=0, ge=0)
    key_presses: int = Field(default=0, ge=0)
    time_spent_seconds: int = Field(default=0, ge=0)


class SessionStats(BaseModel):
    """Statistics for current session only"""
    total_active_seconds: int = Field(default=0, ge=0)
    total_idle_seconds: int = Field(default=0, ge=0)
    total_mouse_movements: int = Field(default=0, ge=0)
    total_key_presses: int = Field(default=0, ge=0)
    snapshot_count: int = Field(default=0, ge=0)


class DailyCumulative(BaseModel):
    """Cumulative statistics across all sessions for the day (IST)"""
    total_active_seconds: int = Field(default=0, ge=0)
    total_idle_seconds: int = Field(default=0, ge=0)
    total_mouse_movements: int = Field(default=0, ge=0)
    total_key_presses: int = Field(default=0, ge=0)
    total_sessions: int = Field(default=0, ge=0)
    total_snapshots: int = Field(default=0, ge=0)
    first_clock_in: Optional[datetime] = Field(None, description="First clock-in of the day (IST)")
    last_activity: Optional[datetime] = Field(None, description="Last activity time (IST)")


class ActivitySession(BaseModel):
    """
    Activity Session Document.
    Represents one work session with cumulative daily tracking.
    All timestamps are in IST (UTC+5:30).
    """
    id: Optional[str] = Field(None, alias="_id")
    
    # Employee & Session
    employee_id: str = Field(..., description="Employee MongoDB ObjectId")
    employee_email: str = Field(..., description="Employee email")
    date: str = Field(..., description="Session date in IST (YYYY-MM-DD)")
    session_number: int = Field(..., ge=1, description="Session number for the day")
    
    # Session Timing (IST)
    clock_in_time: datetime = Field(..., description="Clock-in time (IST)")
    clock_out_time: Optional[datetime] = Field(None, description="Clock-out time (IST)")
    status: str = Field(default="active", description="Session status: 'active' | 'completed'")
    
    # Current Session Stats
    session_stats: SessionStats = Field(default_factory=SessionStats)
    
    # Daily Cumulative (across all sessions today)
    daily_cumulative: DailyCumulative = Field(default_factory=DailyCumulative)
    
    # Application Breakdown (for this session)
    applications: List[ApplicationActivity] = Field(default_factory=list)
    
    # Timestamps (IST)
    created_at: datetime = Field(default_factory=lambda: datetime.now())
    updated_at: datetime = Field(default_factory=lambda: datetime.now())
    last_activity_time: datetime = Field(default_factory=lambda: datetime.now())
    
    class Config:
        json_encoders = {
            ObjectId: str,
            datetime: lambda dt: dt.isoformat()
        }
        populate_by_name = True


class ActivitySessionDB(ActivitySession):
    """Database representation with ObjectId"""
    id: ObjectId = Field(default_factory=ObjectId, alias="_id")
    
    class Config:
        arbitrary_types_allowed = True
        json_encoders = {
            ObjectId: str,
            datetime: lambda dt: dt.isoformat()
        }