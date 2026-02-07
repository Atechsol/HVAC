from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class Message(BaseModel):
    """
    Contextual messaging system with threading support.
    Messages can be linked to tasks, projects, or leave requests.
    """
    from_user: str  # Sender user_id
    to_user: str  # Recipient user_id
    content: str
    
    # Context linking (optional)
    task_id: Optional[str] = None
    project_id: Optional[str] = None
    leave_request_id: Optional[str] = None
    checkpoint_id: Optional[str] = None
    
    # Threading
    parent_message_id: Optional[str] = None  # For replies
    thread_root_id: Optional[str] = None  # Root message of thread
    
    # Status
    is_read: bool = False
    read_at: Optional[datetime] = None
    
    # Metadata
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None  # Soft delete
    is_deleted: bool = False