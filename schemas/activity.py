from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

# ============= ACTIVITY TRACKING SCHEMAS =============

class ApplicationActivityData(BaseModel):
    """Application usage data from desktop agent"""
    application: str
    window_title: Optional[str] = ""
    url: Optional[str] = ""
    mouse_movements: int = 0
    key_presses: int = 0
    time_spent_seconds: int = 0

class ActivityDataSubmit(BaseModel):
    """Activity data submitted by desktop agent"""
    timestamp: str
    is_idle: bool
    
    # Lifetime cumulative (all sessions today)
    idle_time_seconds: int
    active_time_seconds: int
    total_mouse_movements: int
    total_key_presses: int
    
    # Current session
    idle_time: int
    active_time: int
    mouse_events: int
    keyboard_events: int
    
    # Application breakdown
    current_application: Optional[str] = None
    applications: List[ApplicationActivityData] = []
    applications_total_time_seconds: int = 0
    
    # Session tracking fields
    session_number: int = 1
    is_partial: bool = False  # True for partial snapshots on clockout
    partial_duration_seconds: Optional[int] = None

class ActivityStatsResponse(BaseModel):
    """Activity statistics response"""
    total_active_hours: float
    total_idle_hours: float
    total_mouse_movements: int
    total_key_presses: int
    productive_app_time_hours: float
    unproductive_app_time_hours: float
    productive_percentage: float
    top_applications: List[dict]
    period_start: datetime
    period_end: datetime

class ActivityScoreResponse(BaseModel):
    """Activity score breakdown"""
    activity_score: float  # 0-30 points
    total_hours_logged: float
    productive_hours: float
    productive_percentage: float
    hours_score: float  # Points from total hours
    productivity_score: float  # Points from productive percentage
    is_sufficient: bool  # Met minimum threshold

# ============= SESSION SCHEMAS =============

class SessionCountResponse(BaseModel):
    """Response for session count endpoint"""
    session_count: int
    date: str  # YYYY-MM-DD
    employee_email: str

class LifetimeTotalsResponse(BaseModel):
    """Response for lifetime totals endpoint"""
    found: bool
    date: str  # YYYY-MM-DD
    session_number: Optional[int] = None
    lifetime_mouse: int = 0
    lifetime_keys: int = 0
    lifetime_active_seconds: int = 0
    lifetime_idle_seconds: int = 0
    message: Optional[str] = None

class ClockoutRequest(BaseModel):
    """Clockout request from agent"""
    employee_email: str
    clockout_time: str
    session_number: int
    final_stats: dict

class ClockoutResponse(BaseModel):
    """Clockout response"""
    status: str
    message: str
    session_number: Optional[int] = None
    clockout_time: Optional[str] = None

# ============= SESSION & DAILY SUMMARY MODELS =============

class ApplicationSessionData(BaseModel):
    """Application data within a session"""
    application: str
    total_time_seconds: int
    total_mouse_movements: int
    total_key_presses: int
    window_titles: List[str] = []
    urls: List[str] = []
    last_seen: datetime

class SessionStats(BaseModel):
    """Session statistics"""
    total_active_seconds: int = 0
    total_idle_seconds: int = 0
    total_mouse_movements: int = 0
    total_key_presses: int = 0
    snapshot_count: int = 0

class ActivitySession(BaseModel):
    """Activity session document"""
    employee_id: str
    employee_email: str
    session_number: int
    date: str  # YYYY-MM-DD
    
    # Timing
    clock_in_time: datetime
    last_activity_time: datetime
    clock_out_time: Optional[datetime] = None
    
    # Session data
    session_stats: SessionStats
    applications: List[ApplicationSessionData] = []
    
    # Metadata
    status: str = "active"  # "active" | "ended" | "abandoned"
    agent_version: Optional[str] = None
    
    created_at: datetime
    updated_at: Optional[datetime] = None

class ApplicationDailySummary(BaseModel):
    """Application summary for daily aggregation"""
    application: str
    total_time_seconds: int
    total_mouse_movements: int
    total_key_presses: int
    percentage_of_active_time: float
    sessions_used: List[int]  # Which sessions used this app

class DailySummary(BaseModel):
    """Daily activity summary (aggregates all sessions for a day)"""
    employee_id: str
    employee_email: str
    date: str  # YYYY-MM-DD
    
    # Aggregate statistics
    total_sessions: int
    total_active_seconds: int
    total_idle_seconds: int
    total_mouse_movements: int
    total_key_presses: int
    
    # Application breakdown
    applications: List[ApplicationDailySummary]
    
    # Productivity metrics
    productive_time_seconds: int
    unproductive_time_seconds: int
    productivity_percentage: float
    
    # Timing
    first_clock_in: datetime
    last_clock_out: datetime
    last_updated: datetime