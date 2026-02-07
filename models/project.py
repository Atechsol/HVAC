from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class ProjectDocument(BaseModel):
    doc_id: str
    filename: str
    file_path: str
    file_size: Optional[int] = None
    file_type: Optional[str] = None
    uploaded_by: str  # User ID
    uploaded_at: datetime = datetime.utcnow()

class ProjectCheckpoint(BaseModel):
    """Checkpoint embedded in project (like BA milestones)"""
    checkpoint_id: str
    name: str
    description: Optional[str] = None
    percentage: float  # Must sum to 100 across all checkpoints
    status: str = "pending"  # pending, in_progress, completed
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    notes: Optional[str] = None
    order: int = 1
    target_date: Optional[datetime] = None
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None

class Project(BaseModel):
    project_name: str
    description: Optional[str] = None
    
    # Assignment (SMC specific)
    created_by: str  # CEO (super_admin) user_id
    assigned_to_team_lead: str  # Team Lead user_id
    team_id: str  # Which team owns this
    
    # Checkpoints (like BA milestones)
    checkpoints: List[ProjectCheckpoint] = []
    
    # Documents
    documents: List[ProjectDocument] = []
    
    # Project details
    status: str = "assigned"  # assigned, in_progress, completed, on_hold, cancelled
    priority: Optional[str] = "medium"  # low, medium, high, critical
    
    # Dates
    start_date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    completion_date: Optional[datetime] = None
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None
    
    # Progress tracking (auto-calculated from checkpoints)
    progress_percentage: float = 0.0  # Sum of completed checkpoint percentages
    total_tasks: int = 0  # Total tasks in this project
    completed_tasks: int = 0  # Completed tasks