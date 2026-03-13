"""
Notification Service
Manages in-app notifications for messages and system events.
Integrates with WebSocket for real-time delivery.
"""

from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
from datetime import datetime
import logging

from repositories.base_repository import BaseRepository, DatabaseError
from utils.timezone import now_ist

logger = logging.getLogger(__name__)


class NotificationServiceError(Exception):
    """Custom exception for notification service operations."""
    pass


class NotificationService:
    """
    Service layer for notification management.
    Handles creation, retrieval, and status updates for notifications.
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Initialize notification service.
        
        Args:
            db: MongoDB database instance
        """
        self.db = db
        self.notification_repo = BaseRepository(db, "notifications")
        logger.info("NotificationService initialized")
    
    # ==================== NOTIFICATION TYPES ====================
    
    NOTIFICATION_TYPES = {
        "new_message": "New Message",
        "message_reply": "Message Reply",
        "message_read": "Message Read",
        "task_assigned": "Task Assigned",
        "task_updated": "Task Updated",
        "project_updated": "Project Updated",
        "leave_approved": "Leave Approved",
        "leave_rejected": "Leave Rejected",
        "system_alert": "System Alert"
    }
    
    # ==================== NOTIFICATION CREATION ====================
    
    async def create_notification(
        self,
        user_id: str,
        notification_type: str,
        title: str,
        message: str,
        metadata: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None
    ) -> str:
        """
        Create a new notification.
        
        Args:
            user_id: User ID to notify
            notification_type: Type of notification (from NOTIFICATION_TYPES)
            title: Notification title
            message: Notification message
            metadata: Additional metadata (message_id, task_id, etc.)
            action_url: URL to navigate when clicked
            
        Returns:
            Created notification ID
            
        Raises:
            NotificationServiceError: If creation fails
        """
        try:
            if notification_type not in self.NOTIFICATION_TYPES:
                logger.warning(f"Unknown notification type: {notification_type}")
            
            notification_doc = {
                "user_id": user_id,
                "type": notification_type,
                "title": title,
                "message": message,
                "metadata": metadata or {},
                "action_url": action_url,
                "is_read": False,
                "read_at": None,
                "created_at": now_ist()
            }
            
            notification_id = await self.notification_repo.create(notification_doc)
            
            logger.info(f"Created {notification_type} notification for user {user_id}: {notification_id}")
            
            return notification_id
            
        except DatabaseError as e:
            logger.error(f"Database error creating notification: {str(e)}")
            raise NotificationServiceError(f"Failed to create notification: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error creating notification: {str(e)}")
            raise NotificationServiceError(f"Failed to create notification: {str(e)}")
    
    async def create_message_notification(
        self,
        recipient_id: str,
        sender_name: str,
        message_id: str,
        message_preview: str,
        is_reply: bool = False
    ) -> str:
        """
        Create notification for new message.
        
        Args:
            recipient_id: Message recipient user ID
            sender_name: Name of message sender
            message_id: Message ID
            message_preview: First 100 chars of message
            is_reply: Whether this is a reply in a thread
            
        Returns:
            Notification ID
            
        Raises:
            NotificationServiceError: If creation fails
        """
        try:
            notification_type = "message_reply" if is_reply else "new_message"
            title = f"New {'Reply' if is_reply else 'Message'} from {sender_name}"
            
            # Truncate preview if too long
            if len(message_preview) > 100:
                message_preview = message_preview[:97] + "..."
            
            notification_id = await self.create_notification(
                user_id=recipient_id,
                notification_type=notification_type,
                title=title,
                message=message_preview,
                metadata={
                    "message_id": message_id,
                    "sender_name": sender_name,
                    "is_reply": is_reply
                },
                action_url=f"/messages?message_id={message_id}"
            )
            
            return notification_id
            
        except NotificationServiceError:
            raise
        except Exception as e:
            logger.error(f"Error creating message notification: {str(e)}")
            raise NotificationServiceError(f"Failed to create message notification: {str(e)}")
    
    async def create_task_notification(
        self,
        user_id: str,
        task_id: str,
        task_title: str,
        notification_type: str,
        assigned_by: Optional[str] = None
    ) -> str:
        """
        Create notification for task events.
        
        Args:
            user_id: User to notify
            task_id: Task ID
            task_title: Task title
            notification_type: 'task_assigned' or 'task_updated'
            assigned_by: Name of person who assigned/updated
            
        Returns:
            Notification ID
            
        Raises:
            NotificationServiceError: If creation fails
        """
        try:
            if notification_type == "task_assigned":
                title = "New Task Assigned"
                message = f"You have been assigned: {task_title}"
                if assigned_by:
                    message += f" by {assigned_by}"
            else:
                title = "Task Updated"
                message = f"Task updated: {task_title}"
            
            notification_id = await self.create_notification(
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                metadata={
                    "task_id": task_id,
                    "task_title": task_title,
                    "assigned_by": assigned_by
                },
                action_url=f"/tasks/{task_id}"
            )
            
            return notification_id
            
        except NotificationServiceError:
            raise
        except Exception as e:
            logger.error(f"Error creating task notification: {str(e)}")
            raise NotificationServiceError(f"Failed to create task notification: {str(e)}")
    
    async def create_leave_notification(
        self,
        user_id: str,
        leave_request_id: str,
        status: str,
        reviewed_by: str
    ) -> str:
        """
        Create notification for leave request status change.
        
        Args:
            user_id: User to notify
            leave_request_id: Leave request ID
            status: 'approved' or 'rejected'
            reviewed_by: Name of reviewer
            
        Returns:
            Notification ID
            
        Raises:
            NotificationServiceError: If creation fails
        """
        try:
            notification_type = f"leave_{status}"
            title = f"Leave Request {status.capitalize()}"
            message = f"Your leave request has been {status} by {reviewed_by}"
            
            notification_id = await self.create_notification(
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                metadata={
                    "leave_request_id": leave_request_id,
                    "status": status,
                    "reviewed_by": reviewed_by
                },
                action_url=f"/leave?request_id={leave_request_id}"
            )
            
            return notification_id
            
        except NotificationServiceError:
            raise
        except Exception as e:
            logger.error(f"Error creating leave notification: {str(e)}")
            raise NotificationServiceError(f"Failed to create leave notification: {str(e)}")
    
    # ==================== NOTIFICATION RETRIEVAL ====================
    
    async def get_user_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        limit: int = 50,
        skip: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get notifications for a user.
        
        Args:
            user_id: User ID
            unread_only: Only return unread notifications
            limit: Maximum notifications to return
            skip: Pagination offset
            
        Returns:
            List of notifications
            
        Raises:
            NotificationServiceError: If retrieval fails
        """
        try:
            filter_query = {"user_id": user_id}
            
            if unread_only:
                filter_query["is_read"] = False
            
            notifications = await self.notification_repo.find_many(
                filter_query=filter_query,
                sort=[("created_at", -1)],
                limit=limit,
                skip=skip
            )
            
            logger.debug(f"Retrieved {len(notifications)} notifications for user {user_id}")
            
            return notifications
            
        except DatabaseError as e:
            logger.error(f"Database error retrieving notifications: {str(e)}")
            raise NotificationServiceError(f"Failed to retrieve notifications: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving notifications: {str(e)}")
            raise NotificationServiceError(f"Failed to retrieve notifications: {str(e)}")
    
    async def get_unread_count(self, user_id: str) -> int:
        """
        Get count of unread notifications for user.
        
        Args:
            user_id: User ID
            
        Returns:
            Number of unread notifications
            
        Raises:
            NotificationServiceError: If retrieval fails
        """
        try:
            count = await self.notification_repo.count_documents({
                "user_id": user_id,
                "is_read": False
            })
            
            return count
            
        except DatabaseError as e:
            logger.error(f"Database error getting unread count: {str(e)}")
            raise NotificationServiceError(f"Failed to get unread count: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error getting unread count: {str(e)}")
            raise NotificationServiceError(f"Failed to get unread count: {str(e)}")
    
    # ==================== NOTIFICATION STATUS ====================
    
    async def mark_as_read(self, notification_id: str, user_id: str) -> bool:
        """
        Mark notification as read.
        
        Args:
            notification_id: Notification ID
            user_id: User ID (for authorization)
            
        Returns:
            True if marked, False if not found or unauthorized
            
        Raises:
            NotificationServiceError: If operation fails
        """
        try:
            # Verify notification belongs to user
            notification = await self.notification_repo.find_by_id(notification_id)
            
            if not notification:
                logger.warning(f"Notification {notification_id} not found")
                return False
            
            if notification["user_id"] != user_id:
                logger.warning(f"User {user_id} not authorized to mark notification {notification_id}")
                return False
            
            # Mark as read
            success = await self.notification_repo.update_by_id(
                doc_id=notification_id,
                update_data={
                    "$set": {
                        "is_read": True,
                        "read_at": now_ist()
                    }
                }
            )
            
            if success:
                logger.info(f"Notification {notification_id} marked as read by {user_id}")
            
            return success
            
        except DatabaseError as e:
            logger.error(f"Database error marking notification as read: {str(e)}")
            raise NotificationServiceError(f"Failed to mark notification as read: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error marking notification as read: {str(e)}")
            raise NotificationServiceError(f"Failed to mark notification as read: {str(e)}")
    
    async def mark_all_as_read(self, user_id: str) -> int:
        """
        Mark all unread notifications as read for user.
        
        Args:
            user_id: User ID
            
        Returns:
            Number of notifications marked as read
            
        Raises:
            NotificationServiceError: If operation fails
        """
        try:
            count = await self.notification_repo.update_many(
                filter_query={
                    "user_id": user_id,
                    "is_read": False
                },
                update_data={
                    "$set": {
                        "is_read": True,
                        "read_at": now_ist()
                    }
                }
            )
            
            logger.info(f"Marked {count} notifications as read for user {user_id}")
            
            return count
            
        except DatabaseError as e:
            logger.error(f"Database error marking all as read: {str(e)}")
            raise NotificationServiceError(f"Failed to mark all as read: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error marking all as read: {str(e)}")
            raise NotificationServiceError(f"Failed to mark all as read: {str(e)}")
    
    # ==================== NOTIFICATION DELETION ====================
    
    async def delete_notification(self, notification_id: str, user_id: str) -> bool:
        """
        Delete notification (hard delete).
        
        Args:
            notification_id: Notification ID
            user_id: User ID (for authorization)
            
        Returns:
            True if deleted, False if not found or unauthorized
            
        Raises:
            NotificationServiceError: If deletion fails
        """
        try:
            # Verify notification belongs to user
            notification = await self.notification_repo.find_by_id(notification_id)
            
            if not notification:
                return False
            
            if notification["user_id"] != user_id:
                logger.warning(f"User {user_id} not authorized to delete notification {notification_id}")
                return False
            
            # Hard delete notifications
            success = await self.notification_repo.delete_by_id(notification_id, soft_delete=False)
            
            if success:
                logger.info(f"Notification {notification_id} deleted by {user_id}")
            
            return success
            
        except DatabaseError as e:
            logger.error(f"Database error deleting notification: {str(e)}")
            raise NotificationServiceError(f"Failed to delete notification: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error deleting notification: {str(e)}")
            raise NotificationServiceError(f"Failed to delete notification: {str(e)}")
    
    async def delete_old_notifications(self, user_id: str, days_old: int = 30) -> int:
        """
        Delete old read notifications for cleanup.
        
        Args:
            user_id: User ID
            days_old: Delete notifications older than this many days
            
        Returns:
            Number of notifications deleted
            
        Raises:
            NotificationServiceError: If deletion fails
        """
        try:
            from datetime import timedelta
            
            cutoff_date = now_ist() - timedelta(days=days_old)
            
            count = await self.notification_repo.delete_many(
                filter_query={
                    "user_id": user_id,
                    "is_read": True,
                    "created_at": {"$lt": cutoff_date}
                },
                soft_delete=False
            )
            
            logger.info(f"Deleted {count} old notifications for user {user_id}")
            
            return count
            
        except DatabaseError as e:
            logger.error(f"Database error deleting old notifications: {str(e)}")
            raise NotificationServiceError(f"Failed to delete old notifications: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error deleting old notifications: {str(e)}")
            raise NotificationServiceError(f"Failed to delete old notifications: {str(e)}")
    
    # ==================== BATCH OPERATIONS ====================
    
    async def create_bulk_notifications(
        self,
        user_ids: List[str],
        notification_type: str,
        title: str,
        message: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[str]:
        """
        Create notifications for multiple users (e.g., team announcements).
        
        Args:
            user_ids: List of user IDs to notify
            notification_type: Type of notification
            title: Notification title
            message: Notification message
            metadata: Additional metadata
            
        Returns:
            List of created notification IDs
            
        Raises:
            NotificationServiceError: If creation fails
        """
        try:
            notifications = []
            
            for user_id in user_ids:
                notification_doc = {
                    "user_id": user_id,
                    "type": notification_type,
                    "title": title,
                    "message": message,
                    "metadata": metadata or {},
                    "action_url": None,
                    "is_read": False,
                    "read_at": None,
                    "created_at": now_ist()
                }
                notifications.append(notification_doc)
            
            if not notifications:
                return []
            
            notification_ids = await self.notification_repo.create_many(notifications)
            
            logger.info(f"Created {len(notification_ids)} bulk notifications")
            
            return notification_ids
            
        except DatabaseError as e:
            logger.error(f"Database error creating bulk notifications: {str(e)}")
            raise NotificationServiceError(f"Failed to create bulk notifications: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error creating bulk notifications: {str(e)}")
            raise NotificationServiceError(f"Failed to create bulk notifications: {str(e)}")