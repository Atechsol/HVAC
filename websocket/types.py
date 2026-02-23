from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_serializer
from datetime import datetime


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


class WSBaseMessage(BaseModel):
    """Base WebSocket message structure."""
    
    type: WSMessageType
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================


class WSConnectionMessage(BaseModel):
    """Connection confirmation message."""
    
    type: WSMessageType = WSMessageType.CONNECTED
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any] = Field(default_factory=dict)
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, user_id: str):
        """Create connection message."""
        return cls(
            data={
                "message": "WebSocket connection established",
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


class WSErrorMessage(BaseModel):
    """Error message."""
    
    type: WSMessageType = WSMessageType.ERROR
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, error_code: str, error_message: str, details: Optional[Dict] = None):
        """Create error message."""
        return cls(
            data={
                "error_code": error_code,
                "message": error_message,
                "details": details or {}
            }
        )


class WSNewMessageEvent(BaseModel):
    """New message event sent to recipient."""
    
    type: WSMessageType = WSMessageType.NEW_MESSAGE
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, message_data: Dict[str, Any]):
        """Create new message event."""
        return cls(data={"message": message_data})


class WSMessageSentEvent(BaseModel):
    """Message sent confirmation to sender."""
    
    type: WSMessageType = WSMessageType.MESSAGE_SENT
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, message_id: str, message_data: Dict[str, Any]):
        """Create message sent confirmation."""
        return cls(
            data={
                "message_id": message_id,
                "message": message_data,
                "status": "sent"
            }
        )


class WSMessageReadEvent(BaseModel):
    """Message read notification."""
    
    type: WSMessageType = WSMessageType.MESSAGE_READ
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, message_id: str, read_by: str, read_at: datetime):
        """Create message read event."""
        return cls(
            data={
                "message_id": message_id,
                "read_by": read_by,
                "read_at": read_at.isoformat()
            }
        )


class WSTypingEvent(BaseModel):
    """Typing indicator event."""
    
    type: WSMessageType
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create_typing_start(cls, from_user: str, from_user_name: str, to_user: str):
        """Create typing start event."""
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
        return cls(
            type=WSMessageType.USER_TYPING,
            data={
                "from_user": from_user,
                "to_user": to_user,
                "is_typing": False
            }
        )


class WSNotificationEvent(BaseModel):
    """Notification event."""
    
    type: WSMessageType = WSMessageType.NEW_NOTIFICATION
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, notification_data: Dict[str, Any]):
        """Create notification event."""
        return cls(data={"notification": notification_data})


class WSMissedMessagesEvent(BaseModel):
    """Missed messages delivery on reconnect."""
    
    type: WSMessageType = WSMessageType.MISSED_MESSAGES
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any]
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================
    
    @classmethod
    def create(cls, messages: List[Dict[str, Any]], count: int):
        """Create missed messages event."""
        return cls(
            data={
                "messages": messages,
                "count": count,
                "message": f"You have {count} missed message(s)"
            }
        )


class WSPingMessage(BaseModel):
    """Ping message for heartbeat."""
    
    type: WSMessageType = WSMessageType.PING
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================


class WSPongMessage(BaseModel):
    """Pong response for heartbeat."""
    
    type: WSMessageType = WSMessageType.PONG
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None
    
    # ============= ADD THIS =============
    @field_serializer('timestamp')
    def serialize_timestamp(self, timestamp: datetime, _info):
        """Serialize timestamp to ISO format string."""
        return timestamp.isoformat()
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    # ===================================


# Client message schemas remain unchanged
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