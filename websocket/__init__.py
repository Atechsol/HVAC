"""
WebSocket Module
Real-time communication infrastructure for messaging.
"""

from .message_websocket_manager import MessageConnectionManager, manager
from .message_handler import MessageHandler
from .heartbeat_service import HeartbeatService
from .types import (
    WSMessageType,
    WSBaseMessage,
    WSConnectionMessage,
    WSErrorMessage,
    WSNewMessageEvent,
    WSMessageSentEvent,
    WSMessageReadEvent,
    WSTypingEvent,
    WSNotificationEvent,
    WSMissedMessagesEvent,
    WSPingMessage,
    WSPongMessage,
)

__all__ = [
    # Connection Management
    "MessageConnectionManager",
    "manager",
    
    # Message Handling
    "MessageHandler",
    
    # Heartbeat
    "HeartbeatService",
    
    # Message Types
    "WSMessageType",
    "WSBaseMessage",
    "WSConnectionMessage",
    "WSErrorMessage",
    "WSNewMessageEvent",
    "WSMessageSentEvent",
    "WSMessageReadEvent",
    "WSTypingEvent",
    "WSNotificationEvent",
    "WSMissedMessagesEvent",
    "WSPingMessage",
    "WSPongMessage",
]