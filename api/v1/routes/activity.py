from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_user, get_current_super_admin, get_database
from schemas.activity import ActivityDataSubmit, ActivityStatsResponse
from models.activity import ActivitySnapshot
from datetime import datetime, date
from typing import List, Optional
from bson import ObjectId
from core.performance_config import config

router = APIRouter(prefix="/activity", tags=["Activity Tracking"])

# ============= HELPER FUNCTIONS =============

def is_productive_app(app_name: str) -> bool:
    """Check if application is in productive apps list"""
    app_lower = app_name.lower()
    return any(productive.lower() in app_lower for productive in config.PRODUCTIVE_APPS)

async def get_user_by_email(email: str, db):
    """Get user by email"""
    return await db.users.find_one({"email": email})

# ============= ACTIVITY DATA SUBMISSION =============

@router.post("/track")
async def submit_activity_data(
    activity_data: ActivityDataSubmit,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Desktop agent submits activity data every 10 seconds.
    Called by desktop agent with bearer token authentication.
    """
    
    # Verify user is active
    if not current_user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled"
        )
    
    # Only employees and team leads can submit activity
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only employees can submit activity data"
        )
    
    # Parse timestamp
    try:
        timestamp = datetime.fromisoformat(activity_data.timestamp.replace('Z', '+00:00'))
    except:
        timestamp = datetime.utcnow()
    
    # Build activity snapshot document
    activity_snapshot = {
        "employee_email": current_user["email"],
        "employee_id": str(current_user["_id"]),
        "timestamp": timestamp,
        "recorded_at": datetime.utcnow(),
        "is_idle": activity_data.is_idle,
        "current_application": activity_data.current_application,
        
        # Interval data
        "applications": [app.dict() for app in activity_data.applications],
        "applications_total_time_seconds": activity_data.applications_total_time_seconds,
        
        # Lifetime cumulative
        "idle_time_seconds": activity_data.idle_time_seconds,
        "active_time_seconds": activity_data.active_time_seconds,
        "total_mouse_movements": activity_data.total_mouse_movements,
        "total_key_presses": activity_data.total_key_presses,
        
        # Current session
        "idle_time": activity_data.idle_time,
        "active_time": activity_data.active_time,
        "mouse_events": activity_data.mouse_events,
        "keyboard_events": activity_data.keyboard_events
    }
    
    # Store in database
    await db.activities.insert_one(activity_snapshot)
    
    return {
        "message": "Activity data received",
        "timestamp": timestamp.isoformat(),
        "is_idle": activity_data.is_idle
    }

# ============= ACTIVITY STATISTICS =============

@router.get("/my-stats", response_model=ActivityStatsResponse)
async def get_my_activity_stats(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get activity statistics for current user"""
    
    # Default to current month if no dates provided
    if not start_date or not end_date:
        start_date, end_date_dt = config.get_period_dates()
        end_date = end_date_dt.date()
        start_date = start_date.date()
    
    start_datetime = datetime.combine(start_date, datetime.min.time())
    end_datetime = datetime.combine(end_date, datetime.max.time())
    
    # Get all activity snapshots for this period
    activities = await db.activities.find({
        "employee_id": str(current_user["_id"]),
        "recorded_at": {
            "$gte": start_datetime,
            "$lte": end_datetime
        }
    }).sort("recorded_at", 1).to_list(length=None)
    
    if not activities:
        return ActivityStatsResponse(
            total_active_hours=0.0,
            total_idle_hours=0.0,
            total_mouse_movements=0,
            total_key_presses=0,
            productive_app_time_hours=0.0,
            unproductive_app_time_hours=0.0,
            productive_percentage=0.0,
            top_applications=[],
            period_start=start_datetime,
            period_end=end_datetime
        )
    
    # Use the latest snapshot for cumulative totals
    latest_activity = activities[-1]
    
    total_active_seconds = latest_activity.get("active_time_seconds", 0)
    total_idle_seconds = latest_activity.get("idle_time_seconds", 0)
    total_mouse = latest_activity.get("total_mouse_movements", 0)
    total_keys = latest_activity.get("total_key_presses", 0)
    
    # Aggregate application time
    app_time_map = {}
    
    for activity in activities:
        for app in activity.get("applications", []):
            app_name = app.get("application", "Unknown")
            time_spent = app.get("time_spent_seconds", 0)
            
            if app_name in app_time_map:
                app_time_map[app_name] += time_spent
            else:
                app_time_map[app_name] = time_spent
    
    # Calculate productive vs unproductive time
    productive_time = 0
    unproductive_time = 0
    
    for app_name, time_seconds in app_time_map.items():
        if is_productive_app(app_name):
            productive_time += time_seconds
        else:
            unproductive_time += time_seconds
    
    total_app_time = productive_time + unproductive_time
    productive_percentage = (productive_time / total_app_time * 100) if total_app_time > 0 else 0.0
    
    # Top applications
    top_apps = sorted(
        [{"app": app, "hours": time / 3600} for app, time in app_time_map.items()],
        key=lambda x: x["hours"],
        reverse=True
    )[:10]
    
    return ActivityStatsResponse(
        total_active_hours=round(total_active_seconds / 3600, 2),
        total_idle_hours=round(total_idle_seconds / 3600, 2),
        total_mouse_movements=total_mouse,
        total_key_presses=total_keys,
        productive_app_time_hours=round(productive_time / 3600, 2),
        unproductive_app_time_hours=round(unproductive_time / 3600, 2),
        productive_percentage=round(productive_percentage, 2),
        top_applications=top_apps,
        period_start=start_datetime,
        period_end=end_datetime
    )

# ============= CEO ACTIVITY VIEWING =============

@router.get("/employee/{employee_id}/stats", response_model=ActivityStatsResponse)
async def get_employee_activity_stats(
    employee_id: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get activity statistics for any employee (CEO only)"""
    
    # Default to current month
    if not start_date or not end_date:
        start_date, end_date_dt = config.get_period_dates()
        end_date = end_date_dt.date()
        start_date = start_date.date()
    
    start_datetime = datetime.combine(start_date, datetime.min.time())
    end_datetime = datetime.combine(end_date, datetime.max.time())
    
    # Get employee
    try:
        employee = await db.users.find_one({"_id": ObjectId(employee_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid employee ID"
        )
    
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found"
        )
    
    # Get activity data (same logic as my-stats)
    activities = await db.activities.find({
        "employee_id": employee_id,
        "recorded_at": {
            "$gte": start_datetime,
            "$lte": end_datetime
        }
    }).sort("recorded_at", 1).to_list(length=None)
    
    if not activities:
        return ActivityStatsResponse(
            total_active_hours=0.0,
            total_idle_hours=0.0,
            total_mouse_movements=0,
            total_key_presses=0,
            productive_app_time_hours=0.0,
            unproductive_app_time_hours=0.0,
            productive_percentage=0.0,
            top_applications=[],
            period_start=start_datetime,
            period_end=end_datetime
        )
    
    # Same calculation as above
    latest_activity = activities[-1]
    
    total_active_seconds = latest_activity.get("active_time_seconds", 0)
    total_idle_seconds = latest_activity.get("idle_time_seconds", 0)
    total_mouse = latest_activity.get("total_mouse_movements", 0)
    total_keys = latest_activity.get("total_key_presses", 0)
    
    app_time_map = {}
    for activity in activities:
        for app in activity.get("applications", []):
            app_name = app.get("application", "Unknown")
            time_spent = app.get("time_spent_seconds", 0)
            app_time_map[app_name] = app_time_map.get(app_name, 0) + time_spent
    
    productive_time = sum(time for app, time in app_time_map.items() if is_productive_app(app))
    unproductive_time = sum(time for app, time in app_time_map.items() if not is_productive_app(app))
    total_app_time = productive_time + unproductive_time
    productive_percentage = (productive_time / total_app_time * 100) if total_app_time > 0 else 0.0
    
    top_apps = sorted(
        [{"app": app, "hours": time / 3600} for app, time in app_time_map.items()],
        key=lambda x: x["hours"],
        reverse=True
    )[:10]
    
    return ActivityStatsResponse(
        total_active_hours=round(total_active_seconds / 3600, 2),
        total_idle_hours=round(total_idle_seconds / 3600, 2),
        total_mouse_movements=total_mouse,
        total_key_presses=total_keys,
        productive_app_time_hours=round(productive_time / 3600, 2),
        unproductive_app_time_hours=round(unproductive_time / 3600, 2),
        productive_percentage=round(productive_percentage, 2),
        top_applications=top_apps,
        period_start=start_datetime,
        period_end=end_datetime
    )