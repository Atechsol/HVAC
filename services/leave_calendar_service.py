"""
Leave Calendar Service
Aggregates leave data and holidays for calendar views
"""

from typing import List, Optional
from datetime import datetime, date, timedelta
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
import logging

logger = logging.getLogger(__name__)

class LeaveCalendarService:
    """Service for generating calendar views with leaves and holidays"""
    
    # Color coding for leave types
    LEAVE_COLORS = {
        "vacation": "#3b82f6",  # Blue
        "sick": "#ef4444",      # Red
        "personal": "#8b5cf6",  # Purple
        "emergency": "#f59e0b"  # Orange
    }
    
    HOLIDAY_COLORS = {
        "public": "#10b981",    # Green
        "optional": "#f59e0b"   # Orange
    }
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.leave_requests = db.leave_requests
        self.holidays = db.public_holidays
        self.users = db.users
        self.teams = db.teams
    
    async def get_calendar_events(
        self,
        start_date: date,
        end_date: date,
        user_id: str,
        user_role: str
    ) -> List[dict]:
        """Get all calendar events (leaves + holidays) for date range"""
        try:
            events = []
            
            # Get approved leaves based on role
            leaves = await self._get_leaves_for_role(
                start_date, end_date, user_id, user_role
            )
            events.extend(leaves)
            
            # Get public holidays
            holidays = await self._get_holidays(start_date, end_date)
            events.extend(holidays)
            
            logger.info(f"Retrieved {len(events)} calendar events for user {user_id}")
            return events
            
        except Exception as e:
            logger.error(f"Failed to get calendar events: {str(e)}")
            raise
    
    async def _get_leaves_for_role(
        self,
        start_date: date,
        end_date: date,
        user_id: str,
        user_role: str
    ) -> List[dict]:
        """
        Get leaves based on user's role and permissions
        OPTIMIZED: Uses batch queries to avoid N+1 problem
        """
        try:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            end_datetime = datetime.combine(end_date, datetime.max.time())
            
            query = {
                "status": "approved",
                "$or": [
                    {
                        "start_date": {"$lte": end_datetime},
                        "end_date": {"$gte": start_datetime}
                    }
                ]
            }
            
            # Role-based filtering
            if user_role == "super_admin":
                pass
            elif user_role == "team_lead":
                team_members = await self._get_team_members(user_id)
                query["employee_id"] = {"$in": team_members}
            elif user_role == "employee":
                user = await self.users.find_one({"_id": ObjectId(user_id)})
                if user and user.get("team_id"):
                    team = await self.teams.find_one({"_id": ObjectId(user["team_id"])})
                    if team:
                        query["employee_id"] = {"$in": team.get("members", [])}
                    else:
                        query["employee_id"] = user_id
                else:
                    query["employee_id"] = user_id
            
            # Fetch all leaves
            leaves_cursor = self.leave_requests.find(query).sort("start_date", 1)
            leaves_list = await leaves_cursor.to_list(length=None)
            
            # === OPTIMIZED: BATCH FETCH EMPLOYEES ===
            employee_ids = set()
            for leave in leaves_list:
                employee_ids.add(leave["employee_id"])
            
            employees_dict = {}
            if employee_ids:
                try:
                    valid_employee_ids = [ObjectId(eid) for eid in employee_ids if eid]
                except:
                    valid_employee_ids = list(employee_ids)
                
                employees_cursor = self.users.find({"_id": {"$in": valid_employee_ids}})
                employees_list = await employees_cursor.to_list(length=None)
                employees_dict = {str(emp["_id"]): emp for emp in employees_list}
            
            # Map employee data to leaves
            events = []
            for leave in leaves_list:
                employee = employees_dict.get(leave["employee_id"], {})
                
                event = {
                    "id": str(leave["_id"]),
                    "type": "leave",
                    "leave_type": leave["leave_type"],
                    "user_id": leave["employee_id"],
                    "user_name": employee.get("full_name", "Unknown"),
                    "user_email": employee.get("email", ""),
                    "start_date": leave["start_date"].date() if isinstance(leave["start_date"], datetime) else leave["start_date"],
                    "end_date": leave["end_date"].date() if isinstance(leave["end_date"], datetime) else leave["end_date"],
                    "total_days": leave["total_days"],
                    "reason": leave.get("reason", ""),
                    "color": self.LEAVE_COLORS.get(leave["leave_type"], "#6b7280")
                }
                events.append(event)
            
            return events
            
        except Exception as e:
            logger.error(f"Failed to get leaves: {str(e)}")
            return []
    
    async def _get_holidays(self, start_date: date, end_date: date) -> List[dict]:
        """Get public holidays in date range"""
        try:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            end_datetime = datetime.combine(end_date, datetime.max.time())
            
            holidays_cursor = self.holidays.find({
                "date": {"$gte": start_datetime, "$lte": end_datetime},
                "is_active": True
            }).sort("date", 1)
            
            holidays_list = await holidays_cursor.to_list(length=None)
            
            events = []
            for holiday in holidays_list:
                holiday_date = holiday["date"]
                if isinstance(holiday_date, datetime):
                    holiday_date = holiday_date.date()
                
                color = self.HOLIDAY_COLORS["optional"] if holiday.get("is_optional", False) else self.HOLIDAY_COLORS["public"]
                
                event = {
                    "id": str(holiday["_id"]),
                    "type": "holiday",
                    "name": holiday["name"],
                    "date": holiday_date,
                    "is_optional": holiday.get("is_optional", False),
                    "description": holiday.get("description", ""),
                    "country": holiday.get("country", ""),
                    "color": color
                }
                events.append(event)
            
            return events
            
        except Exception as e:
            logger.error(f"Failed to get holidays: {str(e)}")
            return []
    
    async def _get_team_members(self, team_lead_id: str) -> List[str]:
        """Get all team members for a team lead"""
        try:
            teams_cursor = self.teams.find({
                "team_lead_id": team_lead_id,
                "is_active": True
            })
            teams_list = await teams_cursor.to_list(length=None)
            
            members = []
            for team in teams_list:
                members.extend(team.get("members", []))
            
            members.append(team_lead_id)
            
            return list(set(members))
            
        except Exception as e:
            logger.error(f"Failed to get team members: {str(e)}")
            return [team_lead_id]
        
    async def get_total_team_members(self, user_id: str, user_role: str) -> int:
        """
        Get total team member count based on user role.
        
        Args:
            user_id: Current user ID
            user_role: Current user role
            
        Returns:
            Total number of team members
        """
        try:
            if user_role == "super_admin":
                # CEO sees all employees
                total_members = await self.db.users.count_documents({
                    "role": {"$in": ["employee", "team_lead"]},
                    "is_active": True
                })
                return total_members
            else:
                # Team Lead sees their team
                teams_cursor = self.db.teams.find({
                    "team_lead_id": user_id,
                    "is_active": True
                })
                teams_list = await teams_cursor.to_list(length=None)
                
                all_members = set()
                for team in teams_list:
                    all_members.update(team.get("members", []))
                
                return len(all_members) + 1  # +1 for team lead
        except Exception as e:
            logger.error(f"Error getting total team members: {e}")
            return 0


    async def build_leave_query(
        self, 
        start_datetime: datetime, 
        end_datetime: datetime, 
        user_id: str, 
        user_role: str
    ) -> dict:
        """
        Build MongoDB query for leave requests based on user role.
        
        Args:
            start_datetime: Start datetime
            end_datetime: End datetime
            user_id: Current user ID
            user_role: Current user role
            
        Returns:
            MongoDB query dict
        """
        base_query = {
            "status": "approved",
            "start_date": {"$gte": start_datetime},
            "end_date": {"$lte": end_datetime}
        }
        
        try:
            if user_role == "team_lead":
                # Get team members
                teams_cursor = self.db.teams.find({
                    "team_lead_id": user_id,
                    "is_active": True
                })
                teams_list = await teams_cursor.to_list(length=None)
                
                all_members = set()
                for team in teams_list:
                    all_members.update(team.get("members", []))
                
                base_query["employee_id"] = {"$in": list(all_members)}
            
            elif user_role == "employee":
                # Get user's team
                user = await self.db.users.find_one({"_id": ObjectId(user_id)})
                if user and user.get("team_id"):
                    team = await self.db.teams.find_one({"_id": ObjectId(user["team_id"])})
                    if team:
                        base_query["employee_id"] = {"$in": team.get("members", [])}
                    else:
                        base_query["employee_id"] = user_id
                else:
                    base_query["employee_id"] = user_id
            
            return base_query
        except Exception as e:
            logger.error(f"Error building leave query: {e}")
            return base_query