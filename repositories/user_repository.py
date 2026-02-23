"""
User Repository
Handles user-related database operations for messaging.
Extends BaseRepository with user-specific queries.
"""

from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
import logging

from .base_repository import BaseRepository, DatabaseError

logger = logging.getLogger(__name__)


class UserRepository(BaseRepository):
    """
    Repository for user operations.
    Focused on lookups needed for messaging.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """Initialize user repository."""
        super().__init__(db, "users")
        logger.info("UserRepository initialized")
    
    # ==================== USER RETRIEVAL ====================
    
    async def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Get user by ID with only necessary fields.
        
        Args:
            user_id: User ID
            
        Returns:
            User document or None
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            user = await self.find_by_id(user_id)
            
            if user and user.get("is_active", True):
                return user
            
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving user: {str(e)}")
            raise DatabaseError(f"Failed to get user: {str(e)}")
    
    async def get_users_by_ids(self, user_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Get multiple users by IDs (batch operation).
        Returns as dictionary for easy lookup.
        
        Args:
            user_ids: List of user IDs
            
        Returns:
            Dictionary mapping user_id -> user_document
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            from bson import ObjectId
            
            # Convert to ObjectIds
            object_ids = []
            for uid in user_ids:
                try:
                    object_ids.append(ObjectId(uid))
                except:
                    logger.warning(f"Invalid user ID skipped: {uid}")
            
            if not object_ids:
                return {}
            
            users = await self.find_many(
                filter_query={
                    "_id": {"$in": object_ids},
                    "is_active": True
                }
            )
            
            # Convert to dictionary for easy lookup
            user_dict = {user["_id"]: user for user in users}
            
            logger.debug(f"Retrieved {len(user_dict)} users from {len(user_ids)} requested")
            return user_dict
            
        except Exception as e:
            logger.error(f"Error retrieving users by IDs: {str(e)}")
            raise DatabaseError(f"Failed to get users: {str(e)}")
    
    async def get_user_name(self, user_id: str) -> Optional[str]:
        """
        Get user's full name.
        
        Args:
            user_id: User ID
            
        Returns:
            User's full name or None
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            user = await self.get_user_by_id(user_id)
            return user.get("full_name") if user else None
            
        except Exception as e:
            logger.error(f"Error retrieving user name: {str(e)}")
            raise DatabaseError(f"Failed to get user name: {str(e)}")
    
    async def verify_user_exists(self, user_id: str) -> bool:
        """
        Check if user exists and is active.
        
        Args:
            user_id: User ID
            
        Returns:
            True if exists and active, False otherwise
        """
        try:
            exists = await self.exists({
                "_id": self._validate_object_id(user_id),
                "is_active": True
            })
            
            return exists
            
        except Exception as e:
            logger.error(f"Error verifying user existence: {str(e)}")
            return False
    
    async def get_users_by_role(self, role: str) -> List[Dict[str, Any]]:
        """
        Get all active users with specific role.
        
        Args:
            role: User role ('employee', 'team_lead', 'ceo')
            
        Returns:
            List of user documents
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            users = await self.find_many(
                filter_query={
                    "role": role,
                    "is_active": True
                },
                sort=[("full_name", 1)]
            )
            
            logger.debug(f"Retrieved {len(users)} users with role {role}")
            return users
            
        except Exception as e:
            logger.error(f"Error retrieving users by role: {str(e)}")
            raise DatabaseError(f"Failed to get users by role: {str(e)}")
    
    async def search_users(self, search_term: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Search users by name or email.
        
        Args:
            search_term: Search query
            limit: Maximum results
            
        Returns:
            List of matching users
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            users = await self.find_many(
                filter_query={
                    "$or": [
                        {"full_name": {"$regex": search_term, "$options": "i"}},
                        {"email": {"$regex": search_term, "$options": "i"}}
                    ],
                    "is_active": True
                },
                sort=[("full_name", 1)],
                limit=limit
            )
            
            logger.debug(f"Found {len(users)} users matching '{search_term}'")
            return users
            
        except Exception as e:
            logger.error(f"Error searching users: {str(e)}")
            raise DatabaseError(f"Failed to search users: {str(e)}")