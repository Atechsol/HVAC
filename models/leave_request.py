from pydantic import BaseModel
from typing import Optional
from datetime import datetime, date

class LeaveRequest(BaseModel):
    """
    Leave request workflow:
    Employee → Team Lead (recommendation) → CEO (final approval)
    """
    employee_id: str  # Employee user_id who requested
    team_lead_id: str  # Team Lead who will recommend
    
    # Leave details
    leave_type: str  # "sick", "vacation", "personal", "emergency"
    start_date: date
    end_date: date
    total_days: float  # Can be 0.5 for half day
    reason: str
    
    # Status tracking
    status: str = "pending_team_lead"  # pending_team_lead, recommended, approved, rejected
    
    # Team Lead recommendation
    team_lead_recommendation: Optional[str] = None  # "approve", "reject"
    team_lead_notes: Optional[str] = None
    team_lead_reviewed_at: Optional[datetime] = None
    
    # CEO final decision
    ceo_decision: Optional[str] = None  # "approved", "rejected"
    ceo_notes: Optional[str] = None
    ceo_decided_at: Optional[datetime] = None
    decided_by: Optional[str] = None  # CEO user_id
    
    # Impact analysis (for Team Lead)
    team_capacity_impact: Optional[str] = None  # Auto-calculated or manual notes
    conflicting_tasks: Optional[int] = None  # Number of active tasks during leave period
    
    # Timestamps
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None
    
    # If approved
    approved_at: Optional[datetime] = None

class LeaveBalance(BaseModel):
    """Track employee leave balance"""
    user_id: str
    year: int
    
    # Leave balances by type
    vacation_total: float = 20.0  # Total annual vacation days
    vacation_used: float = 0.0
    vacation_remaining: float = 20.0
    
    sick_total: float = 10.0  # Total annual sick days
    sick_used: float = 0.0
    sick_remaining: float = 10.0
    
    personal_total: float = 5.0  # Total annual personal days
    personal_used: float = 0.0
    personal_remaining: float = 5.0
    
    # Emergency leaves (unlimited but tracked)
    emergency_used: float = 0.0
    
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None