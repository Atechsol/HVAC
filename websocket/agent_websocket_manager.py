# Backend/websocket/agent_websocket_manager.py

"""
Agent WebSocket Manager with IST timezone support.
Handles real-time communication with desktop agents.
"""

import json
import logging
from typing import Dict, Optional
from datetime import datetime
from fastapi import WebSocket, WebSocketDisconnect
from motor.motor_asyncio import AsyncIOMotorDatabase

from schemas.activity import ActivitySnapshotRequest, ClockOutRequest
from services.activity_tracker_service import ActivityTrackerService
from utils.timezone import now_ist, get_ist_date_string

logger = logging.getLogger(__name__)


class AgentConnectionManager:
    """Manages WebSocket connections for desktop agents"""
    
    def __init__(self):
        """Initialize connection manager"""
        self.active_connections: Dict[str, WebSocket] = {}
        self.agent_metadata: Dict[str, dict] = {}
        self.last_heartbeat: Dict[str, datetime] = {}
    
    async def connect(self, employee_id: str, websocket: WebSocket, employee_email: str):
        """
        Accept WebSocket connection for agent.
        Handles reconnections by closing old connection first.
        
        Args:
            employee_id: Employee ID (MongoDB ObjectId string)
            websocket: WebSocket connection
            employee_email: Employee email (for logging only)
        """
        # Check if agent already connected
        if employee_id in self.active_connections:
            old_websocket = self.active_connections[employee_id]
            logger.warning(f"[WS-MANAGER] ⚠️ Agent {employee_id} reconnecting, closing old connection")
            
            # Try to close old connection gracefully
            try:
                await old_websocket.close(code=1000, reason="Reconnecting from new session")
            except Exception as e:
                logger.error(f"[WS-MANAGER] Error closing old connection: {e}")
            
            # Clean up old connection
            self.disconnect(employee_id)
        
        # Store new connection
        self.active_connections[employee_id] = websocket
        self.last_heartbeat[employee_id] = now_ist()
        logger.info(f"[WS-MANAGER] ✅ Agent connected: {employee_email} (ID: {employee_id})")
        logger.info(f"[WS-MANAGER] Total unique online agents: {len(self.active_connections)}")
    
    def disconnect(self, employee_id: str):
        """
        Remove agent connection.
        
        Args:
            employee_id: Employee ID
        """
        if employee_id in self.active_connections:
            del self.active_connections[employee_id]
            if employee_id in self.last_heartbeat:
                del self.last_heartbeat[employee_id]
            if employee_id in self.agent_metadata:
                del self.agent_metadata[employee_id]
            logger.info(f"[WS] Agent disconnected: {employee_id}")
    
    async def send_message(self, employee_id: str, message: dict):
        """
        Send message to specific agent.
        
        Args:
            employee_id: Employee ID
            message: Message dict
        """
        websocket = self.active_connections.get(employee_id)
        if websocket:
            try:
                await websocket.send_json(message)
                logger.debug(f"[WS] Sent to {employee_id}: {message.get('type')}")
            except Exception as e:
                logger.error(f"[WS] Send error for {employee_id}: {e}")
                self.disconnect(employee_id)
    
    async def broadcast(self, message: dict, exclude: Optional[str] = None):
        """
        Broadcast message to all connected agents.
        
        Args:
            message: Message dict
            exclude: Employee ID to exclude from broadcast
        """
        disconnected = []
        
        for employee_id, websocket in self.active_connections.items():
            if employee_id == exclude:
                continue
            
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"[WS] Broadcast error for {employee_id}: {e}")
                disconnected.append(employee_id)
        
        # Clean up disconnected
        for employee_id in disconnected:
            self.disconnect(employee_id)
    
    def get_connected_agents(self) -> list:
        """Get list of connected agent IDs"""
        return list(self.active_connections.keys())
    
    def is_connected(self, employee_id: str) -> bool:
        """Check if agent is connected"""
        return employee_id in self.active_connections
    
    # ==================== NEW METHODS FOR COMPATIBILITY ====================
    
    def is_agent_online(self, employee_id: str) -> bool:
        """
        Check if agent is online.
        
        Args:
            employee_id: Employee ID
        
        Returns:
            bool: True if agent is connected
        """
        return employee_id in self.active_connections
    
    def update_heartbeat(self, employee_id: str):
        """Update last heartbeat time for agent"""
        self.last_heartbeat[employee_id] = now_ist()
    
    def update_agent_metadata(self, employee_id: str, metadata: dict):
        """Update agent metadata (version, platform, etc.)"""
        self.agent_metadata[employee_id] = {
            **metadata,
            "last_updated": now_ist().isoformat()
        }
    
    def get_agent_count(self) -> int:
        """Get number of online agents"""
        return len(self.active_connections)
    
    def get_online_agents(self) -> list:
        """Get list of online agents with details"""
        online = []
        for employee_id in self.active_connections.keys():
            online.append({
                "employee_id": employee_id,
                "last_heartbeat": self.last_heartbeat.get(employee_id, now_ist()).isoformat(),
                "metadata": self.agent_metadata.get(employee_id, {})
            })
        return online
    
    async def send_command(self, employee_id: str, command: str, params: dict = None) -> bool:
        """
        Send command to specific agent.
        
        Args:
            employee_id: Employee ID
            command: Command name (e.g., "start_tracking", "stop_tracking")
            params: Command parameters
        
        Returns:
            bool: True if sent successfully
        """
        websocket = self.active_connections.get(employee_id)
        if not websocket:
            logger.warning(f"[WS] Agent not online: {employee_id}")
            return False
        
        try:
            await websocket.send_json({
                "type": "command",
                "command": command,
                "params": params or {},
                "timestamp": now_ist().isoformat()
            })
            logger.info(f"[WS] Command '{command}' sent to {employee_id}")
            return True
        except Exception as e:
            logger.error(f"[WS] Error sending command to {employee_id}: {e}")
            return False
    
    async def send_notification(self, employee_id: str, notification: dict) -> bool:
        """
        Send notification to specific agent.
        
        Args:
            employee_id: Employee ID
            notification: Notification data
        
        Returns:
            bool: True if sent successfully
        """
        websocket = self.active_connections.get(employee_id)
        if not websocket:
            return False
        
        try:
            await websocket.send_json({
                "type": "notification",
                "data": notification,
                "timestamp": now_ist().isoformat()
            })
            logger.info(f"[WS] Notification sent to {employee_id}")
            return True
        except Exception as e:
            logger.error(f"[WS] Error sending notification to {employee_id}: {e}")
            return False



