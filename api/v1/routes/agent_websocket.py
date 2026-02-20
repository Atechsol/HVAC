# Backend/api/v1/routes/agent_websocket.py

"""
Agent WebSocket endpoint - Production-grade with proper error handling.
Uses NEW activity_sessions structure with safe message sending.
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from bson import ObjectId
from datetime import datetime, timedelta, timezone
import json
import logging

from core.security import decode_access_token
from db.mongo import get_database
from services.activity_tracker_service import ActivityTrackerService
from schemas.activity import ActivitySnapshotRequest, ClockOutRequest
from websocket.agent_websocket_manager import agent_manager
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["Agent WebSocket"])

# Indian Standard Time (IST = UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))

def now_ist() -> datetime:
    """Get current time in IST"""
    return datetime.now(IST)

def get_ist_date_string() -> str:
    """Get today's date in IST as YYYY-MM-DD string"""
    return now_ist().strftime("%Y-%m-%d")


async def safe_send_json(websocket: WebSocket, data: dict) -> bool:
    """
    Safely send JSON data through WebSocket with connection state check.
    
    Args:
        websocket: WebSocket connection
        data: Dictionary to send as JSON
        
    Returns:
        bool: True if sent successfully, False otherwise
    """
    try:
        # Check if connection is still open
        if websocket.client_state.name != "CONNECTED":
            logger.debug(f"[WS] Cannot send - connection state: {websocket.client_state.name}")
            return False
        
        await websocket.send_json(data)
        return True
        
    except RuntimeError as e:
        if "close message has been sent" in str(e):
            logger.debug("[WS] Connection already closed - message not sent")
        else:
            logger.warning(f"[WS] RuntimeError sending message: {e}")
        return False
        
    except WebSocketDisconnect:
        logger.debug("[WS] Client disconnected during send")
        return False
        
    except Exception as e:
        logger.error(f"[WS] Unexpected error sending message: {e}")
        return False


# ============= WEBSOCKET ENDPOINT =============

