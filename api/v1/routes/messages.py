from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from api.v1.deps import get_current_user, get_database
from schemas.message import (
    MessageCreate, MessageResponse, MessageThreadResponse, 
    ConversationResponse, WebSocketMessage
)
from services.websocket_manager import manager
from bson import ObjectId
from typing import List, Optional
from datetime import datetime
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/messages", tags=["Messages"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db):
    """Get user details"""
    try:
        return await db.users.find_one({"_id": ObjectId(user_id)})
    except:
        return None

async def get_task_details(task_id: str, db):
    """Get task details"""
    try:
        task = await db.tasks.find_one({"_id": ObjectId(task_id)})
        return task
    except:
        return None

async def get_project_details(project_id: str, db):
    """Get project details"""
    try:
        return await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        return None

async def build_message_response(message: dict, db) -> MessageResponse:
    """Build message response with user names and context"""
    from_user = await get_user_details(message["from_user"], db)
    to_user = await get_user_details(message["to_user"], db)
    
    # Get context details
    task_title = None
    if message.get("task_id"):
        task = await get_task_details(message["task_id"], db)
        task_title = task["title"] if task else None
    
    project_name = None
    if message.get("project_id"):
        project = await get_project_details(message["project_id"], db)
        project_name = project["project_name"] if project else None
    
    # Count replies
    reply_count = 0
    if not message.get("parent_message_id"):  # Only for root messages
        reply_count = await db.messages.count_documents({
            "thread_root_id": str(message["_id"]),
            "is_deleted": False
        })
    
    return MessageResponse(
        id=str(message["_id"]),
        from_user=message["from_user"],
        from_user_name=from_user["full_name"] if from_user else "Unknown",
        to_user=message["to_user"],
        to_user_name=to_user["full_name"] if to_user else "Unknown",
        content=message["content"],
        task_id=message.get("task_id"),
        task_title=task_title,
        project_id=message.get("project_id"),
        project_name=project_name,
        leave_request_id=message.get("leave_request_id"),
        checkpoint_id=message.get("checkpoint_id"),
        parent_message_id=message.get("parent_message_id"),
        thread_root_id=message.get("thread_root_id"),
        reply_count=reply_count,
        is_read=message["is_read"],
        read_at=message.get("read_at"),
        created_at=message["created_at"],
        updated_at=message.get("updated_at")
    )

# ============= WEBSOCKET ENDPOINT =============

@router.websocket("/ws/{token}")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str,
    db = Depends(get_database)
):
    """
    WebSocket endpoint for real-time messaging.
    Client connects with bearer token in URL.
    """
    
    # Authenticate user from token
    from core.security import decode_access_token
    payload = decode_access_token(token)
    
    if not payload:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    
    user_id = payload.get("sub")
    
    # Verify user exists and is active
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user or not user.get("is_active"):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    
    # Connect user
    await manager.connect(user_id, websocket)
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            
            # Handle different message types
            message_type = data.get("type")
            
            if message_type == "ping":
                # Keepalive
                await manager.send_personal_message(user_id, {
                    "type": "pong",
                    "timestamp": now_ist().isoformat()
                })
            
            elif message_type == "typing":
                # Notify recipient that user is typing
                recipient_id = data.get("to_user")
                if recipient_id:
                    await manager.send_personal_message(recipient_id, {
                        "type": "typing",
                        "from_user": user_id,
                        "from_user_name": user["full_name"]
                    })
            
            elif message_type == "read":
                # Mark message as read
                message_id = data.get("message_id")
                if message_id:
                    await db.messages.update_one(
                        {"_id": ObjectId(message_id), "to_user": user_id},
                        {"$set": {"is_read": True, "read_at": now_ist()}}
                    )
                    
                    # Notify sender that message was read
                    message = await db.messages.find_one({"_id": ObjectId(message_id)})
                    if message:
                        await manager.send_personal_message(message["from_user"], {
                            "type": "message_read",
                            "message_id": message_id,
                            "read_by": user_id,
                            "read_at": now_ist().isoformat()
                        })
    
    except WebSocketDisconnect:
        manager.disconnect(user_id)

# ============= REST API ENDPOINTS =============

