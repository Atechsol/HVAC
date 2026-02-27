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
    login_time_ist = mongodb_to_ist(att["login_time"]) if att.get("login_time") else None
    logout_time_ist = mongodb_to_ist(att["logout_time"]) if att.get("logout_time") else None
    
    return AttendanceResponse(
        id=str(att["_id"]),
        user_id=att["user_id"],
        user_name=user_name or att.get("user_full_name", "Unknown"),
        user_email=user_email or att.get("user_email", "Unknown"),
        login_time=login_time_ist,
        logout_time=logout_time_ist,
        total_hours=att.get("total_hours"),
        date=att["date"],
        status=att["status"],
        notes=att.get("notes")
    )


# ==================== CHECK-IN ====================

@router.post(
    "/check-in",
    response_model=AttendanceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Employee Check-In",
    description="""
    **Record employee check-in to start work day**
    
    This endpoint records the employee's check-in time and initiates desktop activity tracking.
    
    **Business Rules:**
    - Only one active check-in session allowed per day
    - Cannot check-in if already checked in today
    - Check-in time recorded in IST timezone
    - Automatically sends `start_tracking` command to desktop agent if online
    
    **Desktop Agent Integration:**
    - Sends tracking command with attendance_id and session details
    - Agent starts monitoring work activities
    - Heartbeat mechanism ensures connection
    
    **Access Control:**
    - **Employee:** Can check-in for themselves
    - **Team Lead:** Can check-in for themselves
    - **CEO:** Can check-in for themselves
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "user_id": "507f191e810c19729de860ea",
        "user_name": "John Doe",
        "user_email": "john@example.com",
        "login_time": "2024-01-15T09:30:00+05:30",
        "logout_time": null,
        "total_hours": null,
        "date": "2024-01-15",
        "status": "active",
        "notes": null
    }
    ```
    
    **Error Responses:**
    - 400: Already checked in today
    - 401: Unauthorized - Invalid or missing authentication token
    - 500: Internal server error - Database or service failure
    """
)
async def check_in(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    try:
        service = AttendanceService(db)
        
        success, attendance_data, error = await service.check_in(
            user_id=str(current_user["_id"]),
            user_email=current_user.get("email", ""),
            user_full_name=current_user.get("full_name", ""),
            user_role=current_user.get("role", "employee"),
            source="desktop_app"
        )
        
        if not success:
            logger.warning(f"[CHECK-IN] Failed for user {current_user['_id']}: {error}")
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
                logger.info(f"[CHECK-IN] ✅ Start tracking command sent to agent for user {employee_id}")
            except Exception as e:
                logger.error(f"[CHECK-IN] Error sending command to agent: {e}")
        else:
            logger.warning(f"[CHECK-IN] Agent offline for user {employee_id}")
        
        logger.info(f"[CHECK-IN] ✅ User {employee_id} checked in successfully")
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHECK-IN] Unexpected error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process check-in. Please try again."
        )


# ==================== CHECK-OUT ====================

