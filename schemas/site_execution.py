import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict
from models.site_execution import ActivityCategory, ActivityStatus


class ActivityCreate(BaseModel):
    category: ActivityCategory
    name: str
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None


class ActivityUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[ActivityCategory] = None
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None
    actual_start: Optional[date] = None
    actual_end: Optional[date] = None
    completion_pct: Optional[Decimal] = None
    status: Optional[ActivityStatus] = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    category: ActivityCategory
    name: str
    planned_start: Optional[date]
    planned_end: Optional[date]
    actual_start: Optional[date]
    actual_end: Optional[date]
    completion_pct: Decimal
    status: ActivityStatus
    created_at: datetime
    updated_at: datetime


class ProgressLogCreate(BaseModel):
    activity_id: uuid.UUID
    log_date: date
    progress_pct: Optional[Decimal] = None
    work_done: Optional[str] = None
    issues: Optional[str] = None
    photos: Optional[list[Any]] = None


class ProgressLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    activity_id: uuid.UUID
    log_date: date
    logged_by: uuid.UUID
    progress_pct: Optional[Decimal]
    work_done: Optional[str]
    issues: Optional[str]
    photos: Optional[list]
    created_at: datetime
    updated_at: datetime


class WeeklyReviewCreate(BaseModel):
    review_date: date
    attendees: Optional[list[Any]] = None
    summary: Optional[str] = None
    action_items: Optional[list[Any]] = None


class WeeklyReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    review_date: date
    scheduled_by: uuid.UUID
    attendees: Optional[list]
    summary: Optional[str]
    planned_vs_actual: Optional[dict]
    action_items: Optional[list]
    created_at: datetime
    updated_at: datetime