@router.post("/send", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    message_data: MessageCreate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Send a message to another user.
    Automatically sent via WebSocket if recipient is online.
    """
    
    # Verify recipient exists
    recipient = await get_user_details(message_data.to_user, db)
    if not recipient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recipient not found"
        )
    
    # Create message
    new_message = {
        "from_user": str(current_user["_id"]),
        "to_user": message_data.to_user,
        "content": message_data.content,
        "task_id": message_data.task_id,
        "project_id": message_data.project_id,
        "leave_request_id": message_data.leave_request_id,
        "checkpoint_id": message_data.checkpoint_id,
        "parent_message_id": message_data.parent_message_id,
        "thread_root_id": None,
        "is_read": False,
        "read_at": None,
        "created_at": now_ist(),
        "updated_at": None,
        "is_deleted": False,
        "deleted_at": None
    }
    
    # Set thread root
    if message_data.parent_message_id:
        # This is a reply
        parent = await db.messages.find_one({"_id": ObjectId(message_data.parent_message_id)})
        if parent:
            # Use parent's thread_root_id if it exists, otherwise parent is the root
            new_message["thread_root_id"] = parent.get("thread_root_id") or str(parent["_id"])
    
    result = await db.messages.insert_one(new_message)
    message_id = str(result.inserted_id)
    
    # Build response
    created_message = await db.messages.find_one({"_id": result.inserted_id})
    message_response = await build_message_response(created_message, db)
    
    # Send via WebSocket if recipient is online
    if manager.is_user_online(message_data.to_user):
        await manager.send_personal_message(message_data.to_user, {
            "type": "new_message",
            "message": message_response.dict()
        })
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "message_sent",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "message_id": message_id,
            "to_user": message_data.to_user,
            "has_context": bool(message_data.task_id or message_data.project_id or message_data.leave_request_id)
        },
        "timestamp": now_ist()
    })
    
    return message_response

@router.get("/inbox", response_model=List[MessageResponse])
async def get_inbox(
    unread_only: bool = False,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get messages received by current user"""
    
    query = {
        "to_user": str(current_user["_id"]),
        "is_deleted": False,
        "parent_message_id": None  # Only root messages (not replies)
    }
    
    if unread_only:
        query["is_read"] = False
    
    messages = await db.messages.find(query).sort("created_at", -1).limit(limit).to_list(length=None)
    
    result = []
    for message in messages:
        result.append(await build_message_response(message, db))
    
    return result

@router.get("/sent", response_model=List[MessageResponse])
async def get_sent_messages(
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get messages sent by current user"""
    
    messages = await db.messages.find({
        "from_user": str(current_user["_id"]),
        "is_deleted": False,
        "parent_message_id": None  # Only root messages
    }).sort("created_at", -1).limit(limit).to_list(length=None)
    
    result = []
    for message in messages:
        result.append(await build_message_response(message, db))
    
    return result

@router.get("/conversations", response_model=List[ConversationResponse])
async def get_conversations(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get list of conversations (unique users current user has messaged with)"""
    
    # Get all users current user has exchanged messages with
    sent_to = await db.messages.distinct("to_user", {
        "from_user": str(current_user["_id"]),
        "is_deleted": False
    })
    
    received_from = await db.messages.distinct("from_user", {
        "to_user": str(current_user["_id"]),
        "is_deleted": False
    })
    
    # Combine and deduplicate
    all_users = list(set(sent_to + received_from))
    
    conversations = []
    for other_user_id in all_users:
        # Get last message between users
        last_message = await db.messages.find_one({
            "$or": [
                {"from_user": str(current_user["_id"]), "to_user": other_user_id},
                {"from_user": other_user_id, "to_user": str(current_user["_id"])}
            ],
            "is_deleted": False
        }, sort=[("created_at", -1)])
        
        if not last_message:
            continue
        
        # Count unread messages from this user
        unread_count = await db.messages.count_documents({
            "from_user": other_user_id,
            "to_user": str(current_user["_id"]),
            "is_read": False,
            "is_deleted": False
        })
        
        # Count total messages
        total_messages = await db.messages.count_documents({
            "$or": [
                {"from_user": str(current_user["_id"]), "to_user": other_user_id},
                {"from_user": other_user_id, "to_user": str(current_user["_id"])}
            ],
            "is_deleted": False
        })
        
        # Get other user details
        other_user = await get_user_details(other_user_id, db)
        if not other_user:
            continue
        
        conversations.append(ConversationResponse(
            other_user_id=other_user_id,
            other_user_name=other_user["full_name"],
            last_message=await build_message_response(last_message, db),
            unread_count=unread_count,
            total_messages=total_messages
        ))
    
    # Sort by last message time
    conversations.sort(key=lambda x: x.last_message.created_at, reverse=True)
    
    return conversations

@router.get("/thread/{message_id}", response_model=MessageThreadResponse)
async def get_message_thread(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get message thread (root message + all replies)"""
    
    try:
        root_message = await db.messages.find_one({"_id": ObjectId(message_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid message ID"
        )
    
    if not root_message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )
    
    # Verify user has access (either sender or recipient)
    if root_message["from_user"] != str(current_user["_id"]) and root_message["to_user"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this message"
        )
    
    # Get all replies
    replies = await db.messages.find({
        "$or": [
            {"thread_root_id": message_id},
            {"parent_message_id": message_id}
        ],
        "is_deleted": False
    }).sort("created_at", 1).to_list(length=None)
    
    reply_responses = []
    for reply in replies:
        reply_responses.append(await build_message_response(reply, db))
    
    return MessageThreadResponse(
        root_message=await build_message_response(root_message, db),
        replies=reply_responses,
        total_replies=len(replies)
    )

@router.patch("/{message_id}/read")
async def mark_message_as_read(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Mark message as read"""
    
    try:
        message = await db.messages.find_one({"_id": ObjectId(message_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid message ID"
        )
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )
    
    # Only recipient can mark as read
    if message["to_user"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized"
        )
    
    await db.messages.update_one(
        {"_id": ObjectId(message_id)},
        {"$set": {"is_read": True, "read_at": now_ist()}}
    )
    
    # Notify sender via WebSocket
    if manager.is_user_online(message["from_user"]):
        await manager.send_personal_message(message["from_user"], {
            "type": "message_read",
            "message_id": message_id,
            "read_by": str(current_user["_id"]),
            "read_at": now_ist().isoformat()
        })
    
    return {"message": "Message marked as read"}

@router.delete("/{message_id}")
async def delete_message(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Soft delete message (only sender can delete)"""
    
    try:
        message = await db.messages.find_one({"_id": ObjectId(message_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid message ID"
        )
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )
    
    # Only sender can delete
    if message["from_user"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only sender can delete messages"
        )
    
    await db.messages.update_one(
        {"_id": ObjectId(message_id)},
        {"$set": {"is_deleted": True, "deleted_at": now_ist()}}
    )
    
    return {"message": "Message deleted"}

@router.get("/unread/count")
async def get_unread_count(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get count of unread messages"""
    
    count = await db.messages.count_documents({
        "to_user": str(current_user["_id"]),
        "is_read": False,
        "is_deleted": False
    })
    
    return {"unread_count": count}