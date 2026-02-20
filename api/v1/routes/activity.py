# Backend/api/v1/routes/activity.py

"""
Activity Tracking API Routes with IST timezone support.
All endpoints handle activity sessions and cumulative tracking.
"""

from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from api.v1.deps import get_current_user, get_database
from models.user import User
from schemas.activity import (
    ActivitySnapshotRequest,
    ClockOutRequest,
    ActivitySessionResponse,
    LifetimeTotalsResponse,
    SessionCountResponse
)
from services.activity_tracker_service import ActivityTrackerService
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/activity", tags=["Activity Tracking"])


# ==================== HELPER FUNCTIONS ====================

def get_activity_service(db: AsyncIOMotorDatabase = Depends(get_database)) -> ActivityTrackerService:
    """Dependency to get activity tracker service"""
    return ActivityTrackerService(db)


# ==================== AGENT ENDPOINTS (Desktop Agent) ====================

@router.get(
    "/employee/session-count",
    response_model=SessionCountResponse,
    summary="Get Next Session Number",
    description="Get the next session number for employee today (IST). Used by agent on startup."
)
async def get_session_count(
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Get next session number for current employee.
    
    - **Returns**: Session count for today (IST)
    - **Used by**: Desktop agent on clock-in
    """
    return await service.get_session_count(str(current_user["_id"]))


@router.get(
    "/employee/lifetime-totals",
    response_model=LifetimeTotalsResponse,
    summary="Get Lifetime Totals for Today",
    description="Get cumulative stats for all sessions today (IST). Used by agent to resume tracking."
)
async def get_lifetime_totals(
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Get lifetime totals for current employee today (IST).
    
    - **Returns**: Cumulative mouse, keys, active/idle time
    - **Used by**: Desktop agent to resume tracking across sessions
    - **Resets**: Daily at midnight IST
    """
    return await service.get_lifetime_totals(str(current_user["_id"]))


@router.post(
    "/employee/snapshot",
    summary="Submit Activity Snapshot",
    description="Submit activity snapshot from desktop agent. Automatically creates/updates session."
)
async def submit_activity_snapshot(
    snapshot: ActivitySnapshotRequest,
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Submit activity snapshot from desktop agent.
    
    - **Frequency**: Every ~60 seconds while tracking active
    - **Creates**: New session if none exists
    - **Updates**: Current session stats and daily cumulative
    - **Timezone**: All times converted to IST
    
    **Request Body:**
    ```json
    {
      "timestamp": "2026-02-15T12:35:17.352+05:30",
      "is_idle": false,
      "active_time": 60,
      "idle_time": 0,
      "mouse_events": 500,
      "keyboard_events": 50,
      "current_application": "Code",
      "applications": [
        {
          "application": "Code",
          "window_title": "agent.py - Visual Studio Code",
          "url": "",
          "mouse_movements": 500,
          "key_presses": 50,
          "time_spent_seconds": 60
        }
      ],
      "session_number": 1
    }
    ```
    """
    try:
        updated_session = await service.process_activity_snapshot(
            employee_id=str(current_user["_id"]),
            employee_email=current_user.email,
            snapshot=snapshot
        )
        
        return {
            "success": True,
            "message": "Activity snapshot processed",
            "session_id": str(updated_session["_id"]),
            "session_number": updated_session["session_number"],
            "daily_cumulative": {
                "total_active_seconds": updated_session["daily_cumulative"]["total_active_seconds"],
                "total_mouse_movements": updated_session["daily_cumulative"]["total_mouse_movements"],
                "total_sessions": updated_session["daily_cumulative"]["total_sessions"]
            }
        }
    
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process activity snapshot: {str(e)}"
        )


@router.post(
    "/employee/clock-out",
    summary="Clock Out (End Session)",
    description="Mark current session as completed. Sent by agent on shutdown."
)
async def clock_out(
    clockout_data: ClockOutRequest,
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Clock out and close active session.
    
    - **Marks**: Current session as "completed"
    - **Sets**: clock_out_time to current IST time
    - **Updates**: Final session stats if provided
    
    **Request Body:**
    ```json
    {
      "employee_email": "e1@smc.com",
      "clockout_time": "2026-02-15T18:00:00+05:30",
      "session_number": 1,
      "final_stats": {
        "total_mouse_movements": 50000,
        "total_key_presses": 5000
      }
    }
    ```
    """
    try:
        updated_session = await service.clock_out_session(
            employee_id=str(current_user["_id"]),
            session_number=clockout_data.session_number,
            clockout_data=clockout_data
        )
        
        if not updated_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active session not found"
            )
        
        return {
            "success": True,
            "message": "Clock-out successful",
            "session_id": str(updated_session["_id"]),
            "session_number": updated_session["session_number"],
            "clock_out_time": updated_session["clock_out_time"].isoformat(),
            "session_stats": updated_session["session_stats"]
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to clock out: {str(e)}"
        )


# ==================== QUERY ENDPOINTS (Dashboard/Reports) ====================

@router.get(
    "/employee/sessions",
    response_model=List[ActivitySessionResponse],
    summary="Get Employee Sessions",
    description="Get all sessions for employee on given date (IST)."
)
async def get_employee_sessions(
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format (IST), default: today"),
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Get all sessions for current employee on given date.
    
    - **Date**: IST date (YYYY-MM-DD), defaults to today
    - **Returns**: List of sessions sorted by session_number
    - **Includes**: Session stats, daily cumulative, applications
    """
    if date is None:
        date = get_ist_date_string()
    
    sessions = await service.get_sessions_by_date(str(current_user["_id"]), date)
    
    # Convert to response model
    return [
        ActivitySessionResponse(
            _id=str(s["_id"]),
            employee_id=s["employee_id"],
            employee_email=s["employee_email"],
            date=s["date"],
            session_number=s["session_number"],
            clock_in_time=s["clock_in_time"].isoformat(),
            clock_out_time=s["clock_out_time"].isoformat() if s.get("clock_out_time") else None,
            status=s["status"],
            session_stats=s["session_stats"],
            daily_cumulative={
                **s["daily_cumulative"],
                "first_clock_in": s["daily_cumulative"]["first_clock_in"].isoformat() if s["daily_cumulative"].get("first_clock_in") else None,
                "last_activity": s["daily_cumulative"]["last_activity"].isoformat() if s["daily_cumulative"].get("last_activity") else None
            },
            applications=s["applications"],
            created_at=s["created_at"].isoformat(),
            updated_at=s["updated_at"].isoformat(),
            last_activity_time=s["last_activity_time"].isoformat()
        )
        for s in sessions
    ]


@router.get(
    "/employee/active-session",
    response_model=Optional[ActivitySessionResponse],
    summary="Get Active Session",
    description="Get currently active session for employee."
)
async def get_active_session(
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Get currently active session for current employee.
    
    - **Returns**: Active session or null if no active session
    - **Status**: Only returns sessions with status="active"
    """
    session = await service.get_active_session(str(current_user["_id"]))
    
    if not session:
        return None
    
    return ActivitySessionResponse(
        _id=str(session["_id"]),
        employee_id=session["employee_id"],
        employee_email=session["employee_email"],
        date=session["date"],
        session_number=session["session_number"],
        clock_in_time=session["clock_in_time"].isoformat(),
        clock_out_time=session["clock_out_time"].isoformat() if session.get("clock_out_time") else None,
        status=session["status"],
        session_stats=session["session_stats"],
        daily_cumulative={
            **session["daily_cumulative"],
            "first_clock_in": session["daily_cumulative"]["first_clock_in"].isoformat() if session["daily_cumulative"].get("first_clock_in") else None,
            "last_activity": session["daily_cumulative"]["last_activity"].isoformat() if session["daily_cumulative"].get("last_activity") else None
        },
        applications=session["applications"],
        created_at=session["created_at"].isoformat(),
        updated_at=session["updated_at"].isoformat(),
        last_activity_time=session["last_activity_time"].isoformat()
    )


@router.get(
    "/employee/daily-summary",
    summary="Get Daily Summary",
    description="Get daily cumulative summary for employee on given date (IST)."
)
async def get_daily_summary(
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format (IST), default: today"),
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Get daily summary for current employee.
    
    - **Date**: IST date (YYYY-MM-DD), defaults to today
    - **Returns**: Aggregated stats from all sessions on that date
    - **Includes**: Total active/idle time, mouse/keys, application breakdown
    """
    if date is None:
        date = get_ist_date_string()
    
    # Get all sessions for the date
    sessions = await service.get_sessions_by_date(str(current_user["_id"]), date)
    
    if not sessions:
        return {
            "date": date,
            "total_sessions": 0,
            "total_active_seconds": 0,
            "total_idle_seconds": 0,
            "total_mouse_movements": 0,
            "total_key_presses": 0,
            "applications": []
        }
    
    # Get daily cumulative from last session (most up-to-date)
    last_session = sessions[-1]
    daily_cumulative = last_session["daily_cumulative"]
    
    # Aggregate applications across all sessions
    app_aggregation = {}
    for session in sessions:
        for app in session.get("applications", []):
            app_name = app["application"]
            if app_name not in app_aggregation:
                app_aggregation[app_name] = {
                    "application": app_name,
                    "total_time_seconds": 0,
                    "total_mouse_movements": 0,
                    "total_key_presses": 0,
                    "sessions": []
                }
            
            app_aggregation[app_name]["total_time_seconds"] += app["time_spent_seconds"]
            app_aggregation[app_name]["total_mouse_movements"] += app["mouse_movements"]
            app_aggregation[app_name]["total_key_presses"] += app["key_presses"]
            app_aggregation[app_name]["sessions"].append(session["session_number"])
    
    applications = sorted(
        app_aggregation.values(),
        key=lambda x: x["total_time_seconds"],
        reverse=True
    )
    
    return {
        "date": date,
        "employee_id": str(current_user["_id"]),
        "employee_email": current_user.email,
        "total_sessions": len(sessions),
        "total_active_seconds": daily_cumulative["total_active_seconds"],
        "total_idle_seconds": daily_cumulative["total_idle_seconds"],
        "total_mouse_movements": daily_cumulative["total_mouse_movements"],
        "total_key_presses": daily_cumulative["total_key_presses"],
        "total_snapshots": daily_cumulative["total_snapshots"],
        "first_clock_in": daily_cumulative["first_clock_in"].isoformat() if daily_cumulative.get("first_clock_in") else None,
        "last_activity": daily_cumulative["last_activity"].isoformat() if daily_cumulative.get("last_activity") else None,
        "applications": applications
    }


# ==================== ADMIN ENDPOINTS ====================

@router.get(
    "/admin/employee/{employee_id}/sessions",
    response_model=List[ActivitySessionResponse],
    summary="[Admin] Get Employee Sessions",
    description="Get all sessions for specific employee on given date (IST). Requires admin role."
)
async def admin_get_employee_sessions(
    employee_id: str,
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format (IST)"),
    current_user: User = Depends(get_current_user),
    service: ActivityTrackerService = Depends(get_activity_service)
):
    """
    Admin endpoint to get sessions for any employee.
    
    - **Requires**: Admin/HR role
    - **Date**: IST date (YYYY-MM-DD), defaults to today
    """
    # TODO: Add role check for admin/HR
    # if current_user.role not in ["admin", "hr"]:
    #     raise HTTPException(status_code=403, detail="Not authorized")
    
    if date is None:
        date = get_ist_date_string()
    
    sessions = await service.get_sessions_by_date(employee_id, date)
    
    return [
        ActivitySessionResponse(
            _id=str(s["_id"]),
            employee_id=s["employee_id"],
            employee_email=s["employee_email"],
            date=s["date"],
            session_number=s["session_number"],
            clock_in_time=s["clock_in_time"].isoformat(),
            clock_out_time=s["clock_out_time"].isoformat() if s.get("clock_out_time") else None,
            status=s["status"],
            session_stats=s["session_stats"],
            daily_cumulative={
                **s["daily_cumulative"],
                "first_clock_in": s["daily_cumulative"]["first_clock_in"].isoformat() if s["daily_cumulative"].get("first_clock_in") else None,
                "last_activity": s["daily_cumulative"]["last_activity"].isoformat() if s["daily_cumulative"].get("last_activity") else None
            },
            applications=s["applications"],
            created_at=s["created_at"].isoformat(),
            updated_at=s["updated_at"].isoformat(),
            last_activity_time=s["last_activity_time"].isoformat()
        )
        for s in sessions
    ]
    

# ==================== AGENT STATUS ENDPOINT ====================

@router.get(
    "/agent/status",
    summary="Check Agent Online Status",
    description="Check if desktop agent is currently connected via WebSocket"
)
async def check_agent_status(
    current_user: dict = Depends(get_current_user)
):
    """
    Check if desktop agent is online for current employee.
    
    Returns:
        dict: Agent status with connection details
    """
    from websocket.agent_websocket_manager import agent_manager
    
    employee_id = str(current_user["_id"])
    
    is_online = agent_manager.is_agent_online(employee_id)
    
    response = {
        "agent_online": is_online,
        "employee_id": employee_id,
        "employee_email": current_user.get("email"),
        "timestamp": now_ist().isoformat()
    }
    
    if is_online:
        # Get additional status info
        status = agent_manager.getStatus() if hasattr(agent_manager, 'getStatus') else {}
        response["message"] = "Desktop agent is connected and ready"
        response["last_heartbeat"] = agent_manager.last_heartbeat.get(employee_id, now_ist()).isoformat() if hasattr(agent_manager, 'last_heartbeat') else None
    else:
        response["message"] = "Desktop agent is offline. Please start the WorkNext desktop application."
    
    return response