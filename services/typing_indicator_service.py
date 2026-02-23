"""
Typing Indicator Service
Simple in-memory typing indicator management.
Tracks who is currently typing in which conversation.
"""

from typing import Dict, Set, Optional
from datetime import datetime, timedelta
import asyncio
import logging

logger = logging.getLogger(__name__)


class TypingIndicatorService:
    """
    Service for managing typing indicators.
    Uses in-memory storage with automatic cleanup.
    
    Note: This is a simple implementation. For production at scale,
    consider using Redis for distributed typing indicators.
    """
    
    def __init__(self, timeout_seconds: int = 5):
        """
        Initialize typing indicator service.
        
        Args:
            timeout_seconds: How long to keep typing indicator active
        """
        # Structure: {conversation_key: {user_id: last_typing_time}}
        self._typing_users: Dict[str, Dict[str, datetime]] = {}
        self.timeout_seconds = timeout_seconds
        logger.info(f"TypingIndicatorService initialized with {timeout_seconds}s timeout")
    
    def _get_conversation_key(self, user1_id: str, user2_id: str) -> str:
        """
        Generate unique conversation key (order-independent).
        
        Args:
            user1_id: First user ID
            user2_id: Second user ID
            
        Returns:
            Conversation key
        """
        # Sort IDs to ensure consistent key regardless of order
        sorted_ids = sorted([user1_id, user2_id])
        return f"{sorted_ids[0]}:{sorted_ids[1]}"
    
    def set_typing(self, user_id: str, other_user_id: str) -> None:
        """
        Mark user as typing in a conversation.
        
        Args:
            user_id: User who is typing
            other_user_id: User they're typing to
        """
        conv_key = self._get_conversation_key(user_id, other_user_id)
        
        if conv_key not in self._typing_users:
            self._typing_users[conv_key] = {}
        
        self._typing_users[conv_key][user_id] = datetime.utcnow()
        
        logger.debug(f"User {user_id} is typing in conversation {conv_key}")
    
    def stop_typing(self, user_id: str, other_user_id: str) -> None:
        """
        Stop typing indicator for user in conversation.
        
        Args:
            user_id: User who stopped typing
            other_user_id: User they were typing to
        """
        conv_key = self._get_conversation_key(user_id, other_user_id)
        
        if conv_key in self._typing_users and user_id in self._typing_users[conv_key]:
            del self._typing_users[conv_key][user_id]
            
            # Clean up empty conversation
            if not self._typing_users[conv_key]:
                del self._typing_users[conv_key]
            
            logger.debug(f"User {user_id} stopped typing in conversation {conv_key}")
    
    def is_typing(self, user_id: str, other_user_id: str) -> bool:
        """
        Check if user is currently typing.
        
        Args:
            user_id: User to check
            other_user_id: Other user in conversation
            
        Returns:
            True if user is typing, False otherwise
        """
        conv_key = self._get_conversation_key(user_id, other_user_id)
        
        if conv_key not in self._typing_users or user_id not in self._typing_users[conv_key]:
            return False
        
        # Check if typing is still active (not expired)
        last_typing = self._typing_users[conv_key][user_id]
        is_active = (datetime.utcnow() - last_typing).total_seconds() < self.timeout_seconds
        
        # Auto-cleanup expired typing
        if not is_active:
            del self._typing_users[conv_key][user_id]
            if not self._typing_users[conv_key]:
                del self._typing_users[conv_key]
        
        return is_active
    
    def get_typing_users(self, user_id: str, other_user_id: str) -> Set[str]:
        """
        Get all users currently typing in a conversation.
        
        Args:
            user_id: Current user
            other_user_id: Other user in conversation
            
        Returns:
            Set of user IDs who are typing
        """
        conv_key = self._get_conversation_key(user_id, other_user_id)
        
        if conv_key not in self._typing_users:
            return set()
        
        # Filter out expired typing indicators
        now = datetime.utcnow()
        active_users = set()
        
        for typing_user_id, last_typing in list(self._typing_users[conv_key].items()):
            if (now - last_typing).total_seconds() < self.timeout_seconds:
                active_users.add(typing_user_id)
            else:
                # Auto-cleanup
                del self._typing_users[conv_key][typing_user_id]
        
        # Clean up empty conversation
        if not self._typing_users[conv_key]:
            del self._typing_users[conv_key]
        
        return active_users
    
    async def cleanup_expired(self) -> int:
        """
        Cleanup expired typing indicators.
        Should be called periodically.
        
        Returns:
            Number of expired indicators removed
        """
        now = datetime.utcnow()
        removed_count = 0
        
        for conv_key in list(self._typing_users.keys()):
            for user_id in list(self._typing_users[conv_key].keys()):
                last_typing = self._typing_users[conv_key][user_id]
                
                if (now - last_typing).total_seconds() >= self.timeout_seconds:
                    del self._typing_users[conv_key][user_id]
                    removed_count += 1
            
            # Clean up empty conversations
            if not self._typing_users[conv_key]:
                del self._typing_users[conv_key]
        
        if removed_count > 0:
            logger.debug(f"Cleaned up {removed_count} expired typing indicators")
        
        return removed_count
    
    def clear_user_typing(self, user_id: str) -> None:
        """
        Clear all typing indicators for a user (e.g., on disconnect).
        
        Args:
            user_id: User ID
        """
        removed_count = 0
        
        for conv_key in list(self._typing_users.keys()):
            if user_id in self._typing_users[conv_key]:
                del self._typing_users[conv_key][user_id]
                removed_count += 1
                
                # Clean up empty conversation
                if not self._typing_users[conv_key]:
                    del self._typing_users[conv_key]
        
        if removed_count > 0:
            logger.info(f"Cleared {removed_count} typing indicators for user {user_id}")


# Global typing indicator service instance
typing_indicator_service = TypingIndicatorService(timeout_seconds=5)