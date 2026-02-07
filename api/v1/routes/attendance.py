from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_user, get_current_super_admin, get_current_team_lead_or_super_admin
from db.mongo import get_database
from schemas.attendance import (
    AttendanceCheckIn, AttendanceCheckOut, AttendanceResponse,
    AttendanceStatusResponse, AttendanceSummary, AttendanceHistory
)
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, timedelta

router = APIRouter(prefix="/attendance", tags=["Attendance"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db) -> dict:
    """Helper to get user details"""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return user
    except:
        return None

def calculate_hours(login_time: datetime, logout_time: datetime) -> float:
    """Calculate hours between two datetimes"""
    if isinstance(login_time, str):
        from dateutil import parser
        login_time = parser.parse(login_time)
    if isinstance(logout_time, str):
        from dateutil import parser
        logout_time = parser.parse(logout_time)
    
    time_diff = logout_time - login_time
    total_seconds = int(time_diff.total_seconds())
    return round(total_seconds / 3600, 2)

# ============= CHECK-IN/CHECK-OUT ENDPOINTS =============

@router.post("/check-in", response_model=AttendanceResponse)
async def check_in(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Employee checks in to start work day
    Creates attendance record with active status
    """
    today = datetime.utcnow().strftime("%Y-%m-%d")
    
    # Check if already checked in today
    existing_attendance = await db.attendance.find_one({
        "user_id": str(current_user["_id"]),
        "date": today,
        "status": "active"
    })
    
    if existing_attendance:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Already checked in today"
        )
    
    # Create attendance record
    attendance = {
        "user_id": str(current_user["_id"]),
        "login_time": datetime.utcnow(),
        "logout_time": None,
        "total_hours": None,
        "date": today,
        "status": "active",
        "notes": None
    }
    
    result = await db.attendance.insert_one(attendance)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "check_in",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "attendance_id": str(result.inserted_id),
            "login_time": attendance["login_time"].isoformat()
        },
        "timestamp": datetime.utcnow()
    })
    
    return AttendanceResponse(
        id=str(result.inserted_id),
        user_id=str(current_user["_id"]),
        user_name=current_user.get("full_name"),
        user_email=current_user.get("email"),
        login_time=attendance["login_time"],
        logout_time=None,
        total_hours=None,
        date=today,
        status="active",
        notes=None
    )

@router.post("/check-out", response_model=AttendanceResponse)
async def check_out(
    checkout_data: AttendanceCheckOut,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Employee checks out to end work day
    Calculates total hours and marks as completed
    """
    today = datetime.utcnow().strftime("%Y-%m-%d")
    
    # Find active attendance
    attendance = await db.attendance.find_one({
        "user_id": str(current_user["_id"]),
        "date": today,
        "status": "active"
    })
    
    if not attendance:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active check-in found for today"
        )
    
    logout_time = datetime.utcnow()
    login_time = attendance["login_time"]
    
    # Calculate hours
    total_hours = calculate_hours(login_time, logout_time)
    
    # Update attendance
    update_data = {
        "logout_time": logout_time,
        "total_hours": total_hours,
        "status": "completed"
    }
    
    if checkout_data.notes:
        update_data["notes"] = checkout_data.notes
    
    await db.attendance.update_one(
        {"_id": attendance["_id"]},
        {"$set": update_data}
    )
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "check_out",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "attendance_id": str(attendance["_id"]),
            "logout_time": logout_time.isoformat(),
            "total_hours": total_hours
        },
        "timestamp": datetime.utcnow()
    })
    
    return AttendanceResponse(
        id=str(attendance["_id"]),
        user_id=str(current_user["_id"]),
        user_name=current_user.get("full_name"),
        user_email=current_user.get("email"),
        login_time=login_time,
        logout_time=logout_time,
        total_hours=total_hours,
        date=today,
        status="completed",
        notes=checkout_data.notes
    )

