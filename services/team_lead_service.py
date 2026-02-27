# Backend/services/team_lead_service.py

"""
Team Lead Service
Handles team lead-specific business logic including team capacity calculations
"""

from datetime import date, datetime
from typing import Tuple, Optional, List
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)


class TeamLeadService:
    """Service for team lead operations and team capacity management"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
    
    async def get_team_member_count(self, team_id: str) -> int:
        """
        Count active team members in a team
        
        Args:
            team_id: Team ID
            
        Returns:
            Number of active team members
        """
        try:
            team = await self.db.teams.find_one({"_id": ObjectId(team_id)})
            if not team:
                logger.warning(f"[TEAM_LEAD_SERVICE] Team {team_id} not found")
                return 0
            
            member_count = len(team.get("members", []))
            logger.debug(f"[TEAM_LEAD_SERVICE] Team {team_id} has {member_count} members")
            return member_count
            
        except Exception as e:
            logger.error(f"[TEAM_LEAD_SERVICE] Error counting team members: {str(e)}")
            return 0
    
    async def get_concurrent_leaves(
        self,
        team_id: str,
        start_date: date,
        end_date: date,
        exclude_request_id: str
    ) -> int:
        """
        Count how many team members will be on leave during specified period
        
        Args:
            team_id: Team ID
            start_date: Leave start date
            end_date: Leave end date
            exclude_request_id: Request ID to exclude from count (current request)
            
        Returns:
            Number of concurrent approved leaves
        """
        try:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            end_datetime = datetime.combine(end_date, datetime.max.time())
            
            # Get team members
            team = await self.db.teams.find_one({"_id": ObjectId(team_id)})
            if not team:
                logger.warning(f"[TEAM_LEAD_SERVICE] Team {team_id} not found")
                return 0
            
            team_member_ids = team.get("members", [])
            
            # Find all approved leaves that overlap with this date range
            count = await self.db.leave_requests.count_documents({
                "_id": {"$ne": ObjectId(exclude_request_id)},
                "employee_id": {"$in": team_member_ids},
                "status": "approved",
                "$or": [
                    {
                        "start_date": {"$lte": end_datetime},
                        "end_date": {"$gte": start_datetime}
                    }
                ]
            })
            
            logger.info(f"[TEAM_LEAD_SERVICE] Found {count} concurrent leaves for team {team_id}")
            return count
            
        except Exception as e:
            logger.error(f"[TEAM_LEAD_SERVICE] Error counting concurrent leaves: {str(e)}")
            return 0
    
    async def calculate_team_capacity_impact(
        self,
        team_id: str,
        start_date: date,
        end_date: date,
        exclude_request_id: str
    ) -> str:
        """
        Calculate impact on team capacity for a leave period
        
        Args:
            team_id: Team ID
            start_date: Leave start date
            end_date: Leave end date
            exclude_request_id: Request ID to exclude (current request)
            
        Returns:
            Impact description string (HIGH/MEDIUM/LOW IMPACT)
        """
        try:
            total_members = await self.get_team_member_count(team_id)
            concurrent_leaves = await self.get_concurrent_leaves(
                team_id, 
                start_date, 
                end_date, 
                exclude_request_id
            )
            
            if total_members == 0:
                return "Unknown - Team has no members"
            
            # Including this new leave
            total_on_leave = concurrent_leaves + 1
            percentage_impact = (total_on_leave / total_members) * 100
            
            if percentage_impact >= 50:
                impact_msg = f"HIGH IMPACT: {total_on_leave}/{total_members} members on leave ({percentage_impact:.0f}%)"
            elif percentage_impact >= 25:
                impact_msg = f"MEDIUM IMPACT: {total_on_leave}/{total_members} members on leave ({percentage_impact:.0f}%)"
            else:
                impact_msg = f"LOW IMPACT: {total_on_leave}/{total_members} members on leave ({percentage_impact:.0f}%)"
            
            logger.info(f"[TEAM_LEAD_SERVICE] Team capacity impact: {impact_msg}")
            return impact_msg
            
        except Exception as e:
            logger.error(f"[TEAM_LEAD_SERVICE] Error calculating capacity impact: {str(e)}")
            return "Unknown - Unable to calculate impact"
    
    async def get_ceo_user(self) -> Optional[dict]:
        """
        Get active CEO user
        
        Returns:
            CEO user document or None
        """
        try:
            ceo = await self.db.users.find_one({
                "role": "super_admin",
                "is_active": True
            })
            
            if not ceo:
                logger.error("[TEAM_LEAD_SERVICE] No active CEO found in system")
            
            return ceo
            
        except Exception as e:
            logger.error(f"[TEAM_LEAD_SERVICE] Error getting CEO user: {str(e)}")
            return None
    
    async def get_team_members_list(self, team_lead_id: str) -> List[str]:
        """
        Get list of team member IDs managed by team lead
        
        Args:
            team_lead_id: Team lead user ID
            
        Returns:
            List of team member user IDs
        """
        try:
            teams = await self.db.teams.find({
                "team_lead_id": team_lead_id,
                "is_active": True
            }).to_list(length=None)
            
            all_members = []
            for team in teams:
                all_members.extend(team.get("members", []))
            
            # Remove duplicates
            unique_members = list(set(all_members))
            
            logger.info(f"[TEAM_LEAD_SERVICE] Found {len(unique_members)} team members for TL {team_lead_id}")
            return unique_members
            
        except Exception as e:
            logger.error(f"[TEAM_LEAD_SERVICE] Error getting team members: {str(e)}")
            return []
    
    async def verify_team_lead_access(
        self,
        team_lead_id: str,
        employee_id: str
    ) -> bool:
        """
        Verify if team lead has access to employee's data
        
        Args:
            team_lead_id: Team lead user ID
            employee_id: Employee user ID
            
        Returns:
            True if team lead manages this employee
        """
        try:
            team_members = await self.get_team_members_list(team_lead_id)
            has_access = employee_id in team_members
            
            if not has_access:
                logger.warning(f"[TEAM_LEAD_SERVICE] TL {team_lead_id} does not manage employee {employee_id}")
            
            return has_access
            
        except Exception as e:
            logger.error(f"[TEAM_LEAD_SERVICE] Error verifying access: {str(e)}")
            return False