import uuid
from datetime import datetime
from pydantic import BaseModel
from typing import Optional, List, Any
from models.lead import LeadSource, LeadStatus


class LeadCreate(BaseModel):
    source: LeadSource
    contact_name: str
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    project_name: Optional[str] = None
    documents: Optional[List[Any]] = None
    assigned_to: Optional[uuid.UUID] = None
    customer_id: Optional[uuid.UUID] = None


class LeadUpdate(BaseModel):
    source: Optional[LeadSource] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    project_name: Optional[str] = None
    documents: Optional[List[Any]] = None
    assigned_to: Optional[uuid.UUID] = None
    customer_id: Optional[uuid.UUID] = None


class LeadStatusUpdate(BaseModel):
    status: LeadStatus
    lost_reason: Optional[str] = None


class LeadOut(BaseModel):
    id: uuid.UUID
    customer_id: Optional[uuid.UUID]
    source: LeadSource
    contact_name: str
    contact_email: Optional[str]
    contact_phone: Optional[str]
    project_name: Optional[str]
    documents: Optional[List[Any]]
    assigned_to: Optional[uuid.UUID]
    status: LeadStatus
    lost_reason: Optional[str]
    lost_at: Optional[datetime]
    converted_at: Optional[datetime]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
