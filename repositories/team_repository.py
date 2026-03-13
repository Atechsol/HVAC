# Backend/repositories/team_repository.py

"""
Team Repository
Handles team-related database operations.
Extends BaseRepository with team-specific queries.
"""

from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
import logging

from .base_repository import BaseRepository, DatabaseError

logger = logging.getLogger(__name__)


class TeamRepository(BaseRepository):
    """
    Repository for team operations.
    Handles team lookups and validations.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """Initialize team repository."""
        super().__init__(db, "teams")
        logger.info("TeamRepository initialized")
    
    # ==================== TEAM RETRIEVAL ====================
    
    async def get_team_by_id(self, team_id: str) -> Optional[Dict[str, Any]]:
        """
        Get team by ID.
        
        Args:
            team_id: Team ID
            
        Returns:
            Team document or None
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            team = await self.find_by_id(team_id)
            
            if team and team.get("is_active", True):
                return team
            
            return None
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error retrieving team: {str(e)}")
            raise DatabaseError(f"Failed to get team: {str(e)}")
    
    async def get_teams_by_ids(self, team_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Get multiple teams by IDs (batch operation).
        Returns as dictionary for easy lookup.
        
        Args:
            team_ids: List of team IDs
            
        Returns:
            Dictionary mapping team_id -> team_document
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            # Convert to ObjectIds
            object_ids = []
            for tid in team_ids:
                try:
                    object_ids.append(ObjectId(tid))
                except:
                    logger.warning(f"[TEAM_REPO] Invalid team ID skipped: {tid}")
            
            if not object_ids:
                return {}
            
            teams = await self.find_many(
                filter_query={
                    "_id": {"$in": object_ids},
                    "is_active": True
                }
            )
            
            # Convert to dictionary for easy lookup
            team_dict = {str(team["_id"]): team for team in teams}
            
            logger.debug(f"[TEAM_REPO] Retrieved {len(team_dict)} teams from {len(team_ids)} requested")
            return team_dict
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error retrieving teams by IDs: {str(e)}")
            raise DatabaseError(f"Failed to get teams: {str(e)}")
    
    async def get_team_name(self, team_id: str) -> Optional[str]:
        """
        Get team's name.
        
        Args:
            team_id: Team ID
            
        Returns:
            Team name or None
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            team = await self.get_team_by_id(team_id)
            return team.get("team_name") if team else None
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error retrieving team name: {str(e)}")
            raise DatabaseError(f"Failed to get team name: {str(e)}")
    
    async def verify_team_exists(self, team_id: str) -> bool:
        """
        Check if team exists and is active.
        
        Args:
            team_id: Team ID
            
        Returns:
            True if exists and active, False otherwise
        """
        try:
            exists = await self.exists({
                "_id": self._validate_object_id(team_id),
                "is_active": True
            })
            
            return exists
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error verifying team existence: {str(e)}")
            return False
    
    # ==================== TEAM MEMBERS ====================
    
    async def get_team_members(self, team_id: str) -> List[str]:
        """
        Get list of member IDs in a team.
        
        Args:
            team_id: Team ID
            
        Returns:
            List of member user IDs
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            team = await self.get_team_by_id(team_id)
            if not team:
                return []
            
            members = team.get("members", [])
            logger.debug(f"[TEAM_REPO] Team {team_id} has {len(members)} members")
            return members
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error getting team members: {str(e)}")
            raise DatabaseError(f"Failed to get team members: {str(e)}")
    
    async def get_team_member_count(self, team_id: str) -> int:
        """
        Count members in a team.
        
        Args:
            team_id: Team ID
            
        Returns:
            Number of team members
        """
        try:
            members = await self.get_team_members(team_id)
            return len(members)
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error counting team members: {str(e)}")
            return 0
    
    # ==================== TEAM LEAD OPERATIONS ====================
    
    async def get_teams_by_lead(self, team_lead_id: str) -> List[Dict[str, Any]]:
        """
        Get all teams managed by a team lead.
        
        Args:
            team_lead_id: Team lead user ID
            
        Returns:
            List of team documents
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            teams = await self.find_many(
                filter_query={
                    "team_lead_id": team_lead_id,
                    "is_active": True
                },
                sort=[("team_name", 1)]
            )
            
            logger.debug(f"[TEAM_REPO] Found {len(teams)} teams for lead {team_lead_id}")
            return teams
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error getting teams by lead: {str(e)}")
            raise DatabaseError(f"Failed to get teams by lead: {str(e)}")
    
    async def verify_team_lead_assignment(
        self,
        team_lead_id: str,
        team_id: str
    ) -> bool:
        """
        Verify that a user is the team lead of a specific team.
        
        Args:
            team_lead_id: Team lead user ID
            team_id: Team ID
            
        Returns:
            True if team lead manages this team, False otherwise
        """
        try:
            team = await self.get_team_by_id(team_id)
            if not team:
                logger.warning(f"[TEAM_REPO] Team {team_id} not found")
                return False
            
            is_lead = team.get("team_lead_id") == team_lead_id
            
            if not is_lead:
                logger.warning(f"[TEAM_REPO] User {team_lead_id} is not lead of team {team_id}")
            
            return is_lead
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error verifying team lead: {str(e)}")
            return False
    
    async def get_team_lead_id(self, team_id: str) -> Optional[str]:
        """
        Get team lead ID for a team.
        
        Args:
            team_id: Team ID
            
        Returns:
            Team lead user ID or None
        """
        try:
            team = await self.get_team_by_id(team_id)
            if not team:
                return None
            
            return team.get("team_lead_id")
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error getting team lead ID: {str(e)}")
            return None
    
    # ==================== TEAM QUERIES ====================
    
    async def get_all_active_teams(self) -> List[Dict[str, Any]]:
        """
        Get all active teams.
        
        Returns:
            List of active team documents
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            teams = await self.find_many(
                filter_query={"is_active": True},
                sort=[("team_name", 1)]
            )
            
            logger.debug(f"[TEAM_REPO] Retrieved {len(teams)} active teams")
            return teams
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error getting all teams: {str(e)}")
            raise DatabaseError(f"Failed to get all teams: {str(e)}")
    
    async def search_teams(
        self,
        search_term: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search teams by name or description.
        
        Args:
            search_term: Search query
            limit: Maximum results
            
        Returns:
            List of matching teams
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            teams = await self.find_many(
                filter_query={
                    "$or": [
                        {"team_name": {"$regex": search_term, "$options": "i"}},
                        {"description": {"$regex": search_term, "$options": "i"}}
                    ],
                    "is_active": True
                },
                sort=[("team_name", 1)],
                limit=limit
            )
            
            logger.debug(f"[TEAM_REPO] Found {len(teams)} teams matching '{search_term}'")
            return teams
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error searching teams: {str(e)}")
            raise DatabaseError(f"Failed to search teams: {str(e)}")
    
    # ==================== TEAM VALIDATION ====================
    
    async def is_member_of_team(
        self,
        user_id: str,
        team_id: str
    ) -> bool:
        """
        Check if a user is a member of a team.
        
        Args:
            user_id: User ID
            team_id: Team ID
            
        Returns:
            True if user is member, False otherwise
        """
        try:
            members = await self.get_team_members(team_id)
            return user_id in members
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error checking team membership: {str(e)}")
            return False
    
    async def get_teams_for_member(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get all teams that a user is a member of.
        
        Args:
            user_id: User ID
            
        Returns:
            List of team documents
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            teams = await self.find_many(
                filter_query={
                    "members": user_id,
                    "is_active": True
                },
                sort=[("team_name", 1)]
            )
            
            logger.debug(f"[TEAM_REPO] User {user_id} is member of {len(teams)} teams")
            return teams
            
        except Exception as e:
            logger.error(f"[TEAM_REPO] Error getting teams for member: {str(e)}")
            raise DatabaseError(f"Failed to get teams for member: {str(e)}")