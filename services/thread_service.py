"""
Thread Service
Manages message threads and replies.
Handles thread creation, retrieval, and thread-specific operations.
"""

from typing import List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
import logging

from repositories.message_repository import MessageRepository
from repositories.user_repository import UserRepository
from repositories.base_repository import DatabaseError
from schemas.message import MessageThreadResponse, MessageResponse

logger = logging.getLogger(__name__)


class ThreadServiceError(Exception):
    """Custom exception for thread service operations."""
    pass


class ThreadService:
    """
    Service layer for message thread management.
    Handles thread retrieval and thread-specific operations.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Initialize thread service with repositories.
        
        Args:
            db: MongoDB database instance
        """
        self.message_repo = MessageRepository(db)
        self.user_repo = UserRepository(db)
        self.db = db
        logger.info("ThreadService initialized")
    
    # ==================== THREAD RETRIEVAL ====================
    
    async def get_thread(
        self,
        thread_root_id: str,
        user_id: str
    ) -> MessageThreadResponse:
        """
        Get complete message thread (root + all replies).
        
        Args:
            thread_root_id: Root message ID
            user_id: Requesting user ID (for access validation)
            
        Returns:
            MessageThreadResponse with root and replies
            
        Raises:
            ThreadServiceError: If retrieval fails or access denied
        """
        try:
            # Get root message
            root_message = await self.message_repo.find_by_id(thread_root_id)
            
            if not root_message:
                raise ThreadServiceError("Thread root message not found")
            
            if root_message.get("is_deleted"):
                raise ThreadServiceError("Thread root message has been deleted")
            
            # Verify user has access (either sender or recipient)
            if (root_message["from_user"] != user_id and 
                root_message["to_user"] != user_id):
                raise ThreadServiceError("Not authorized to view this thread")
            
            # Get all thread messages (root + replies)
            thread_messages = await self.message_repo.get_thread_messages(
                thread_root_id=thread_root_id,
                include_root=True
            )
            
            # Enrich messages
            enriched_messages = await self._enrich_messages_batch(thread_messages)
            
            # Separate root from replies
            root = enriched_messages[0] if enriched_messages else None
            replies = enriched_messages[1:] if len(enriched_messages) > 1 else []
            
            if not root:
                raise ThreadServiceError("Failed to build thread response")
            
            logger.debug(f"Retrieved thread {thread_root_id} with {len(replies)} replies")
            
            return MessageThreadResponse(
                root_message=root,
                replies=replies,
                total_replies=len(replies)
            )
            
        except ThreadServiceError:
            raise
        except DatabaseError as e:
            logger.error(f"Database error retrieving thread: {str(e)}")
            raise ThreadServiceError(f"Failed to retrieve thread: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving thread: {str(e)}")
            raise ThreadServiceError(f"Failed to retrieve thread: {str(e)}")
    
    # ==================== HELPER METHODS ====================
    
    async def _enrich_messages_batch(
        self,
        messages: List[Dict[str, Any]]
    ) -> List[MessageResponse]:
        """
        Enrich multiple messages efficiently (batch user lookup).
        
        Args:
            messages: List of raw message documents
            
        Returns:
            List of enriched MessageResponse objects
        """
        try:
            if not messages:
                return []
            
            # Collect all unique user IDs
            user_ids = set()
            for msg in messages:
                user_ids.add(msg["from_user"])
                user_ids.add(msg["to_user"])
            
            # Batch fetch users
            user_cache = await self.user_repo.get_users_by_ids(list(user_ids))
            
            # Enrich each message
            enriched = []
            for msg in messages:
                from_user = user_cache.get(msg["from_user"])
                to_user = user_cache.get(msg["to_user"])
                
                enriched_msg = MessageResponse(
                    id=msg["_id"],
                    from_user=msg["from_user"],
                    from_user_name=from_user.get("full_name") if from_user else "Unknown",
                    to_user=msg["to_user"],
                    to_user_name=to_user.get("full_name") if to_user else "Unknown",
                    content=msg["content"],
                    task_id=msg.get("task_id"),
                    project_id=msg.get("project_id"),
                    leave_request_id=msg.get("leave_request_id"),
                    checkpoint_id=msg.get("checkpoint_id"),
                    parent_message_id=msg.get("parent_message_id"),
                    thread_root_id=msg.get("thread_root_id"),
                    reply_count=0,  # Replies don't have reply counts
                    is_read=msg["is_read"],
                    read_at=msg.get("read_at"),
                    created_at=msg["created_at"],
                    updated_at=msg.get("updated_at")
                )
                enriched.append(enriched_msg)
            
            return enriched
            
        except Exception as e:
            logger.error(f"Error enriching messages batch: {str(e)}")
            raise ThreadServiceError(f"Failed to enrich messages: {str(e)}")
    
    # ==================== THREAD STATISTICS ====================
    
    async def get_thread_participants(self, thread_root_id: str) -> List[Dict[str, Any]]:
        """
        Get all unique participants in a thread.
        
        Args:
            thread_root_id: Root message ID
            
        Returns:
            List of participant user details
            
        Raises:
            ThreadServiceError: If retrieval fails
        """
        try:
            # Get all messages in thread
            thread_messages = await self.message_repo.get_thread_messages(
                thread_root_id=thread_root_id,
                include_root=True
            )
            
            # Collect unique user IDs
            user_ids = set()
            for msg in thread_messages:
                user_ids.add(msg["from_user"])
                user_ids.add(msg["to_user"])
            
            # Get user details
            users = await self.user_repo.get_users_by_ids(list(user_ids))
            
            participants = []
            for user_id, user in users.items():
                participants.append({
                    "user_id": user_id,
                    "name": user.get("full_name"),
                    "email": user.get("email"),
                    "role": user.get("role")
                })
            
            logger.debug(f"Thread {thread_root_id} has {len(participants)} participants")
            
            return participants
            
        except DatabaseError as e:
            logger.error(f"Database error getting thread participants: {str(e)}")
            raise ThreadServiceError(f"Failed to get thread participants: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error getting thread participants: {str(e)}")
            raise ThreadServiceError(f"Failed to get thread participants: {str(e)}")