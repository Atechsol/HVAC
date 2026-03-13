"""
Conversation Service
Manages conversations between users.
Handles conversation list, message history, and conversation metadata.
"""

from typing import List, Dict, Any, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from datetime import datetime
import logging

from repositories.message_repository import MessageRepository
from repositories.user_repository import UserRepository
from repositories.base_repository import DatabaseError
from schemas.message import ConversationResponse, MessageResponse

logger = logging.getLogger(__name__)


class ConversationServiceError(Exception):
    """Custom exception for conversation service operations."""
    pass


class ConversationService:
    """
    Service layer for conversation management.
    Handles conversation listing and message retrieval between users.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Initialize conversation service with repositories.
        
        Args:
            db: MongoDB database instance
        """
        self.message_repo = MessageRepository(db)
        self.user_repo = UserRepository(db)
        self.db = db
        logger.info("ConversationService initialized")
    
    # ==================== CONVERSATION LISTING ====================
    
    async def get_conversations(self, user_id: str) -> List[ConversationResponse]:
        """
        Get list of all conversations for a user.
        Each conversation shows the other user and last message.
        
        Args:
            user_id: Current user ID
            
        Returns:
            List of conversations sorted by last message time
            
        Raises:
            ConversationServiceError: If retrieval fails
        """
        try:
            # Get all users current user has exchanged messages with
            partner_ids = await self.message_repo.get_conversation_partners(user_id)
            
            if not partner_ids:
                logger.debug(f"No conversations found for user {user_id}")
                return []
            
            # Batch fetch user details
            users = await self.user_repo.get_users_by_ids(partner_ids)
            
            conversations = []
            
            for partner_id in partner_ids:
                try:
                    # Get last message between users
                    last_message_doc = await self.message_repo.get_last_message_with_user(
                        user_id, partner_id
                    )
                    
                    if not last_message_doc:
                        continue
                    
                    # Get unread count from this partner
                    unread_count = await self.message_repo.count_documents({
                        "from_user": partner_id,
                        "to_user": user_id,
                        "is_read": False,
                        "is_deleted": False
                    })
                    
                    # Get total message count
                    total_messages = await self.message_repo.count_documents({
                        "$or": [
                            {"from_user": user_id, "to_user": partner_id},
                            {"from_user": partner_id, "to_user": user_id}
                        ],
                        "is_deleted": False
                    })
                    
                    # Get partner details
                    partner = users.get(partner_id)
                    if not partner:
                        logger.warning(f"Partner {partner_id} not found in user cache")
                        continue
                    
                    # Build last message response
                    from_user = users.get(last_message_doc["from_user"])
                    to_user = users.get(last_message_doc["to_user"])
                    
                    last_message = MessageResponse(
                        id=last_message_doc["_id"],
                        from_user=last_message_doc["from_user"],
                        from_user_name=from_user.get("full_name") if from_user else "Unknown",
                        to_user=last_message_doc["to_user"],
                        to_user_name=to_user.get("full_name") if to_user else "Unknown",
                        content=last_message_doc["content"],
                        task_id=last_message_doc.get("task_id"),
                        project_id=last_message_doc.get("project_id"),
                        leave_request_id=last_message_doc.get("leave_request_id"),
                        checkpoint_id=last_message_doc.get("checkpoint_id"),
                        parent_message_id=last_message_doc.get("parent_message_id"),
                        thread_root_id=last_message_doc.get("thread_root_id"),
                        is_read=last_message_doc["is_read"],
                        read_at=last_message_doc.get("read_at"),
                        created_at=last_message_doc["created_at"],
                        updated_at=last_message_doc.get("updated_at")
                    )
                    
                    conversations.append(ConversationResponse(
                        other_user_id=partner_id,
                        other_user_name=partner["full_name"],
                        last_message=last_message,
                        unread_count=unread_count,
                        total_messages=total_messages
                    ))
                    
                except Exception as e:
                    logger.error(f"Error processing conversation with {partner_id}: {str(e)}")
                    continue
            
            # Sort by last message time (newest first)
            conversations.sort(key=lambda x: x.last_message.created_at, reverse=True)
            
            logger.info(f"Retrieved {len(conversations)} conversations for user {user_id}")
            return conversations
            
        except DatabaseError as e:
            logger.error(f"Database error retrieving conversations: {str(e)}")
            raise ConversationServiceError(f"Failed to retrieve conversations: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving conversations: {str(e)}")
            raise ConversationServiceError(f"Failed to retrieve conversations: {str(e)}")
    
    # ==================== CONVERSATION MESSAGES ====================
    
    async def get_conversation_messages(
        self,
        user_id: str,
        other_user_id: str,
        limit: int = 50,
        skip: int = 0
    ) -> Dict[str, Any]:
        """
        Get messages in a conversation between two users.
        
        Args:
            user_id: Current user ID
            other_user_id: Other user ID
            limit: Maximum messages to return
            skip: Pagination offset
            
        Returns:
            Dictionary with messages and conversation metadata
            
        Raises:
            ConversationServiceError: If retrieval fails
        """
        try:
            # Verify other user exists
            other_user_exists = await self.user_repo.verify_user_exists(other_user_id)
            if not other_user_exists:
                raise ConversationServiceError("Other user not found or inactive")
            
            # Get messages
            messages = await self.message_repo.get_conversation_messages(
                user1_id=user_id,
                user2_id=other_user_id,
                limit=limit,
                skip=skip
            )
            
            # Enrich messages
            enriched_messages = await self._enrich_messages_batch(messages)
            
            # Get conversation stats
            total_messages = await self.message_repo.count_documents({
                "$or": [
                    {"from_user": user_id, "to_user": other_user_id},
                    {"from_user": other_user_id, "to_user": user_id}
                ],
                "is_deleted": False,
                "parent_message_id": None
            })
            
            unread_count = await self.message_repo.count_documents({
                "from_user": other_user_id,
                "to_user": user_id,
                "is_read": False,
                "is_deleted": False
            })
            
            # Get other user details
            other_user = await self.user_repo.get_user_by_id(other_user_id)
            
            logger.debug(f"Retrieved {len(enriched_messages)} messages in conversation between {user_id} and {other_user_id}")
            
            return {
                "messages": enriched_messages,
                "total_messages": total_messages,
                "unread_count": unread_count,
                "other_user": {
                    "id": other_user_id,
                    "name": other_user.get("full_name") if other_user else "Unknown",
                    "email": other_user.get("email") if other_user else None,
                    "role": other_user.get("role") if other_user else None
                },
                "pagination": {
                    "limit": limit,
                    "skip": skip,
                    "has_more": (skip + len(enriched_messages)) < total_messages
                }
            }
            
        except ConversationServiceError:
            raise
        except DatabaseError as e:
            logger.error(f"Database error retrieving conversation messages: {str(e)}")
            raise ConversationServiceError(f"Failed to retrieve conversation messages: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving conversation messages: {str(e)}")
            raise ConversationServiceError(f"Failed to retrieve conversation messages: {str(e)}")
    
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
                
                # Get reply count for root messages
                reply_count = 0
                if not msg.get("parent_message_id"):
                    reply_count = await self.message_repo.get_reply_count(msg["_id"])
                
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
                    reply_count=reply_count,
                    is_read=msg["is_read"],
                    read_at=msg.get("read_at"),
                    created_at=msg["created_at"],
                    updated_at=msg.get("updated_at")
                )
                enriched.append(enriched_msg)
            
            return enriched
            
        except Exception as e:
            logger.error(f"Error enriching messages batch: {str(e)}")
            raise ConversationServiceError(f"Failed to enrich messages: {str(e)}")
    
    # ==================== CONVERSATION ACTIONS ====================
    
    async def mark_conversation_as_read(
        self,
        user_id: str,
        other_user_id: str
    ) -> int:
        """
        Mark all unread messages in conversation as read.
        
        Args:
            user_id: Current user ID
            other_user_id: Other user ID
            
        Returns:
            Number of messages marked as read
            
        Raises:
            ConversationServiceError: If operation fails
        """
        try:
            count = await self.message_repo.mark_conversation_as_read(user_id, other_user_id)
            
            logger.info(f"Marked {count} messages as read in conversation between {user_id} and {other_user_id}")
            
            return count
            
        except DatabaseError as e:
            logger.error(f"Database error marking conversation as read: {str(e)}")
            raise ConversationServiceError(f"Failed to mark conversation as read: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error marking conversation as read: {str(e)}")
            raise ConversationServiceError(f"Failed to mark conversation as read: {str(e)}")
    
    async def get_conversation_summary(
        self,
        user_id: str,
        other_user_id: str
    ) -> Dict[str, Any]:
        """
        Get summary statistics for a conversation.
        
        Args:
            user_id: Current user ID
            other_user_id: Other user ID
            
        Returns:
            Conversation summary with statistics
            
        Raises:
            ConversationServiceError: If retrieval fails
        """
        try:
            # Get total messages
            total_messages = await self.message_repo.count_documents({
                "$or": [
                    {"from_user": user_id, "to_user": other_user_id},
                    {"from_user": other_user_id, "to_user": user_id}
                ],
                "is_deleted": False
            })
            
            # Get unread count
            unread_count = await self.message_repo.count_documents({
                "from_user": other_user_id,
                "to_user": user_id,
                "is_read": False,
                "is_deleted": False
            })
            
            # Get messages sent by current user
            sent_by_user = await self.message_repo.count_documents({
                "from_user": user_id,
                "to_user": other_user_id,
                "is_deleted": False
            })
            
            # Get messages received by current user
            received_by_user = await self.message_repo.count_documents({
                "from_user": other_user_id,
                "to_user": user_id,
                "is_deleted": False
            })
            
            # Get last message
            last_message = await self.message_repo.get_last_message_with_user(user_id, other_user_id)
            
            # Get other user details
            other_user = await self.user_repo.get_user_by_id(other_user_id)
            
            return {
                "other_user_id": other_user_id,
                "other_user_name": other_user.get("full_name") if other_user else "Unknown",
                "total_messages": total_messages,
                "unread_count": unread_count,
                "sent_by_you": sent_by_user,
                "received_by_you": received_by_user,
                "last_message_at": last_message["created_at"] if last_message else None,
                "last_message_from": last_message["from_user"] if last_message else None
            }
            
        except DatabaseError as e:
            logger.error(f"Database error getting conversation summary: {str(e)}")
            raise ConversationServiceError(f"Failed to get conversation summary: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error getting conversation summary: {str(e)}")
            raise ConversationServiceError(f"Failed to get conversation summary: {str(e)}")