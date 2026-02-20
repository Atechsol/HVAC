from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

class Task(BaseModel):
    """
    Tasks are created by Team Leads and assigned to Employees.
    Tasks can be linked to project checkpoints for progress tracking.
    """
    title: str
    description: str
    
    # Assignment
    assigned_to: str  # Employee user_id
    assigned_by: str  # Team Lead user_id
    
    # Project/Checkpoint linking
    project_id: str  # Required - tasks must belong to a project
    checkpoint_id: Optional[str] = None  # Optional - link to specific checkpoint
    
    # Status tracking
    status: str = "assigned"  # assigned, in_progress, pending_review, completed, revision_needed
    
    # Dates
    due_date: Optional[datetime] = None
    created_at: datetime = now_ist()
    started_at: Optional[datetime] = None  # When employee starts
    submitted_at: Optional[datetime] = None  # When employee submits for review
    completed_at: Optional[datetime] = None  # When team lead approves
    
    # Validation by Team Lead
    review_notes: Optional[str] = None  # Team Lead feedback
    reviewed_by: Optional[str] = None  # Team Lead user_id who reviewed
    reviewed_at: Optional[datetime] = None
    
    # Employee notes
    employee_notes: Optional[str] = None  # Employee can add progress notes
    
    # Priority
    priority: str = "medium"  # low, medium, high, critical
    
    # Metadata
    updated_at: Optional[datetime] = None