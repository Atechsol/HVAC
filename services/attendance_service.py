"""
Attendance Service Module
Reusable business logic for attendance management
Production-safe with comprehensive error handling
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple, Dict, Any
from bson import ObjectId

logger = logging.getLogger(__name__)

# Indian Standard Time (IST = UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))

def now_ist() -> datetime:
    """Get current time in IST"""
    return datetime.now(IST)

def today_ist_str() -> str:
    """Get today's date string in IST"""
    return now_ist().strftime("%Y-%m-%d")


class AttendanceService:
    """
    Production-grade attendance service
    Handles all attendance business logic with error handling
    """
    
    def __init__(self, db):
        """
        Initialize service with database connection
        
        Args:
            db: MongoDB database instance
        """
        self.db = db
    
    async def check_in(
        self, 
        user_id: str, 
        user_email: str,
        user_full_name: str,
        user_role: str,
        source: str = "desktop_app"
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Check in user - Create attendance record
        
        Args:
            user_id: User ID
            user_email: User email
            user_full_name: User full name
            user_role: User role
            source: Source of check-in (desktop_app, web, mobile)
        
        Returns:
            Tuple of (success: bool, attendance_data: dict, error_message: str)
        """
        try:
            today = today_ist_str()
            
            # Check if already checked in
            existing = await self.db.attendance.find_one({
                "user_id": user_id,
                "date": today,
                "status": "active"
            })
            
            if existing:
                return False, None, "Already checked in today"
            
            # Create attendance record
            login_time = now_ist()
            
            attendance = {
                "user_id": user_id,
                "user_email": user_email,
                "user_full_name": user_full_name,
                "login_time": login_time,
                "logout_time": None,
                "total_hours": None,
                "date": today,
                "status": "active",
                "source": source,
                "notes": None,
                "created_at": login_time,
                "updated_at": login_time
            }
            
            result = await self.db.attendance.insert_one(attendance)
            
            # Create audit log
            await self._create_audit_log(
                action_type="check_in",
                user_id=user_id,
                user_role=user_role,
                details={
                    "attendance_id": str(result.inserted_id),
                    "login_time": login_time.isoformat(),
                    "source": source
                }
            )
            
            attendance["_id"] = result.inserted_id
            
            logger.info(f"[ATTENDANCE] Check-in successful: {user_email} (source: {source})")
            
            return True, attendance, None
            
        except Exception as e:
            logger.error(f"[ATTENDANCE] Check-in error: {e}", exc_info=True)
            return False, None, f"System error: {str(e)}"
    
    async def check_out(
        self,
        user_id: str,
        user_email: str,
        user_role: str,
        notes: Optional[str] = None
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Check out user - Complete attendance record
        
        Args:
            user_id: User ID
            user_email: User email
            user_role: User role
            notes: Optional checkout notes
        
        Returns:
            Tuple of (success: bool, attendance_data: dict, error_message: str)
        """
        try:
            today = today_ist_str()
            
            # Find active attendance
            attendance = await self.db.attendance.find_one({
                "user_id": user_id,
                "date": today,
                "status": "active"
            })
            
            if not attendance:
                return False, None, "No active check-in found for today"
            
            logout_time = now_ist()
            login_time = attendance["login_time"]
            
            # Calculate hours
            total_hours = self._calculate_hours(login_time, logout_time)
            
            # Update attendance
            update_data = {
                "logout_time": logout_time,
                "total_hours": total_hours,
                "status": "completed",
                "updated_at": logout_time
            }
            
            if notes:
                update_data["notes"] = notes
            
            await self.db.attendance.update_one(
                {"_id": attendance["_id"]},
                {"$set": update_data}
            )
            
            # Create audit log
            await self._create_audit_log(
                action_type="check_out",
                user_id=user_id,
                user_role=user_role,
                details={
                    "attendance_id": str(attendance["_id"]),
                    "logout_time": logout_time.isoformat(),
                    "total_hours": total_hours
                }
            )
            
            attendance.update(update_data)
            
            logger.info(f"[ATTENDANCE] Check-out successful: {user_email} ({total_hours:.2f} hours)")
            
            return True, attendance, None
            
        except Exception as e:
            logger.error(f"[ATTENDANCE] Check-out error: {e}", exc_info=True)
            return False, None, f"System error: {str(e)}"
    
    async def get_status(
        self,
        user_id: str
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Get current attendance status for user
        
        Args:
            user_id: User ID
        
        Returns:
            Tuple of (success: bool, status_data: dict, error_message: str)
        """
        try:
            today = today_ist_str()
            
            # Find active session
            active_session = await self.db.attendance.find_one({
                "user_id": user_id,
                "date": today,
                "status": "active"
            })
            
            # Calculate today's completed hours
            completed_sessions = await self.db.attendance.find({
                "user_id": user_id,
                "date": today,
                "status": "completed"
            }).to_list(length=100)
            
            today_total = sum(
                session.get("total_hours", 0) or 0 
                for session in completed_sessions
            )
            
            # Add current session time if active
            current_session_data = None
            if active_session:
                current_time = now_ist()
                login_time = active_session["login_time"]
                current_hours = self._calculate_hours(login_time, current_time)
                today_total += current_hours
                
                current_session_data = {
                    "id": str(active_session["_id"]),
                    "login_time": login_time.isoformat(),
                    "current_hours": current_hours
                }
            
            status_data = {
                "is_checked_in": bool(active_session),
                "current_session": current_session_data,
                "today_total_hours": round(today_total, 2),
                "date": today
            }
            
            return True, status_data, None
            
        except Exception as e:
            logger.error(f"[ATTENDANCE] Get status error: {e}", exc_info=True)
            return False, None, f"System error: {str(e)}"
    
    def _calculate_hours(self, start_time: datetime, end_time: datetime) -> float:
        """Calculate hours between two datetimes"""
        try:
            # Ensure both are datetime objects
            if isinstance(start_time, str):
                from dateutil import parser
                start_time = parser.parse(start_time)
            if isinstance(end_time, str):
                from dateutil import parser
                end_time = parser.parse(end_time)
            
            # Make both timezone-aware (IST) or both naive
            if start_time.tzinfo is None and end_time.tzinfo is not None:
                start_time = start_time.replace(tzinfo=IST)
            elif start_time.tzinfo is not None and end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=IST)
            
            time_diff = end_time - start_time
            total_seconds = int(time_diff.total_seconds())
            hours = total_seconds / 3600
            return round(hours, 2)
        except Exception as e:
            logger.error(f"[ATTENDANCE] Calculate hours error: {e}")
            return 0.0
    
    async def _create_audit_log(
        self,
        action_type: str,
        user_id: str,
        user_role: str,
        details: dict
    ):
        """Create audit log entry"""
        try:
            await self.db.audit_logs.insert_one({
                "action_type": action_type,
                "performed_by": user_id,
                "user_role": user_role,
                "details": details,
                "timestamp": now_ist()
            })
        except Exception as e:
            logger.error(f"[ATTENDANCE] Audit log error: {e}")
            # Don't fail the main operation if audit logging fails