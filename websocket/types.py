"""WebSocket message types and models."""

from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_serializer
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class WSMessageType(str, Enum):
    """WebSocket message types."""
    
    # Connection events
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    
    # Heartbeat
    PING = "ping"
    PONG = "pong"
    
    # Message events
    NEW_MESSAGE = "new_message"
    MESSAGE_SENT = "message_sent"
    MESSAGE_READ = "message_read"
    MESSAGE_DELETED = "message_deleted"
    
    # Typing indicators
    TYPING_START = "typing_start"
    TYPING_STOP = "typing_stop"
    USER_TYPING = "user_typing"
    
    # Notification events
    NEW_NOTIFICATION = "new_notification"
    NOTIFICATION_READ = "notification_read"
    
    # Missed messages
    MISSED_MESSAGES = "missed_messages"
    
    # User status
    USER_ONLINE = "user_online"
    USER_OFFLINE = "user_offline"


# ============= BASE MODEL =============
class WSBaseModel(BaseModel):
    """Base model for WebSocket messages with datetime serialization."""
    
    timestamp: Optional[datetime] = None
    
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info) -> str:
        """Serialize timestamp to ISO format."""
        try:
            return timestamp.isoformat()
        except Exception as e:
            logger.error(f"Error serializing timestamp: {e}")
            return datetime.utcnow().isoformat()
    
    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}
        arbitrary_types_allowed = True
        use_enum_values = True


# ============= SERVER MESSAGES =============
class WSBaseMessage(WSBaseModel):
    """Base WebSocket message structure."""
    
    type: WSMessageType
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None


class WSConnectionMessage(WSBaseModel):
    """Connection confirmation message."""
    
    type: WSMessageType = WSMessageType.CONNECTED
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any] = Field(default_factory=dict)
    
    @classmethod
    def create(cls, user_id: str):
        """Create connection message."""
        if not user_id:
            raise ValueError("user_id cannot be empty")
        
        logger.info(f"Creating connection message for user: {user_id}")
        return cls(
            data={
                "message": "WebSocket connection established",
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


class WSErrorMessage(WSBaseModel):
    """Error message."""
    
    type: WSMessageType = WSMessageType.ERROR
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create(cls, error_code: str, error_message: str, details: Optional[Dict] = None):
        """Create error message."""
        if not error_code or not error_message:
            raise ValueError("error_code and error_message are required")
        
        logger.warning(f"Creating error: {error_code} - {error_message}")
        return cls(
            data={
                "error_code": error_code,
                "message": error_message,
                "details": details or {}
            }
        )


class WSNewMessageEvent(WSBaseModel):
    """New message event sent to recipient."""
    
    type: WSMessageType = WSMessageType.NEW_MESSAGE
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create(cls, message_data: Dict[str, Any]):
        """Create new message event."""
        if not message_data:
            raise ValueError("message_data cannot be empty")
        
        return cls(data={"message": message_data})


class WSMessageSentEvent(WSBaseModel):
    """Message sent confirmation to sender."""
    
    type: WSMessageType = WSMessageType.MESSAGE_SENT
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create(cls, message_id: str, message_data: Dict[str, Any]):
        """Create message sent confirmation."""
        if not message_id or not message_data:
            raise ValueError("message_id and message_data are required")
        
        return cls(
            data={
                "message_id": message_id,
                "message": message_data,
                "status": "sent"
            }
        )


class WSMessageReadEvent(WSBaseModel):
    """Message read notification."""
    
    type: WSMessageType = WSMessageType.MESSAGE_READ
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create(cls, message_id: str, read_by: str, read_at: datetime):
        """Create message read event."""
        if not all([message_id, read_by, read_at]):
            raise ValueError("message_id, read_by, and read_at are required")
        
        return cls(
            data={
                "message_id": message_id,
                "read_by": read_by,
                "read_at": read_at.isoformat()
            }
        )


class WSTypingEvent(WSBaseModel):
    """Typing indicator event."""
    
    type: WSMessageType
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create_typing_start(cls, from_user: str, from_user_name: str, to_user: str):
        """Create typing start event."""
        if not all([from_user, from_user_name, to_user]):
            raise ValueError("from_user, from_user_name, and to_user are required")
        
        return cls(
            type=WSMessageType.USER_TYPING,
            data={
                "from_user": from_user,
                "from_user_name": from_user_name,
                "to_user": to_user,
                "is_typing": True
            }
        )
    
    @classmethod
    def create_typing_stop(cls, from_user: str, to_user: str):
        """Create typing stop event."""
        if not all([from_user, to_user]):
            raise ValueError("from_user and to_user are required")
        
        return cls(
            type=WSMessageType.USER_TYPING,
            data={
                "from_user": from_user,
                "to_user": to_user,
                "is_typing": False
            }
        )


class WSNotificationEvent(WSBaseModel):
    """Notification event."""
    
    type: WSMessageType = WSMessageType.NEW_NOTIFICATION
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create(cls, notification_data: Dict[str, Any]):
        """Create notification event."""
        if not notification_data:
            raise ValueError("notification_data cannot be empty")
        
        return cls(data={"notification": notification_data})


class WSMissedMessagesEvent(WSBaseModel):
    """Missed messages delivery on reconnect."""
    
    type: WSMessageType = WSMessageType.MISSED_MESSAGES
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    @classmethod
    def create(cls, messages: List[Dict[str, Any]], count: int):
        """Create missed messages event."""
        if messages is None:
            raise ValueError("messages cannot be None")
        if count < 0:
            raise ValueError("count must be non-negative")
        
        logger.info(f"Creating missed messages event with {count} messages")
        return cls(
            data={
                "messages": messages,
                "count": count,
                "message": f"You have {count} missed message(s)" if count > 0 else "No missed messages"
            }
        )


class WSPingMessage(WSBaseModel):
    """Ping message for heartbeat."""
    
    type: WSMessageType = WSMessageType.PING
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None


class WSPongMessage(WSBaseModel):
    """Pong response for heartbeat."""
    
    type: WSMessageType = WSMessageType.PONG
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None


# ============= CLIENT MESSAGES =============
class WSClientMessage(BaseModel):
    """Base class for messages from client."""
    
    type: str
    data: Optional[Dict[str, Any]] = None


class WSClientTypingMessage(BaseModel):
    """Typing indicator from client."""
    
    type: str
    data: Dict[str, Any]


class WSClientReadMessage(BaseModel):
    """Read receipt from client."""
    
    type: str = "read"
    data: Dict[str, Any]


class WSClientPingMessage(BaseModel):
    """Ping from client."""
    
    type: str = "ping"
    data: Optional[Dict[str, Any]] = None


# ============= UTILITY =============
def create_error_response(error_code: str, message: str, details: Optional[Dict] = None) -> Dict[str, Any]:
    """Create standardized error response."""
    try:
        error_msg = WSErrorMessage.create(error_code, message, details)
        return error_msg.model_dump()
    except Exception as e:
        logger.error(f"Error creating error response: {e}")
        return {
            "type": "error",
            "timestamp": datetime.utcnow().isoformat(),
            "data": {
                "error_code": "INTERNAL_ERROR",
                "message": "An internal error occurred",
                "details": {}
            }
        }