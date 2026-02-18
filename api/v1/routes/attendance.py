# Backend/api/v1/routes/attendance.py

from fastapi import APIRouter, Depends, HTTPException, status, Query
from api.v1.deps import get_current_user, get_current_super_admin, get_current_team_lead_or_super_admin
from db.mongo import get_database
from schemas.attendance import (
    AttendanceCheckIn, AttendanceCheckOut, AttendanceResponse,
    AttendanceStatusResponse, AttendanceSummary, AttendanceHistory
)
from bson import ObjectId
from typing import List, Optional
from datetime import timedelta
from websocket.agent_websocket_manager import agent_manager
from services.attendance_service import AttendanceService

# ✅ USE CENTRALIZED TIMEZONE UTILITIES
from utils.timezone import now_ist, get_ist_date_string, mongodb_to_ist

import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/attendance", tags=["Attendance"])


# ==================== HELPER FUNCTION ====================

def convert_attendance_to_response(att: dict, user_name: str = None, user_email: str = None) -> AttendanceResponse:
    """
    Helper to convert attendance document to response with IST timestamps.
    
    Args:
        att: Attendance document from MongoDB
        user_name: Optional user name (if not in document)
        user_email: Optional user email (if not in document)
    
    Returns:
        AttendanceResponse with IST timestamps
    """
    # ✅ Convert MongoDB UTC timestamps to IST
    login_time_ist = mongodb_to_ist(att["login_time"]) if att.get("login_time") else None
    logout_time_ist = mongodb_to_ist(att["logout_time"]) if att.get("logout_time") else None
    
    return AttendanceResponse(
        id=str(att["_id"]),
        user_id=att["user_id"],
        user_name=user_name or att.get("user_full_name", "Unknown"),
        user_email=user_email or att.get("user_email", "Unknown"),
        login_time=login_time_ist,  # ✅ IST datetime
        logout_time=logout_time_ist,  # ✅ IST datetime
        total_hours=att.get("total_hours"),
        date=att["date"],
        status=att["status"],
        notes=att.get("notes")
    )


# ==================== CHECK-IN ====================

