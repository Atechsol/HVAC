# Backend/services/attendance_service.py

"""
Attendance Service Module
Production-safe with centralized timezone handling
"""

import logging
from typing import Optional, Tuple, Dict, Any
from bson import ObjectId

# ✅ USE CENTRALIZED TIMEZONE UTILITIES
from utils.timezone import (
    now_ist,
    get_ist_date_string,
    ist_to_mongodb,
    mongodb_to_ist
)

logger = logging.getLogger(__name__)


class AttendanceService:
    """
    Production-grade attendance service with IST timezone support.
    
    **Timezone Strategy:**
    - Storage: UTC naive (MongoDB standard)
    - Processing: IST aware (business logic)
    - Returns: IST aware (for API responses)
    """
    
    def __init__(self, db):
        """Initialize service with database connection"""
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
        
        Returns:
            Tuple of (success: bool, attendance_data: dict, error_message: str)
        """
        try:
            today = get_ist_date_string()  # ✅ IST date string
            
            # Check if already checked in
            existing = await self.db.attendance.find_one({
                "user_id": user_id,
                "date": today,
                "status": "active"
            })
            
            if existing:
                return False, None, "Already checked in today"
            
            # Create attendance record
            login_time_ist = now_ist()  # ✅ IST aware
            login_time_utc = ist_to_mongodb(login_time_ist)  # ✅ Convert to UTC naive for MongoDB
            
            attendance = {
                "user_id": user_id,
                "user_email": user_email,
                "user_full_name": user_full_name,
                "login_time": login_time_utc,  # ✅ UTC naive in MongoDB
                "logout_time": None,
                "total_hours": None,
                "date": today,  # ✅ IST date string
                "status": "active",
                "source": source,
                "notes": None,
                "created_at": login_time_utc,
                "updated_at": login_time_utc
            }
            
            result = await self.db.attendance.insert_one(attendance)
            
            # Create audit log
            await self._create_audit_log(
                action_type="check_in",
                user_id=user_id,
                user_role=user_role,
                details={
                    "attendance_id": str(result.inserted_id),
                    "login_time": login_time_ist.isoformat(),  # IST for logging
                    "source": source
                }
            )
            
            attendance["_id"] = result.inserted_id
            
            # ✅ Convert back to IST for response
            attendance["login_time"] = login_time_ist
            attendance["created_at"] = login_time_ist
            attendance["updated_at"] = login_time_ist
            
            logger.info(f"[ATTENDANCE] Check-in successful: {user_email} at {login_time_ist.strftime('%I:%M %p IST')}")
            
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
        
        Returns:
            Tuple of (success: bool, attendance_data: dict, error_message: str)
        """
        try:
            today = get_ist_date_string()
            
            # Find active attendance
            attendance = await self.db.attendance.find_one({
                "user_id": user_id,
                "date": today,
                "status": "active"
            })
            
            if not attendance:
                return False, None, "No active check-in found for today"
            
            logout_time_ist = now_ist()  # ✅ IST aware
            logout_time_utc = ist_to_mongodb(logout_time_ist)  # ✅ Convert to UTC naive
            
            # ✅ Convert MongoDB UTC to IST for calculation
            login_time_ist = mongodb_to_ist(attendance["login_time"])
            
            # Calculate hours
            total_hours = self._calculate_hours(login_time_ist, logout_time_ist)
            
            # Update attendance
            update_data = {
                "logout_time": logout_time_utc,  # ✅ UTC naive in MongoDB
                "total_hours": total_hours,
                "status": "completed",
                "updated_at": logout_time_utc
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
                    "logout_time": logout_time_ist.isoformat(),
                    "total_hours": total_hours
                }
            )
            
            # ✅ Convert timestamps to IST for response
            attendance["login_time"] = login_time_ist
            attendance["logout_time"] = logout_time_ist
            attendance["total_hours"] = total_hours
            attendance["status"] = "completed"
            attendance["updated_at"] = logout_time_ist
            
            if notes:
                attendance["notes"] = notes
            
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
        
        Returns:
            Tuple of (success: bool, status_data: dict, error_message: str)
        """
        try:
            today = get_ist_date_string()
            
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
                current_time_ist = now_ist()
                
                # ✅ Convert MongoDB UTC to IST
                login_time_ist = mongodb_to_ist(active_session["login_time"])
                
                current_hours = self._calculate_hours(login_time_ist, current_time_ist)
                today_total += current_hours
                
                current_session_data = {
                    "id": str(active_session["_id"]),
                    "login_time": login_time_ist.isoformat(),  # ✅ IST string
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
    
    def _calculate_hours(self, start_time, end_time) -> float:
        """
        Calculate hours between two datetimes.
        Both should be timezone-aware IST.
        """
        try:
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
                "timestamp": ist_to_mongodb(now_ist())  # ✅ UTC naive for MongoDB
            })
        except Exception as e:
            logger.error(f"[ATTENDANCE] Audit log error: {e}")
            # Don't fail the main operation if audit logging fails