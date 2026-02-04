from pydantic import BaseModel, validator
from typing import Optional
from datetime import datetime, date

# ============= LEAVE REQUEST SCHEMAS =============

class LeaveRequestCreate(BaseModel):
    """Employee submits leave request"""
    leave_type: str
    start_date: date
    end_date: date
    reason: str
    
    @validator('leave_type')
    def validate_leave_type(cls, v):
        valid_types = ["sick", "vacation", "personal", "emergency"]
        if v not in valid_types:
            raise ValueError(f'Leave type must be one of: {", ".join(valid_types)}')
        return v
    
    @validator('end_date')
    def validate_dates(cls, v, values):
        if 'start_date' in values and v < values['start_date']:
            raise ValueError('End date must be after start date')
        return v
    
    @validator('reason')
    def validate_reason(cls, v):
        if not v or len(v.strip()) < 10:
            raise ValueError('Reason must be at least 10 characters')
        return v.strip()

class TeamLeadRecommendation(BaseModel):
    """Team Lead provides recommendation"""
    recommendation: str  # "approve", "reject"
    notes: Optional[str] = None
    
    @validator('recommendation')
    def validate_recommendation(cls, v):
        if v not in ["approve", "reject"]:
            raise ValueError('Recommendation must be "approve" or "reject"')
        return v

class CEODecision(BaseModel):
    """CEO makes final decision"""
    decision: str  # "approved", "rejected"
    notes: Optional[str] = None
    
    @validator('decision')
    def validate_decision(cls, v):
        if v not in ["approved", "rejected"]:
            raise ValueError('Decision must be "approved" or "rejected"')
        return v

class LeaveRequestResponse(BaseModel):
    id: str
    employee_id: str
    employee_name: Optional[str] = None
    team_lead_id: str
    team_lead_name: Optional[str] = None
    
    leave_type: str
    start_date: date
    end_date: date
    total_days: float
    reason: str
    
    status: str
    
    # Team Lead recommendation
    team_lead_recommendation: Optional[str] = None
    team_lead_notes: Optional[str] = None
    team_lead_reviewed_at: Optional[datetime] = None
    
    # CEO decision
    ceo_decision: Optional[str] = None
    ceo_notes: Optional[str] = None
    ceo_decided_at: Optional[datetime] = None
    decided_by_name: Optional[str] = None
    
    # Impact
    team_capacity_impact: Optional[str] = None
    conflicting_tasks: Optional[int] = None
    
    created_at: datetime
    updated_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    
    # Calculated fields
    is_past: Optional[bool] = None
    days_until_leave: Optional[int] = None

class LeaveRequestDetailResponse(LeaveRequestResponse):
    """Detailed leave request with full history"""
    employee_details: Optional[dict] = None
    team_lead_details: Optional[dict] = None
    ceo_details: Optional[dict] = None

# ============= LEAVE BALANCE SCHEMAS =============

class LeaveBalanceResponse(BaseModel):
    user_id: str
    year: int
    
    vacation_total: float
    vacation_used: float
    vacation_remaining: float
    
    sick_total: float
    sick_used: float
    sick_remaining: float
    
    personal_total: float
    personal_used: float
    personal_remaining: float
    
    emergency_used: float
    
    created_at: datetime
    updated_at: Optional[datetime] = None

class LeaveBalanceUpdate(BaseModel):
    """Admin can update leave balances"""
    vacation_total: Optional[float] = None
    sick_total: Optional[float] = None
    personal_total: Optional[float] = None