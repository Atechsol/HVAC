import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict, field_validator
from models.service import ServiceCallType, ServiceCallStatus, ServiceReportStatus, AMCStatus


class ServiceCallCreate(BaseModel):
    customer_id: uuid.UUID
    project_id: Optional[uuid.UUID] = None
    type: ServiceCallType
    complaint: Optional[str] = None
    equipment_details: Optional[str] = None
    preferred_time: Optional[datetime] = None


class ServiceCallUpdate(BaseModel):
    status: Optional[ServiceCallStatus] = None
    scheduled_at: Optional[datetime] = None
    complaint: Optional[str] = None
    equipment_details: Optional[str] = None


class ServiceCallAssign(BaseModel):
    engineer_id: uuid.UUID


class ServiceCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customer_id: uuid.UUID
    project_id: Optional[uuid.UUID]
    type: ServiceCallType
    complaint: Optional[str]
    equipment_details: Optional[str]
    preferred_time: Optional[datetime]
    assigned_to: Optional[uuid.UUID]
    status: ServiceCallStatus
    scheduled_at: Optional[datetime]
    schedule_confirmed_at: Optional[datetime]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ServiceReportCreate(BaseModel):
    work_done: Optional[str] = None
    parts_used: Optional[list[Any]] = None
    recommendations: Optional[str] = None


class ServiceReportAcknowledge(BaseModel):
    client_signature: Optional[str] = None


class ServiceReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    service_call_id: uuid.UUID
    engineer_id: uuid.UUID
    work_done: Optional[str]
    parts_used: Optional[list]
    recommendations: Optional[str]
    client_signature: Optional[str]
    client_acknowledged_at: Optional[datetime]
    status: ServiceReportStatus
    created_at: datetime
    updated_at: datetime


class AMCCreate(BaseModel):
    customer_id: uuid.UUID
    project_id: Optional[uuid.UUID] = None
    start_date: date
    end_date: date
    coverage_details: Optional[str] = None
    annual_value: Optional[Decimal] = None
    scheduled_visits: Optional[list[Any]] = None


class AMCUpdate(BaseModel):
    end_date: Optional[date] = None
    coverage_details: Optional[str] = None
    annual_value: Optional[Decimal] = None
    status: Optional[AMCStatus] = None
    scheduled_visits: Optional[list[Any]] = None


class AMCOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customer_id: uuid.UUID
    project_id: Optional[uuid.UUID]
    start_date: date
    end_date: date
    coverage_details: Optional[str]
    annual_value: Optional[Decimal]
    scheduled_visits: Optional[list]
    status: AMCStatus
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class FeedbackCreate(BaseModel):
    rating: int
    comments: Optional[str] = None

    @field_validator("rating")
    @classmethod
    def rating_in_range(cls, v: int) -> int:
        if not 1 <= v <= 5:
            raise ValueError("rating must be between 1 and 5")
        return v


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    service_call_id: uuid.UUID
    rating: int
    comments: Optional[str]
    logged_by: uuid.UUID
    logged_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
