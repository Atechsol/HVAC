from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class Note(BaseModel):
    """
    Personal notes for individual users.
    Each user can only see and edit their own notes.
    Used for task reminders, personal documentation, etc.
    """
    user_id: str  # Owner of the note
    title: str
    content: str
    
    # Optional context linking
    task_id: Optional[str] = None
    project_id: Optional[str] = None
    
    # Organization
    tags: List[str] = []  # User-defined tags for filtering
    category: Optional[str] = None  # e.g., "work", "reminder", "idea"
    
    # Pinning
    is_pinned: bool = False
    
    # Metadata
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    is_deleted: bool = False