from pydantic import BaseModel, validator
from typing import Optional, List
from datetime import datetime
from .checkpoint import CheckpointResponse, CheckpointCreate

# ============= PROJECT DOCUMENT SCHEMAS =============
class ProjectDocumentUpload(BaseModel):
    filename: str
    file_path: str
    file_size: Optional[int] = None
    file_type: Optional[str] = None

class ProjectDocumentResponse(BaseModel):
    doc_id: str
    filename: str
    file_path: str
    file_size: Optional[int] = None
    file_type: Optional[str] = None
    uploaded_by: str
    uploaded_by_name: Optional[str] = None
    uploaded_at: datetime

# ============= PROJECT SCHEMAS =============

class ProjectCreate(BaseModel):
    """CEO creates project and assigns to Team Lead"""
    project_name: str
    description: Optional[str] = None
    assigned_to_team_lead: str  # Team Lead user_id
    team_id: str  # Team ID
    priority: Optional[str] = "medium"
    start_date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    checkpoints: Optional[List[CheckpointCreate]] = []
    
    @validator('priority')
    def validate_priority(cls, v):
        valid_priorities = ["low", "medium", "high", "critical"]
        if v not in valid_priorities:
            raise ValueError(f'Priority must be one of: {", ".join(valid_priorities)}')
        return v
    
    @validator('checkpoints')
    def validate_checkpoints(cls, v):
        if v and len(v) > 0:
            # Validate total percentage = 100
            total_percentage = sum(cp.percentage for cp in v)
            if abs(total_percentage - 100.0) > 0.01:
                raise ValueError(f'Checkpoint percentages must sum to 100%. Current total: {total_percentage}%')
        return v

class ProjectUpdate(BaseModel):
    """CEO or Team Lead can update project details"""
    project_name: Optional[str] = None
    description: Optional[str] = None
    assigned_to_team_lead: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    start_date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    completion_date: Optional[datetime] = None

class ProjectStatusUpdate(BaseModel):
    status: str  # "assigned", "in_progress", "completed", "on_hold", "cancelled"
    completion_date: Optional[datetime] = None
    
    @validator('status')
    def validate_status(cls, v):
        valid_statuses = ["assigned", "in_progress", "completed", "on_hold", "cancelled"]
        if v not in valid_statuses:
            raise ValueError(f'Status must be one of: {", ".join(valid_statuses)}')
        return v

class ProjectResponse(BaseModel):
    id: str
    project_name: str
    description: Optional[str] = None
    assigned_to_team_lead: str
    team_lead_name: Optional[str] = None
    team_id: str
    team_name: Optional[str] = None
    created_by: str
    created_by_name: Optional[str] = None
    status: str
    priority: str
    progress_percentage: float = 0.0
    total_tasks: int = 0
    completed_tasks: int = 0
    total_checkpoints: int = 0
    completed_checkpoints: int = 0
    document_count: int = 0
    start_date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    completion_date: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

class ProjectDetailResponse(ProjectResponse):
    """Detailed project view with checkpoints and documents"""
    checkpoints: List[CheckpointResponse] = []
    documents: List[ProjectDocumentResponse] = []
    team_lead_details: Optional[dict] = None
    team_details: Optional[dict] = None