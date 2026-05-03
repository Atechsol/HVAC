from pydantic import BaseModel, EmailStr
from models.user import UserRole, UserTeam
import uuid
from datetime import datetime


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    phone: str
    role: UserRole
    team: UserTeam
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    phone: str
    role: UserRole
    team: UserTeam
    password: str