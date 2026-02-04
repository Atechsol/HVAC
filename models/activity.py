from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class ApplicationActivity(BaseModel):
    """Individual application usage in an activity snapshot"""
    application: str
    window_title: Optional[str] = None
    url: Optional[str] = None
    mouse_movements: int = 0
    key_presses: int = 0
    time_spent_seconds: int = 0

class ActivitySnapshot(BaseModel):
    """
    Activity data sent from desktop agent every 10 seconds.
    Stores both interval data and cumulative session/lifetime totals.
    """
    employee_email: str
    
    # Timestamp
    timestamp: datetime = datetime.utcnow()
    recorded_at: datetime = datetime.utcnow()
    
    # Current state
    is_idle: bool = False
    current_application: Optional[str] = None
    
    # Interval data (this 10-second snapshot)
    applications: List[ApplicationActivity] = []
    applications_total_time_seconds: int = 0
    
    # Lifetime cumulative (across all sessions)
    idle_time_seconds: int = 0  # Total idle time ever
    active_time_seconds: int = 0  # Total active time ever
    total_mouse_movements: int = 0  # Total mouse movements ever
    total_key_presses: int = 0  # Total key presses ever
    
    # Current session data (this login session)
    idle_time: int = 0  # Idle time this session
    active_time: int = 0  # Active time this session
    mouse_events: int = 0  # Mouse events this session
    keyboard_events: int = 0  # Keyboard events this session
    
    # Metadata
    agent_version: Optional[str] = None