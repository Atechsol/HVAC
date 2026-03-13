"""
WebSocket Message Handler
Routes and processes incoming WebSocket messages.
Handles typing indicators, read receipts, and message sending.
"""

from typing import Dict, Any, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from datetime import datetime
import logging

from .message_websocket_manager import MessageConnectionManager
from .types import (
    WSMessageType, WSErrorMessage, WSTypingEvent,
    WSMessageReadEvent, WSNewMessageEvent, WSNotificationEvent
)
from services.message_service import MessageService, MessageServiceError
from services.typing_indicator_service import typing_indicator_service
from services.notification_service import NotificationService
from repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)


class MessageHandler:
    """
    Handles incoming WebSocket messages and routes them appropriately.
    Processes client actions and broadcasts events to relevant users.
    """
    
    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        connection_manager: MessageConnectionManager
    ):
        """
        Initialize message handler.
        
        Args:
            db: MongoDB database instance
            connection_manager: WebSocket connection manager
        """
        self.db = db
        self.manager = connection_manager
        self.message_service = MessageService(db)
        self.notification_service = NotificationService(db)
        self.user_repo = UserRepository(db)
        logger.info("MessageHandler initialized")
    
    # ==================== MESSAGE ROUTING ====================
    
    async def handle_client_message(
        self,
        user_id: str,
        message_type: str,
        data: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Route incoming client message to appropriate handler.
        
        Args:
            user_id: User ID who sent the message
            message_type: Type of message
            data: Message data
        """
        try:
            logger.debug(f"📨 Handling {message_type} from user {user_id}")
            
            if message_type == "ping":
                await self._handle_ping(user_id)
            
            elif message_type == "typing_start":
                await self._handle_typing_start(user_id, data or {})
            
            elif message_type == "typing_stop":
                await self._handle_typing_stop(user_id, data or {})
            
            elif message_type == "read":
                await self._handle_message_read(user_id, data or {})
            
            elif message_type == "mark_conversation_read":
                await self._handle_conversation_read(user_id, data or {})
            
            else:
                logger.warning(f"Unknown message type: {message_type} from user {user_id}")
                await self._send_error(
                    user_id,
                    "UNKNOWN_MESSAGE_TYPE",
                    f"Unknown message type: {message_type}"
                )
        
        except Exception as e:
            logger.error(f"Error handling message from {user_id}: {str(e)}")
            await self._send_error(
                user_id,
                "MESSAGE_HANDLING_ERROR",
                "Failed to process message",
                {"error": str(e)}
            )
    
    # ==================== PING/PONG ====================
    
    async def _handle_ping(self, user_id: str) -> None:
        """
        Handle ping message (heartbeat).
        
        Args:
            user_id: User ID
        """
        await self.manager.send_pong(user_id)
        logger.debug(f"🏓 Pong sent to {user_id}")
    
    # ==================== TYPING INDICATORS ====================
    
    async def _handle_typing_start(self, user_id: str, data: Dict[str, Any]) -> None:
        """
        Handle typing start indicator.
        
        Args:
            user_id: User who is typing
            data: Must contain "to_user"
        """
        try:
            to_user = data.get("to_user")
            
            if not to_user:
                await self._send_error(user_id, "MISSING_RECIPIENT", "to_user is required")
                return
            
            # Verify recipient exists
            recipient_exists = await self.user_repo.verify_user_exists(to_user)
            if not recipient_exists:
                await self._send_error(user_id, "INVALID_RECIPIENT", "Recipient not found")
                return
            
            # Update typing indicator
            typing_indicator_service.set_typing(user_id, to_user)
            
            # Notify recipient if online
            if self.manager.is_user_online(to_user):
                user = await self.user_repo.get_user_by_id(user_id)
                user_name = user.get("full_name") if user else "Unknown"
                
                typing_event = WSTypingEvent.create_typing_start(
                    from_user=user_id,
                    from_user_name=user_name,
                    to_user=to_user
                )
                
                await self.manager.send_personal_message(to_user, typing_event.dict())
                logger.debug(f"⌨️ Typing indicator sent: {user_id} -> {to_user}")
        
        except Exception as e:
            logger.error(f"Error handling typing start: {str(e)}")
            await self._send_error(user_id, "TYPING_ERROR", str(e))
    
    async def _handle_typing_stop(self, user_id: str, data: Dict[str, Any]) -> None:
        """
        Handle typing stop indicator.
        
        Args:
            user_id: User who stopped typing
            data: Must contain "to_user"
        """
        try:
            to_user = data.get("to_user")
            
            if not to_user:
                return  # Silently ignore if no recipient
            
            # Update typing indicator
            typing_indicator_service.stop_typing(user_id, to_user)
            
            # Notify recipient if online
            if self.manager.is_user_online(to_user):
                typing_event = WSTypingEvent.create_typing_stop(
                    from_user=user_id,
                    to_user=to_user
                )
                
                await self.manager.send_personal_message(to_user, typing_event.dict())
                logger.debug(f"⌨️ Typing stopped: {user_id} -> {to_user}")
        
        except Exception as e:
            logger.error(f"Error handling typing stop: {str(e)}")
    
    # ==================== MESSAGE READ RECEIPTS ====================
    
    async def _handle_message_read(self, user_id: str, data: Dict[str, Any]) -> None:
        """
        Handle message read receipt.
        
        Args:
            user_id: User who read the message
            data: Must contain "message_id"
        """
        try:
            message_id = data.get("message_id")
            
            if not message_id:
                await self._send_error(user_id, "MISSING_MESSAGE_ID", "message_id is required")
                return
            
            # Mark message as read
            result = await self.message_service.mark_message_as_read(message_id, user_id)
            
            if result["success"] and not result.get("already_read"):
                # Notify sender if online
                message = await self.message_service.message_repo.find_by_id(message_id)
                
                if message and self.manager.is_user_online(message["from_user"]):
                    read_event = WSMessageReadEvent.create(
                        message_id=message_id,
                        read_by=user_id,
                        read_at=result["read_at"]
                    )
                    
                    await self.manager.send_personal_message(
                        message["from_user"],
                        read_event.dict()
                    )
                    logger.debug(f"✅ Read receipt sent: message {message_id}")
        
        except MessageServiceError as e:
            logger.error(f"Error marking message as read: {str(e)}")
            await self._send_error(user_id, "READ_ERROR", str(e))
        except Exception as e:
            logger.error(f"Unexpected error in message read: {str(e)}")
            await self._send_error(user_id, "READ_ERROR", "Failed to mark message as read")
    
    async def _handle_conversation_read(self, user_id: str, data: Dict[str, Any]) -> None:
        """
        Handle marking entire conversation as read.
        
        Args:
            user_id: Current user ID
            data: Must contain "other_user_id"
        """
        try:
            other_user_id = data.get("other_user_id")
            
            if not other_user_id:
                await self._send_error(user_id, "MISSING_USER_ID", "other_user_id is required")
                return
            
            # Mark all messages from other user as read
            count = await self.message_service.mark_conversation_as_read(user_id, other_user_id)
            
            logger.info(f"✅ Marked {count} messages as read in conversation: {user_id} <-> {other_user_id}")
            
            # Send confirmation to client
            await self.manager.send_personal_message(user_id, {
                "type": "conversation_marked_read",
                "data": {
                    "other_user_id": other_user_id,
                    "messages_marked": count
                }
            })
        
        except MessageServiceError as e:
            logger.error(f"Error marking conversation as read: {str(e)}")
            await self._send_error(user_id, "READ_ERROR", str(e))
        except Exception as e:
            logger.error(f"Unexpected error in conversation read: {str(e)}")
            await self._send_error(user_id, "READ_ERROR", "Failed to mark conversation as read")
    
    # ==================== MESSAGE BROADCASTING ====================
    
    async def broadcast_new_message(
        self,
        message_data: Dict[str, Any],
        recipient_id: str,
        sender_id: str
    ) -> bool:
        """
        Broadcast new message to recipient via WebSocket.
        
        Args:
            message_data: Full message response data
            recipient_id: Recipient user ID
            sender_id: Sender user ID
            
        Returns:
            True if delivered via WebSocket
        """
        try:
            if self.manager.is_user_online(recipient_id):
                # Send message via WebSocket
                new_message_event = WSNewMessageEvent.create(message_data)
                success = await self.manager.send_personal_message(
                    recipient_id,
                    new_message_event.dict()
                )
                
                if success:
                    logger.info(f"📬 New message delivered via WebSocket to {recipient_id}")
                    
                    # Also create notification
                    await self._create_message_notification(message_data, recipient_id)
                    
                    return True
            
            # Recipient offline - notification will be delivered on reconnect
            logger.debug(f"📭 Recipient {recipient_id} offline, message stored")
            await self._create_message_notification(message_data, recipient_id)
            return False
        
        except Exception as e:
            logger.error(f"Error broadcasting message: {str(e)}")
            return False
    
    async def _create_message_notification(
        self,
        message_data: Dict[str, Any],
        recipient_id: str
    ) -> None:
        """
        Create in-app notification for message.
        
        Args:
            message_data: Message data
            recipient_id: Recipient user ID
        """
        try:
            notification_id = await self.notification_service.create_message_notification(
                recipient_id=recipient_id,
                sender_name=message_data.get("from_user_name", "Unknown"),
                message_id=message_data["id"],
                message_preview=message_data["content"],
                is_reply=bool(message_data.get("parent_message_id"))
            )
            
            # If user is online, send notification via WebSocket
            if self.manager.is_user_online(recipient_id):
                notification = await self.notification_service.notification_repo.find_by_id(
                    notification_id
                )
                
                if notification:
                    notification_event = WSNotificationEvent.create(notification)
                    await self.manager.send_personal_message(
                        recipient_id,
                        notification_event.dict()
                    )
        
        except Exception as e:
            logger.error(f"Error creating message notification: {str(e)}")
    
    # ==================== MISSED MESSAGES ====================
    
    async def deliver_missed_messages(self, user_id: str) -> int:
        """
        Deliver messages missed while user was offline.
        
        Args:
            user_id: User ID who just connected
            
        Returns:
            Number of missed messages delivered
        """
        try:
            last_disconnect = self.manager.get_last_disconnect_time(user_id)
            
            if not last_disconnect:
                logger.debug(f"No disconnect time tracked for {user_id}, skipping missed messages")
                return 0
            
            # Get missed messages
            missed_messages = await self.message_service.get_missed_messages(
                user_id=user_id,
                since=last_disconnect
            )
            
            if not missed_messages:
                logger.debug(f"No missed messages for {user_id}")
                self.manager.clear_disconnect_time(user_id)
                return 0
            
            # Convert to dict format
            missed_messages_dict = [msg.dict() for msg in missed_messages]
            
            # Send missed messages event
            from .types import WSMissedMessagesEvent
            
            missed_event = WSMissedMessagesEvent.create(
                messages=missed_messages_dict,
                count=len(missed_messages)
            )
            
            success = await self.manager.send_personal_message(user_id, missed_event.dict())
            
            if success:
                logger.info(f"📬 Delivered {len(missed_messages)} missed messages to {user_id}")
                self.manager.clear_disconnect_time(user_id)
                return len(missed_messages)
            else:
                logger.warning(f"Failed to deliver missed messages to {user_id}")
                return 0
        
        except Exception as e:
            logger.error(f"Error delivering missed messages to {user_id}: {str(e)}")
            return 0
    
    # ==================== ERROR HANDLING ====================
    
    async def _send_error(
        self,
        user_id: str,
        error_code: str,
        error_message: str,
        details: Optional[Dict] = None
    ) -> None:
        """
        Send error message to user.
        
        Args:
            user_id: User ID
            error_code: Error code
            error_message: Error message
            details: Additional error details
        """
        try:
            error_msg = WSErrorMessage.create(error_code, error_message, details)
            await self.manager.send_personal_message(user_id, error_msg.dict())
        except Exception as e:
            logger.error(f"Failed to send error message to {user_id}: {str(e)}")