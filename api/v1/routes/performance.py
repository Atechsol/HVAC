from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from api.v1.deps import get_current_user, get_current_team_lead, get_current_super_admin, get_database
from schemas.performance import (
    ColorTierResponse, PerformanceBreakdownResponse, 
    TeamMemberPerformance, PerformanceRecalculateResponse
)
from services.performance_service import PerformanceCalculationService
from core.performance_config import config
from bson import ObjectId
from typing import List
from datetime import datetime
import time
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/performance", tags=["Performance"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db):
    """Get user details"""
    try:
        return await db.users.find_one({"_id": ObjectId(user_id)})
    except:
        return None

def get_tier_display_info(tier: str) -> dict:
    """Get tier display information"""
    tier_config = config.COLOR_TIERS.get(tier, config.COLOR_TIERS["below_average"])
    return {
        "tier_name": tier_config["name"],
        "tier_emoji": tier_config["emoji"],
        "tier_description": tier_config["description"]
    }

# ============= EMPLOYEE ROUTES (See Color Tier Only) =============

@router.get("/my-tier", response_model=ColorTierResponse)
async def get_my_performance_tier(
    period: str = None,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Employee sees ONLY their color tier (no numerical score).
    Privacy: Numerical points are hidden from employee view.
    """
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only employees can view their tier"
        )
    
    # Default to current period
    if not period:
        period = config.get_current_period()
    
    # Get performance record
    performance = await db.performance_scores.find_one({
        "user_id": str(current_user["_id"]),
        "period": period
    })
    
    if not performance:
        # No data yet - return unranked
        return ColorTierResponse(
            color_tier="unranked",
            tier_name="Unranked",
            tier_emoji="⚪",
            tier_description="Performance not yet calculated for this period",
            period=period,
            last_calculated=now_ist()
        )
    
    tier_info = get_tier_display_info(performance["color_tier"])
    
    return ColorTierResponse(
        color_tier=performance["color_tier"],
        tier_name=tier_info["tier_name"],
        tier_emoji=tier_info["tier_emoji"],
        tier_description=tier_info["tier_description"],
        period=performance["period"],
        last_calculated=performance["last_calculated"]
    )

# ============= TEAM LEAD ROUTES (See Team's Color Tiers Only) =============

@router.get("/my-team", response_model=List[TeamMemberPerformance])
async def get_team_performance(
    period: str = None,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    Team Lead sees color tiers of their team members (no numerical scores).
    """
    
    if not period:
        period = config.get_current_period()
    
    # Get team members
    teams = await db.teams.find({
        "team_lead_id": str(current_user["_id"]),
        "is_active": True
    }).to_list(length=None)
    
    if not teams:
        return []
    
    all_members = []
    for team in teams:
        all_members.extend(team.get("members", []))
    
    # Remove duplicates
    all_members = list(set(all_members))
    
    # Get performance for each member
    result = []
    for member_id in all_members:
        member = await get_user_details(member_id, db)
        if not member:
            continue
        
        performance = await db.performance_scores.find_one({
            "user_id": member_id,
            "period": period
        })
        
        if performance:
            tier_info = get_tier_display_info(performance["color_tier"])
            result.append(TeamMemberPerformance(
                user_id=member_id,
                user_name=member["full_name"],
                color_tier=performance["color_tier"],
                tier_name=tier_info["tier_name"],
                tier_emoji=tier_info["tier_emoji"],
                period=period
            ))
        else:
            # Unranked
            result.append(TeamMemberPerformance(
                user_id=member_id,
                user_name=member["full_name"],
                color_tier="unranked",
                tier_name="Unranked",
                tier_emoji="⚪",
                period=period
            ))
    
    # Sort by tier (elite first)
    tier_order = {"elite": 0, "standard": 1, "support": 2, "below_average": 3, "unranked": 4}
    result.sort(key=lambda x: tier_order.get(x.color_tier, 999))
    
    return result

# ============= CEO ROUTES (See All Numerical Scores) =============

@router.get("/all-employees", response_model=List[PerformanceBreakdownResponse])
async def get_all_employee_performance(
    period: str = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    CEO sees complete numerical breakdown for all employees.
    Full transparency for bonus/increment decisions.
    """
    
    if not period:
        period = config.get_current_period()
    
    # Get all performance records for this period
    performances = await db.performance_scores.find({
        "period": period
    }).sort("total_points", -1).to_list(length=None)  # Sort by score descending
    
    result = []
    for perf in performances:
        user = await get_user_details(perf["user_id"], db)
        if not user:
            continue
        
        tier_info = get_tier_display_info(perf["color_tier"])
        
        result.append(PerformanceBreakdownResponse(
            user_id=perf["user_id"],
            user_name=user["full_name"],
            period=perf["period"],
            total_points=perf["total_points"],
            task_output_points=perf["task_output_points"],
            activity_points=perf["activity_points"],
            task_completion_points=perf["task_completion_points"],
            checkpoint_progress_points=perf["checkpoint_progress_points"],
            quality_review_points=perf["quality_review_points"],
            total_tasks_completed=perf["total_tasks_completed"],
            tasks_before_due=perf["tasks_before_due"],
            tasks_on_time=perf["tasks_on_time"],
            tasks_late=perf["tasks_late"],
            total_checkpoints_completed=perf["total_checkpoints_completed"],
            checkpoints_ahead=perf["checkpoints_ahead"],
            checkpoints_on_time=perf["checkpoints_on_time"],
            checkpoints_late=perf["checkpoints_late"],
            first_review_approvals=perf["first_review_approvals"],
            one_revision_approvals=perf["one_revision_approvals"],
            multiple_revision_approvals=perf["multiple_revision_approvals"],
            activity_total_hours=perf["activity_total_hours"],
            activity_productive_hours=perf["activity_productive_hours"],
            activity_productive_percentage=perf["activity_productive_percentage"],
            activity_hours_score=perf["activity_hours_score"],
            activity_productivity_score=perf["activity_productivity_score"],
            color_tier=perf["color_tier"],
            tier_name=tier_info["tier_name"],
            tier_emoji=tier_info["tier_emoji"],
            tier_percentile=perf["tier_percentile"],
            last_calculated=perf["last_calculated"]
        ))
    
    return result

@router.get("/employee/{employee_id}", response_model=PerformanceBreakdownResponse)
async def get_employee_performance_details(
    employee_id: str,
    period: str = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get detailed performance breakdown for specific employee (CEO only)"""
    
    if not period:
        period = config.get_current_period()
    
    employee = await get_user_details(employee_id, db)
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found"
        )
    
    performance = await db.performance_scores.find_one({
        "user_id": employee_id,
        "period": period
    })
    
    if not performance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No performance data found for period {period}"
        )
    
    tier_info = get_tier_display_info(performance["color_tier"])
    
    return PerformanceBreakdownResponse(
        user_id=performance["user_id"],
        user_name=employee["full_name"],
        period=performance["period"],
        total_points=performance["total_points"],
        task_output_points=performance["task_output_points"],
        activity_points=performance["activity_points"],
        task_completion_points=performance["task_completion_points"],
        checkpoint_progress_points=performance["checkpoint_progress_points"],
        quality_review_points=performance["quality_review_points"],
        total_tasks_completed=performance["total_tasks_completed"],
        tasks_before_due=performance["tasks_before_due"],
        tasks_on_time=performance["tasks_on_time"],
        tasks_late=performance["tasks_late"],
        total_checkpoints_completed=performance["total_checkpoints_completed"],
        checkpoints_ahead=performance["checkpoints_ahead"],
        checkpoints_on_time=performance["checkpoints_on_time"],
        checkpoints_late=performance["checkpoints_late"],
        first_review_approvals=performance["first_review_approvals"],
        one_revision_approvals=performance["one_revision_approvals"],
        multiple_revision_approvals=performance["multiple_revision_approvals"],
        activity_total_hours=performance["activity_total_hours"],
        activity_productive_hours=performance["activity_productive_hours"],
        activity_productive_percentage=performance["activity_productive_percentage"],
        activity_hours_score=performance["activity_hours_score"],
        activity_productivity_score=performance["activity_productivity_score"],
        color_tier=performance["color_tier"],
        tier_name=tier_info["tier_name"],
        tier_emoji=tier_info["tier_emoji"],
        tier_percentile=performance["tier_percentile"],
        last_calculated=performance["last_calculated"]
    )

# ============= RECALCULATION (CEO Only) =============

@router.post("/recalculate", response_model=PerformanceRecalculateResponse)
async def recalculate_performance(
    period: str = None,
    background_tasks: BackgroundTasks = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    Manually trigger performance recalculation (CEO only).
    Normally runs automatically at end of month via scheduled job.
    """
    
    if not period:
        period = config.get_current_period()
    
    start_time = time.time()
    
    # Initialize performance service
    perf_service = PerformanceCalculationService(db)
    
    # Calculate and assign tiers
    scores = await perf_service.assign_color_tiers(period)
    
    end_time = time.time()
    calculation_time = f"{end_time - start_time:.2f}s"
    
    return PerformanceRecalculateResponse(
        period=period,
        employees_calculated=len(scores),
        calculation_time=calculation_time,
        message=f"Performance calculated for {len(scores)} employees"
    )