# Global connection manager
agent_manager = AgentConnectionManager()


class AgentWebSocketHandler:
    """Handles WebSocket messages from desktop agents"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Initialize WebSocket handler.
        
        Args:
            db: MongoDB database
        """
        self.db = db
        self.activity_service = ActivityTrackerService(db)
    
    async def handle_connection(
        self,
        websocket: WebSocket,
        employee_id: str,
        employee_email: str
    ):
        """
        Handle WebSocket connection lifecycle.
        
        Args:
            websocket: WebSocket connection
            employee_id: Employee MongoDB ObjectId
            employee_email: Employee email
        """
        await agent_manager.connect(employee_email, websocket)
        
        try:
            # Send connection confirmation (IST timestamp)
            await websocket.send_json({
                "type": "connected",
                "message": "Agent WebSocket connection established",
                "timestamp": now_ist().isoformat(),
                "employee_email": employee_email,
                "heartbeat_interval": 30,  # seconds
                "activity_interval": 60    # seconds
            })
            
            # Message loop
            while True:
                # Receive message from agent
                data = await websocket.receive_json()
                
                # Handle message
                await self.handle_message(
                    websocket=websocket,
                    employee_id=employee_id,
                    employee_email=employee_email,
                    message=data
                )
        
        except WebSocketDisconnect:
            logger.info(f"[WS] Agent disconnected normally: {employee_email}")
        
        except Exception as e:
            logger.error(f"[WS] Error handling connection for {employee_email}: {e}")
        
        finally:
            agent_manager.disconnect(employee_email)
    
    async def handle_message(
        self,
        websocket: WebSocket,
        employee_id: str,
        employee_email: str,
        message: dict
    ):
        """
        Handle incoming message from agent.
        
        Args:
            websocket: WebSocket connection
            employee_id: Employee ID
            employee_email: Employee email
            message: Message dict
        """
        message_type = message.get("type")
        
        logger.debug(f"[WS] Received from {employee_email}: {message_type}")
        
        try:
            if message_type == "heartbeat":
                await self.handle_heartbeat(websocket, employee_email, message)
            
            elif message_type == "activity":
                await self.handle_activity(websocket, employee_id, employee_email, message)
            
            elif message_type == "clockout":
                await self.handle_clockout(websocket, employee_id, employee_email, message)
            
            elif message_type == "metadata":
                await self.handle_metadata(websocket, employee_email, message)
            
            else:
                logger.warning(f"[WS] Unknown message type from {employee_email}: {message_type}")
                await websocket.send_json({
                    "type": "error",
                    "message": f"Unknown message type: {message_type}"
                })
        
        except Exception as e:
            logger.error(f"[WS] Error handling {message_type} for {employee_email}: {e}")
            await websocket.send_json({
                "type": "error",
                "message": f"Error processing {message_type}: {str(e)}"
            })
    
    async def handle_heartbeat(
        self,
        websocket: WebSocket,
        employee_email: str,
        message: dict
    ):
        """Handle heartbeat ping from agent"""
        await websocket.send_json({
            "type": "pong",
            "timestamp": now_ist().isoformat()
        })
    
    async def handle_activity(
        self,
        websocket: WebSocket,
        employee_id: str,
        employee_email: str,
        message: dict
    ):
        """
        Handle activity snapshot from agent.
        
        Args:
            websocket: WebSocket connection
            employee_id: Employee ID
            employee_email: Employee email
            message: Activity message
        """
        try:
            # Parse activity snapshot
            activity_data = message.get("data", {})
            snapshot = ActivitySnapshotRequest(**activity_data)
            
            # Process snapshot
            updated_session = await self.activity_service.process_activity_snapshot(
                employee_id=employee_id,
                employee_email=employee_email,
                snapshot=snapshot
            )
            
            # Send acknowledgment
            await websocket.send_json({
                "type": "activity_ack",
                "success": True,
                "message": "Activity data processed successfully",
                "timestamp": now_ist().isoformat(),
                "session_id": str(updated_session["_id"]),
                "session_number": updated_session["session_number"],
                "daily_cumulative": {
                    "total_active_seconds": updated_session["daily_cumulative"]["total_active_seconds"],
                    "total_mouse_movements": updated_session["daily_cumulative"]["total_mouse_movements"],
                    "total_sessions": updated_session["daily_cumulative"]["total_sessions"]
                }
            })
            
            logger.info(
                f"[WS] Activity processed for {employee_email}: "
                f"Session #{updated_session['session_number']}, "
                f"Snapshot #{updated_session['session_stats']['snapshot_count']}"
            )
        
        except Exception as e:
            logger.error(f"[WS] Activity processing error for {employee_email}: {e}")
            await websocket.send_json({
                "type": "activity_ack",
                "success": False,
                "message": f"Failed to process activity: {str(e)}",
                "timestamp": now_ist().isoformat()
            })
    
    async def handle_clockout(
        self,
        websocket: WebSocket,
        employee_id: str,
        employee_email: str,
        message: dict
    ):
        """
        Handle clock-out from agent.
        
        Args:
            websocket: WebSocket connection
            employee_id: Employee ID
            employee_email: Employee email
            message: Clock-out message
        """
        try:
            clockout_data = ClockOutRequest(**message)
            
            # Close session
            updated_session = await self.activity_service.clock_out_session(
                employee_id=employee_id,
                session_number=clockout_data.session_number,
                clockout_data=clockout_data
            )
            
            if updated_session:
                await websocket.send_json({
                    "type": "clockout_ack",
                    "success": True,
                    "message": "Clock-out successful",
                    "timestamp": now_ist().isoformat(),
                    "session_id": str(updated_session["_id"]),
                    "session_number": updated_session["session_number"]
                })
                
                logger.info(f"[WS] Clock-out successful for {employee_email}")
            else:
                await websocket.send_json({
                    "type": "clockout_ack",
                    "success": False,
                    "message": "No active session found",
                    "timestamp": now_ist().isoformat()
                })
        
        except Exception as e:
            logger.error(f"[WS] Clock-out error for {employee_email}: {e}")
            await websocket.send_json({
                "type": "clockout_ack",
                "success": False,
                "message": f"Clock-out failed: {str(e)}",
                "timestamp": now_ist().isoformat()
            })
    
    async def handle_metadata(
        self,
        websocket: WebSocket,
        employee_email: str,
        message: dict
    ):
        """Handle agent metadata (version, platform, etc.)"""
        metadata = message.get("data", {})
        logger.info(f"[WS] Agent metadata from {employee_email}: {metadata}")
        
        # Could store metadata in database if needed
        # For now, just acknowledge
        await websocket.send_json({
            "type": "metadata_ack",
            "success": True,
            "timestamp": now_ist().isoformat()
        })
    
    # ==================== SERVER-TO-AGENT COMMANDS ====================
    
    async def send_command(
        self,
        employee_email: str,
        command: str,
        params: Optional[dict] = None
    ):
        """
        Send command to agent.
        
        Args:
            employee_email: Employee email
            command: Command name (e.g., "start_tracking", "stop_tracking")
            params: Command parameters
        """
        await agent_manager.send_message(employee_email, {
            "type": "command",
            "command": command,
            "params": params or {},
            "timestamp": now_ist().isoformat()
        })
        
        logger.info(f"[WS] Sent command '{command}' to {employee_email}")
    
    async def send_notification(
        self,
        employee_email: str,
        notification_type: str,
        message: str,
        title: Optional[str] = None
    ):
        """
        Send notification to agent.
        
        Args:
            employee_email: Employee email
            notification_type: Type (info, warning, error, success)
            message: Notification message
            title: Notification title
        """
        await agent_manager.send_message(employee_email, {
            "type": "notification",
            "data": {
                "type": notification_type,
                "message": message,
                "title": title or "WorkNext",
                "timestamp": now_ist().isoformat()
            }
        })
        
        logger.info(f"[WS] Sent notification to {employee_email}: {message}")