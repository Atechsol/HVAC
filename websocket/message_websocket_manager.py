"""
WebSocket Connection Manager
Manages WebSocket connections with single-device enforcement.
Handles connection lifecycle, message broadcasting, and user status tracking.
"""

from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict, Set, Optional
from datetime import datetime
import asyncio
import json
import logging

from .types import (
    WSMessageType, WSBaseMessage, WSConnectionMessage, 
    WSErrorMessage, WSPongMessage
)

logger = logging.getLogger(__name__)


class MessageConnectionManager:
    """
    Manages WebSocket connections for real-time messaging.
    Enforces single connection per user (desktop app only).
    """
    
    def __init__(self):
        """Initialize connection manager."""
        # user_id -> WebSocket connection
        self.active_connections: Dict[str, WebSocket] = {}
        
        # user_id -> last activity timestamp
        self.last_activity: Dict[str, datetime] = {}
        
        # user_id -> last disconnect timestamp (for missed messages)
        self.last_disconnect: Dict[str, datetime] = {}
        
        logger.info("ConnectionManager initialized (single-device mode)")
    
    # ==================== CONNECTION MANAGEMENT ====================
    
    async def connect(self, user_id: str, websocket: WebSocket) -> bool:
        """
        Accept WebSocket connection.
        Disconnects existing connection if present (single-device enforcement).
        
        Args:
            user_id: User ID
            websocket: WebSocket connection
            
        Returns:
            True if connected successfully
        """
        try:
            # Disconnect existing connection if present
            if user_id in self.active_connections:
                await self._force_disconnect(user_id, reason="new_connection")
            
            # Accept new connection
            await websocket.accept()
            
            # Store connection
            self.active_connections[user_id] = websocket
            self.last_activity[user_id] = datetime.utcnow()
            
            logger.info(f"✅ User {user_id} connected via WebSocket")
            
            # ============= UPDATE THIS =============
            # Send connection confirmation
            connection_msg = WSConnectionMessage.create(user_id)
            await self.send_personal_message(user_id, connection_msg.model_dump())
            # ======================================
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Error connecting user {user_id}: {str(e)}")
            return False
    
    def disconnect(self, user_id: str, save_disconnect_time: bool = True) -> None:
        """
        Remove WebSocket connection.
        
        Args:
            user_id: User ID
            save_disconnect_time: Save disconnect timestamp for missed messages
        """
        if user_id in self.active_connections:
            del self.active_connections[user_id]
            
            if save_disconnect_time:
                self.last_disconnect[user_id] = datetime.utcnow()
            
            # Cleanup activity tracking
            if user_id in self.last_activity:
                del self.last_activity[user_id]
            
            logger.info(f"🔌 User {user_id} disconnected from WebSocket")
    
    async def _force_disconnect(self, user_id: str, reason: str = "forced") -> None:
        """
        Force disconnect existing connection.
        
        Args:
            user_id: User ID
            reason: Reason for disconnect
        """
        try:
            if user_id in self.active_connections:
                websocket = self.active_connections[user_id]
                
                # Send disconnect notification
                error_msg = WSErrorMessage.create(
                    error_code="CONNECTION_REPLACED",
                    error_message="Connection replaced by new device",
                    details={"reason": reason}
                )
                
                try:
                    await websocket.send_json(error_msg.dict())
                except:
                    pass  # Ignore send errors on forced disconnect
                
                # Close connection
                await websocket.close(code=1000, reason=reason)
                
                # Remove from tracking
                self.disconnect(user_id, save_disconnect_time=True)
                
                logger.warning(f"⚠️ Forced disconnect for user {user_id}: {reason}")
                
        except Exception as e:
            logger.error(f"Error forcing disconnect for {user_id}: {str(e)}")
    
    # ==================== MESSAGE SENDING ====================
    
    async def send_personal_message(
        self, 
        user_id: str, 
        message: Dict
    ) -> bool:
        """
        Send message to specific user.
        
        Args:
            user_id: User ID
            message: Message dictionary
            
        Returns:
            True if sent successfully, False if user offline or error
        """
        if user_id not in self.active_connections:
            logger.debug(f"User {user_id} not online, cannot send message")
            return False
        
        try:
            websocket = self.active_connections[user_id]
            
            # ============= ADD THIS FUNCTION =============
            # Serialize datetime objects to ISO format strings
            serialized_message = self._serialize_message(message)
            # =============================================
            
            await websocket.send_json(serialized_message)
            
            # Update activity
            self.last_activity[user_id] = datetime.utcnow()
            
            logger.debug(f"✉️ Sent message to user {user_id}: {message.get('type')}")
            return True
            
        except WebSocketDisconnect:
            logger.warning(f"WebSocket disconnected while sending to {user_id}")
            self.disconnect(user_id)
            return False
            
        except Exception as e:
            logger.error(f"❌ Error sending message to {user_id}: {str(e)}")
            self.disconnect(user_id)
            return False

    # ============= ADD THIS NEW METHOD =============
    
    def _serialize_message(self, message: Dict) -> Dict:
        """
        Serialize message for JSON transmission.
        Converts datetime objects to ISO format strings.
        
        Args:
            message: Message dictionary
            
        Returns:
            Serialized message dictionary
        """
        from datetime import datetime
        
        def serialize_value(value):
            """Recursively serialize values."""
            if isinstance(value, datetime):
                return value.isoformat()
            elif isinstance(value, dict):
                return {k: serialize_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [serialize_value(item) for item in value]
            else:
                return value
        
        return serialize_value(message)
    
    # =============================================
    
    async def send_personal_message_safe(
        self,
        user_id: str,
        message: Dict
    ) -> bool:
        """
        Send message with error handling (won't raise exceptions).
        
        Args:
            user_id: User ID
            message: Message dictionary
            
        Returns:
            True if sent successfully
        """
        try:
            return await self.send_personal_message(user_id, message)
        except Exception as e:
            logger.error(f"Safe send failed for {user_id}: {str(e)}")
            return False
    
    async def broadcast_to_users(
        self, 
        user_ids: Set[str], 
        message: Dict
    ) -> Dict[str, bool]:
        """
        Send message to multiple users.
        
        Args:
            user_ids: Set of user IDs
            message: Message dictionary
            
        Returns:
            Dictionary mapping user_id -> success status
        """
        results = {}
        
        for user_id in user_ids:
            success = await self.send_personal_message_safe(user_id, message)
            results[user_id] = success
        
        successful = sum(1 for success in results.values() if success)
        logger.debug(f"📢 Broadcast to {successful}/{len(user_ids)} users")
        
        return results
    
    # ==================== USER STATUS ====================
    
    def is_user_online(self, user_id: str) -> bool:
        """
        Check if user is connected.
        
        Args:
            user_id: User ID
            
        Returns:
            True if user is online
        """
        return user_id in self.active_connections
    
    def get_online_users(self) -> Set[str]:
        """
        Get set of online user IDs.
        
        Returns:
            Set of online user IDs
        """
        return set(self.active_connections.keys())
    
    def get_online_count(self) -> int:
        """
        Get count of online users.
        
        Returns:
            Number of online users
        """
        return len(self.active_connections)
    
    def get_last_disconnect_time(self, user_id: str) -> Optional[datetime]:
        """
        Get last disconnect time for user (for missed messages).
        
        Args:
            user_id: User ID
            
        Returns:
            Last disconnect datetime or None
        """
        return self.last_disconnect.get(user_id)
    
    def clear_disconnect_time(self, user_id: str) -> None:
        """
        Clear disconnect time after delivering missed messages.
        
        Args:
            user_id: User ID
        """
        if user_id in self.last_disconnect:
            del self.last_disconnect[user_id]
    
    def get_user_activity(self, user_id: str) -> Optional[datetime]:
        """
        Get last activity time for user.
        
        Args:
            user_id: User ID
            
        Returns:
            Last activity datetime or None
        """
        return self.last_activity.get(user_id)
    
    # ==================== HEARTBEAT ====================
    
    async def send_ping(self, user_id: str) -> bool:
        """
        Send ping to user for heartbeat check.
        
        Args:
            user_id: User ID
            
        Returns:
            True if ping sent successfully
        """
        from .types import WSPingMessage
        
        ping_msg = WSPingMessage()
        return await self.send_personal_message_safe(user_id, ping_msg.dict())
    
    async def send_pong(self, user_id: str) -> bool:
        """
        Send pong response to user.
        
        Args:
            user_id: User ID
            
        Returns:
            True if pong sent successfully
        """
        pong_msg = WSPongMessage()
        return await self.send_personal_message_safe(user_id, pong_msg.dict())
    
    # ==================== CLEANUP ====================
    
    async def cleanup_stale_connections(self, timeout_minutes: int = 10) -> int:
        """
        Cleanup connections with no recent activity.
        
        Args:
            timeout_minutes: Minutes of inactivity before cleanup
            
        Returns:
            Number of connections cleaned up
        """
        from datetime import timedelta
        
        now = datetime.utcnow()
        timeout = timedelta(minutes=timeout_minutes)
        stale_users = []
        
        for user_id, last_activity in self.last_activity.items():
            if now - last_activity > timeout:
                stale_users.append(user_id)
        
        for user_id in stale_users:
            await self._force_disconnect(user_id, reason="inactivity_timeout")
        
        if stale_users:
            logger.info(f"🧹 Cleaned up {len(stale_users)} stale connections")
        
        return len(stale_users)
    
    # ==================== STATISTICS ====================
    
    def get_connection_stats(self) -> Dict:
        """
        Get connection statistics.
        
        Returns:
            Statistics dictionary
        """
        return {
            "total_connections": len(self.active_connections),
            "online_users": list(self.active_connections.keys()),
            "tracked_disconnects": len(self.last_disconnect),
            "timestamp": datetime.utcnow().isoformat()
        }


# Global connection manager instance
manager = MessageConnectionManager()