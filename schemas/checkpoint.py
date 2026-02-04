from pydantic import BaseModel, validator
from typing import Optional
from datetime import datetime

# ============= CHECKPOINT SCHEMAS =============

class CheckpointCreate(BaseModel):
    name: str
    description: Optional[str] = None
    percentage: float
    target_date: Optional[datetime] = None
    order: int = 1
    
    @validator('percentage')
    def validate_percentage(cls, v):
        if v <= 0 or v > 100:
            raise ValueError('Percentage must be between 0 and 100')
        return v
    
    @validator('name')
    def validate_name(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError('Checkpoint name cannot be empty')
        return v.strip()

class CheckpointUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    percentage: Optional[float] = None
    target_date: Optional[datetime] = None
    order: Optional[int] = None
    notes: Optional[str] = None
    
    @validator('percentage')
    def validate_percentage(cls, v):
        if v is not None and (v <= 0 or v > 100):
            raise ValueError('Percentage must be between 0 and 100')
        return v

class CheckpointStatusUpdate(BaseModel):
    status: str  # "pending", "in_progress", "completed"
    notes: Optional[str] = None
    
    @validator('status')
    def validate_status(cls, v):
        valid_statuses = ["pending", "in_progress", "completed"]
        if v not in valid_statuses:
            raise ValueError(f'Status must be one of: {", ".join(valid_statuses)}')
        return v

class CheckpointResponse(BaseModel):
    checkpoint_id: str
    name: str
    description: Optional[str] = None
    percentage: float
    status: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    notes: Optional[str] = None
    order: int
    target_date: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    # Additional info for display
    is_overdue: Optional[bool] = None  # Calculated in API
    days_until_due: Optional[int] = None  # Calculated in API

class CheckpointBulkCreate(BaseModel):
    """For creating multiple checkpoints at once"""
    checkpoints: list[CheckpointCreate]
    
    @validator('checkpoints')
    def validate_checkpoints(cls, v):
        if not v or len(v) == 0:
            raise ValueError('At least one checkpoint is required')
        
        # Validate total percentage = 100
        total_percentage = sum(cp.percentage for cp in v)
        if abs(total_percentage - 100.0) > 0.01:  # Allow small floating point errors
            raise ValueError(f'Checkpoint percentages must sum to 100%. Current total: {total_percentage}%')
        
        return v