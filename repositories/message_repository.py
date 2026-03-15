"""
Message Repository
Handles all message-related database operations.
Extends BaseRepository with message-specific queries.
"""

from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
from datetime import datetime
import logging

from .base_repository import BaseRepository, DatabaseError
from bson import ObjectId

logger = logging.getLogger(__name__)


class MessageRepository(BaseRepository):
    """
    Repository for message operations.
    Provides optimized queries for messaging features.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """Initialize message repository."""
        super().__init__(db, "messages")
        logger.info("MessageRepository initialized")
    
    # ==================== MESSAGE RETRIEVAL ====================
    
    async def get_conversation_messages(
        self,
        user1_id: str,
        user2_id: str,
        limit: int = 50,
        skip: int = 0,
        include_deleted: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Get messages between two users (conversation).
        
        Args:
            user1_id: First user ID
            user2_id: Second user ID
            limit: Maximum messages to return
            skip: Number of messages to skip (pagination)
            include_deleted: Include soft-deleted messages
            
        Returns:
            List of message documents
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            # ============= UPDATED QUERY =============
            filter_query = {
                "$and": [
                    {
                        "$or": [
                            {"from_user": user1_id, "to_user": user2_id},
                            {"from_user": user2_id, "to_user": user1_id}
                        ]
                    },
                    {
                        "$or": [
                            {"parent_message_id": None},
                            {"parent_message_id": {"$exists": False}}
                        ]
                    }
                ]
            }
            
            if not include_deleted:
                filter_query["$and"].append({
                    "$or": [
                        {"is_deleted": False},
                        {"is_deleted": {"$exists": False}}
                    ]
                })
            # =========================================
            
            messages = await self.find_many(
                filter_query=filter_query,
                sort=[("created_at", -1)],
                limit=limit,
                skip=skip
            )
            
            logger.debug(f"Retrieved {len(messages)} conversation messages between {user1_id} and {user2_id}")
            return messages
            
        except Exception as e:
            logger.error(f"Error retrieving conversation messages: {str(e)}")
            raise DatabaseError(f"Failed to get conversation messages: {str(e)}")
    
    async def get_user_inbox(
        self,
        user_id: str,
        unread_only: bool = False,
        limit: int = 50,
        skip: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get messages received by user.
        
        Args:
            user_id: User ID
            unread_only: Only return unread messages
            limit: Maximum messages
            skip: Pagination offset
            
        Returns:
            List of received messages
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            filter_query = {
                "to_user": user_id,
                "is_deleted": False,
                "parent_message_id": None  # Root messages only
            }
            
            if unread_only:
                filter_query["is_read"] = False
            
            messages = await self.find_many(
                filter_query=filter_query,
                sort=[("created_at", -1)],
                limit=limit,
                skip=skip
            )
            
            logger.debug(f"Retrieved {len(messages)} inbox messages for user {user_id}")
            return messages
            
        except Exception as e:
            logger.error(f"Error retrieving inbox: {str(e)}")
            raise DatabaseError(f"Failed to get inbox: {str(e)}")
    
    async def get_user_sent_messages(
        self,
        user_id: str,
        limit: int = 50,
        skip: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get messages sent by user.
        
        Args:
            user_id: User ID
            limit: Maximum messages
            skip: Pagination offset
            
        Returns:
            List of sent messages
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            filter_query = {
                "from_user": user_id,
                "is_deleted": False,
                "parent_message_id": None  # Root messages only
            }
            
            messages = await self.find_many(
                filter_query=filter_query,
                sort=[("created_at", -1)],
                limit=limit,
                skip=skip
            )
            
            logger.debug(f"Retrieved {len(messages)} sent messages for user {user_id}")
            return messages
            
        except Exception as e:
            logger.error(f"Error retrieving sent messages: {str(e)}")
            raise DatabaseError(f"Failed to get sent messages: {str(e)}")
    
    async def get_thread_messages(
        self,
        thread_root_id: str,
        include_root: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get all messages in a thread.
        
        Args:
            thread_root_id: Root message ID
            include_root: Include the root message in results
            
        Returns:
            List of messages in thread (chronological order)
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            messages = []
            
            # Get root message
            if include_root:
                root = await self.find_by_id(thread_root_id)
                if root and not root.get("is_deleted", False):
                    messages.append(root)
            
            # Get all replies
            replies = await self.find_many(
                filter_query={
                    "$or": [
                        {"thread_root_id": thread_root_id},
                        {"parent_message_id": thread_root_id}
                    ],
                    "is_deleted": False
                },
                sort=[("created_at", 1)]  # Oldest first for threads
            )
            
            messages.extend(replies)
            
            logger.debug(f"Retrieved {len(messages)} messages in thread {thread_root_id}")
            return messages
            
        except Exception as e:
            logger.error(f"Error retrieving thread messages: {str(e)}")
            raise DatabaseError(f"Failed to get thread messages: {str(e)}")
    
    async def get_context_messages(
        self,
        context_type: str,
        context_id: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get messages linked to a specific context (task/project/leave/checkpoint).
        
        Args:
            context_type: Type of context ('task', 'project', 'leave_request', 'checkpoint')
            context_id: Context entity ID
            limit: Maximum messages
            
        Returns:
            List of messages linked to context
            
        Raises:
            DatabaseError: If query fails or invalid context type
        """
        try:
            valid_contexts = ["task_id", "project_id", "leave_request_id", "checkpoint_id"]
            context_field = f"{context_type}_id" if not context_type.endswith("_id") else context_type
            
            if context_field not in valid_contexts:
                raise DatabaseError(f"Invalid context type: {context_type}")
            
            filter_query = {
                context_field: context_id,
                "is_deleted": False
            }
            
            messages = await self.find_many(
                filter_query=filter_query,
                sort=[("created_at", -1)],
                limit=limit
            )
            
            logger.debug(f"Retrieved {len(messages)} messages for {context_type}={context_id}")
            return messages
            
        except DatabaseError:
            raise
        except Exception as e:
            logger.error(f"Error retrieving context messages: {str(e)}")
            raise DatabaseError(f"Failed to get context messages: {str(e)}")
    
    # ==================== MESSAGE STATUS ====================
    
    async def mark_as_read(self, message_id: str, user_id: str) -> bool:
        """
        Mark message as read (only recipient can mark).
        
        Args:
            message_id: Message ID
            user_id: User ID (must be recipient)
            
        Returns:
            True if marked, False if not authorized or already read
            
        Raises:
            DatabaseError: If operation fails
        """
        try:
            from utils.timezone import now_ist
            
            result = await self.collection.update_one(
                {
                    "_id": self._validate_object_id(message_id),
                    "to_user": user_id,
                    "is_read": False  # Only update if unread
                },
                {
                    "$set": {
                        "is_read": True,
                        "read_at": now_ist()
                    }
                }
            )
            
            if result.modified_count > 0:
                logger.info(f"Message {message_id} marked as read by {user_id}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error marking message as read: {str(e)}")
            raise DatabaseError(f"Failed to mark message as read: {str(e)}")
    
    async def mark_conversation_as_read(self, user_id: str, other_user_id: str) -> int:
        """
        Mark all unread messages from another user as read.
        
        Args:
            user_id: Current user ID (recipient)
            other_user_id: Sender user ID
            
        Returns:
            Number of messages marked as read
            
        Raises:
            DatabaseError: If operation fails
        """
        try:
            from utils.timezone import now_ist
            
            result = await self.collection.update_many(
                {
                    "from_user": other_user_id,
                    "to_user": user_id,
                    "is_read": False,
                    "is_deleted": False
                },
                {
                    "$set": {
                        "is_read": True,
                        "read_at": now_ist()
                    }
                }
            )
            
            count = result.modified_count
            if count > 0:
                logger.info(f"Marked {count} messages as read for user {user_id} from {other_user_id}")
            
            return count
            
        except Exception as e:
            logger.error(f"Error marking conversation as read: {str(e)}")
            raise DatabaseError(f"Failed to mark conversation as read: {str(e)}")
    
    # ==================== STATISTICS ====================
    
    async def get_unread_count(self, user_id: str) -> int:
        """
        Get count of unread messages for user.
        
        Args:
            user_id: User ID
            
        Returns:
            Number of unread messages
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            count = await self.count_documents({
                "to_user": user_id,
                "is_read": False,
                "is_deleted": False
            })
            
            return count
            
        except Exception as e:
            logger.error(f"Error getting unread count: {str(e)}")
            raise DatabaseError(f"Failed to get unread count: {str(e)}")
    
    async def get_conversation_partners(self, user_id: str) -> List[str]:
        """
        Get list of user IDs that current user has exchanged messages with.
        
        Args:
            user_id: Current user ID
            
        Returns:
            List of unique user IDs
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            # ============= UPDATE THESE QUERIES =============
            # Users current user sent messages to
            sent_to = await self.distinct("to_user", {
                "from_user": user_id,
                "$or": [
                    {"is_deleted": False},
                    {"is_deleted": {"$exists": False}}  # Handle old messages
                ]
            })
            
            # Users who sent messages to current user
            received_from = await self.distinct("from_user", {
                "to_user": user_id,
                "$or": [
                    {"is_deleted": False},
                    {"is_deleted": {"$exists": False}}  # Handle old messages
                ]
            })
            # ================================================
            
            # Combine and deduplicate
            partners = list(set(sent_to + received_from))
            
            logger.debug(f"User {user_id} has {len(partners)} conversation partners")
            return partners
            
        except Exception as e:
            logger.error(f"Error getting conversation partners: {str(e)}")
            raise DatabaseError(f"Failed to get conversation partners: {str(e)}")
    
    async def get_last_message_with_user(
        self,
        user1_id: str,
        user2_id: str
    ) -> Optional[dict]:
        """
        Get the latest message in a conversation between two users.
        
        Args:
            user1_id: First user ID
            user2_id: Second user ID
            
        Returns:
            Latest message document or None if no conversation exists
            
        Raises:
            DatabaseError: If query fails
            
        Performance:
            Uses single query with sort and limit instead of two queries.
            Optimized to reduce database round trips.
        """
        try:
            messages = await self.find_many(
                filter_query={
                    "$or": [
                        {"from_user": user1_id, "to_user": user2_id},
                        {"from_user": user2_id, "to_user": user1_id}
                    ],
                    "is_deleted": False
                },
                sort=[("created_at", -1)],  # Sort by newest first
                limit=1  # Only need the latest one
            )
            
            result = messages[0] if messages else None
            
            if result:
                logger.debug(f"Found latest message in conversation: {user1_id} <-> {user2_id}")
            else:
                logger.debug(f"No messages found in conversation: {user1_id} <-> {user2_id}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error getting latest conversation message: {str(e)}")
            raise DatabaseError(f"Failed to get latest message: {str(e)}")
    
    
    async def get_reply_count(self, message_id: str) -> int:
        """
        Get number of replies to a message.
        
        Args:
            message_id: Root message ID
            
        Returns:
            Number of replies
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            count = await self.count_documents({
                "$or": [
                    {"thread_root_id": message_id},
                    {"parent_message_id": message_id}
                ],
                "is_deleted": False
            })
            
            return count
            
        except Exception as e:
            logger.error(f"Error getting reply count: {str(e)}")
            raise DatabaseError(f"Failed to get reply count: {str(e)}")
    
    # ==================== MISSED MESSAGES ====================
    
    async def get_missed_messages(
        self,
        user_id: str,
        since: datetime
    ) -> List[Dict[str, Any]]:
        """
        Get messages sent to user since a specific time (for reconnection).
        
        Args:
            user_id: User ID
            since: Get messages created after this time
            
        Returns:
            List of missed messages
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            messages = await self.find_many(
                filter_query={
                    "to_user": user_id,
                    "created_at": {"$gt": since},
                    "is_deleted": False
                },
                sort=[("created_at", 1)]  # Oldest first
            )
            
            logger.info(f"Retrieved {len(messages)} missed messages for user {user_id}")
            return messages
            
        except Exception as e:
            logger.error(f"Error retrieving missed messages: {str(e)}")
            raise DatabaseError(f"Failed to get missed messages: {str(e)}")