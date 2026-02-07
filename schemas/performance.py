from pydantic import BaseModel
from typing import Optional
from datetime import datetime

# ============= PERFORMANCE SCHEMAS =============

class ColorTierResponse(BaseModel):
    """Employee sees only color tier (no numerical score)"""
    color_tier: str  # elite, standard, support, below_average, unranked
    tier_name: str
    tier_emoji: str
    tier_description: str
    period: str
    last_calculated: datetime

class PerformanceBreakdownResponse(BaseModel):
    """CEO sees full numerical breakdown"""
    user_id: str
    user_name: str
    period: str
    
    # Overall scores
    total_points: float
    task_output_points: float
    activity_points: float
    
    # Task component breakdown
    task_completion_points: float
    checkpoint_progress_points: float
    quality_review_points: float
    
    # Task statistics
    total_tasks_completed: int
    tasks_before_due: int
    tasks_on_time: int
    tasks_late: int
    
    total_checkpoints_completed: int
    checkpoints_ahead: int
    checkpoints_on_time: int
    checkpoints_late: int
    
    first_review_approvals: int
    one_revision_approvals: int
    multiple_revision_approvals: int
    
    # Activity statistics
    activity_total_hours: float
    activity_productive_hours: float
    activity_productive_percentage: float
    activity_hours_score: float
    activity_productivity_score: float
    
    # Tier
    color_tier: str
    tier_name: str
    tier_emoji: str
    tier_percentile: float
    
    last_calculated: datetime

class TeamMemberPerformance(BaseModel):
    """Team Lead sees team members' color tiers only"""
    user_id: str
    user_name: str
    color_tier: str
    tier_name: str
    tier_emoji: str
    period: str

class PerformanceRecalculateResponse(BaseModel):
    """Response after recalculation"""
    period: str
    employees_calculated: int
    calculation_time: str
    message: str