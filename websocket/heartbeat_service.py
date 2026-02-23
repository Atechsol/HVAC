"""
Heartbeat Service
Manages WebSocket connection health checks.
Sends periodic pings and cleans up dead connections.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Optional
import logging

from .message_websocket_manager import MessageConnectionManager

logger = logging.getLogger(__name__)


class HeartbeatService:
    """
    Service for WebSocket connection health monitoring.
    Sends periodic pings and cleans up stale connections.
    """
    
    def __init__(
        self,
        connection_manager: MessageConnectionManager,
        ping_interval: int = 30,
        timeout_minutes: int = 5
    ):
        """
        Initialize heartbeat service.
        
        Args:
            connection_manager: WebSocket connection manager
            ping_interval: Seconds between ping messages
            timeout_minutes: Minutes of inactivity before connection cleanup
        """
        self.manager = connection_manager
        self.ping_interval = ping_interval
        self.timeout_minutes = timeout_minutes
        self._running = False
        self._task: Optional[asyncio.Task] = None
        logger.info(f"HeartbeatService initialized (ping every {ping_interval}s, timeout {timeout_minutes}m)")
    
    # ==================== SERVICE CONTROL ====================
    
    async def start(self) -> None:
        """Start the heartbeat service."""
        if self._running:
            logger.warning("HeartbeatService already running")
            return
        
        self._running = True
        self._task = asyncio.create_task(self._heartbeat_loop())
        logger.info("✅ HeartbeatService started")
    
    async def stop(self) -> None:
        """Stop the heartbeat service."""
        if not self._running:
            return
        
        self._running = False
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        logger.info("🛑 HeartbeatService stopped")
    
    # ==================== HEARTBEAT LOOP ====================
    
    async def _heartbeat_loop(self) -> None:
        """Main heartbeat loop."""
        logger.info("🫀 Heartbeat loop started")
        
        while self._running:
            try:
                await self._perform_heartbeat()
                await asyncio.sleep(self.ping_interval)
                
            except asyncio.CancelledError:
                logger.info("Heartbeat loop cancelled")
                break
                
            except Exception as e:
                logger.error(f"Error in heartbeat loop: {str(e)}")
                await asyncio.sleep(5)  # Brief pause before retry
    
    async def _perform_heartbeat(self) -> None:
        """Perform heartbeat checks on all connections."""
        try:
            online_users = self.manager.get_online_users()
            
            if not online_users:
                return
            
            logger.debug(f"🫀 Heartbeat check for {len(online_users)} connections")
            
            # Send pings to all online users
            ping_results = await self._send_pings(online_users)
            
            # Cleanup stale connections
            cleaned = await self.manager.cleanup_stale_connections(self.timeout_minutes)
            
            if cleaned > 0:
                logger.info(f"🧹 Cleaned up {cleaned} stale connections")
            
            # Log statistics
            successful_pings = sum(1 for success in ping_results.values() if success)
            if successful_pings < len(online_users):
                logger.warning(
                    f"⚠️ Only {successful_pings}/{len(online_users)} pings successful"
                )
        
        except Exception as e:
            logger.error(f"Error performing heartbeat: {str(e)}")
    
    async def _send_pings(self, user_ids: set) -> dict:
        """
        Send ping to all specified users.
        
        Args:
            user_ids: Set of user IDs
            
        Returns:
            Dictionary mapping user_id -> success status
        """
        results = {}
        
        for user_id in user_ids:
            try:
                success = await self.manager.send_ping(user_id)
                results[user_id] = success
                
                if not success:
                    logger.debug(f"Failed to ping user {user_id}")
            
            except Exception as e:
                logger.error(f"Error pinging user {user_id}: {str(e)}")
                results[user_id] = False
        
        return results
    
    # ==================== CONNECTION HEALTH ====================
    
    def check_connection_health(self, user_id: str) -> dict:
        """
        Check health of a specific connection.
        
        Args:
            user_id: User ID
            
        Returns:
            Health status dictionary
        """
        is_online = self.manager.is_user_online(user_id)
        last_activity = self.manager.get_user_activity(user_id)
        
        status = {
            "user_id": user_id,
            "is_online": is_online,
            "last_activity": last_activity.isoformat() if last_activity else None,
            "health": "unknown"
        }
        
        if not is_online:
            status["health"] = "offline"
            return status
        
        if last_activity:
            inactive_seconds = (datetime.utcnow() - last_activity).total_seconds()
            
            if inactive_seconds < self.ping_interval * 2:
                status["health"] = "healthy"
            elif inactive_seconds < self.timeout_minutes * 60:
                status["health"] = "idle"
            else:
                status["health"] = "stale"
            
            status["inactive_seconds"] = inactive_seconds
        
        return status
    
    def get_all_connection_health(self) -> list:
        """
        Get health status of all connections.
        
        Returns:
            List of health status dictionaries
        """
        online_users = self.manager.get_online_users()
        return [self.check_connection_health(user_id) for user_id in online_users]
    
    # ==================== STATISTICS ====================
    
    def get_heartbeat_stats(self) -> dict:
        """
        Get heartbeat service statistics.
        
        Returns:
            Statistics dictionary
        """
        online_users = self.manager.get_online_users()
        health_statuses = self.get_all_connection_health()
        
        health_counts = {
            "healthy": 0,
            "idle": 0,
            "stale": 0,
            "offline": 0
        }
        
        for status in health_statuses:
            health = status.get("health", "unknown")
            if health in health_counts:
                health_counts[health] += 1
        
        return {
            "is_running": self._running,
            "ping_interval": self.ping_interval,
            "timeout_minutes": self.timeout_minutes,
            "total_connections": len(online_users),
            "health_distribution": health_counts,
            "timestamp": datetime.utcnow().isoformat()
        }