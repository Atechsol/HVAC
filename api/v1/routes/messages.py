"""
Messages API Routes
RESTful endpoints and WebSocket for real-time messaging.

Features:
- Send/receive messages
- Conversation management
- Message threading
- Real-time WebSocket delivery
- Typing indicators
- Read receipts
"""

from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect, Query
from typing import List, Optional
import logging

from api.v1.deps import get_current_user, get_database
from schemas.message import (
    MessageCreate, MessageResponse, MessageThreadResponse,
    ConversationResponse
)
from services.message_service import MessageService, MessageServiceError
from services.conversation_service import ConversationService, ConversationServiceError
from services.thread_service import ThreadService, ThreadServiceError
from websocket.message_websocket_manager import manager
from websocket.message_handler import MessageHandler
from core.security import decode_access_token
from bson import ObjectId

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/messages", tags=["Messages"])

# ==================== WEBSOCKET ENDPOINT ====================

@router.websocket("/ws/{token}")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str,
    db = Depends(get_database)
):
    """
    WebSocket endpoint for real-time messaging.
    
    ## Connection
    - Client connects with JWT token in URL
    - Single connection per user (desktop app only)
    - Existing connections are disconnected automatically
    
    ## Client Message Types
    - `ping`: Heartbeat keepalive
    - `typing_start`: User started typing (requires `to_user`)
    - `typing_stop`: User stopped typing (requires `to_user`)
    - `read`: Mark message as read (requires `message_id`)
    - `mark_conversation_read`: Mark all messages from user as read (requires `other_user_id`)
    
    ## Server Message Types
    - `connected`: Connection established
    - `pong`: Response to ping
    - `new_message`: New message received
    - `message_read`: Message was read by recipient
    - `user_typing`: Other user is typing
    - `new_notification`: New notification
    - `missed_messages`: Messages missed while offline
    - `error`: Error occurred
    
    ## Example Client Messages
    ```json
    {"type": "ping"}
    {"type": "typing_start", "data": {"to_user": "user_id"}}
    {"type": "read", "data": {"message_id": "msg_id"}}
    ```
    """
    
    # Authenticate user from token
    try:
        payload = decode_access_token(token)
        
        if not payload:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
            return
        
        user_id = payload.get("sub")
        
        # Verify user exists and is active
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        if not user or not user.get("is_active"):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="User inactive")
            return
        
    except Exception as e:
        logger.error(f"WebSocket authentication error: {str(e)}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication failed")
        return
    
    # Connect user
    connection_success = await manager.connect(user_id, websocket)
    
    if not connection_success:
        logger.error(f"Failed to establish WebSocket connection for user {user_id}")
        return
    
    # Initialize message handler
    message_handler = MessageHandler(db, manager)
    
    # Deliver missed messages
    try:
        missed_count = await message_handler.deliver_missed_messages(user_id)
        if missed_count > 0:
            logger.info(f"Delivered {missed_count} missed messages to user {user_id}")
    except Exception as e:
        logger.error(f"Error delivering missed messages: {str(e)}")
    
    # Message receiving loop
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            
            # Extract message type and data
            message_type = data.get("type")
            message_data = data.get("data")
            
            # Route to message handler
            await message_handler.handle_client_message(
                user_id=user_id,
                message_type=message_type,
                data=message_data
            )
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for user {user_id}")
        manager.disconnect(user_id, save_disconnect_time=True)
    
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {str(e)}")
        manager.disconnect(user_id, save_disconnect_time=True)


# ==================== MESSAGE ENDPOINTS ====================

