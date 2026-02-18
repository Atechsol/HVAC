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
from websocket.agent_websocket_manager import agent_manager
from services.attendance_service import AttendanceService



import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
# Test log on module load
logger.info("[ATTENDANCE] Module loaded - logger configured")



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

# ============= UPDATED CHECK-IN ENDPOINT =============

@router.post("/check-in", response_model=AttendanceResponse)
async def check_in(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Employee checks in to start work day
    Creates attendance record with active status
    """
    service = AttendanceService(db)
    
    success, attendance_data, error = await service.check_in(
        user_id=str(current_user["_id"]),
        user_email=current_user.get("email", ""),
        user_full_name=current_user.get("full_name", ""),
        user_role=current_user.get("role", "employee"),
        source="desktop_app"
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error
        )
    
    # ===== Send start_tracking command to agent =====
    employee_id = str(current_user["_id"])
    employee_email = current_user.get("email", "")

    # Enhanced logging for debugging
    logger.info(f"[CHECK-IN] ========================================")
    logger.info(f"[CHECK-IN] Employee: {employee_email}")
    logger.info(f"[CHECK-IN] Employee ID: {employee_id}")
    logger.info(f"[CHECK-IN] Checking agent online status...")

    # Get list of online agents
    online_agents = agent_manager.get_connected_agents()
    logger.info(f"[CHECK-IN] Online agents count: {len(online_agents)}")
    logger.info(f"[CHECK-IN] Online agent IDs: {online_agents}")

    # Check if THIS agent is online
    is_online = agent_manager.is_agent_online(employee_id)
    logger.info(f"[CHECK-IN] Is agent {employee_id} online? {is_online}")

    if is_online:
        try:
            logger.info(f"[CHECK-IN] Attempting to send start_tracking command...")
            
            command_sent = await agent_manager.send_command(
                employee_id,
                "start_tracking",
                {
                    "attendance_id": str(attendance_data["_id"]),
                    "clock_in_time": attendance_data["login_time"].isoformat(),
                    "date": attendance_data["date"],
                    "session_number": 1  # Add session number
                }
            )
            
            if command_sent:
                logger.info(f"[CHECK-IN] ✅ start_tracking command sent successfully to {employee_email}")
            else:
                logger.warning(f"[CHECK-IN] ⚠️ send_command returned False for {employee_email}")
                
        except Exception as e:
            logger.error(f"[CHECK-IN] ❌ Exception sending command to agent: {e}")
            import traceback
            logger.error(traceback.format_exc())
    else:
        logger.warning(f"[CHECK-IN] ⚠️ Agent NOT online for {employee_email}")
        logger.warning(f"[CHECK-IN] Expected ID: {employee_id}")
        logger.warning(f"[CHECK-IN] Available IDs: {online_agents}")

    logger.info(f"[CHECK-IN] ========================================")
        
    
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


# ============= UPDATED CHECK-OUT ENDPOINT =============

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
    service = AttendanceService(db)
    
    # ===== Send stop_tracking command BEFORE check-out =====
    from websocket.agent_websocket_manager import agent_manager
    
    employee_id = str(current_user["_id"])
    if agent_manager.is_agent_online(employee_id):
        try:
            command_sent = await agent_manager.send_command(
                employee_id,
                "stop_tracking",
                {
                    "clock_out_time": datetime.now().isoformat(),
                }
            )
            if command_sent:
                logger.info(f"[CHECK-OUT] ✅ Stop tracking command sent to agent")
                # Wait for agent to send final data
                import asyncio
                await asyncio.sleep(3)
            else:
                logger.warning(f"[CHECK-OUT] ⚠️ Failed to send command to agent")
        except Exception as e:
            logger.error(f"[CHECK-OUT] ❌ Error sending command to agent: {e}")
    
    
    success, attendance_data, error = await service.check_out(
        user_id=str(current_user["_id"]),
        user_email=current_user.get("email", ""),
        user_role=current_user.get("role", "employee"),
        notes=checkout_data.notes
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error
        )
    
    return AttendanceResponse(
        id=str(attendance_data["_id"]),
        user_id=attendance_data["user_id"],
        user_name=current_user.get("full_name"),
        user_email=current_user.get("email"),
        login_time=attendance_data["login_time"],
        logout_time=attendance_data["logout_time"],
        total_hours=attendance_data["total_hours"],
        date=attendance_data["date"],
        status=attendance_data["status"],
        notes=checkout_data.notes
    )


# ============= UPDATED STATUS ENDPOINT =============

@router.get("/status", response_model=AttendanceStatusResponse)
async def get_status(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get current attendance status for user
    Shows if checked in and today's total hours
    """
    service = AttendanceService(db)
    
    success, status_data, error = await service.get_status(
        user_id=str(current_user["_id"])
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error
        )
    
    # Build response
    current_session_response = None
    if status_data["current_session"]:
        sess = status_data["current_session"]
        current_session_response = AttendanceResponse(
            id=sess["id"],
            user_id=str(current_user["_id"]),
            user_name=current_user.get("full_name"),
            user_email=current_user.get("email"),
            login_time=sess["login_time"],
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


@router.get("/today", response_model=List[AttendanceResponse])
async def get_today_attendance(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get today's attendance records for current user
    Shows all check-ins/check-outs for today
    """
    today = datetime.now().strftime("%Y-%m-%d")
    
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
    start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    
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
    today = datetime.now().strftime("%Y-%m-%d")
    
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
    target_date = date if date else datetime.now().strftime("%Y-%m-%d")
    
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
    target_date = date if date else datetime.now().strftime("%Y-%m-%d")
    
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
