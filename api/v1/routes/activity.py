from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_user, get_current_super_admin, get_database
from schemas.activity import ActivityDataSubmit, ActivityStatsResponse
from datetime import datetime, date, timedelta, timezone
from typing import List, Optional
from bson import ObjectId
from core.performance_config import config

router = APIRouter(prefix="/activity", tags=["Activity Tracking"])

# Indian Standard Time (IST = UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))

def now_ist() -> datetime:
    """Get current time in IST"""
    return datetime.now(IST)

def today_ist_str() -> str:
    """Get today's date in IST as YYYY-MM-DD string"""
    return now_ist().strftime("%Y-%m-%d")

# ============= HELPER FUNCTIONS =============

def is_productive_app(app_name: str) -> bool:
    """Check if application is in productive apps list"""
    app_lower = app_name.lower()
    return any(productive.lower() in app_lower for productive in config.PRODUCTIVE_APPS)

async def get_user_by_email(email: str, db):
    """Get user by email"""
    return await db.users.find_one({"email": email})

# ============= SESSION MANAGEMENT ENDPOINTS =============

@router.get("/employee/session-count")
async def get_session_count(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get current session number for today.
    Called by agent on startup to determine session #.
    Returns next available session number (e.g., if 2 sessions exist, returns 3)
    """
    today = today_ist_str()
    
    # Count existing sessions for today
    session_count = await db.activity_sessions.count_documents({
        "employee_id": str(current_user["_id"]),
        "date": today
    })
    
    # Next session number is count + 1
    next_session = session_count + 1
    
    return {
        "session_count": next_session,
        "date": today,
        "employee_email": current_user["email"]
    }

@router.get("/employee/lifetime-totals")
async def get_lifetime_totals(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get lifetime cumulative totals from last session today.
    Agent uses this to resume tracking if clocking in multiple times.
    Returns totals from the most recent ENDED session today.
    """
    today = today_ist_str()
    
    # Find the most recent session for today
    last_session = await db.activity_sessions.find_one(
        {
            "employee_id": str(current_user["_id"]),
            "date": today,
            "status": "ended"  # Only completed sessions
        },
        sort=[("session_number", -1)]
    )
    
    if not last_session:
        return {
            "found": False,
            "date": today,
            "message": "No previous sessions found for today"
        }
    
    # Return cumulative totals from last session
    session_stats = last_session.get("session_stats", {})
    
    return {
        "found": True,
        "date": today,
        "session_number": last_session.get("session_number"),
        "lifetime_mouse": session_stats.get("total_mouse_movements", 0),
        "lifetime_keys": session_stats.get("total_key_presses", 0),
        "lifetime_active_seconds": session_stats.get("total_active_seconds", 0),
        "lifetime_idle_seconds": session_stats.get("total_idle_seconds", 0)
    }

# ============= ACTIVITY DATA SUBMISSION =============

@router.post("/track")
async def submit_activity_data(
    activity_data: ActivityDataSubmit,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Desktop agent submits activity data every 60 seconds.
    Supports session-based tracking with proper validation.
    Handles both regular snapshots and partial snapshots (on clockout).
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
    
    # Parse timestamp (convert to IST)
    try:
        timestamp = datetime.fromisoformat(activity_data.timestamp.replace('Z', '+00:00'))
        timestamp_ist = timestamp.astimezone(IST)
    except:
        timestamp_ist = now_ist()
    
    today = today_ist_str()
    session_number = activity_data.session_number if hasattr(activity_data, 'session_number') else 1
    
    # Find or create active session
    active_session = await db.activity_sessions.find_one({
        "employee_id": str(current_user["_id"]),
        "date": today,
        "session_number": session_number,
        "status": "active"
    })
    
    # Check if session already ended (clockout was called)
    if not active_session:
        # Check if session exists but ended
        ended_session = await db.activity_sessions.find_one({
            "employee_id": str(current_user["_id"]),
            "date": today,
            "session_number": session_number,
            "status": "ended"
        })
        
        if ended_session:
            # Check if this snapshot is after clockout
            clockout_time = ended_session.get("clock_out_time")
            if clockout_time and timestamp_ist > clockout_time.replace(tzinfo=IST):
                return {
                    "status": "rejected",
                    "reason": "session_already_ended",
                    "message": "Clockout already processed for this session"
                }
        
        # Create new session
        active_session = {
            "employee_id": str(current_user["_id"]),
            "employee_email": current_user["email"],
            "session_number": session_number,
            "date": today,
            "clock_in_time": timestamp_ist,
            "last_activity_time": timestamp_ist,
            "clock_out_time": None,
            "session_stats": {
                "total_active_seconds": 0,
                "total_idle_seconds": 0,
                "total_mouse_movements": 0,
                "total_key_presses": 0,
                "snapshot_count": 0
            },
            "applications": [],
            "status": "active",
            "created_at": now_ist()
        }
        
        result = await db.activity_sessions.insert_one(active_session)
        active_session["_id"] = result.inserted_id
    
    # Update session with new data
    is_partial = activity_data.is_partial if hasattr(activity_data, 'is_partial') else False
    
    update_data = {
        "last_activity_time": timestamp_ist,
        "session_stats.total_active_seconds": activity_data.active_time_seconds,
        "session_stats.total_idle_seconds": activity_data.idle_time_seconds,
        "session_stats.total_mouse_movements": activity_data.total_mouse_movements,
        "session_stats.total_key_presses": activity_data.total_key_presses,
        "updated_at": now_ist()
    }
    
    # Increment snapshot count (don't count very short partial snapshots)
        # Prepare update document
    update_document = {"$set": update_data}
    
    # Increment snapshot count (separate from $set)
    if not is_partial or (is_partial and activity_data.active_time > 30):
        update_document["$inc"] = {"session_stats.snapshot_count": 1}
    
    await db.activity_sessions.update_one(
        {"_id": active_session["_id"]},
        update_document
    )
    
    # Merge application data
    await merge_application_data(
        active_session["_id"],
        activity_data.applications,
        timestamp_ist,
        db
    )
    
    # Update daily summary
    await update_daily_summary(
        str(current_user["_id"]),
        current_user["email"],
        today,
        db
    )
    
    return {
        "status": "accepted",
        "message": "Activity data received",
        "timestamp": timestamp_ist.isoformat(),
        "is_idle": activity_data.is_idle,
        "is_partial": is_partial
    }

# ============= CLOCKOUT HANDLING =============

@router.post("/clockout")
async def handle_clockout(
    clockout_data: dict,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Handle explicit clockout signal from agent.
    Marks session as ended and prevents further data submission.
    Called when employee explicitly clocks out or agent shuts down.
    """
    today = today_ist_str()
    session_number = clockout_data.get("session_number", 1)
    
    # Parse clockout time
    try:
        clockout_time = datetime.fromisoformat(clockout_data["clockout_time"])
        clockout_time_ist = clockout_time.astimezone(IST)
    except:
        clockout_time_ist = now_ist()
    
    # Find active session
    session = await db.activity_sessions.find_one({
        "employee_id": str(current_user["_id"]),
        "date": today,
        "session_number": session_number,
        "status": "active"
    })
    
    if not session:
        return {
            "status": "no_active_session",
            "message": "No active session found"
        }
    
    # Mark session as ended
    await db.activity_sessions.update_one(
        {"_id": session["_id"]},
        {
            "$set": {
                "clock_out_time": clockout_time_ist,
                "status": "ended",
                "updated_at": now_ist()
            }
        }
    )
    
    # Update daily summary
    await update_daily_summary(
        str(current_user["_id"]),
        current_user["email"],
        today,
        db
    )
    
    return {
        "status": "success",
        "message": "Clockout recorded",
        "session_number": session_number,
        "clockout_time": clockout_time_ist.isoformat()
    }

# ============= HELPER FUNCTIONS FOR SESSION MANAGEMENT =============

async def merge_application_data(
    session_id: ObjectId,
    applications: list,
    timestamp: datetime,
    db
):
    """
    Merge application data into session.
    Updates existing apps or adds new ones.
    Maintains cumulative totals and metadata.
    """
    session = await db.activity_sessions.find_one({"_id": session_id})
    if not session:
        return
    
    existing_apps = {app["application"]: app for app in session.get("applications", [])}
    
    for app_data in applications:
        app_name = app_data.application
        
        if app_name in existing_apps:
            # Update existing app
            existing_apps[app_name]["total_time_seconds"] += app_data.time_spent_seconds
            existing_apps[app_name]["total_mouse_movements"] += app_data.mouse_movements
            existing_apps[app_name]["total_key_presses"] += app_data.key_presses
            existing_apps[app_name]["last_seen"] = timestamp
            
            # Update window titles (keep unique)
            if app_data.window_title:
                if "window_titles" not in existing_apps[app_name]:
                    existing_apps[app_name]["window_titles"] = []
                if app_data.window_title not in existing_apps[app_name]["window_titles"]:
                    existing_apps[app_name]["window_titles"].append(app_data.window_title)
            
            # Update URLs (keep unique)
            if app_data.url:
                if "urls" not in existing_apps[app_name]:
                    existing_apps[app_name]["urls"] = []
                if app_data.url not in existing_apps[app_name]["urls"]:
                    existing_apps[app_name]["urls"].append(app_data.url)
        else:
            # Add new app
            new_app = {
                "application": app_name,
                "total_time_seconds": app_data.time_spent_seconds,
                "total_mouse_movements": app_data.mouse_movements,
                "total_key_presses": app_data.key_presses,
                "window_titles": [app_data.window_title] if app_data.window_title else [],
                "urls": [app_data.url] if app_data.url else [],
                "last_seen": timestamp
            }
            existing_apps[app_name] = new_app
    
    # Update session with merged applications
    await db.activity_sessions.update_one(
        {"_id": session_id},
        {"$set": {"applications": list(existing_apps.values())}}
    )

async def update_daily_summary(
    employee_id: str,
    employee_email: str,
    date_str: str,
    db
):
    """
    Update or create daily summary by aggregating all sessions.
    Provides fast access to daily statistics without querying all snapshots.
    """
    # Get all sessions for this day
    sessions = await db.activity_sessions.find({
        "employee_id": employee_id,
        "date": date_str
    }).to_list(length=None)
    
    if not sessions:
        return
    
    # Aggregate totals across all sessions
    total_active = sum(s.get("session_stats", {}).get("total_active_seconds", 0) for s in sessions)
    total_idle = sum(s.get("session_stats", {}).get("total_idle_seconds", 0) for s in sessions)
    total_mouse = sum(s.get("session_stats", {}).get("total_mouse_movements", 0) for s in sessions)
    total_keys = sum(s.get("session_stats", {}).get("total_key_presses", 0) for s in sessions)
    
    # Merge applications from all sessions
    app_map = {}
    for session in sessions:
        for app in session.get("applications", []):
            app_name = app["application"]
            if app_name in app_map:
                app_map[app_name]["total_time_seconds"] += app["total_time_seconds"]
                app_map[app_name]["total_mouse_movements"] += app["total_mouse_movements"]
                app_map[app_name]["total_key_presses"] += app["total_key_presses"]
                if session["session_number"] not in app_map[app_name]["sessions_used"]:
                    app_map[app_name]["sessions_used"].append(session["session_number"])
            else:
                app_map[app_name] = {
                    "application": app_name,
                    "total_time_seconds": app["total_time_seconds"],
                    "total_mouse_movements": app["total_mouse_movements"],
                    "total_key_presses": app["total_key_presses"],
                    "percentage_of_active_time": 0.0,
                    "sessions_used": [session["session_number"]]
                }
    
    # Calculate percentages
    for app in app_map.values():
        if total_active > 0:
            app["percentage_of_active_time"] = round(
                (app["total_time_seconds"] / total_active) * 100, 2
            )
    
    # Calculate productive vs unproductive time
    productive_time = sum(
        app["total_time_seconds"]
        for app in app_map.values()
        if is_productive_app(app["application"])
    )
    unproductive_time = total_active - productive_time
    
    # Get first clock-in and last clock-out
    first_clock_in = min((s["clock_in_time"] for s in sessions), default=now_ist())
    last_clock_out = max(
        (s["clock_out_time"] for s in sessions if s.get("clock_out_time")),
        default=now_ist()
    )
    
    # Upsert daily summary
    await db.activity_daily_summary.update_one(
        {
            "employee_id": employee_id,
            "date": date_str
        },
        {
            "$set": {
                "employee_email": employee_email,
                "total_sessions": len(sessions),
                "total_active_seconds": total_active,
                "total_idle_seconds": total_idle,
                "total_mouse_movements": total_mouse,
                "total_key_presses": total_keys,
                "applications": list(app_map.values()),
                "productive_time_seconds": productive_time,
                "unproductive_time_seconds": unproductive_time,
                "productivity_percentage": round(
                    (productive_time / total_active * 100) if total_active > 0 else 0, 2
                ),
                "first_clock_in": first_clock_in,
                "last_clock_out": last_clock_out,
                "last_updated": now_ist()
            }
        },
        upsert=True
    )

# ============= ACTIVITY STATISTICS =============

@router.get("/my-stats", response_model=ActivityStatsResponse)
async def get_my_activity_stats(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get activity statistics for current user.
    Uses daily summaries for efficient querying.
    """
    
    # Default to current month if no dates provided
    if not start_date or not end_date:
        start_date, end_date_dt = config.get_period_dates()
        end_date = end_date_dt.date()
        start_date = start_date.date()
    
    start_datetime = datetime.combine(start_date, datetime.min.time())
    end_datetime = datetime.combine(end_date, datetime.max.time())
    
    # Use daily summaries for efficiency
    summaries = await db.activity_daily_summary.find({
        "employee_id": str(current_user["_id"]),
        "date": {
            "$gte": start_date.strftime("%Y-%m-%d"),
            "$lte": end_date.strftime("%Y-%m-%d")
        }
    }).to_list(length=None)
    
    if not summaries:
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
    
    # Aggregate across days
    total_active = sum(s["total_active_seconds"] for s in summaries)
    total_idle = sum(s["total_idle_seconds"] for s in summaries)
    total_mouse = sum(s["total_mouse_movements"] for s in summaries)
    total_keys = sum(s["total_key_presses"] for s in summaries)
    
    # Merge applications
    app_map = {}
    for summary in summaries:
        for app in summary.get("applications", []):
            app_name = app["application"]
            if app_name in app_map:
                app_map[app_name] += app["total_time_seconds"]
            else:
                app_map[app_name] = app["total_time_seconds"]
    
    # Calculate productive vs unproductive
    productive_time = sum(t for app, t in app_map.items() if is_productive_app(app))
    unproductive_time = sum(t for app, t in app_map.items() if not is_productive_app(app))
    
    productive_percentage = (productive_time / total_active * 100) if total_active > 0 else 0.0
    
    # Top applications
    top_apps = sorted(
        [{"app": app, "hours": time / 3600} for app, time in app_map.items()],
        key=lambda x: x["hours"],
        reverse=True
    )[:10]
    
    return ActivityStatsResponse(
        total_active_hours=round(total_active / 3600, 2),
        total_idle_hours=round(total_idle / 3600, 2),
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
    """
    Get activity statistics for any employee (CEO only).
    Uses daily summaries for efficient querying.
    """
    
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
    
    # Use daily summaries (same as my-stats)
    summaries = await db.activity_daily_summary.find({
        "employee_id": employee_id,
        "date": {
            "$gte": start_date.strftime("%Y-%m-%d"),
            "$lte": end_date.strftime("%Y-%m-%d")
        }
    }).to_list(length=None)
    
    if not summaries:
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
    
    # Same aggregation logic as my-stats
    total_active = sum(s["total_active_seconds"] for s in summaries)
    total_idle = sum(s["total_idle_seconds"] for s in summaries)
    total_mouse = sum(s["total_mouse_movements"] for s in summaries)
    total_keys = sum(s["total_key_presses"] for s in summaries)
    
    app_map = {}
    for summary in summaries:
        for app in summary.get("applications", []):
            app_name = app["application"]
            app_map[app_name] = app_map.get(app_name, 0) + app["total_time_seconds"]
    
    productive_time = sum(t for app, t in app_map.items() if is_productive_app(app))
    unproductive_time = sum(t for app, t in app_map.items() if not is_productive_app(app))
    productive_percentage = (productive_time / total_active * 100) if total_active > 0 else 0.0
    
    top_apps = sorted(
        [{"app": app, "hours": time / 3600} for app, time in app_map.items()],
        key=lambda x: x["hours"],
        reverse=True
    )[:10]
    
    return ActivityStatsResponse(
        total_active_hours=round(total_active / 3600, 2),
        total_idle_hours=round(total_idle / 3600, 2),
        total_mouse_movements=total_mouse,
        total_key_presses=total_keys,
        productive_app_time_hours=round(productive_time / 3600, 2),
        unproductive_app_time_hours=round(unproductive_time / 3600, 2),
        productive_percentage=round(productive_percentage, 2),
        top_applications=top_apps,
        period_start=start_datetime,
        period_end=end_datetime
    )