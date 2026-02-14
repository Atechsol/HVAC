# Backend/services/agent_websocket_manager.py

from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict, Optional, Any
import json
import logging
import asyncio
from datetime import datetime

logger = logging.getLogger(__name__)

class AgentConnectionManager:
    """
    Manages WebSocket connections for desktop monitoring agents.
    Separate from user WebSocket manager to handle agent-specific logic.
    """
    
    def __init__(self):
        # employee_id -> WebSocket connection
        self.active_agents: Dict[str, WebSocket] = {}
        
        # employee_id -> agent metadata
        self.agent_metadata: Dict[str, dict] = {}
        
        # Heartbeat tracking
        self.last_heartbeat: Dict[str, datetime] = {}
    
    async def connect(self, employee_id: str, websocket: WebSocket, employee_email: str):
        """Accept WebSocket connection from agent"""
        await websocket.accept()
        
        self.active_agents[employee_id] = websocket
        self.agent_metadata[employee_id] = {
            "email": employee_email,
            "connected_at": datetime.utcnow(),
            "version": None,
            "platform": None
        }
        self.last_heartbeat[employee_id] = datetime.utcnow()
        
        logger.info(f"🔌 Agent connected: {employee_email} (ID: {employee_id})")
        
        # Send connection confirmation
        await self.send_to_agent(employee_id, {
            "type": "connected",
            "message": "Agent WebSocket connection established",
            "timestamp": datetime.utcnow().isoformat(),
            "heartbeat_interval": 30,  # seconds
            "activity_interval": 60    # seconds
        })
    
    def disconnect(self, employee_id: str):
        """Remove agent connection"""
        if employee_id in self.active_agents:
            email = self.agent_metadata.get(employee_id, {}).get("email", "Unknown")
            del self.active_agents[employee_id]
            del self.agent_metadata[employee_id]
            
            if employee_id in self.last_heartbeat:
                del self.last_heartbeat[employee_id]
            
            logger.info(f"🔌 Agent disconnected: {email} (ID: {employee_id})")
    
    async def send_to_agent(self, employee_id: str, message: dict):
        """Send message to specific agent"""
        if employee_id in self.active_agents:
            try:
                await self.active_agents[employee_id].send_json(message)
                logger.debug(f"📤 Sent to agent {employee_id}: {message.get('type')}")
                return True
            except Exception as e:
                logger.error(f"❌ Error sending to agent {employee_id}: {e}")
                self.disconnect(employee_id)
                return False
        return False
    
    async def broadcast_to_agents(self, employee_ids: list, message: dict):
        """Send message to multiple agents"""
        results = []
        for employee_id in employee_ids:
            result = await self.send_to_agent(employee_id, message)
            results.append(result)
        return results
    
    async def broadcast_to_all(self, message: dict):
        """Send message to all connected agents"""
        disconnected = []
        for employee_id in list(self.active_agents.keys()):
            try:
                await self.active_agents[employee_id].send_json(message)
            except Exception as e:
                logger.error(f"❌ Broadcast error for agent {employee_id}: {e}")
                disconnected.append(employee_id)
        
        # Clean up disconnected agents
        for employee_id in disconnected:
            self.disconnect(employee_id)
    
    def update_heartbeat(self, employee_id: str):
        """Update last heartbeat timestamp"""
        self.last_heartbeat[employee_id] = datetime.utcnow()
    
    def is_agent_online(self, employee_id: str) -> bool:
        """Check if agent is connected"""
        return employee_id in self.active_agents
    
    def get_online_agents(self) -> Dict[str, dict]:
        """Get all online agents with metadata"""
        return {
            emp_id: {
                **self.agent_metadata[emp_id],
                "last_heartbeat": self.last_heartbeat.get(emp_id)
            }
            for emp_id in self.active_agents.keys()
        }
    
    def get_agent_count(self) -> int:
        """Get count of connected agents"""
        return len(self.active_agents)
    
    async def send_notification(self, employee_id: str, notification: dict):
        """Send notification to agent"""
        message = {
            "type": "notification",
            "data": notification,
            "timestamp": datetime.utcnow().isoformat()
        }
        return await self.send_to_agent(employee_id, message)
    
    async def send_command(self, employee_id: str, command: str, params: dict = None):
        """Send command to agent (pause, resume, update_config, etc.)"""
        message = {
            "type": "command",
            "command": command,
            "params": params or {},
            "timestamp": datetime.utcnow().isoformat()
        }
        return await self.send_to_agent(employee_id, message)
    
    async def handle_activity_data(self, employee_id: str, activity_data: dict, db):
        """Handle activity data received from agent"""
        try:
            # Add metadata
            activity_data["received_at"] = datetime.utcnow()
            
            # Store in database
            result = await db.activities.insert_one(activity_data)
            
            logger.info(f"✅ Activity data saved for agent {employee_id}")
            
            # Send acknowledgment
            await self.send_to_agent(employee_id, {
                "type": "activity_ack",
                "success": True,
                "message": "Activity data received",
                "timestamp": datetime.utcnow().isoformat()
            })
            
            return True
        except Exception as e:
            logger.error(f"❌ Failed to save activity data: {e}")
            
            # Send error response
            await self.send_to_agent(employee_id, {
                "type": "activity_ack",
                "success": False,
                "message": str(e),
                "timestamp": datetime.utcnow().isoformat()
            })
            
            return False
    
    def update_agent_metadata(self, employee_id: str, metadata: dict):
        """Update agent metadata (version, platform, etc.)"""
        if employee_id in self.agent_metadata:
            self.agent_metadata[employee_id].update(metadata)

# Global agent connection manager instance
agent_manager = AgentConnectionManager()