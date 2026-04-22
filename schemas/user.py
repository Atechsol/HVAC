from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime
from models.user import OfficeHours

class UserCreate(BaseModel):
    """Schema for creating a new user"""
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=6)
    role: str = Field(default="employee", pattern="^(super_admin|team_lead|employee)$")
    required_hours: float = Field(default=8.0, ge=0, le=24)
    base_salary: float = Field(default=0.0, ge=0)
    team_id: Optional[str] = None
    reporting_to: Optional[str] = None
    office_hours: Optional[OfficeHours] = None

class UserLogin(BaseModel):
    """Schema for user login"""
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    """Schema for user response (what frontend receives)"""
    id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    office_hours: OfficeHours
    required_hours: float
    base_salary: float
    team_id: Optional[str] = None
    reporting_to: Optional[str] = None
    managed_teams: List[str] = []
    created_at: datetime
    
    class Config:
        from_attributes = True

class UserUpdate(BaseModel):
    """Schema for updating user"""
    full_name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    role: Optional[str] = Field(None, pattern="^(super_admin|team_lead|employee)$")
    team_id: Optional[str] = None
    reporting_to: Optional[str] = None
    required_hours: Optional[float] = Field(None, ge=0, le=24)
    base_salary: Optional[float] = Field(None, ge=0)
    is_active: Optional[bool] = None
    office_hours: Optional[OfficeHours] = None

class Token(BaseModel):
    """Schema for JWT token response"""
    access_token: str
    token_type: str
    user: UserResponse