@router.post(
    "/check-out",
    response_model=AttendanceResponse,
    status_code=status.HTTP_200_OK,
    summary="Employee Check-Out",
    description="""
    **Record employee check-out to end work day**
    
    This endpoint records the employee's check-out time, calculates total work hours, and stops desktop activity tracking.
    
    **Business Rules:**
    - Must have an active check-in session for today
    - Cannot check-out if already checked out
    - Automatically calculates total work hours
    - Check-out time recorded in IST timezone
    - Sends `stop_tracking` command to desktop agent
    
    **Desktop Agent Integration:**
    - Sends stop tracking command to agent
    - Waits 3 seconds for agent to send final activity data
    - Agent uploads any pending tracking data
    
    **Access Control:**
    - **Employee:** Can check-out for themselves
    - **Team Lead:** Can check-out for themselves
    - **CEO:** Can check-out for themselves
    
    **Request Body:**
    ```json
    {
        "notes": "Completed daily tasks and project work"
    }
    ```
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "user_id": "507f191e810c19729de860ea",
        "user_name": "John Doe",
        "user_email": "john@example.com",
        "login_time": "2024-01-15T09:30:00+05:30",
        "logout_time": "2024-01-15T18:45:00+05:30",
        "total_hours": 9.25,
        "date": "2024-01-15",
        "status": "completed",
        "notes": "Completed daily tasks and project work"
    }
    ```
    
    **Error Responses:**
    - 400: Not checked in today or validation error
    - 401: Unauthorized - Invalid or missing authentication token
    - 500: Internal server error - Database or service failure
    """
)
async def check_out(
    checkout_data: AttendanceCheckOut,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    try:
        # Send stop_tracking command to agent
        employee_id = str(current_user["_id"])
        if agent_manager.is_agent_online(employee_id):
            try:
                await agent_manager.send_command(
                    employee_id,
                    "stop_tracking",
                    {"clock_out_time": now_ist().isoformat()}
                )
                logger.info(f"[CHECK-OUT] ✅ Stop tracking command sent to agent for user {employee_id}")
                
                # Wait for agent to send final data
                import asyncio
                await asyncio.sleep(3)
            except Exception as e:
                logger.error(f"[CHECK-OUT] Error sending stop command to agent: {e}")
        else:
            logger.warning(f"[CHECK-OUT] Agent offline for user {employee_id}")
        
        service = AttendanceService(db)
        
        success, attendance_data, error = await service.check_out(
            user_id=str(current_user["_id"]),
            user_email=current_user.get("email", ""),
            user_role=current_user.get("role", "employee"),
            notes=checkout_data.notes
        )
        
        if not success:
            logger.warning(f"[CHECK-OUT] Failed for user {employee_id}: {error}")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
        
        logger.info(f"[CHECK-OUT] ✅ User {employee_id} checked out successfully. Total hours: {attendance_data.get('total_hours')}")
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHECK-OUT] Unexpected error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process check-out. Please try again."
        )


# ==================== STATUS ====================