@router.post("/check-in", response_model=AttendanceResponse)
async def check_in(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Employee checks in to start work day"""
    service = AttendanceService(db)
    
    success, attendance_data, error = await service.check_in(
        user_id=str(current_user["_id"]),
        user_email=current_user.get("email", ""),
        user_full_name=current_user.get("full_name", ""),
        user_role=current_user.get("role", "employee"),
        source="desktop_app"
    )
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    # Send start_tracking command to agent
    employee_id = str(current_user["_id"])
    
    if agent_manager.is_agent_online(employee_id):
        try:
            await agent_manager.send_command(
                employee_id,
                "start_tracking",
                {
                    "attendance_id": str(attendance_data["_id"]),
                    "clock_in_time": attendance_data["login_time"].isoformat(),
                    "date": attendance_data["date"],
                    "session_number": 1
                }
            )
            logger.info(f"[CHECK-IN] ✅ Start tracking command sent")
        except Exception as e:
            logger.error(f"[CHECK-IN] Error sending command: {e}")
    
    # ✅ attendance_data already has IST timestamps from service
    return AttendanceResponse(
        id=str(attendance_data["_id"]),
        user_id=attendance_data["user_id"],
        user_name=current_user.get("full_name"),
        user_email=current_user.get("email"),
        login_time=attendance_data["login_time"], 
        logout_time=None,
        total_hours=None,
        date=attendance_data["date"],
        status=attendance_data["status"],
        notes=None
    )


# ==================== CHECK-OUT ====================

@router.post("/check-out", response_model=AttendanceResponse)
async def check_out(
    checkout_data: AttendanceCheckOut,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Employee checks out to end work day"""
    service = AttendanceService(db)
    
    # Send stop_tracking command to agent
    employee_id = str(current_user["_id"])
    if agent_manager.is_agent_online(employee_id):
        try:
            await agent_manager.send_command(
                employee_id,
                "stop_tracking",
                {"clock_out_time": now_ist().isoformat()}
            )
            logger.info(f"[CHECK-OUT] ✅ Stop tracking command sent")
            
            # Wait for agent to send final data
            import asyncio
            await asyncio.sleep(3)
        except Exception as e:
            logger.error(f"[CHECK-OUT] Error sending command: {e}")
    
    success, attendance_data, error = await service.check_out(
        user_id=str(current_user["_id"]),
        user_email=current_user.get("email", ""),
        user_role=current_user.get("role", "employee"),
        notes=checkout_data.notes
    )
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    # ✅ attendance_data already has IST timestamps from service
    return AttendanceResponse(
        id=str(attendance_data["_id"]),
        user_id=attendance_data["user_id"],
        user_name=current_user.get("full_name"),
        user_email=current_user.get("email"),
        login_time=attendance_data["login_time"],  # ✅ Already IST
        logout_time=attendance_data["logout_time"],  # ✅ Already IST
        total_hours=attendance_data["total_hours"],
        date=attendance_data["date"],
        status=attendance_data["status"],
        notes=checkout_data.notes
    )


# ==================== STATUS ====================

@router.get("/status", response_model=AttendanceStatusResponse)
async def get_status(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get current attendance status"""
    service = AttendanceService(db)
    
    success, status_data, error = await service.get_status(
        user_id=str(current_user["_id"])
    )
    
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error)
    
    # Build response
    current_session_response = None
    if status_data["current_session"]:
        sess = status_data["current_session"]
        current_session_response = AttendanceResponse(
            id=sess["id"],
            user_id=str(current_user["_id"]),
            user_name=current_user.get("full_name"),
            user_email=current_user.get("email"),
            login_time=sess["login_time"],  # ✅ Already IST string from service
            logout_time=None,
            total_hours=sess["current_hours"],
            date=status_data["date"],
            status="active",
            notes=None
        )
    
    return AttendanceStatusResponse(
        is_checked_in=status_data["is_checked_in"],
        current_session=current_session_response,
        today_total_hours=status_data["today_total_hours"],
        date=status_data["date"]
    )



# ==================== HISTORY ====================

@router.get("/history", response_model=AttendanceHistory)
async def get_attendance_history(
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get attendance history"""
    # Calculate start date
    start_date = (now_ist() - timedelta(days=days))
    start_date_str = get_ist_date_string(start_date)
    
    attendances = await db.attendance.find({
        "user_id": str(current_user["_id"]),
        "date": {"$gte": start_date_str}
    }).sort("date", -1).to_list(length=1000)
    
    # ✅ Convert timestamps
    records = []
    total_hours = 0
    
    for att in attendances:
        hours = att.get("total_hours", 0) or 0
        total_hours += hours
        
        records.append(convert_attendance_to_response(
            att,
            user_name=current_user.get("full_name"),
            user_email=current_user.get("email")
        ))
    
    total_days = len(records)
    avg_hours = round(total_hours / total_days, 2) if total_days > 0 else 0
    
    return AttendanceHistory(
        user_id=str(current_user["_id"]),
        user_name=current_user.get("full_name", ""),
        user_email=current_user.get("email", ""),
        total_days=total_days,
        total_hours=round(total_hours, 2),
        average_hours=avg_hours,
        records=records
    )
    

# ==================== TEAM ENDPOINTS ====================

@router.get("/team/today", response_model=List[AttendanceResponse])
async def get_team_attendance_today(
    current_user: dict = Depends(get_current_team_lead_or_super_admin),
    db = Depends(get_database)
):
    """Get today's attendance for team"""
    today = get_ist_date_string()
    
    # Get team member IDs
    if current_user["role"] == "super_admin":
        team_members = await db.users.find({
            "role": {"$in": ["employee", "team_lead"]},
            "is_active": True
        }).to_list(length=1000)
    else:
        managed_teams = current_user.get("managed_teams", [])
        if not managed_teams:
            return []
        
        team_members = await db.users.find({
            "team_id": {"$in": managed_teams},
            "is_active": True
        }).to_list(length=1000)
    
    member_ids = [str(member["_id"]) for member in team_members]
    user_map = {str(m["_id"]): m for m in team_members}
    
    # Get attendance records
    attendances = await db.attendance.find({
        "user_id": {"$in": member_ids},
        "date": today
    }).sort("login_time", -1).to_list(length=1000)
    
    # ✅ Convert timestamps
    result = []
    for att in attendances:
        user = user_map.get(att["user_id"])
        result.append(convert_attendance_to_response(
            att,
            user_name=user.get("full_name") if user else "Unknown",
            user_email=user.get("email") if user else "Unknown"
        ))
    
    return result



@router.get("/team/summary", response_model=AttendanceSummary)
async def get_team_attendance_summary(
    date: Optional[str] = None,
    current_user: dict = Depends(get_current_team_lead_or_super_admin),
    db = Depends(get_database)
):
    """
    Get attendance summary for team
    Shows checked in, checked out, active counts
    """
    target_date = date if date else now_ist().strftime("%Y-%m-%d")
    
    # Get team members
    if current_user["role"] == "super_admin":
        team_members = await db.users.find({
            "role": {"$in": ["employee", "team_lead"]},
            "is_active": True
        }).to_list(length=1000)
    else:
        managed_teams = current_user.get("managed_teams", [])
        if not managed_teams:
            return AttendanceSummary(
                date=target_date,
                total_employees=0,
                checked_in=0,
                checked_out=0,
                active=0,
                average_hours=0,
                attendances=[]
            )
        
        team_members = await db.users.find({
            "team_id": {"$in": managed_teams},
            "is_active": True
        }).to_list(length=1000)
    
    member_ids = [str(member["_id"]) for member in team_members]
    
    # Get attendance records
    attendances = await db.attendance.find({
        "user_id": {"$in": member_ids},
        "date": target_date
    }).to_list(length=1000)
    
    checked_in = 0
    checked_out = 0
    active = 0
    total_hours = 0
    count_with_hours = 0
    
    attendance_responses = []
    
    for att in attendances:
        user = next((m for m in team_members if str(m["_id"]) == att["user_id"]), None)
        
        if att["status"] == "active":
            active += 1
            checked_in += 1
        elif att["status"] == "completed":
            checked_out += 1
            checked_in += 1
            if att.get("total_hours"):
                total_hours += att["total_hours"]
                count_with_hours += 1
        
        attendance_responses.append(AttendanceResponse(
            id=str(att["_id"]),
            user_id=att["user_id"],
            user_name=user.get("full_name") if user else "Unknown",
            user_email=user.get("email") if user else "Unknown",
            login_time=att["login_time"],
            logout_time=att.get("logout_time"),
            total_hours=att.get("total_hours"),
            date=att["date"],
            status=att["status"],
            notes=att.get("notes")
        ))
    
    avg_hours = round(total_hours / count_with_hours, 2) if count_with_hours > 0 else 0
    
    return AttendanceSummary(
        date=target_date,
        total_employees=len(team_members),
        checked_in=checked_in,
        checked_out=checked_out,
        active=active,
        average_hours=avg_hours,
        attendances=attendance_responses
    )

# ============= CEO ENDPOINTS =============

@router.get("/all", response_model=List[AttendanceResponse])
async def get_all_attendance(
    date: Optional[str] = None,
    status_filter: Optional[str] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    Get all attendance records (CEO only)
    Filter by date and status
    """
    target_date = date if date else now_ist().strftime("%Y-%m-%d")
    
    query = {"date": target_date}
    if status_filter:
        query["status"] = status_filter
    
    attendances = await db.attendance.find(query).sort("login_time", -1).to_list(length=1000)
    
    # Get all user details
    user_ids = list(set(att["user_id"] for att in attendances))
    users = await db.users.find({"_id": {"$in": [ObjectId(uid) for uid in user_ids]}}).to_list(length=1000)
    user_map = {str(user["_id"]): user for user in users}
    
    result = []
    for att in attendances:
        user = user_map.get(att["user_id"])
        
        result.append(AttendanceResponse(
            id=str(att["_id"]),
            user_id=att["user_id"],
            user_name=user.get("full_name") if user else "Unknown",
            user_email=user.get("email") if user else "Unknown",
            login_time=att["login_time"],
            logout_time=att.get("logout_time"),
            total_hours=att.get("total_hours"),
            date=att["date"],
            status=att["status"],
            notes=att.get("notes")
        ))
    
    return result
