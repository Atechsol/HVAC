from pydantic import BaseModel, validator
from typing import Optional, List
from datetime import datetime

# ============= NOTE SCHEMAS =============

class NoteCreate(BaseModel):
    """Create a new personal note"""
    title: str
    content: str
    task_id: Optional[str] = None
    project_id: Optional[str] = None
    tags: List[str] = []
    category: Optional[str] = None
    is_pinned: bool = False
    
    @validator('title')
    def validate_title(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError('Note title cannot be empty')
        if len(v) > 200:
            raise ValueError('Note title too long (max 200 characters)')
        return v.strip()
    
    @validator('content')
    def validate_content(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError('Note content cannot be empty')
        return v.strip()
    
    @validator('tags')
    def validate_tags(cls, v):
        # Limit to 10 tags
        if len(v) > 10:
            raise ValueError('Maximum 10 tags allowed')
        # Each tag max 30 chars
        for tag in v:
            if len(tag) > 30:
                raise ValueError('Tag too long (max 30 characters)')
        return [tag.strip().lower() for tag in v]

class NoteUpdate(BaseModel):
    """Update a note"""
    title: Optional[str] = None
    content: Optional[str] = None
    task_id: Optional[str] = None
    project_id: Optional[str] = None
    tags: Optional[List[str]] = None
    category: Optional[str] = None
    is_pinned: Optional[bool] = None

class NoteResponse(BaseModel):
    """Note response"""
    id: str
    user_id: str
    title: str
    content: str
    
    # Context
    task_id: Optional[str] = None
    task_title: Optional[str] = None
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    
    # Organization
    tags: List[str] = []
    category: Optional[str] = None
    is_pinned: bool
    
    created_at: datetime
    updated_at: Optional[datetime] = None

class NoteSearchResponse(BaseModel):
    """Search results"""
    notes: List[NoteResponse]
    total: int
    page: int
    page_size: int