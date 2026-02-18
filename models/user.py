# Backend/models/user.py

from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

class PyObjectId(ObjectId):
    """Custom ObjectId for Pydantic models"""
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid ObjectId")
        return ObjectId(v)

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema, handler):
        json_schema = handler(core_schema)
        json_schema.update(type="string")
        return json_schema

class OfficeHours(BaseModel):
    """Office hours configuration"""
    start: str = "09:00"
    end: str = "18:00"

class UserBase(BaseModel):
    """Base user model with common fields"""
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=100)
    role: str = Field(..., pattern="^(super_admin|team_lead|employee)$")
    is_active: bool = True
    office_hours: OfficeHours = OfficeHours()
    required_hours: float = Field(default=8.0, ge=0, le=24)
    base_salary: float = Field(default=0.0, ge=0)
    team_id: Optional[str] = None
    reporting_to: Optional[str] = None

class UserInDB(UserBase):
    """User model stored in database"""
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    hashed_password: str
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    created_by: Optional[str] = None
    managed_teams: List[str] = []  # For team_leads only
    
    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}

# ✅ ADD THIS: Alias for use in API routes
User = UserInDB