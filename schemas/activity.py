# Backend/schemas/activity.py

"""
Activity API Schemas with IST timezone support.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator


class ApplicationActivitySnapshot(BaseModel):
    """Application activity in a single snapshot"""
    application: str
    window_title: str = ""
    url: str = ""
    mouse_movements: int = Field(ge=0)
    key_presses: int = Field(ge=0)
    time_spent_seconds: int = Field(ge=0)


class ActivitySnapshotRequest(BaseModel):
    """
    Activity snapshot from desktop agent.
    Sent every ~60 seconds while tracking is active.
    """
    timestamp: str = Field(..., description="Snapshot timestamp (ISO format, IST)")
    is_idle: bool = Field(default=False)
    
    # Lifetime cumulative (from agent startup)
    idle_time_seconds: int = Field(ge=0)
    active_time_seconds: int = Field(ge=0)
    total_mouse_movements: int = Field(ge=0)
    total_key_presses: int = Field(ge=0)
    
    # Current interval (since last snapshot)
    idle_time: int = Field(ge=0)
    active_time: int = Field(ge=0)
    mouse_events: int = Field(ge=0)
    keyboard_events: int = Field(ge=0)
    
    # Application data
    current_application: str = Field(default="Unknown")
    applications: List[ApplicationActivitySnapshot] = Field(default_factory=list)
    applications_total_time_seconds: int = Field(ge=0)
    
    # Session info
    session_number: Optional[int] = Field(None)
    is_partial: bool = Field(default=False, description="Partial snapshot (e.g., during clock-out)")
    partial_duration_seconds: Optional[int] = Field(None)


class ClockOutRequest(BaseModel):
    """Clock-out request from agent"""
    employee_email: str
    clockout_time: str = Field(..., description="Clock-out time (ISO format, IST)")
    session_number: int = Field(ge=1)
    final_stats: dict = Field(default_factory=dict)


class SessionStatsResponse(BaseModel):
    """Session statistics response"""
    total_active_seconds: int
    total_idle_seconds: int
    total_mouse_movements: int
    total_key_presses: int
    snapshot_count: int


class DailyCumulativeResponse(BaseModel):
    """Daily cumulative response"""
    total_active_seconds: int
    total_idle_seconds: int
    total_mouse_movements: int
    total_key_presses: int
    total_sessions: int
    total_snapshots: int
    first_clock_in: Optional[str] = None  # IST ISO string
    last_activity: Optional[str] = None   # IST ISO string


class ActivitySessionResponse(BaseModel):
    """Activity session response"""
    id: str = Field(alias="_id")
    employee_id: str
    employee_email: str
    date: str
    session_number: int
    clock_in_time: str  # IST ISO string
    clock_out_time: Optional[str] = None  # IST ISO string
    status: str
    session_stats: SessionStatsResponse
    daily_cumulative: DailyCumulativeResponse
    applications: List[ApplicationActivitySnapshot]
    created_at: str  # IST ISO string
    updated_at: str  # IST ISO string
    last_activity_time: str  # IST ISO string
    
    class Config:
        populate_by_name = True


class LifetimeTotalsResponse(BaseModel):
    """Lifetime cumulative totals for today (IST)"""
    found: bool
    date: Optional[str] = None  # IST date (YYYY-MM-DD)
    lifetime_mouse: int = 0
    lifetime_keys: int = 0
    lifetime_active_seconds: int = 0
    lifetime_idle_seconds: int = 0
    session_count: int = 0


class SessionCountResponse(BaseModel):
    """Session count response"""
    session_count: int = Field(ge=1)
    date: str  # IST date (YYYY-MM-DD)