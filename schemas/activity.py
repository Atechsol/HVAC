from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

# ============= ACTIVITY TRACKING SCHEMAS =============

class ApplicationActivityData(BaseModel):
    """Application usage data from desktop agent"""
    application: str
    window_title: Optional[str] = None
    url: Optional[str] = None
    mouse_movements: int = 0
    key_presses: int = 0
    time_spent_seconds: int = 0

class ActivityDataSubmit(BaseModel):
    """Activity data submitted by desktop agent"""
    timestamp: str
    is_idle: bool
    
    # Lifetime cumulative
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