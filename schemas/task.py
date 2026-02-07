from pydantic import BaseModel, validator
from typing import Optional
from datetime import datetime

# ============= TASK SCHEMAS =============

class TaskCreate(BaseModel):
    """Team Lead creates task for Employee"""
    title: str
    description: str
    assigned_to: str  # Employee user_id
    project_id: str  # Required
    checkpoint_id: Optional[str] = None  # Optional checkpoint link
    due_date: Optional[datetime] = None
    priority: str = "medium"
    
    @validator('title')
    def validate_title(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError('Task title cannot be empty')
        return v.strip()
    
    @validator('priority')
    def validate_priority(cls, v):
        valid_priorities = ["low", "medium", "high", "critical"]
        if v not in valid_priorities:
            raise ValueError(f'Priority must be one of: {", ".join(valid_priorities)}')
        return v

class TaskUpdate(BaseModel):
    """Team Lead can update task details"""
    title: Optional[str] = None
    description: Optional[str] = None
    assigned_to: Optional[str] = None
    checkpoint_id: Optional[str] = None
    due_date: Optional[datetime] = None
    priority: Optional[str] = None

class TaskStatusUpdate(BaseModel):
    """Employee updates task status"""
    status: str  # "in_progress", "pending_review"
    employee_notes: Optional[str] = None
    
    @validator('status')
    def validate_status(cls, v):
        allowed_statuses = ["in_progress", "pending_review"]
        if v not in allowed_statuses:
            raise ValueError(f'Employee can only set status to: {", ".join(allowed_statuses)}')
        return v

class TaskReviewUpdate(BaseModel):
    """Team Lead reviews and validates task"""
    status: str  # "completed", "revision_needed"
    review_notes: Optional[str] = None
    
    @validator('status')
    def validate_status(cls, v):
        allowed_statuses = ["completed", "revision_needed"]
        if v not in allowed_statuses:
            raise ValueError(f'Review status must be: {", ".join(allowed_statuses)}')
        return v

class TaskResponse(BaseModel):
    id: str
    title: str
    description: str
    assigned_to: str
    assigned_to_name: Optional[str] = None
    assigned_by: str
    assigned_by_name: Optional[str] = None
    project_id: str
    project_name: Optional[str] = None
    checkpoint_id: Optional[str] = None
    checkpoint_name: Optional[str] = None
    status: str
    due_date: Optional[datetime] = None
    priority: str
    created_at: datetime
    started_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    # Additional calculated fields
    is_overdue: Optional[bool] = None
    days_until_due: Optional[int] = None

class TaskDetailResponse(TaskResponse):
    """Detailed task view with all notes and history"""
    review_notes: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_by_name: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    employee_notes: Optional[str] = None
    project_details: Optional[dict] = None
    checkpoint_details: Optional[dict] = None