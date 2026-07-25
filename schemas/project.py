import uuid
from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel, ConfigDict
from models.project import ProjectStatus


class ProjectCreate(BaseModel):
    lead_id: uuid.UUID
    customer_id: uuid.UUID
    project_name: str
    site_address: Optional[str] = None
    project_manager_id: Optional[uuid.UUID] = None
    agreement_id: Optional[uuid.UUID] = None
    target_completion: Optional[date] = None


class ProjectUpdate(BaseModel):
    project_name: Optional[str] = None
    site_address: Optional[str] = None
    project_manager_id: Optional[uuid.UUID] = None
    status: Optional[ProjectStatus] = None
    advance_collected: Optional[bool] = None
    target_completion: Optional[date] = None
    started_at: Optional[datetime] = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lead_id: uuid.UUID
    agreement_id: Optional[uuid.UUID]
    customer_id: uuid.UUID
    project_name: str
    site_address: Optional[str]
    project_manager_id: Optional[uuid.UUID]
    status: ProjectStatus
    advance_collected: bool
    shop_drawings_approved: bool
    started_at: Optional[datetime]
    target_completion: Optional[date]
    actual_completion: Optional[datetime]
    closed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class TeamMemberAdd(BaseModel):
    user_id: uuid.UUID
    role_in_project: Optional[str] = None