@router.get(
    "/status",
    response_model=AttendanceStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Current Attendance Status",
    description="""
    **Get current user's attendance status for today**
    
    This endpoint returns the current attendance status including active session details and total hours worked today.
    
    **Business Rules:**
    - Returns current session if user is checked in
    - Shows cumulative hours for the day (if multiple sessions)
    - All times returned in IST timezone
    
    **Use Cases:**
    - Display check-in/check-out buttons in UI
    - Show current work session duration
    - Track daily work hours in real-time
    
    **Access Control:**
    - **Employee:** Can view their own status
    - **Team Lead:** Can view their own status
    - **CEO:** Can view their own status
    
    **Response (Checked In):**
    ```json
    {
        "is_checked_in": true,
        "current_session": {
            "id": "507f1f77bcf86cd799439011",
            "user_id": "507f191e810c19729de860ea",
            "user_name": "John Doe",
            "user_email": "john@example.com",
            "login_time": "2024-01-15T09:30:00+05:30",
            "logout_time": null,
            "total_hours": 3.5,
            "date": "2024-01-15",
            "status": "active",
            "notes": null
        },
        "today_total_hours": 3.5,
        "date": "2024-01-15"
    }
    ```
    
    **Response (Not Checked In):**
    ```json
    {
        "is_checked_in": false,
        "current_session": null,
        "today_total_hours": 0,
        "date": "2024-01-15"
    }
    ```
    
    **Error Responses:**
    - 401: Unauthorized - Invalid or missing authentication token
    - 500: Internal server error - Database or service failure
    """
)
async def get_status(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    try:
        service = AttendanceService(db)
        
        success, status_data, error = await service.get_status(
            user_id=str(current_user["_id"])
        )
        
        if not success:
            logger.error(f"[STATUS] Failed to get status for user {current_user['_id']}: {error}")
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
        
        logger.info(f"[STATUS] Retrieved status for user {current_user['_id']}: checked_in={status_data['is_checked_in']}")
        
        return AttendanceStatusResponse(
            is_checked_in=status_data["is_checked_in"],
            current_session=current_session_response,
            today_total_hours=status_data["today_total_hours"],
            date=status_data["date"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[STATUS] Unexpected error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve attendance status. Please try again."
        )


# ==================== HISTORY ====================

@router.get(
    "/history",
    response_model=AttendanceHistory,
    status_code=status.HTTP_200_OK,
    summary="Get Attendance History",
    description="""
    **Get attendance history for specified number of days**
    
    This endpoint returns the user's attendance records for a given date range with aggregated statistics.
    
    **Business Rules:**
    - Returns records sorted by date (most recent first)
    - Calculates total days, hours, and average hours worked
    - All times in IST timezone
    - Maximum 365 days of history can be requested
    
    **Use Cases:**
    - View personal attendance records
    - Track work hours over time
    - Generate attendance reports
    - Calculate productivity metrics
    
    **Access Control:**
    - **Employee:** Can view their own attendance history
    - **Team Lead:** Can view their own attendance history
    - **CEO:** Can view their own attendance history
    
    **Query Parameters:**
    - days: Number of days to retrieve (1-365, default: 30)
    
    **Response:**
    ```json
    {
        "user_id": "507f191e810c19729de860ea",
        "user_name": "John Doe",
        "user_email": "john@example.com",
        "total_days": 20,
        "total_hours": 165.5,
        "average_hours": 8.28,
        "records": [
            {
                "id": "507f1f77bcf86cd799439011",
                "user_id": "507f191e810c19729de860ea",
                "user_name": "John Doe",
                "user_email": "john@example.com",
                "login_time": "2024-01-15T09:30:00+05:30",
                "logout_time": "2024-01-15T18:45:00+05:30",
                "total_hours": 9.25,
                "date": "2024-01-15",
                "status": "completed",
                "notes": "Regular work day"
            }
        ]
    }
    ```
    
    **Error Responses:**
    - 400: Invalid days parameter
    - 401: Unauthorized - Invalid or missing authentication token
    - 500: Internal server error - Database failure
    """
)
async def get_attendance_history(
    days: int = Query(30, ge=1, le=365, description="Number of days of history to retrieve"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    try:
        # Calculate start date
        start_date = (now_ist() - timedelta(days=days))
        start_date_str = get_ist_date_string(start_date)
        
        attendances = await db.attendance.find({
            "user_id": str(current_user["_id"]),
            "date": {"$gte": start_date_str}
        }).sort("date", -1).to_list(length=1000)
        
        # Convert timestamps and calculate stats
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
        
        logger.info(f"[HISTORY] Retrieved {total_days} attendance records for user {current_user['_id']}")
        
        return AttendanceHistory(
            user_id=str(current_user["_id"]),
            user_name=current_user.get("full_name", ""),
            user_email=current_user.get("email", ""),
            total_days=total_days,
            total_hours=round(total_hours, 2),
            average_hours=avg_hours,
            records=records
        )
        
    except Exception as e:
        logger.error(f"[HISTORY] Error retrieving history: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve attendance history. Please try again."
        )


# ==================== TEAM ENDPOINTS ====================

@router.get(
    "/team/today",
    response_model=List[AttendanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Team Attendance for Today",
    description="""
    **Get today's attendance records for team members**
    
    This endpoint returns attendance records for all team members based on user role and access level.
    
    **Business Rules:**
    - CEO sees all employees and team leads
    - Team Lead sees only their team members
    - Returns only active users
    - Sorted by check-in time (most recent first)
    
    **Use Cases:**
    - Monitor team attendance
    - Track who is currently working
    - Identify late arrivals or absences
    - Generate daily attendance reports
    
    **Access Control:**
    - **CEO:** Can view all employees' and team leads' attendance
    - **Team Lead:** Can view their managed team members' attendance
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "user_id": "507f191e810c19729de860ea",
            "user_name": "John Doe",
            "user_email": "john@example.com",
            "login_time": "2024-01-15T09:30:00+05:30",
            "logout_time": null,
            "total_hours": null,
            "date": "2024-01-15",
            "status": "active",
            "notes": null
        },
        {
            "id": "507f1f77bcf86cd799439012",
            "user_id": "507f191e810c19729de860eb",
            "user_name": "Jane Smith",
            "user_email": "jane@example.com",
            "login_time": "2024-01-15T09:15:00+05:30",
            "logout_time": "2024-01-15T18:30:00+05:30",
            "total_hours": 9.25,
            "date": "2024-01-15",
            "status": "completed",
            "notes": "Completed sprint tasks"
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized - Invalid or missing authentication token
    - 403: Forbidden - User does not have permission
    - 500: Internal server error - Database failure
    """
)
async def get_team_attendance_today(
    current_user: dict = Depends(get_current_team_lead_or_super_admin),
    db = Depends(get_database)
):
    try:
        today = get_ist_date_string()
        
        # Get team member IDs based on role
        if current_user["role"] == "super_admin":
            team_members = await db.users.find({
                "role": {"$in": ["employee", "team_lead"]},
                "is_active": True
            }).to_list(length=1000)
        else:
            managed_teams = current_user.get("managed_teams", [])
            if not managed_teams:
                logger.info(f"[TEAM_TODAY] Team lead {current_user['_id']} has no managed teams")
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
        
        # Convert timestamps
        result = []
        for att in attendances:
            user = user_map.get(att["user_id"])
            result.append(convert_attendance_to_response(
                att,
                user_name=user.get("full_name") if user else "Unknown",
                user_email=user.get("email") if user else "Unknown"
            ))
        
        logger.info(f"[TEAM_TODAY] Retrieved {len(result)} attendance records for {len(member_ids)} team members")
        
        return result
        
    except Exception as e:
        logger.error(f"[TEAM_TODAY] Error retrieving team attendance: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve team attendance. Please try again."
        )


@router.get(
    "/team/summary",
    response_model=AttendanceSummary,
    status_code=status.HTTP_200_OK,
    summary="Get Team Attendance Summary",
    description="""
    **Get attendance summary with statistics for team members**
    
    This endpoint provides aggregated attendance data including counts and averages for a specific date.
    
    **Business Rules:**
    - CEO sees statistics for all employees and team leads
    - Team Lead sees statistics for their team members only
    - Calculates average hours from completed sessions
    - Returns detailed attendance records along with summary
    
    **Use Cases:**
    - Dashboard widgets showing team presence
    - Daily attendance reports
    - Track attendance patterns
    - Monitor team productivity
    
    **Access Control:**
    - **CEO:** Can view summary for all employees and team leads
    - **Team Lead:** Can view summary for their managed team members
    
    **Query Parameters:**
    - date: Date for summary (YYYY-MM-DD, optional, defaults to today)
    
    **Response:**
    ```json
    {
        "date": "2024-01-15",
        "total_employees": 50,
        "checked_in": 45,
        "checked_out": 30,
        "active": 15,
        "average_hours": 8.5,
        "attendances": [
            {
                "id": "507f1f77bcf86cd799439011",
                "user_id": "507f191e810c19729de860ea",
                "user_name": "John Doe",
                "user_email": "john@example.com",
                "login_time": "2024-01-15T09:30:00+05:30",
                "logout_time": "2024-01-15T18:45:00+05:30",
                "total_hours": 9.25,
                "date": "2024-01-15",
                "status": "completed",
                "notes": "Regular work day"
            }
        ]
    }
    ```
    
    **Statistics Explanation:**
    - total_employees: Total team members under management
    - checked_in: Total who checked in (active + completed)
    - checked_out: Total who have checked out (completed sessions)
    - active: Currently working (not yet checked out)
    - average_hours: Average work hours from completed sessions
    
    **Error Responses:**
    - 400: Invalid date format
    - 401: Unauthorized - Invalid or missing authentication token
    - 403: Forbidden - User does not have permission
    - 500: Internal server error - Database failure
    """
)
async def get_team_attendance_summary(
    date: Optional[str] = Query(None, description="Date for summary (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_team_lead_or_super_admin),
    db = Depends(get_database)
):
    try:
        target_date = date if date else now_ist().strftime("%Y-%m-%d")
        
        # Get team members based on role
        if current_user["role"] == "super_admin":
            team_members = await db.users.find({
                "role": {"$in": ["employee", "team_lead"]},
                "is_active": True
            }).to_list(length=1000)
        else:
            managed_teams = current_user.get("managed_teams", [])
            if not managed_teams:
                logger.info(f"[TEAM_SUMMARY] Team lead {current_user['_id']} has no managed teams")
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
        
        # Calculate statistics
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
        
        logger.info(f"[TEAM_SUMMARY] Generated summary for {len(team_members)} members on {target_date}")
        
        return AttendanceSummary(
            date=target_date,
            total_employees=len(team_members),
            checked_in=checked_in,
            checked_out=checked_out,
            active=active,
            average_hours=avg_hours,
            attendances=attendance_responses
        )
        
    except Exception as e:
        logger.error(f"[TEAM_SUMMARY] Error generating summary: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate attendance summary. Please try again."
        )


# ==================== CEO ENDPOINTS ====================

@router.get(
    "/all",
    response_model=List[AttendanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Get All Attendance Records (CEO Only)",
    description="""
    **Get all attendance records for specified date with optional filtering**
    
    This endpoint provides comprehensive attendance data across the entire organization.
    
    **Business Rules:**
    - CEO-only access
    - Can filter by date and status
    - Returns all employees and team leads
    - Sorted by check-in time (most recent first)
    
    **Use Cases:**
    - Organization-wide attendance monitoring
    - Generate company attendance reports
    - Compliance and audit tracking
    - HR analytics and insights
    
    **Access Control:**
    - **CEO Only:** Full organization access
    
    **Query Parameters:**
    - date: Date to retrieve (YYYY-MM-DD, optional, defaults to today)
    - status_filter: Filter by status ('active', 'completed', optional)
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "user_id": "507f191e810c19729de860ea",
            "user_name": "John Doe",
            "user_email": "john@example.com",
            "login_time": "2024-01-15T09:30:00+05:30",
            "logout_time": "2024-01-15T18:45:00+05:30",
            "total_hours": 9.25,
            "date": "2024-01-15",
            "status": "completed",
            "notes": "Regular work day"
        },
        {
            "id": "507f1f77bcf86cd799439012",
            "user_id": "507f191e810c19729de860eb",
            "user_name": "Jane Smith",
            "user_email": "jane@example.com",
            "login_time": "2024-01-15T08:45:00+05:30",
            "logout_time": null,
            "total_hours": null,
            "date": "2024-01-15",
            "status": "active",
            "notes": null
        }
    ]
    ```
    
    **Status Filter Values:**
    - active: Currently working (not checked out)
    - completed: Checked out for the day
    
    **Error Responses:**
    - 400: Invalid date or status filter
    - 401: Unauthorized - Invalid or missing authentication token
    - 403: Forbidden - User is not CEO
    - 500: Internal server error - Database failure
    """
)
async def get_all_attendance(
    date: Optional[str] = Query(None, description="Date to retrieve (YYYY-MM-DD)"),
    status_filter: Optional[str] = Query(None, description="Filter by status (active/completed)"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    try:
        target_date = date if date else now_ist().strftime("%Y-%m-%d")
        
        # Build query
        query = {"date": target_date}
        if status_filter:
            if status_filter not in ["active", "completed"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid status filter. Must be 'active' or 'completed'"
                )
            query["status"] = status_filter
        
        attendances = await db.attendance.find(query).sort("login_time", -1).to_list(length=1000)
        
        # Get all user details
        user_ids = list(set(att["user_id"] for att in attendances))
        users = await db.users.find({
            "_id": {"$in": [ObjectId(uid) for uid in user_ids]}
        }).to_list(length=1000)
        user_map = {str(user["_id"]): user for user in users}
        
        # Build response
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
        
        logger.info(f"[ALL_ATTENDANCE] Retrieved {len(result)} records for date {target_date}")
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ALL_ATTENDANCE] Error retrieving records: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve attendance records. Please try again."
        )