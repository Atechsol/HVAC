# Backend/services/leave_request_service.py

"""
Leave Request Service
Handles leave request business logic and validations
"""

from datetime import date, timedelta, datetime
from typing import Tuple, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)


class LeaveRequestService:
    """Service for leave request business logic and validations"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
    
    def calculate_working_days(self, start_date: date, end_date: date) -> float:
        """
        Calculate total working days between dates (excluding weekends)
        
        Args:
            start_date: Leave start date
            end_date: Leave end date
            
        Returns:
            Number of working days (excluding weekends)
        """
        total_days = 0.0
        current_date = start_date
        
        while current_date <= end_date:
            # Skip weekends (Saturday=5, Sunday=6)
            if current_date.weekday() < 5:
                total_days += 1.0
            current_date += timedelta(days=1)
        
        logger.debug(f"Calculated {total_days} working days between {start_date} and {end_date}")
        return total_days
    
    async def count_conflicting_tasks(
        self,
        user_id: str,
        start_date: date,
        end_date: date
    ) -> int:
        """
        Count active tasks during leave period
        
        Args:
            user_id: Employee user ID
            start_date: Leave start date
            end_date: Leave end date
            
        Returns:
            Number of conflicting tasks
        """
        try:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            end_datetime = datetime.combine(end_date, datetime.max.time())
            
            count = await self.db.tasks.count_documents({
                "assigned_to": user_id,
                "status": {"$in": ["assigned", "in_progress"]},
                "$or": [
                    {
                        "due_date": {
                            "$gte": start_datetime,
                            "$lte": end_datetime
                        }
                    },
                    {
                        "due_date": None  # Tasks without due date
                    }
                ]
            })
            
            logger.info(f"[LEAVE_REQUEST_SERVICE] Found {count} conflicting tasks for user {user_id}")
            return count
            
        except Exception as e:
            logger.error(f"[LEAVE_REQUEST_SERVICE] Error counting conflicting tasks: {str(e)}")
            return 0
    
    async def validate_leave_request(
        self,
        user_id: str,
        leave_type: str,
        start_date: date,
        end_date: date,
        total_days: float
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate leave request before submission
        
        Args:
            user_id: Employee user ID
            leave_type: Type of leave (vacation, sick, personal, emergency)
            start_date: Leave start date
            end_date: Leave end date
            total_days: Total working days
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            # Check if dates are in the past
            if start_date < date.today():
                return False, "Cannot request leave for past dates"
            
            # Check if at least one working day
            if total_days == 0:
                return False, "Leave request must include at least one working day"
            
            # Check if end date is after start date
            if end_date < start_date:
                return False, "End date must be after start date"
            
            # Validate leave type
            valid_types = ["vacation", "sick", "personal", "emergency"]
            if leave_type not in valid_types:
                return False, f"Invalid leave type. Must be one of: {', '.join(valid_types)}"
            
            logger.debug(f"[LEAVE_REQUEST_SERVICE] Validation passed for user {user_id}")
            return True, None
            
        except Exception as e:
            logger.error(f"[LEAVE_REQUEST_SERVICE] Error validating request: {str(e)}")
            return False, "Failed to validate leave request"
    
    async def check_leave_balance(
        self,
        user_id: str,
        leave_type: str,
        days: float,
        user_role: str = "employee"
    ) -> Tuple[bool, str]:
        """
        Check if user has sufficient leave balance
        
        Uses existing LeaveBalanceService to get balance
        
        Args:
            user_id: Employee user ID
            leave_type: Type of leave
            days: Number of days requested
            user_role: User's role (employee or team_lead)
            
        Returns:
            Tuple of (has_balance, message)
        """
        try:
            from services.leave_balance_service import LeaveBalanceService
            from utils.timezone import now_ist
            
            balance_service = LeaveBalanceService(self.db)
            year = now_ist().year
            
            # Get or create balance using existing service
            balance = await balance_service.get_or_create_balance(user_id, year, user_role)
            
            # Check balance based on leave type
            if leave_type == "vacation":
                if balance["vacation_remaining"] < days:
                    return False, f"Insufficient vacation days. Available: {balance['vacation_remaining']}, Requested: {days}"
            elif leave_type == "sick":
                if balance["sick_remaining"] < days:
                    return False, f"Insufficient sick days. Available: {balance['sick_remaining']}, Requested: {days}"
            elif leave_type == "personal":
                if balance["personal_remaining"] < days:
                    return False, f"Insufficient personal days. Available: {balance['personal_remaining']}, Requested: {days}"
            elif leave_type == "emergency":
                # Emergency leaves are unlimited, just log
                logger.info(f"[LEAVE_REQUEST_SERVICE] Emergency leave requested for user {user_id}: {days} days")
            
            logger.info(f"[LEAVE_REQUEST_SERVICE] Balance check passed for user {user_id}, {leave_type}: {days} days")
            return True, "Balance sufficient"
            
        except Exception as e:
            logger.error(f"[LEAVE_REQUEST_SERVICE] Error checking balance: {str(e)}")
            return False, "Failed to verify leave balance"
    
    async def get_team_lead_for_employee(
        self,
        user_id: str,
        team_id: Optional[str]
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Get team lead ID for employee
        
        Args:
            user_id: Employee user ID
            team_id: Employee's team ID
            
        Returns:
            Tuple of (success, team_lead_id, error_message)
        """
        try:
            if not team_id:
                return False, None, "You must be assigned to a team to request leave"
            
            # Get team from database
            team = await self.db.teams.find_one({"_id": ObjectId(team_id)})
            if not team:
                return False, None, "Team not found"
            
            team_lead_id = team.get("team_lead_id")
            if not team_lead_id:
                return False, None, "Team has no assigned Team Lead"
            
            logger.info(f"[LEAVE_REQUEST_SERVICE] Found team lead {team_lead_id} for user {user_id}")
            return True, team_lead_id, None
            
        except Exception as e:
            logger.error(f"[LEAVE_REQUEST_SERVICE] Error getting team lead: {str(e)}")
            return False, None, "Failed to get team information"
    
    async def can_cancel_leave_request(
        self,
        request: dict,
        user_id: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if leave request can be cancelled
        
        Args:
            request: Leave request document
            user_id: User attempting to cancel
            
        Returns:
            Tuple of (can_cancel, error_message)
        """
        try:
            # Verify ownership
            if request["employee_id"] != user_id:
                return False, "Not authorized to cancel this request"
            
            # Cannot cancel if leave has already started
            if request["start_date"].date() <= date.today():
                return False, "Cannot cancel leave that has already started"
            
            # Check if status allows cancellation
            cancellable_statuses = ["pending_team_lead", "recommended", "approved"]
            if request["status"] not in cancellable_statuses:
                return False, f"Cannot cancel request with status: {request['status']}"
            
            logger.debug(f"[LEAVE_REQUEST_SERVICE] Cancellation allowed for request {request['_id']}")
            return True, None
            
        except Exception as e:
            logger.error(f"[LEAVE_REQUEST_SERVICE] Error checking cancellation: {str(e)}")
            return False, "Failed to validate cancellation request"