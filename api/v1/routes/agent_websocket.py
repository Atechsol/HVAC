# Backend/api/v1/routes/agent_websocket.py

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, status
from fastapi.exceptions import HTTPException
from api.v1.deps import get_current_super_admin, get_current_user
from websocket.agent_websocket_manager import agent_manager
from core.security import decode_access_token
from db.mongo import get_database
from datetime import datetime, timedelta, timezone
from bson import ObjectId
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["Agent WebSocket"])

# Indian Standard Time (IST = UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))

def now_ist() -> datetime:
    """Get current time in IST"""
    return datetime.now(IST)

def today_ist_str() -> str:
    """Get today's date in IST as YYYY-MM-DD string"""
    return now_ist().strftime("%Y-%m-%d")

# ============= WEBSOCKET ENDPOINT =============

@router.websocket("/ws")
async def agent_websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for desktop monitoring agents.
    
    Connection URL: ws://localhost:8000/api/v1/agent/ws?token=<jwt_token>
    
    Handles message types:
    - heartbeat: Keep-alive ping
    - activity: Activity data submission
    - clockout: Session end signal
    - metadata: Agent version/platform info
    """
    
    employee_id = None
    db = None
    
    try:
        # Get database connection directly
        db = await get_database()
        
        # Get token from query params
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
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        if not user:
            logger.warning(f"[WS] User not found: {user_id_from_token}")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        logger.info(f"[WS] User found: {user.get('email')}")
        
        if not user.get("is_active", True):
            logger.warning(f"[WS] User inactive: {user.get('email')}")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        employee_email = user.get("email")
        employee_id = str(user["_id"])
        
        logger.info(f"[WS] User authenticated: {employee_email}")
        
        # Allow all roles for testing
        allowed_roles = ["super_admin", "employee", "team_lead"]
        if user.get("role") not in allowed_roles:
            logger.warning(f"[WS] Invalid role: {user.get('role')}")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        # Accept connection
        logger.info("[WS] Accepting WebSocket connection...")
        await agent_manager.connect(employee_id, websocket, employee_email)
        logger.info("[WS] Connection accepted")
        
        # Main message loop
        while True:
            try:
                data = await websocket.receive_json()
                message_type = data.get("type")
                
                logger.debug(f"[WS] Received message: {message_type}")
                
                # ===== HEARTBEAT =====
                if message_type == "heartbeat":
                    agent_manager.update_heartbeat(employee_id)
                    await websocket.send_json({
                        "type": "pong",
                        "timestamp": now_ist().isoformat()
                    })
                
                # ===== ACTIVITY DATA =====
                elif message_type == "activity":
                    activity_data = data.get("data", {})
                    activity_data["employee_id"] = employee_id
                    activity_data["employee_email"] = employee_email
                    
                    # Process activity data through standard endpoint logic
                    success = await process_activity_snapshot(
                        employee_id,
                        employee_email,
                        activity_data,
                        db
                    )
                    
                    # Send acknowledgment
                    await websocket.send_json({
                        "type": "activity_ack",
                        "success": success,
                        "timestamp": now_ist().isoformat()
                    })
                
                # ===== CLOCKOUT SIGNAL =====
                elif message_type == "clockout":
                    clockout_data = data.get("data") or data
                    session_number = clockout_data.get("session_number", 1)
                    
                    logger.info(f"[WS] Clockout signal received: {employee_email} (Session #{session_number})")
                    
                    # Process clockout
                    success = await process_clockout(
                        employee_id,
                        employee_email,
                        clockout_data,
                        db
                    )
                    
                    # Send acknowledgment
                    await websocket.send_json({
                        "type": "clockout_ack",
                        "success": success,
                        "message": "Clockout recorded" if success else "Clockout failed",
                        "timestamp": now_ist().isoformat()
                    })
                    
                    logger.info(f"[WS] Clockout processed: {employee_email}")
                
                # ===== METADATA =====
                elif message_type == "metadata":
                    metadata = data.get("data", {})
                    agent_manager.update_agent_metadata(employee_id, metadata)
                    logger.info(f"[WS] Metadata updated: {employee_email}")
                
                # ===== ERROR REPORTING =====
                elif message_type == "error":
                    error_msg = data.get("message", "Unknown error")
                    logger.error(f"[WS] Agent error ({employee_email}): {error_msg}")
                
                # ===== UNKNOWN MESSAGE TYPE =====
                else:
                    logger.warning(f"[WS] Unknown message type: {message_type}")
                    await websocket.send_json({
                        "type": "error",
                        "message": f"Unknown message type: {message_type}"
                    })
            
            except WebSocketDisconnect:
                logger.info(f"[WS] Agent disconnected: {employee_email}")
                break
            
            except json.JSONDecodeError as e:
                logger.error(f"[WS] Invalid JSON: {e}")
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid JSON format"
                })
            
            except Exception as e:
                logger.error(f"[WS] Message processing error: {e}")
                import traceback
                traceback.print_exc()
                await websocket.send_json({
                    "type": "error",
                    "message": str(e)
                })
    
    except Exception as e:
        logger.error(f"[WS] WebSocket error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        if employee_id:
            agent_manager.disconnect(employee_id)
            logger.info(f"[WS] Cleanup complete for: {employee_id}")

# ============= MESSAGE PROCESSING HELPERS =============

async def process_activity_snapshot(
    employee_id: str,
    employee_email: str,
    activity_data: dict,
    db
) -> bool:
    """
    Process activity snapshot data.
    Integrates with activity tracking endpoints.
    """
    try:
        # Parse timestamp (convert to IST)
        timestamp_str = activity_data.get("timestamp")
        try:
            timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            timestamp_ist = timestamp.astimezone(IST)
        except:
            timestamp_ist = now_ist()
        
        today = today_ist_str()
        session_number = activity_data.get("session_number", 1)
                # Update session with new data
        is_partial = activity_data.get("is_partial", False)
        
        # Prepare $set operation
        set_data = {
            "last_activity_time": timestamp_ist,
            "session_stats.total_active_seconds": activity_data.get("active_time_seconds", 0),
            "session_stats.total_idle_seconds": activity_data.get("idle_time_seconds", 0),
            "session_stats.total_mouse_movements": activity_data.get("total_mouse_movements", 0),
            "session_stats.total_key_presses": activity_data.get("total_key_presses", 0),
            "updated_at": now_ist()
        }
        
        # Prepare update document with $set
        update_document = {"$set": set_data}
        
        # Add $inc if needed (separate from $set)
        if not is_partial or (is_partial and activity_data.get("active_time", 0) > 30):
            update_document["$inc"] = {"session_stats.snapshot_count": 1}
        
        await db.activity_sessions.update_one(
            {"_id": active_session["_id"]},
            update_document
        )
        
        # Merge application data
        await merge_application_data(
            active_session["_id"],
            activity_data.get("applications", []),
            timestamp_ist,
            db
        )
        
        # Update daily summary
        await update_daily_summary(employee_id, employee_email, today, db)
        
        logger.info(f"[WS] Activity snapshot processed: {employee_email} (partial={is_partial})")
        return True
        
    except Exception as e:
        logger.error(f"[WS] Error processing activity: {e}")
        import traceback
        traceback.print_exc()
        return False

async def process_clockout(
    employee_id: str,
    employee_email: str,
    clockout_data: dict,
    db
) -> bool:
    """
    Process clockout signal from agent.
    Marks session as ended.
    """
    try:
        today = today_ist_str()
        session_number = clockout_data.get("session_number", 1)
        
        # Parse clockout time
        try:
            clockout_time = datetime.fromisoformat(clockout_data["clockout_time"])
            clockout_time_ist = clockout_time.astimezone(IST)
        except:
            clockout_time_ist = now_ist()
        
        # Find active session
        session = await db.activity_sessions.find_one({
            "employee_id": employee_id,
            "date": today,
            "session_number": session_number,
            "status": "active"
        })
        
        if not session:
            logger.warning(f"[WS] No active session found for clockout: {employee_email}")
            return False
        
        # Mark session as ended
        await db.activity_sessions.update_one(
            {"_id": session["_id"]},
            {
                "$set": {
                    "clock_out_time": clockout_time_ist,
                    "status": "ended",
                    "updated_at": now_ist()
                }
            }
        )
        
        # Update daily summary
        await update_daily_summary(employee_id, employee_email, today, db)
        
        logger.info(f"[WS] Clockout recorded: {employee_email} (Session #{session_number})")
        return True
        
    except Exception as e:
        logger.error(f"[WS] Error processing clockout: {e}")
        import traceback
        traceback.print_exc()
        return False

async def merge_application_data(session_id: ObjectId, applications: list, timestamp: datetime, db):
    """Merge application data into session"""
    session = await db.activity_sessions.find_one({"_id": session_id})
    if not session:
        return
    
    existing_apps = {app["application"]: app for app in session.get("applications", [])}
    
    for app_data in applications:
        app_name = app_data.get("application")
        if not app_name:
            continue
        
        if app_name in existing_apps:
            existing_apps[app_name]["total_time_seconds"] += app_data.get("time_spent_seconds", 0)
            existing_apps[app_name]["total_mouse_movements"] += app_data.get("mouse_movements", 0)
            existing_apps[app_name]["total_key_presses"] += app_data.get("key_presses", 0)
            existing_apps[app_name]["last_seen"] = timestamp
            
            if app_data.get("window_title"):
                if "window_titles" not in existing_apps[app_name]:
                    existing_apps[app_name]["window_titles"] = []
                if app_data["window_title"] not in existing_apps[app_name]["window_titles"]:
                    existing_apps[app_name]["window_titles"].append(app_data["window_title"])
            
            if app_data.get("url"):
                if "urls" not in existing_apps[app_name]:
                    existing_apps[app_name]["urls"] = []
                if app_data["url"] not in existing_apps[app_name]["urls"]:
                    existing_apps[app_name]["urls"].append(app_data["url"])
        else:
            new_app = {
                "application": app_name,
                "total_time_seconds": app_data.get("time_spent_seconds", 0),
                "total_mouse_movements": app_data.get("mouse_movements", 0),
                "total_key_presses": app_data.get("key_presses", 0),
                "window_titles": [app_data["window_title"]] if app_data.get("window_title") else [],
                "urls": [app_data["url"]] if app_data.get("url") else [],
                "last_seen": timestamp
            }
            existing_apps[app_name] = new_app
    
    await db.activity_sessions.update_one(
        {"_id": session_id},
        {"$set": {"applications": list(existing_apps.values())}}
    )

async def update_daily_summary(employee_id: str, employee_email: str, date_str: str, db):
    """Update daily summary by aggregating all sessions"""
    from core.performance_config import config
    
    def is_productive_app(app_name: str) -> bool:
        app_lower = app_name.lower()
        return any(productive.lower() in app_lower for productive in config.PRODUCTIVE_APPS)
    
    sessions = await db.activity_sessions.find({
        "employee_id": employee_id,
        "date": date_str
    }).to_list(length=None)
    
    if not sessions:
        return
    
    total_active = sum(s.get("session_stats", {}).get("total_active_seconds", 0) for s in sessions)
    total_idle = sum(s.get("session_stats", {}).get("total_idle_seconds", 0) for s in sessions)
    total_mouse = sum(s.get("session_stats", {}).get("total_mouse_movements", 0) for s in sessions)
    total_keys = sum(s.get("session_stats", {}).get("total_key_presses", 0) for s in sessions)
    
    app_map = {}
    for session in sessions:
        for app in session.get("applications", []):
            app_name = app["application"]
            if app_name in app_map:
                app_map[app_name]["total_time_seconds"] += app["total_time_seconds"]
                app_map[app_name]["total_mouse_movements"] += app["total_mouse_movements"]
                app_map[app_name]["total_key_presses"] += app["total_key_presses"]
                if session["session_number"] not in app_map[app_name]["sessions_used"]:
                    app_map[app_name]["sessions_used"].append(session["session_number"])
            else:
                app_map[app_name] = {
                    "application": app_name,
                    "total_time_seconds": app["total_time_seconds"],
                    "total_mouse_movements": app["total_mouse_movements"],
                    "total_key_presses": app["total_key_presses"],
                    "percentage_of_active_time": 0.0,
                    "sessions_used": [session["session_number"]]
                }
    
    for app in app_map.values():
        if total_active > 0:
            app["percentage_of_active_time"] = round(
                (app["total_time_seconds"] / total_active) * 100, 2
            )
    
    productive_time = sum(
        app["total_time_seconds"]
        for app in app_map.values()
        if is_productive_app(app["application"])
    )
    unproductive_time = total_active - productive_time
    
    first_clock_in = min((s["clock_in_time"] for s in sessions), default=now_ist())
    last_clock_out = max(
        (s["clock_out_time"] for s in sessions if s.get("clock_out_time")),
        default=now_ist()
    )
    
    await db.activity_daily_summary.update_one(
        {"employee_id": employee_id, "date": date_str},
        {
            "$set": {
                "employee_email": employee_email,
                "total_sessions": len(sessions),
                "total_active_seconds": total_active,
                "total_idle_seconds": total_idle,
                "total_mouse_movements": total_mouse,
                "total_key_presses": total_keys,
                "applications": list(app_map.values()),
                "productive_time_seconds": productive_time,
                "unproductive_time_seconds": unproductive_time,
                "productivity_percentage": round(
                    (productive_time / total_active * 100) if total_active > 0 else 0, 2
                ),
                "first_clock_in": first_clock_in,
                "last_clock_out": last_clock_out,
                "last_updated": now_ist()
            }
        },
        upsert=True
    )

# ============= REST ENDPOINTS =============

@router.post("/command/{employee_id}")
async def send_command_to_agent(
    employee_id: str,
    command: str,
    params: dict = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Send command to specific agent (CEO only)"""
    
    if not agent_manager.is_agent_online(employee_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent is not online"
        )
    
    success = await agent_manager.send_command(employee_id, command, params or {})
    
    return {
        "success": success,
        "message": f"Command '{command}' sent to agent" if success else "Failed to send command"
    }

@router.post("/notify/{employee_id}")
async def send_notification_to_agent(
    employee_id: str,
    notification: dict,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Send notification to specific agent"""
    
    if not agent_manager.is_agent_online(employee_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent is not online"
        )
    
    success = await agent_manager.send_notification(employee_id, notification)
    
    return {
        "success": success,
        "message": "Notification sent" if success else "Failed to send notification"
    }

@router.get("/online")
async def get_online_agents(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get list of online agents (CEO only)"""
    
    return {
        "count": agent_manager.get_agent_count(),
        "agents": agent_manager.get_online_agents()
    }