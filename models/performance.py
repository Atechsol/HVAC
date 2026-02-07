from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class PerformanceScore(BaseModel):
    """
    Stores monthly performance scores for employees.
    Points are calculated from task/checkpoint completion.
    """
    user_id: str
    period: str  # Format: "2025-01" for January 2025
    
    # Point breakdown
    task_completion_points: float = 0.0
    checkpoint_progress_points: float = 0.0
    quality_review_points: float = 0.0
    total_points: float = 0.0
    
    # Task statistics
    total_tasks_completed: int = 0
    tasks_before_due: int = 0
    tasks_on_time: int = 0
    tasks_late: int = 0
    
    # Checkpoint statistics
    total_checkpoints_completed: int = 0
    checkpoints_ahead: int = 0
    checkpoints_on_time: int = 0
    checkpoints_late: int = 0
    
    # Quality statistics
    first_review_approvals: int = 0
    one_revision_approvals: int = 0
    multiple_revision_approvals: int = 0
    
    # Tier assignment
    color_tier: str = "unranked"  # elite, standard, support, below_average, unranked
    tier_percentile: Optional[float] = None  # 0-100 (higher is better)
    
    # Metadata
    last_calculated: datetime = datetime.utcnow()
    calculation_version: str = "1.0"  # Track config version
    
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None