@router.websocket("/ws")
async def agent_websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for desktop monitoring agents.
    
    Connection URL: ws://localhost:8000/api/v1/agent/ws?token=<jwt_token>
    
    Features:
    - Safe message sending with connection state checks
    - Graceful error handling
    - Proper cleanup on disconnect
    - Activity session tracking with daily cumulative totals
    """
    
    employee_id = None
    employee_email = None
    db = None
    is_authenticated = False
    
    try:
        # ===== STEP 1: DATABASE CONNECTION =====
        db = await get_database()
        
        # ===== STEP 2: AUTHENTICATION =====
        query_params = dict(websocket.query_params)
        token = query_params.get("token")
        
        logger.info("[WS] WebSocket connection attempt")
        logger.info(f"[WS] Query params: {list(query_params.keys())}")
        
        if not token:
            logger.warning("[WS] No token provided")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        logger.info(f"[WS] Token received (length: {len(token)})")
        
        # Verify token
        payload = decode_access_token(token)
        logger.info(f"[WS] Token payload: {payload}")
        
        if not payload:
            logger.warning("[WS] Token decode failed")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        # Get user ID from token
        user_id_from_token = payload.get("sub")
        user_role = payload.get("role")
        
        logger.info(f"[WS] User ID from token: {user_id_from_token}")
        logger.info(f"[WS] Role from token: {user_role}")
        
        if not user_id_from_token:
            logger.warning("[WS] No user ID in token")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        # Get user from database
        try:
            user = await db.users.find_one({"_id": ObjectId(user_id_from_token)})
            logger.info(f"[WS] Database query result: {user is not None}")
        except Exception as e:
            logger.error(f"[WS] Database error: {e}")
            import traceback
            traceback.print_exc()
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        if not user:
            logger.error(f"[WS] User not found: {user_id_from_token}")
            user_count = await db.users.count_documents({})
            logger.error(f"[WS] Total users in database: {user_count}")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        logger.info(f"[WS] User found: {user.get('email')}")
        
        if not user.get("is_active", True):
            logger.warning(f"[WS] User inactive: {user.get('email')}")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        employee_email = user.get("email")
        employee_id = str(user["_id"])
        
        logger.info(f"[WS] SUCCESS - User authenticated: {employee_email} (ID: {employee_id})")
        
        # ===== STEP 3: ACCEPT CONNECTION =====
        await websocket.accept()
        is_authenticated = True
        logger.info(f"[WS] Connection accepted: {employee_email}")
        
        # ===== STEP 4: REGISTER WITH MANAGER =====
        await agent_manager.connect(employee_id, websocket, employee_email)
        logger.info(f"[WS] Agent registered in manager: {employee_id}")
        
        # ===== STEP 5: SEND CONNECTION CONFIRMATION =====
        await safe_send_json(websocket, {
            "type": "connected",
            "message": "Agent WebSocket connection established",
            "timestamp": now_ist().isoformat(),
            "employee_email": employee_email,
            "heartbeat_interval": 30,
            "activity_interval": 60
        })
        
        # ===== STEP 6: INITIALIZE ACTIVITY SERVICE =====
        activity_service = ActivityTrackerService(db)
        
        # ===== STEP 7: MAIN MESSAGE LOOP =====
        logger.info(f"[WS] Entering message loop for {employee_email}")
        
        while True:
            try:
                data = await websocket.receive_json()
                message_type = data.get("type")
                
                logger.debug(f"[WS] Received from {employee_email}: {message_type}")
                
                # ===== HEARTBEAT =====
                if message_type == "heartbeat":
                    await safe_send_json(websocket, {
                        "type": "pong",
                        "timestamp": now_ist().isoformat()
                    })
                
                # ===== ACTIVITY DATA =====
                elif message_type == "activity":
                    try:
                        activity_data = data.get("data", {})
                        
                        # Validate and convert to schema
                        snapshot = ActivitySnapshotRequest(**activity_data)
                        
                        # Process activity (database operation)
                        updated_session = await activity_service.process_activity_snapshot(
                            employee_id=employee_id,
                            employee_email=employee_email,
                            snapshot=snapshot
                        )
                        
                        # Send acknowledgment (with connection check)
                        ack_sent = await safe_send_json(websocket, {
                            "type": "activity_ack",
                            "success": True,
                            "message": "Activity data processed",
                            "timestamp": now_ist().isoformat(),
                            "session_id": str(updated_session["_id"]),
                            "session_number": updated_session["session_number"],
                            "daily_cumulative": {
                                "total_active_seconds": updated_session["daily_cumulative"]["total_active_seconds"],
                                "total_mouse_movements": updated_session["daily_cumulative"]["total_mouse_movements"],
                                "total_sessions": updated_session["daily_cumulative"]["total_sessions"]
                            }
                        })
                        
                        if ack_sent:
                            logger.info(f"[WS] Activity processed and ACK sent: {employee_email}")
                        else:
                            logger.warning(f"[WS] Activity processed but ACK failed (connection closed): {employee_email}")
                        
                    except Exception as e:
                        logger.error(f"[WS] Activity processing error: {e}")
                        import traceback
                        traceback.print_exc()
                        
                        # Try to send error (if connection still open)
                        await safe_send_json(websocket, {
                            "type": "activity_ack",
                            "success": False,
                            "message": f"Failed to process activity: {str(e)}",
                            "timestamp": now_ist().isoformat()
                        })
                
                # ===== CLOCKOUT SIGNAL =====
                elif message_type == "clockout":
                    try:
                        # Parse clockout data
                        clockout_data = ClockOutRequest(
                            employee_email=employee_email,
                            clockout_time=data.get("clockout_time", now_ist().isoformat()),
                            session_number=data.get("session_number", 1),
                            final_stats=data.get("final_stats", {})
                        )
                        
                        logger.info(f"[WS] Clockout signal received: {employee_email} (Session #{clockout_data.session_number})")
                        
                        # Process clockout (database operation)
                        updated_session = await activity_service.clock_out_session(
                            employee_id=employee_id,
                            session_number=clockout_data.session_number,
                            clockout_data=clockout_data
                        )
                        
                        # Prepare acknowledgment
                        if updated_session:
                            ack_message = {
                                "type": "clockout_ack",
                                "success": True,
                                "message": "Clock-out successful",
                                "timestamp": now_ist().isoformat(),
                                "session_id": str(updated_session["_id"]),
                                "session_number": updated_session["session_number"]
                            }
                            logger.info(f"[WS] Clockout processed successfully: {employee_email}")
                        else:
                            ack_message = {
                                "type": "clockout_ack",
                                "success": False,
                                "message": "No active session found",
                                "timestamp": now_ist().isoformat()
                            }
                            logger.warning(f"[WS] Clockout failed - no active session: {employee_email}")
                        
                        # Send acknowledgment (with connection check)
                        ack_sent = await safe_send_json(websocket, ack_message)
                        
                        if not ack_sent:
                            logger.warning(f"[WS] Clockout ACK not sent (connection closed): {employee_email}")
                        
                        # IMPORTANT: Give agent time to close gracefully
                        # Agent might close connection immediately after receiving ACK
                        # This is expected behavior - not an error
                        
                    except Exception as e:
                        logger.error(f"[WS] Clockout error: {e}")
                        import traceback
                        traceback.print_exc()
                        
                        # Try to send error
                        await safe_send_json(websocket, {
                            "type": "clockout_ack",
                            "success": False,
                            "message": f"Clock-out failed: {str(e)}",
                            "timestamp": now_ist().isoformat()
                        })
                
                # ===== METADATA =====
                elif message_type == "metadata":
                    metadata = data.get("data", {})
                    logger.info(f"[WS] Metadata from {employee_email}: {metadata}")
                    
                    await safe_send_json(websocket, {
                        "type": "metadata_ack",
                        "success": True,
                        "timestamp": now_ist().isoformat()
                    })
                
                # ===== ERROR REPORTING =====
                elif message_type == "error":
                    error_msg = data.get("message", "Unknown error")
                    logger.error(f"[WS] Agent error ({employee_email}): {error_msg}")
                
                # ===== UNKNOWN MESSAGE TYPE =====
                else:
                    logger.warning(f"[WS] Unknown message type: {message_type}")
                    await safe_send_json(websocket, {
                        "type": "error",
                        "message": f"Unknown message type: {message_type}"
                    })
            
            except WebSocketDisconnect:
                logger.info(f"[WS] Agent disconnected gracefully: {employee_email}")
                break
            
            except json.JSONDecodeError as e:
                logger.error(f"[WS] Invalid JSON from {employee_email}: {e}")
                # Try to send error (connection might still be open)
                await safe_send_json(websocket, {
                    "type": "error",
                    "message": "Invalid JSON format"
                })
            
            except Exception as e:
                logger.error(f"[WS] Message processing error for {employee_email}: {e}")
                import traceback
                traceback.print_exc()
                
                # Try to send error
                await safe_send_json(websocket, {
                    "type": "error",
                    "message": f"Server error: {str(e)}"
                })
    
    except WebSocketDisconnect:
        if is_authenticated:
            logger.info(f"[WS] Client disconnected during operation: {employee_email}")
        else:
            logger.info("[WS] Client disconnected before authentication")
    
    except Exception as e:
        logger.error(f"[WS] Fatal WebSocket error: {e}")
        import traceback
        traceback.print_exc()
        
        # Only try to send if authenticated and connection might be open
        if is_authenticated:
            await safe_send_json(websocket, {
                "type": "error",
                "message": f"Server error: {str(e)}"
            })
    
    finally:
        # ===== CLEANUP =====
        if employee_id:
            agent_manager.disconnect(employee_id)
            logger.info(f"[WS] Cleanup complete for: {employee_email}")
        
        # Try to close connection if still open
        try:
            if websocket.client_state.name == "CONNECTED":
                await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)
                logger.info(f"[WS] Connection closed gracefully: {employee_email}")
        except:
            pass  # Already closed or error during close - safe to ignore