@router.get("/status", response_model=AttendanceStatusResponse)
async def get_status(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get current attendance status for user
    Shows if checked in and today's total hours
    """
    today = datetime.utcnow().strftime("%Y-%m-%d")
    
    # Find active session
    active_session = await db.attendance.find_one({
        "user_id": str(current_user["_id"]),
        "date": today,
        "status": "active"
    })
    
    # Calculate today's completed hours
    completed_sessions = await db.attendance.find({
        "user_id": str(current_user["_id"]),
        "date": today,
        "status": "completed"
    }).to_list(length=100)
    
    today_total = sum(session.get("total_hours", 0) or 0 for session in completed_sessions)
    
    # Add current session time if active
    if active_session:
        current_time = datetime.utcnow()
        login_time = active_session["login_time"]
        current_hours = calculate_hours(login_time, current_time)
        today_total += current_hours
        
        current_session_response = AttendanceResponse(
            id=str(active_session["_id"]),
            user_id=str(current_user["_id"]),
            user_name=current_user.get("full_name"),
            user_email=current_user.get("email"),
            login_time=login_time,
            logout_time=None,
            total_hours=current_hours,
            date=today,
            status="active",
            notes=None
        )
    else:
        current_session_response = None
    
    return AttendanceStatusResponse(
        is_checked_in=bool(active_session),
        current_session=current_session_response,
        today_total_hours=round(today_total, 2),
        date=today
    )

@router.get("/today", response_model=List[AttendanceResponse])
async def get_today_attendance(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get today's attendance records for current user
    Shows all check-ins/check-outs for today
    """
    today = datetime.utcnow().strftime("%Y-%m-%d")
    
    attendances = await db.attendance.find({
        "user_id": str(current_user["_id"]),
        "date": today
    }).sort("login_time", -1).to_list(length=100)
    
    result = []
    for att in attendances:
        result.append(AttendanceResponse(
            id=str(att["_id"]),
            user_id=str(current_user["_id"]),
            user_name=current_user.get("full_name"),
            user_email=current_user.get("email"),
            login_time=att["login_time"],
            logout_time=att.get("logout_time"),
            total_hours=att.get("total_hours"),
            date=att["date"],
            status=att["status"],
            notes=att.get("notes")
        ))
    
    return result

@router.get("/history", response_model=AttendanceHistory)
async def get_attendance_history(
    days: int = 30,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get attendance history for current user
    Default last 30 days
    """
    start_date = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
    
    attendances = await db.attendance.find({
        "user_id": str(current_user["_id"]),
        "date": {"$gte": start_date}
    }).sort("date", -1).to_list(length=1000)
    
    records = []
    total_hours = 0
    
    for att in attendances:
        hours = att.get("total_hours", 0) or 0
        total_hours += hours
        
        records.append(AttendanceResponse(
            id=str(att["_id"]),
            user_id=str(current_user["_id"]),
            user_name=current_user.get("full_name"),
            user_email=current_user.get("email"),
            login_time=att["login_time"],
            logout_time=att.get("logout_time"),
            total_hours=hours,
            date=att["date"],
            status=att["status"],
            notes=att.get("notes")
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

# ============= TEAM LEAD ENDPOINTS =============

@router.get("/team/today", response_model=List[AttendanceResponse])
async def get_team_attendance_today(
    current_user: dict = Depends(get_current_team_lead_or_super_admin),
    db = Depends(get_database)
):
    """
    Get today's attendance for team members
    Team Lead sees their team, CEO sees all
    """
    today = datetime.utcnow().strftime("%Y-%m-%d")
    
    # Get team member IDs
    if current_user["role"] == "super_admin":
        # CEO sees all
        team_members = await db.users.find({
            "role": {"$in": ["employee", "team_lead"]},
            "is_active": True
        }).to_list(length=1000)
    else:
        # Team Lead sees their team
        managed_teams = current_user.get("managed_teams", [])
        if not managed_teams:
            return []
        
        team_members = await db.users.find({
            "team_id": {"$in": managed_teams},
            "is_active": True
        }).to_list(length=1000)
    
    member_ids = [str(member["_id"]) for member in team_members]
    
    # Get attendance records
    attendances = await db.attendance.find({
        "user_id": {"$in": member_ids},
        "date": today
    }).sort("login_time", -1).to_list(length=1000)
    
    result = []
    for att in attendances:
        user = next((m for m in team_members if str(m["_id"]) == att["user_id"]), None)
        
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
    target_date = date if date else datetime.utcnow().strftime("%Y-%m-%d")
    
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
    target_date = date if date else datetime.utcnow().strftime("%Y-%m-%d")
    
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