@router.post(
    "/send",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message",
    description="""
    Send a message to another user.
    
    ## Features
    - Context linking (task, project, leave request, checkpoint)
    - Message threading (replies)
    - Real-time WebSocket delivery if recipient online
    - Automatic notification creation
    
    ## Context Linking
    Link message to a context by providing the appropriate ID:
    - `task_id`: Link to task
    - `project_id`: Link to project
    - `leave_request_id`: Link to leave request
    - `checkpoint_id`: Link to checkpoint
    
    ## Threading
    Create a reply by providing `parent_message_id`.
    """
)
async def send_message(
    message_data: MessageCreate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Send a message to another user.
    
    **Request Body:**
    ```json
    {
        "to_user": "user_id",
        "content": "Message content",
        "task_id": "optional_task_id",
        "parent_message_id": "optional_for_replies"
    }
    ```
    
    **Response:** MessageResponse with full message details
    """
    try:
        message_service = MessageService(db)
        
        # Send message
        sent_message = await message_service.send_message(
            sender_id=str(current_user["_id"]),
            message_data=message_data
        )
        
        # Broadcast via WebSocket if recipient online
        message_handler = MessageHandler(db, manager)
        await message_handler.broadcast_new_message(
            message_data=sent_message.dict(),
            recipient_id=message_data.to_user,
            sender_id=str(current_user["_id"])
        )
        
        logger.info(f"Message sent: {sent_message.id} from {current_user['_id']} to {message_data.to_user}")
        
        return sent_message
    
    except MessageServiceError as e:
        logger.error(f"Error sending message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Unexpected error sending message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send message"
        )


@router.get(
    "/inbox",
    response_model=List[MessageResponse],
    summary="Get inbox messages",
    description="""
    Get messages received by current user.
    
    ## Query Parameters
    - `unread_only`: Only return unread messages
    - `limit`: Maximum messages to return (default: 50, max: 100)
    - `skip`: Pagination offset (default: 0)
    
    ## Returns
    List of messages sorted by newest first (root messages only, not replies).
    """
)
async def get_inbox(
    unread_only: bool = Query(False, description="Only return unread messages"),
    limit: int = Query(50, ge=1, le=100, description="Maximum messages to return"),
    skip: int = Query(0, ge=0, description="Pagination offset"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get inbox messages for current user.
    
    **Response:** Array of MessageResponse objects
    """
    try:
        message_service = MessageService(db)
        
        messages = await message_service.get_inbox(
            user_id=str(current_user["_id"]),
            unread_only=unread_only,
            limit=limit,
            skip=skip
        )
        
        return messages
    
    except MessageServiceError as e:
        logger.error(f"Error retrieving inbox: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inbox"
        )


@router.get(
    "/sent",
    response_model=List[MessageResponse],
    summary="Get sent messages",
    description="""
    Get messages sent by current user.
    
    ## Query Parameters
    - `limit`: Maximum messages to return (default: 50, max: 100)
    - `skip`: Pagination offset (default: 0)
    
    ## Returns
    List of messages sorted by newest first (root messages only, not replies).
    """
)
async def get_sent_messages(
    limit: int = Query(50, ge=1, le=100, description="Maximum messages to return"),
    skip: int = Query(0, ge=0, description="Pagination offset"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get sent messages for current user.
    
    **Response:** Array of MessageResponse objects
    """
    try:
        message_service = MessageService(db)
        
        messages = await message_service.get_sent_messages(
            user_id=str(current_user["_id"]),
            limit=limit,
            skip=skip
        )
        
        return messages
    
    except MessageServiceError as e:
        logger.error(f"Error retrieving sent messages: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve sent messages"
        )


@router.get(
    "/unread/count",
    summary="Get unread message count",
    description="Get total count of unread messages for current user."
)
async def get_unread_count(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get unread message count.
    
    **Response:**
    ```json
    {
        "unread_count": 5
    }
    ```
    """
    try:
        message_service = MessageService(db)
        
        count = await message_service.get_unread_count(str(current_user["_id"]))
        
        return {"unread_count": count}
    
    except MessageServiceError as e:
        logger.error(f"Error getting unread count: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get unread count"
        )


@router.patch(
    "/{message_id}/read",
    summary="Mark message as read",
    description="Mark a specific message as read. Only recipient can mark messages as read."
)
async def mark_message_as_read(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Mark message as read.
    
    **Response:**
    ```json
    {
        "success": true,
        "already_read": false,
        "read_at": "2024-01-01T12:00:00"
    }
    ```
    """
    try:
        message_service = MessageService(db)
        
        result = await message_service.mark_message_as_read(
            message_id=message_id,
            user_id=str(current_user["_id"])
        )
        
        # Notify sender via WebSocket if online
        if result["success"] and not result.get("already_read"):
            message = await message_service.message_repo.find_by_id(message_id)
            
            if message and manager.is_user_online(message["from_user"]):
                from websocket.types import WSMessageReadEvent
                
                read_event = WSMessageReadEvent.create(
                    message_id=message_id,
                    read_by=str(current_user["_id"]),
                    read_at=result["read_at"]
                )
                
                await manager.send_personal_message(
                    message["from_user"],
                    read_event.dict()
                )
        
        return result
    
    except MessageServiceError as e:
        logger.error(f"Error marking message as read: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.delete(
    "/{message_id}",
    summary="Delete message",
    description="Soft delete a message. Only sender can delete their own messages."
)
async def delete_message(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Delete message (soft delete).
    
    **Response:**
    ```json
    {
        "message": "Message deleted successfully"
    }
    ```
    """
    try:
        message_service = MessageService(db)
        
        success = await message_service.delete_message(
            message_id=message_id,
            user_id=str(current_user["_id"])
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        return {"message": "Message deleted successfully"}
    
    except MessageServiceError as e:
        logger.error(f"Error deleting message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ==================== CONVERSATION ENDPOINTS ====================

@router.get(
    "/conversations",
    response_model=List[ConversationResponse],
    summary="Get all conversations",
    description="""
    Get list of all conversations for current user.
    Each conversation shows the other user, last message, and unread count.
    
    ## Returns
    Conversations sorted by last message time (newest first).
    """
)
async def get_conversations(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get all conversations for current user.
    
    **Response:** Array of ConversationResponse objects
    """
    try:
        conversation_service = ConversationService(db)
        
        conversations = await conversation_service.get_conversations(
            user_id=str(current_user["_id"])
        )
        
        return conversations
    
    except ConversationServiceError as e:
        logger.error(f"Error retrieving conversations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve conversations"
        )


@router.get(
    "/conversations/{other_user_id}",
    summary="Get conversation messages",
    description="""
    Get all messages in a conversation with another user.
    
    ## Query Parameters
    - `limit`: Maximum messages to return (default: 50, max: 100)
    - `skip`: Pagination offset (default: 0)
    
    ## Returns
    Messages sorted by newest first with conversation metadata.
    """
)
async def get_conversation_messages(
    other_user_id: str,
    limit: int = Query(50, ge=1, le=100),
    skip: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get messages in conversation with another user.
    
    **Response:**
    ```json
    {
        "messages": [...],
        "total_messages": 100,
        "unread_count": 5,
        "other_user": {...},
        "pagination": {...}
    }
    ```
    """
    try:
        conversation_service = ConversationService(db)
        
        conversation_data = await conversation_service.get_conversation_messages(
            user_id=str(current_user["_id"]),
            other_user_id=other_user_id,
            limit=limit,
            skip=skip
        )
        
        return conversation_data
    
    except ConversationServiceError as e:
        logger.error(f"Error retrieving conversation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.patch(
    "/conversations/{other_user_id}/read",
    summary="Mark conversation as read",
    description="Mark all unread messages from another user as read."
)
async def mark_conversation_as_read(
    other_user_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Mark all messages in conversation as read.
    
    **Response:**
    ```json
    {
        "messages_marked": 5
    }
    ```
    """
    try:
        conversation_service = ConversationService(db)
        
        count = await conversation_service.mark_conversation_as_read(
            user_id=str(current_user["_id"]),
            other_user_id=other_user_id
        )
        
        return {"messages_marked": count}
    
    except ConversationServiceError as e:
        logger.error(f"Error marking conversation as read: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ==================== THREAD ENDPOINTS ====================

@router.get(
    "/thread/{message_id}",
    response_model=MessageThreadResponse,
    summary="Get message thread",
    description="""
    Get complete message thread (root message + all replies).
    
    ## Returns
    - Root message
    - All replies sorted chronologically
    - Total reply count
    """
)
async def get_message_thread(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get message thread with all replies.
    
    **Response:** MessageThreadResponse with root and replies
    """
    try:
        thread_service = ThreadService(db)
        
        thread = await thread_service.get_thread(
            thread_root_id=message_id,
            user_id=str(current_user["_id"])
        )
        
        return thread
    
    except ThreadServiceError as e:
        logger.error(f"Error retrieving thread: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ==================== CONTEXT MESSAGES ====================

@router.get(
    "/context/{context_type}/{context_id}",
    response_model=List[MessageResponse],
    summary="Get messages by context",
    description="""
    Get all messages linked to a specific context.
    
    ## Context Types
    - `task`: Messages linked to a task
    - `project`: Messages linked to a project
    - `leave_request`: Messages linked to a leave request
    - `checkpoint`: Messages linked to a checkpoint
    
    ## Query Parameters
    - `limit`: Maximum messages to return (default: 50, max: 100)
    """
)
async def get_context_messages(
    context_type: str,
    context_id: str,
    limit: int = Query(50, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get messages linked to a context.
    
    **Response:** Array of MessageResponse objects
    """
    try:
        message_service = MessageService(db)
        
        messages = await message_service.get_context_messages(
            context_type=context_type,
            context_id=context_id,
            user_id=str(current_user["_id"]),
            limit=limit
        )
        
        return messages
    
    except MessageServiceError as e:
        logger.error(f"Error retrieving context messages: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ==================== CONNECTION STATUS ====================

@router.get(
    "/connection/status",
    summary="Get WebSocket connection status",
    description="Check if current user is connected via WebSocket."
)
async def get_connection_status(
    current_user: dict = Depends(get_current_user)
):
    """
    Get WebSocket connection status.
    
    **Response:**
    ```json
    {
        "is_online": true,
        "total_online_users": 10
    }
    ```
    """
    user_id = str(current_user["_id"])
    
    return {
        "is_online": manager.is_user_online(user_id),
        "total_online_users": manager.get_online_count()
    }