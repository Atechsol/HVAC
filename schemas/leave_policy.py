from pydantic import BaseModel, validator
from typing import Optional, List
from datetime import datetime

# ============= LEAVE POLICY SCHEMAS =============

class RoleLeaveAllocation(BaseModel):
    """Leave allocation per role"""
    role: str  # "employee" or "team_lead"
    vacation_days: float = 20.0
    sick_days: float = 10.0
    personal_days: float = 5.0
    
    @validator('role')
    def validate_role(cls, v):
        if v not in ["employee", "team_lead"]:
            raise ValueError('Role must be "employee" or "team_lead"')
        return v

class LeavePolicyCreate(BaseModel):
    """Schema for creating/updating leave policy"""
    year: int
    
    # Probation settings
    probation_enabled: bool = True
    probation_period_days: int = 90
    
    # Carry forward settings
    carry_forward_enabled: bool = True
    carry_forward_expiry_month: int = 3  # March
    carry_forward_expiry_day: int = 31
    
    # Leave rules
    advance_notice_days: int = 7  # Days in advance required
    max_consecutive_days: Optional[int] = 15  # Max consecutive leave days
    
    # Weekend configuration
    weekend_days: List[str] = ["Saturday", "Sunday"]
    exclude_weekends: bool = True  # Exclude weekends from leave count
    exclude_public_holidays: bool = True  # Exclude holidays from leave count
    
    # Role-based allocations
    role_allocations: List[RoleLeaveAllocation] = [
        RoleLeaveAllocation(role="employee", vacation_days=20, sick_days=10, personal_days=5),
        RoleLeaveAllocation(role="team_lead", vacation_days=15, sick_days=10, personal_days=5)
    ]
    
    @validator('year')
    def validate_year(cls, v):
        if v < datetime.now().year:
            raise ValueError('Cannot create policy for past years')
        return v
    
    @validator('weekend_days')
    def validate_weekend_days(cls, v):
        valid_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        for day in v:
            if day not in valid_days:
                raise ValueError(f'Invalid day: {day}')
        return v

class LeavePolicyUpdate(BaseModel):
    """Schema for partial policy updates"""
    probation_enabled: Optional[bool] = None
    probation_period_days: Optional[int] = None
    carry_forward_enabled: Optional[bool] = None
    carry_forward_expiry_month: Optional[int] = None
    carry_forward_expiry_day: Optional[int] = None
    advance_notice_days: Optional[int] = None
    max_consecutive_days: Optional[int] = None
    weekend_days: Optional[List[str]] = None
    exclude_weekends: Optional[bool] = None
    exclude_public_holidays: Optional[bool] = None
    role_allocations: Optional[List[RoleLeaveAllocation]] = None

class LeavePolicyResponse(BaseModel):
    """Response schema for leave policy"""
    id: str
    year: int
    probation_enabled: bool
    probation_period_days: int
    carry_forward_enabled: bool
    carry_forward_expiry_month: int
    carry_forward_expiry_day: int
    advance_notice_days: int
    max_consecutive_days: Optional[int]
    weekend_days: List[str]
    exclude_weekends: bool
    exclude_public_holidays: bool
    role_allocations: List[RoleLeaveAllocation]
    is_active: bool
    updated_by: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]

class LeaveBalanceUpdate(BaseModel):
    """Schema for updating individual user's leave balance"""
    vacation_total: Optional[float] = None
    sick_total: Optional[float] = None
    personal_total: Optional[float] = None
    
    @validator('vacation_total', 'sick_total', 'personal_total')
    def validate_positive(cls, v):
        if v is not None and v < 0:
            raise ValueError('Leave balance cannot be negative')
        return v