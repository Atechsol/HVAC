# Backend/services/activity_tracker_service.py

"""
Activity Tracking Service with Daily Cumulative (IST) and Production-Grade Error Handling.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
import logging

from models.activity import (
    ActivitySession,
    SessionStats,
    DailyCumulative,
    ApplicationActivity
)
from schemas.activity import (
    ActivitySnapshotRequest,
    ClockOutRequest,
    LifetimeTotalsResponse,
    SessionCountResponse
)
from utils.timezone import (
    now_ist,
    now_utc,
    get_ist_date_string,
    parse_ist_datetime,
    ist_to_mongodb,
    mongodb_to_ist,
    get_day_start_ist,
    get_day_end_ist,
    is_same_day_ist,
    to_ist_string
)

logger = logging.getLogger(__name__)


class ActivityTrackerService:
    """
    Service for activity tracking with daily cumulative support.
    
    **Production Features:**
    - IST timezone handling
    - MongoDB UTC storage
    - Race condition protection
    - Comprehensive error handling
    - Detailed logging
    - Session count accuracy
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Initialize activity tracker service.
        
        Args:
            db: MongoDB database instance
        """
        self.db = db
        self.collection = db.activity_sessions
        logger.info("[SERVICE] ActivityTrackerService initialized")
    
    # ==================== SESSION MANAGEMENT ====================
    
    async def get_or_create_session(
        self,
        employee_id: str,
        employee_email: str,
        session_number: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Get active session or create new one.
        Properly stores timestamps as UTC in MongoDB, returns as IST.
        """
        try:
            from utils.timezone import ist_to_mongodb, mongodb_to_ist
            
            current_time_ist = now_ist()
            date_ist = get_ist_date_string(current_time_ist)
            
            logger.info(f"[SESSION] Looking for active session: {employee_email} | Date (IST): {date_ist}")
            
            # Find active session
            active_session = await self.collection.find_one({
                "employee_id": employee_id,
                "date": date_ist,
                "status": "active"
            })
            
            if active_session:
                logger.info(f"[SESSION] Found active session #{active_session['session_number']}")
                # ✅ Convert UTC to IST before returning
                return self._convert_session_timestamps_to_ist(active_session)
            
            # Create new session
            logger.info(f"[SESSION] No active session - creating new")
            
            if session_number is None:
                session_number = await self.get_next_session_number(employee_id, date_ist)
            
            # Get daily cumulative
            daily_cumulative = await self.get_daily_cumulative(employee_id, date_ist)
            
            # ✅ Convert IST to UTC naive for MongoDB storage
            clock_in_utc_naive = ist_to_mongodb(current_time_ist)
            
            logger.info(f"[SESSION] Clock-in time (IST): {current_time_ist.isoformat()}")
            logger.info(f"[SESSION] Clock-in time (UTC for MongoDB): {clock_in_utc_naive.isoformat()}")
            
            # Create session document
            new_session = ActivitySession(
                employee_id=employee_id,
                employee_email=employee_email,
                date=date_ist,  # IST date string
                session_number=session_number,
                clock_in_time=clock_in_utc_naive,  # ✅ UTC naive
                clock_out_time=None,
                status="active",
                session_stats=SessionStats(),
                daily_cumulative=daily_cumulative,
                applications=[],
                created_at=clock_in_utc_naive,  # ✅ UTC naive
                updated_at=clock_in_utc_naive,  # ✅ UTC naive
                last_activity_time=clock_in_utc_naive  # ✅ UTC naive
            )
            
            session_dict = new_session.model_dump(by_alias=True, exclude={"id"})
            
            logger.info(f"[SESSION] Inserting session document...")
            
            # Insert into MongoDB
            result = await self.collection.insert_one(session_dict)
            
            if not result.inserted_id:
                raise Exception("Failed to insert session")
            
            logger.info(f"[SESSION] ✅ Created session #{session_number} (ID: {result.inserted_id})")
            
            # Fetch created session
            created_session = await self.collection.find_one({"_id": result.inserted_id})
            
            if not created_session:
                raise Exception(f"Session created but not found: {result.inserted_id}")
            
            # ✅ Convert UTC to IST before returning
            return self._convert_session_timestamps_to_ist(created_session)
            
        except Exception as e:
            logger.error(f"[SESSION] CRITICAL ERROR: {e}")
            import traceback
            logger.error(traceback.format_exc())
            raise
    
    def _convert_session_timestamps_to_ist(self, session: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert MongoDB UTC timestamps to IST in session document.
        
        **MongoDB Storage**: UTC naive datetimes
        **Application Layer**: IST timezone-aware datetimes
        
        Args:
            session: Session document from MongoDB (UTC timestamps)
        
        Returns:
            Session document with IST timestamps
        """
        try:
            # Convert main timestamps
            if "clock_in_time" in session and session["clock_in_time"]:
                session["clock_in_time"] = mongodb_to_ist(session["clock_in_time"])
            
            if "clock_out_time" in session and session["clock_out_time"]:
                session["clock_out_time"] = mongodb_to_ist(session["clock_out_time"])
            
            if "created_at" in session and session["created_at"]:
                session["created_at"] = mongodb_to_ist(session["created_at"])
            
            if "updated_at" in session and session["updated_at"]:
                session["updated_at"] = mongodb_to_ist(session["updated_at"])
            
            if "last_activity_time" in session and session["last_activity_time"]:
                session["last_activity_time"] = mongodb_to_ist(session["last_activity_time"])
            
            # Convert daily_cumulative timestamps
            if "daily_cumulative" in session:
                dc = session["daily_cumulative"]
                
                if "first_clock_in" in dc and dc["first_clock_in"]:
                    dc["first_clock_in"] = mongodb_to_ist(dc["first_clock_in"])
                
                if "last_activity" in dc and dc["last_activity"]:
                    dc["last_activity"] = mongodb_to_ist(dc["last_activity"])
            
            return session
            
        except Exception as e:
            logger.error(f"[TIMEZONE] Error converting timestamps: {e}")
            return session  # Return as-is on error
    
    async def get_next_session_number(self, employee_id: str, date_ist: str) -> int:
        """
        Get next session number for employee on given date (IST).
        
        Args:
            employee_id: Employee ID
            date_ist: Date string in IST (YYYY-MM-DD)
            
        Returns:
            Next session number (1-indexed)
        """
        try:
            count = await self.collection.count_documents({
                "employee_id": employee_id,
                "date": date_ist  # IST date string
            })
            
            next_session = count + 1
            logger.info(f"[SESSION] Existing sessions today: {count} → Next: {next_session}")
            return next_session
            
        except Exception as e:
            logger.error(f"[SESSION] Error getting session count: {e}")
            return 1  # Default to 1 if error
    
    async def get_daily_cumulative(
        self,
        employee_id: str,
        date_ist: str
    ) -> DailyCumulative:
        """Calculate daily cumulative from completed sessions"""
        try:
            from utils.timezone import ist_to_mongodb
            
            # Get completed sessions
            completed_sessions = await self.collection.find({
                "employee_id": employee_id,
                "date": date_ist,
                "status": "completed"
            }).to_list(length=None)
            
            if not completed_sessions:
                logger.info(f"[CUMULATIVE] No completed sessions")
                return DailyCumulative(
                    total_active_seconds=0,
                    total_idle_seconds=0,
                    total_mouse_movements=0,
                    total_key_presses=0,
                    total_sessions=0,
                    total_snapshots=0,
                    first_clock_in=None,
                    last_activity=None
                )
            
            logger.info(f"[CUMULATIVE] Found {len(completed_sessions)} completed sessions")
            
            # Aggregate stats
            total_active = sum(s["session_stats"]["total_active_seconds"] for s in completed_sessions)
            total_idle = sum(s["session_stats"]["total_idle_seconds"] for s in completed_sessions)
            total_mouse = sum(s["session_stats"]["total_mouse_movements"] for s in completed_sessions)
            total_keys = sum(s["session_stats"]["total_key_presses"] for s in completed_sessions)
            total_snapshots = sum(s["session_stats"]["snapshot_count"] for s in completed_sessions)
            
            # Get first/last times (MongoDB stores as UTC naive)
            first_clock_in_utc = min(s["clock_in_time"] for s in completed_sessions)
            last_activity_utc = max(s["last_activity_time"] for s in completed_sessions)
            
            # ✅ Keep as UTC naive for storage in daily_cumulative
            # (will be converted to IST when session is returned)
            return DailyCumulative(
                total_active_seconds=total_active,
                total_idle_seconds=total_idle,
                total_mouse_movements=total_mouse,
                total_key_presses=total_keys,
                total_sessions=len(completed_sessions),
                total_snapshots=total_snapshots,
                first_clock_in=first_clock_in_utc,  # UTC naive
                last_activity=last_activity_utc  # UTC naive
            )
            
        except Exception as e:
            logger.error(f"[CUMULATIVE] ERROR: {e}")
            return DailyCumulative(
                total_active_seconds=0,
                total_idle_seconds=0,
                total_mouse_movements=0,
                total_key_presses=0,
                total_sessions=0,
                total_snapshots=0,
                first_clock_in=None,
                last_activity=None
            )
    
    # ==================== ACTIVITY PROCESSING ====================
    
    async def process_activity_snapshot(
        self,
        employee_id: str,
        employee_email: str,
        snapshot: ActivitySnapshotRequest
    ) -> Dict[str, Any]:
        """Process activity snapshot with proper timezone handling"""
        try:
            from utils.timezone import ist_to_mongodb
            
            current_time_ist = now_ist()
            date_ist = get_ist_date_string(current_time_ist)
            
            logger.info(f"[ACTIVITY] Processing snapshot for {employee_email} (Session #{snapshot.session_number})")
            
            # Check for completed session (race condition)
            existing_completed = await self.collection.find_one({
                "employee_id": employee_id,
                "date": date_ist,
                "session_number": snapshot.session_number,
                "status": "completed"
            })
            
            if existing_completed:
                logger.warning(f"[ACTIVITY] Rejecting - session already completed")
                return self._convert_session_timestamps_to_ist(existing_completed)
            
            # Get or create session
            session = await self.get_or_create_session(
                employee_id,
                employee_email,
                snapshot.session_number
            )
            
            session_id = session["_id"]
            
            # Update session stats
            session_stats = session.get("session_stats", {})
            session_stats["total_active_seconds"] += snapshot.active_time
            session_stats["total_idle_seconds"] += snapshot.idle_time
            session_stats["total_mouse_movements"] += snapshot.mouse_events
            session_stats["total_key_presses"] += snapshot.keyboard_events
            session_stats["snapshot_count"] = session_stats.get("snapshot_count", 0) + 1
            
            # Update daily cumulative
            daily_cumulative = session.get("daily_cumulative", {})
            daily_cumulative["total_active_seconds"] += snapshot.active_time
            daily_cumulative["total_idle_seconds"] += snapshot.idle_time
            daily_cumulative["total_mouse_movements"] += snapshot.mouse_events
            daily_cumulative["total_key_presses"] += snapshot.keyboard_events
            daily_cumulative["total_snapshots"] = daily_cumulative.get("total_snapshots", 0) + 1
            
            # ✅ FIX: Update total_sessions
            daily_cumulative["total_sessions"] = session["session_number"]
            
            # ✅ Convert IST to UTC naive for MongoDB
            current_time_utc_naive = ist_to_mongodb(current_time_ist)
            daily_cumulative["last_activity"] = current_time_utc_naive
            
            # Set first_clock_in if not set
            if not daily_cumulative.get("first_clock_in"):
                # session["clock_in_time"] is already IST (converted by _convert_session_timestamps_to_ist)
                # Need to convert back to UTC for storage
                daily_cumulative["first_clock_in"] = ist_to_mongodb(session["clock_in_time"])
            
            # Merge applications
            existing_apps = {app["application"]: app for app in session.get("applications", [])}
            
            for new_app in snapshot.applications:
                app_name = new_app.application
                
                if app_name in existing_apps:
                    existing_apps[app_name]["mouse_movements"] += new_app.mouse_movements
                    existing_apps[app_name]["key_presses"] += new_app.key_presses
                    existing_apps[app_name]["time_spent_seconds"] += new_app.time_spent_seconds
                    existing_apps[app_name]["window_title"] = new_app.window_title
                    if new_app.url:
                        existing_apps[app_name]["url"] = new_app.url
                else:
                    existing_apps[app_name] = new_app.model_dump()
            
            updated_applications = list(existing_apps.values())
            
            # Update in database
            update_data = {
                "$set": {
                    "session_stats": session_stats,
                    "daily_cumulative": daily_cumulative,
                    "applications": updated_applications,
                    "updated_at": current_time_utc_naive,  # ✅ UTC naive
                    "last_activity_time": current_time_utc_naive  # ✅ UTC naive
                }
            }
            
            result = await self.collection.update_one(
                {"_id": ObjectId(session_id)},
                update_data
            )
            
            if result.matched_count == 0:
                raise Exception(f"Session not found: {session_id}")
            
            logger.info(f"[ACTIVITY] ✅ Snapshot processed")
            
            # Fetch updated session
            updated_session = await self.collection.find_one({"_id": ObjectId(session_id)})
            
            if not updated_session:
                raise Exception(f"Updated session not found: {session_id}")
            
            # ✅ Convert to IST before returning
            return self._convert_session_timestamps_to_ist(updated_session)
            
        except Exception as e:
            logger.error(f"[ACTIVITY] ERROR: {e}")
            import traceback
            logger.error(traceback.format_exc())
            raise
    
    async def clock_out_session(
        self,
        employee_id: str,
        session_number: int,
        clockout_data: ClockOutRequest
    ) -> Optional[Dict[str, Any]]:
        """Close active session with proper timezone handling"""
        try:
            from utils.timezone import ist_to_mongodb
            
            date_ist = get_ist_date_string()
            
            # Parse IST datetime from clockout_data
            clockout_time_ist = parse_ist_datetime(clockout_data.clockout_time)
            
            # ✅ Convert to UTC naive for MongoDB
            clockout_time_utc_naive = ist_to_mongodb(clockout_time_ist)
            
            logger.info(f"[CLOCKOUT] Processing for session #{session_number}")
            logger.info(f"[CLOCKOUT] Clockout time (IST): {clockout_time_ist.isoformat()}")
            logger.info(f"[CLOCKOUT] Clockout time (UTC): {clockout_time_utc_naive.isoformat()}")
            
            # Find active session
            session = await self.collection.find_one({
                "employee_id": employee_id,
                "date": date_ist,
                "session_number": session_number,
                "status": "active"
            })
            
            if not session:
                logger.warning(f"[CLOCKOUT] No active session found")
                return None
            
            logger.info(f"[CLOCKOUT] Found session ID: {session['_id']}")
            
            # Update session
            update_data = {
                "$set": {
                    "clock_out_time": clockout_time_utc_naive,  # ✅ UTC naive
                    "status": "completed",
                    "updated_at": ist_to_mongodb(now_ist())  # ✅ UTC naive
                }
            }
            
            # Update final stats if provided
            if clockout_data.final_stats:
                update_data["$set"]["session_stats"] = {
                    **session.get("session_stats", {}),
                    **clockout_data.final_stats
                }
            
            result = await self.collection.update_one(
                {"_id": session["_id"]},
                update_data
            )
            
            if result.modified_count > 0:
                logger.info(f"[CLOCKOUT] ✅ Session completed")
            
            # Fetch updated session
            updated_session = await self.collection.find_one({"_id": session["_id"]})
            
            # ✅ Convert to IST before returning
            return self._convert_session_timestamps_to_ist(updated_session)
            
        except Exception as e:
            logger.error(f"[CLOCKOUT] ERROR: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None
    
    # ==================== QUERIES ====================
    
    async def get_lifetime_totals(
        self,
        employee_id: str
    ) -> LifetimeTotalsResponse:
        """
        Get lifetime totals for today (IST).
        
        Returns:
            Lifetime cumulative totals (all sessions for today)
        """
        try:
            date_ist = get_ist_date_string()
            
            logger.info(f"[LIFETIME] Fetching totals for {employee_id} on {date_ist}")
            
            sessions = await self.collection.find({
                "employee_id": employee_id,
                "date": date_ist  # IST date string
            }).to_list(length=None)
            
            if not sessions:
                logger.info(f"[LIFETIME] No sessions found")
                return LifetimeTotalsResponse(
                    found=False,
                    date=date_ist,
                    session_count=0
                )
            
            logger.info(f"[LIFETIME] Found {len(sessions)} sessions")
            
            # Sum up stats
            total_mouse = sum(s["session_stats"]["total_mouse_movements"] for s in sessions)
            total_keys = sum(s["session_stats"]["total_key_presses"] for s in sessions)
            total_active = sum(s["session_stats"]["total_active_seconds"] for s in sessions)
            total_idle = sum(s["session_stats"]["total_idle_seconds"] for s in sessions)
            
            logger.info(f"[LIFETIME] Totals - Mouse: {total_mouse} | Keys: {total_keys} | Active: {total_active}s")
            
            return LifetimeTotalsResponse(
                found=True,
                date=date_ist,
                lifetime_mouse=total_mouse,
                lifetime_keys=total_keys,
                lifetime_active_seconds=total_active,
                lifetime_idle_seconds=total_idle,
                session_count=len(sessions)
            )
            
        except Exception as e:
            logger.error(f"[LIFETIME] Error fetching totals: {e}")
            return LifetimeTotalsResponse(
                found=False,
                date=get_ist_date_string(),
                session_count=0
            )
    
    async def get_session_count(
        self,
        employee_id: str
    ) -> SessionCountResponse:
        """Get next session number for employee today (IST)"""
        try:
            date_ist = get_ist_date_string()
            count = await self.collection.count_documents({
                "employee_id": employee_id,
                "date": date_ist  # IST date string
            })
            
            logger.info(f"[SESSION-COUNT] Employee {employee_id} has {count} sessions today → Next: {count + 1}")
            
            return SessionCountResponse(
                session_count=count + 1,
                date=date_ist
            )
            
        except Exception as e:
            logger.error(f"[SESSION-COUNT] Error: {e}")
            return SessionCountResponse(
                session_count=1,
                date=get_ist_date_string()
            )
    
    async def get_sessions_by_date(
        self,
        employee_id: str,
        date_ist: str
    ) -> List[Dict[str, Any]]:
        """
        Get all sessions for employee on given date (IST).
        
        Returns sessions with IST-converted timestamps.
        """
        try:
            sessions = await self.collection.find({
                "employee_id": employee_id,
                "date": date_ist  # IST date string
            }).sort("session_number", 1).to_list(length=None)
            
            logger.info(f"[SESSIONS] Found {len(sessions)} sessions for {date_ist}")
            
            # Convert all timestamps to IST
            ist_sessions = [self._convert_session_timestamps_to_ist(s) for s in sessions]
            
            return ist_sessions
            
        except Exception as e:
            logger.error(f"[SESSIONS] Error fetching sessions: {e}")
            return []
    
    async def get_active_session(
        self,
        employee_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get currently active session for employee.
        
        Returns session with IST-converted timestamps.
        """
        try:
            date_ist = get_ist_date_string()
            
            session = await self.collection.find_one({
                "employee_id": employee_id,
                "date": date_ist,
                "status": "active"
            })
            
            if session:
                logger.info(f"[ACTIVE-SESSION] Found session #{session['session_number']}")
                return self._convert_session_timestamps_to_ist(session)
            else:
                logger.info(f"[ACTIVE-SESSION] No active session found")
                return None
            
        except Exception as e:
            logger.error(f"[ACTIVE-SESSION] Error: {e}")
            return None