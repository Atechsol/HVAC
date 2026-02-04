from pydantic import BaseModel, validator
from typing import Optional
from datetime import datetime

# ============= MESSAGE SCHEMAS =============

class MessageCreate(BaseModel):
    """Create a new message"""
    to_user: str
    content: str
    task_id: Optional[str] = None
    project_id: Optional[str] = None
    leave_request_id: Optional[str] = None
    checkpoint_id: Optional[str] = None
    parent_message_id: Optional[str] = None  # For replies
    
    @validator('content')
    def validate_content(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError('Message content cannot be empty')
        if len(v) > 5000:
            raise ValueError('Message content too long (max 5000 characters)')
        return v.strip()

class MessageResponse(BaseModel):
    """Message response"""
    id: str
    from_user: str
    from_user_name: Optional[str] = None
    to_user: str
    to_user_name: Optional[str] = None
    content: str
    
    # Context
    task_id: Optional[str] = None
    task_title: Optional[str] = None
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    leave_request_id: Optional[str] = None
    checkpoint_id: Optional[str] = None
    
    # Threading
    parent_message_id: Optional[str] = None
    thread_root_id: Optional[str] = None
    reply_count: Optional[int] = 0
    
    # Status
    is_read: bool
    read_at: Optional[datetime] = None
    
    created_at: datetime
    updated_at: Optional[datetime] = None

class MessageThreadResponse(BaseModel):
    """Message thread with replies"""
    root_message: MessageResponse
    replies: list[MessageResponse] = []
    total_replies: int

class ConversationResponse(BaseModel):
    """Conversation between two users"""
    other_user_id: str
    other_user_name: str
    last_message: MessageResponse
    unread_count: int
    total_messages: int

# ============= WEBSOCKET SCHEMAS =============

class WebSocketMessage(BaseModel):
    """WebSocket message format"""
    type: str  # "message", "typing", "read", "error"
    data: dict