from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class Checkpoint(BaseModel):
    """
    Team Lead-defined progress milestones for project tracking.
    Similar to BA milestones but for deliverables instead of payments.
    """
    checkpoint_id: str  # UUID
    name: str  # e.g., "Phase 1: Design Complete", "User Testing Done"
    description: Optional[str] = None  # Detailed requirements
    percentage: float  # Progress weight (e.g., 25.0 for 25% of project)
    
    # Status tracking (manual by Team Lead)
    status: str = "pending"  # pending, in_progress, completed
    
    # Manual updates by Team Lead
    started_at: Optional[datetime] = None  # When TL marks "in_progress"
    completed_at: Optional[datetime] = None  # When TL marks "completed"
    
    # Optional notes/documentation
    notes: Optional[str] = None  # TL can add progress notes
    
    # Order/sequence
    order: int = 1  # Display order (1, 2, 3...)
    
    # Dates
    target_date: Optional[datetime] = None  # When this should be done
    created_at: datetime = datetime.utcnow()
    updated_at: Optional[datetime] = None