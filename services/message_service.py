"""
Message Service
Core business logic for messaging operations.
Handles message creation, retrieval, and status management.
"""

from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
from datetime import datetime
import logging

from repositories.message_repository import MessageRepository
from repositories.user_repository import UserRepository
from repositories.base_repository import DatabaseError
from schemas.message import MessageCreate, MessageResponse
from utils.timezone import now_ist

logger = logging.getLogger(__name__)


class MessageServiceError(Exception):
    """Custom exception for message service operations."""
    pass


class MessageService:
    """
    Service layer for message operations.
    Handles business logic and coordinates between repositories.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Initialize message service with repositories.
        
        Args:
            db: MongoDB database instance
        """
        self.message_repo = MessageRepository(db)
        self.user_repo = UserRepository(db)
        self.db = db
        logger.info("MessageService initialized")
    
    # ==================== HELPER METHODS ====================
    
    async def _enrich_message_with_details(
        self,
        message: Dict[str, Any],
        user_cache: Dict[str, Dict[str, Any]] = None
    ) -> MessageResponse:
        """
        Enrich message with user names and context details.
        
        Args:
            message: Raw message document
            user_cache: Optional cache of user documents
            
        Returns:
            Enriched MessageResponse
            
        Raises:
            MessageServiceError: If enrichment fails
        """
        try:
            # Get user details (use cache if provided)
            if user_cache:
                from_user = user_cache.get(message["from_user"])
                to_user = user_cache.get(message["to_user"])
            else:
                from_user = await self.user_repo.get_user_by_id(message["from_user"])
                to_user = await self.user_repo.get_user_by_id(message["to_user"])
            
            # Get context details
            task_title = None
            project_name = None
            
            if message.get("task_id"):
                task = await self.db.tasks.find_one({"_id": self.message_repo._validate_object_id(message["task_id"])})
                task_title = task.get("title") if task else None
            
            if message.get("project_id"):
                project = await self.db.projects.find_one({"_id": self.message_repo._validate_object_id(message["project_id"])})
                project_name = project.get("project_name") if project else None
            
            # Count replies (only for root messages)
            reply_count = 0
            if not message.get("parent_message_id"):
                reply_count = await self.message_repo.get_reply_count(message["_id"])
            
            return MessageResponse(
                id=message["_id"],
                from_user=message["from_user"],
                from_user_name=from_user.get("full_name") if from_user else "Unknown User",
                to_user=message["to_user"],
                to_user_name=to_user.get("full_name") if to_user else "Unknown User",
                content=message["content"],
                task_id=message.get("task_id"),
                task_title=task_title,
                project_id=message.get("project_id"),
                project_name=project_name,
                leave_request_id=message.get("leave_request_id"),
                checkpoint_id=message.get("checkpoint_id"),
                parent_message_id=message.get("parent_message_id"),
                thread_root_id=message.get("thread_root_id"),
                reply_count=reply_count,
                is_read=message["is_read"],
                read_at=message.get("read_at"),
                created_at=message["created_at"],
                updated_at=message.get("updated_at")
            )
            
        except Exception as e:
            logger.error(f"Error enriching message: {str(e)}")
            raise MessageServiceError(f"Failed to enrich message: {str(e)}")
    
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
            
        Raises:
            MessageServiceError: If enrichment fails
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
                enriched_msg = await self._enrich_message_with_details(msg, user_cache)
                enriched.append(enriched_msg)
            
            return enriched
            
        except Exception as e:
            logger.error(f"Error enriching messages batch: {str(e)}")
            raise MessageServiceError(f"Failed to enrich messages: {str(e)}")
    
    # ==================== MESSAGE CREATION ====================
    
    async def send_message(
        self,
        sender_id: str,
        message_data: MessageCreate
    ) -> MessageResponse:
        """
        Send a new message.
        
        Args:
            sender_id: Sender user ID
            message_data: Message creation data
            
        Returns:
            Created message with details
            
        Raises:
            MessageServiceError: If sending fails or validation fails
        """
        try:
            # Validate recipient exists
            recipient_exists = await self.user_repo.verify_user_exists(message_data.to_user)
            if not recipient_exists:
                raise MessageServiceError("Recipient not found or inactive")
            
            # Validate sender cannot message themselves
            if sender_id == message_data.to_user:
                raise MessageServiceError("Cannot send message to yourself")
            
            # Prepare message document
            message_doc = {
                "from_user": sender_id,
                "to_user": message_data.to_user,
                "content": message_data.content,
                "task_id": message_data.task_id,
                "project_id": message_data.project_id,
                "leave_request_id": message_data.leave_request_id,
                "checkpoint_id": message_data.checkpoint_id,
                "parent_message_id": message_data.parent_message_id,
                "thread_root_id": None,
                "is_read": False,
                "read_at": None,
                "created_at": now_ist(),
                "updated_at": None,
                "is_deleted": False,
                "deleted_at": None
            }
            
            # Set thread root if this is a reply
            if message_data.parent_message_id:
                parent = await self.message_repo.find_by_id(message_data.parent_message_id)
                if parent:
                    # Use parent's thread_root_id if exists, otherwise parent is the root
                    message_doc["thread_root_id"] = parent.get("thread_root_id") or parent["_id"]
                else:
                    raise MessageServiceError("Parent message not found")
            
            # Create message
            message_id = await self.message_repo.create(message_doc)
            
            # Retrieve and enrich created message
            created_message = await self.message_repo.find_by_id(message_id)
            enriched_message = await self._enrich_message_with_details(created_message)
            
            logger.info(f"Message sent from {sender_id} to {message_data.to_user}: {message_id}")
            
            # Create audit log
            await self.db.audit_logs.insert_one({
                "action_type": "message_sent",
                "performed_by": sender_id,
                "details": {
                    "message_id": message_id,
                    "recipient": message_data.to_user,
                    "has_context": bool(
                        message_data.task_id or 
                        message_data.project_id or 
                        message_data.leave_request_id or
                        message_data.checkpoint_id
                    ),
                    "is_reply": bool(message_data.parent_message_id)
                },
                "timestamp": now_ist()
            })
            
            return enriched_message
            
        except MessageServiceError:
            raise
        except DatabaseError as e:
            logger.error(f"Database error sending message: {str(e)}")
            raise MessageServiceError(f"Failed to send message: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error sending message: {str(e)}")
            raise MessageServiceError(f"Failed to send message: {str(e)}")
    
    # ==================== MESSAGE RETRIEVAL ====================
    
    async def get_inbox(
        self,
        user_id: str,
        unread_only: bool = False,
        limit: int = 50,
        skip: int = 0
    ) -> List[MessageResponse]:
        """
        Get user's inbox messages.
        
        Args:
            user_id: User ID
            unread_only: Only return unread messages
            limit: Maximum messages to return
            skip: Pagination offset
            
        Returns:
            List of inbox messages
            
        Raises:
            MessageServiceError: If retrieval fails
        """
        try:
            messages = await self.message_repo.get_user_inbox(
                user_id=user_id,
                unread_only=unread_only,
                limit=limit,
                skip=skip
            )
            
            enriched_messages = await self._enrich_messages_batch(messages)
            
            logger.debug(f"Retrieved {len(enriched_messages)} inbox messages for user {user_id}")
            return enriched_messages
            
        except DatabaseError as e:
            logger.error(f"Database error retrieving inbox: {str(e)}")
            raise MessageServiceError(f"Failed to retrieve inbox: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving inbox: {str(e)}")
            raise MessageServiceError(f"Failed to retrieve inbox: {str(e)}")
    
    async def get_sent_messages(
        self,
        user_id: str,
        limit: int = 50,
        skip: int = 0
    ) -> List[MessageResponse]:
        """
        Get messages sent by user.
        
        Args:
            user_id: User ID
            limit: Maximum messages
            skip: Pagination offset
            
        Returns:
            List of sent messages
            
        Raises:
            MessageServiceError: If retrieval fails
        """
        try:
            messages = await self.message_repo.get_user_sent_messages(
                user_id=user_id,
                limit=limit,
                skip=skip
            )
            
            enriched_messages = await self._enrich_messages_batch(messages)
            
            logger.debug(f"Retrieved {len(enriched_messages)} sent messages for user {user_id}")
            return enriched_messages
            
        except DatabaseError as e:
            logger.error(f"Database error retrieving sent messages: {str(e)}")
            raise MessageServiceError(f"Failed to retrieve sent messages: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving sent messages: {str(e)}")
            raise MessageServiceError(f"Failed to retrieve sent messages: {str(e)}")
    
    async def get_context_messages(
        self,
        context_type: str,
        context_id: str,
        user_id: str,
        limit: int = 50
    ) -> List[MessageResponse]:
        """
        Get messages linked to a specific context.
        Validates user has access to the context.
        
        Args:
            context_type: Type of context ('task', 'project', 'leave_request', 'checkpoint')
            context_id: Context entity ID
            user_id: Requesting user ID (for access validation)
            limit: Maximum messages
            
        Returns:
            List of context-linked messages
            
        Raises:
            MessageServiceError: If retrieval fails or access denied
        """
        try:
            # TODO: Add access validation based on context type
            # For now, allow all users to see messages in contexts they have access to
            
            messages = await self.message_repo.get_context_messages(
                context_type=context_type,
                context_id=context_id,
                limit=limit
            )
            
            enriched_messages = await self._enrich_messages_batch(messages)
            
            logger.debug(f"Retrieved {len(enriched_messages)} messages for {context_type}={context_id}")
            return enriched_messages
            
        except DatabaseError as e:
            logger.error(f"Database error retrieving context messages: {str(e)}")
            raise MessageServiceError(f"Failed to retrieve context messages: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving context messages: {str(e)}")
            raise MessageServiceError(f"Failed to retrieve context messages: {str(e)}")
    
    # ==================== MESSAGE STATUS ====================
    
    async def mark_message_as_read(
        self,
        message_id: str,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Mark message as read.
        
        Args:
            message_id: Message ID
            user_id: User ID (must be recipient)
            
        Returns:
            Dictionary with success status and read timestamp
            
        Raises:
            MessageServiceError: If marking fails or unauthorized
        """
        try:
            # Mark as read
            success = await self.message_repo.mark_as_read(message_id, user_id)
            
            if not success:
                # Check if message exists and get details
                message = await self.message_repo.find_by_id(message_id)
                if not message:
                    raise MessageServiceError("Message not found")
                if message["to_user"] != user_id:
                    raise MessageServiceError("Not authorized to mark this message as read")
                if message.get("is_read"):
                    logger.debug(f"Message {message_id} already read")
                    return {
                        "success": True,
                        "already_read": True,
                        "read_at": message.get("read_at")
                    }
            
            logger.info(f"Message {message_id} marked as read by {user_id}")
            
            return {
                "success": True,
                "already_read": False,
                "read_at": now_ist()
            }
            
        except MessageServiceError:
            raise
        except DatabaseError as e:
            logger.error(f"Database error marking message as read: {str(e)}")
            raise MessageServiceError(f"Failed to mark message as read: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error marking message as read: {str(e)}")
            raise MessageServiceError(f"Failed to mark message as read: {str(e)}")
    
    async def mark_conversation_as_read(
        self,
        user_id: str,
        other_user_id: str
    ) -> int:
        """
        Mark all unread messages from another user as read.
        
        Args:
            user_id: Current user ID
            other_user_id: Other user ID
            
        Returns:
            Number of messages marked as read
            
        Raises:
            MessageServiceError: If operation fails
        """
        try:
            count = await self.message_repo.mark_conversation_as_read(user_id, other_user_id)
            
            logger.info(f"Marked {count} messages as read in conversation between {user_id} and {other_user_id}")
            
            return count
            
        except DatabaseError as e:
            logger.error(f"Database error marking conversation as read: {str(e)}")
            raise MessageServiceError(f"Failed to mark conversation as read: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error marking conversation as read: {str(e)}")
            raise MessageServiceError(f"Failed to mark conversation as read: {str(e)}")
    
    # ==================== MESSAGE DELETION ====================
    
    async def delete_message(
        self,
        message_id: str,
        user_id: str
    ) -> bool:
        """
        Soft delete message (only sender can delete).
        
        Args:
            message_id: Message ID
            user_id: User ID (must be sender)
            
        Returns:
            True if deleted
            
        Raises:
            MessageServiceError: If deletion fails or unauthorized
        """
        try:
            # Verify user is the sender
            message = await self.message_repo.find_by_id(message_id)
            if not message:
                raise MessageServiceError("Message not found")
            
            if message["from_user"] != user_id:
                raise MessageServiceError("Only sender can delete messages")
            
            # Soft delete
            success = await self.message_repo.delete_by_id(message_id, soft_delete=True)
            
            if success:
                logger.info(f"Message {message_id} deleted by {user_id}")
                
                # Create audit log
                await self.db.audit_logs.insert_one({
                    "action_type": "message_deleted",
                    "performed_by": user_id,
                    "details": {
                        "message_id": message_id,
                        "recipient": message["to_user"]
                    },
                    "timestamp": now_ist()
                })
            
            return success
            
        except MessageServiceError:
            raise
        except DatabaseError as e:
            logger.error(f"Database error deleting message: {str(e)}")
            raise MessageServiceError(f"Failed to delete message: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error deleting message: {str(e)}")
            raise MessageServiceError(f"Failed to delete message: {str(e)}")
    
    # ==================== STATISTICS ====================
    
    async def get_unread_count(self, user_id: str) -> int:
        """
        Get count of unread messages for user.
        
        Args:
            user_id: User ID
            
        Returns:
            Number of unread messages
            
        Raises:
            MessageServiceError: If retrieval fails
        """
        try:
            count = await self.message_repo.get_unread_count(user_id)
            return count
            
        except DatabaseError as e:
            logger.error(f"Database error getting unread count: {str(e)}")
            raise MessageServiceError(f"Failed to get unread count: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error getting unread count: {str(e)}")
            raise MessageServiceError(f"Failed to get unread count: {str(e)}")
    
    # ==================== MISSED MESSAGES ====================
    
    async def get_missed_messages(
        self,
        user_id: str,
        since: datetime
    ) -> List[MessageResponse]:
        """
        Get messages user missed while offline (for reconnection).
        
        Args:
            user_id: User ID
            since: Get messages created after this time
            
        Returns:
            List of missed messages
            
        Raises:
            MessageServiceError: If retrieval fails
        """
        try:
            messages = await self.message_repo.get_missed_messages(user_id, since)
            enriched_messages = await self._enrich_messages_batch(messages)
            
            logger.info(f"Retrieved {len(enriched_messages)} missed messages for user {user_id}")
            
            return enriched_messages
            
        except DatabaseError as e:
            logger.error(f"Database error getting missed messages: {str(e)}")
            raise MessageServiceError(f"Failed to get missed messages: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error getting missed messages: {str(e)}")
            raise MessageServiceError(f"Failed to get missed messages: {str(e)}")