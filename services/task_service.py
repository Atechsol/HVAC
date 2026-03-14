"""
Task Service
Business logic and utility helpers for task operations.

Architecture:
    - All DB-touching helpers live here (not in routes).
    - Routes import TaskService, call one method, return the result.
    - Non-fatal side-effects (notifications, audit logs) are wrapped so a
      failure there never crashes the primary operation.
    - Zero business-logic changes from the original implementation.
"""

from typing import Tuple, Optional, Dict, Any, List
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
from datetime import datetime
import logging

from utils.timezone import now_ist

logger = logging.getLogger(__name__)


class TaskService:
    """
    Service layer for task operations.

    Responsibilities:
        - Validation helpers (employee-in-team, project ownership, checkpoint existence)
        - Overdue calculation
        - CRUD conveniences (get_task_by_id, get_user_details, get_project_details)
        - Checkpoint extraction helpers
        - Side-effect helpers (send_task_message, create_audit_log)
        - Project task-count sync
        - Status-transition validation
        - Task statistics
    """

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self.db = db
        logger.debug("[TASK_SERVICE] TaskService initialized")

    # ==================== PROJECT TASK COUNTS ====================

    async def update_project_task_counts(self, project_id: str) -> None:
        """
        Sync project.total_tasks and project.completed_tasks with the tasks
        collection.  Non-fatal: errors are logged but never re-raised so that
        a count failure never rolls back a task operation.

        Args:
            project_id: Project ID whose counts need updating.
        """
        try:
            total_tasks = await self.db.tasks.count_documents(
                {"project_id": project_id}
            )
            completed_tasks = await self.db.tasks.count_documents(
                {"project_id": project_id, "status": "completed"}
            )
            await self.db.projects.update_one(
                {"_id": ObjectId(project_id)},
                {
                    "$set": {
                        "total_tasks": total_tasks,
                        "completed_tasks": completed_tasks,
                        "updated_at": now_ist(),
                    }
                },
            )
            logger.debug(
                f"[TASK_SERVICE] Task counts updated for project {project_id}: "
                f"{completed_tasks}/{total_tasks}"
            )
        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error updating task counts for project "
                f"{project_id}: {str(e)}"
            )

    # ==================== OVERDUE CALCULATION ====================

    def calculate_task_overdue(
        self,
        due_date: Optional[datetime],
        current_status: str,
    ) -> Tuple[bool, Optional[int]]:
        """
        Determine whether a task is overdue and how many days until/past due.

        Args:
            due_date:       Task due datetime (may be None).
            current_status: Current status string.

        Returns:
            (is_overdue, days_until_due)
            days_until_due is negative when past due, None when no due date.
        """
        is_overdue = False
        days_until_due = None

        if due_date and current_status not in ["completed"]:
            # ✅ FIX: Make due_date timezone-aware if it's naive
            if due_date.tzinfo is None:
                # Assume naive datetime is IST
                from utils.timezone import IST
                due_date = due_date.replace(tzinfo=IST)
            
            # Now both are timezone-aware, subtraction works
            delta = due_date - now_ist()
            days_until_due = delta.days
            is_overdue = days_until_due < 0

        return is_overdue, days_until_due

    # ==================== TASK VALIDATION ====================

    async def verify_employee_in_team(
        self,
        employee_id: str,
        team_lead_id: str,
    ) -> bool:
        """
        Return True when the employee belongs to a team managed by team_lead_id.

        Args:
            employee_id: Employee's user ID.
            team_lead_id: Team lead's user ID.
        """
        try:
            employee = await self.db.users.find_one({"_id": ObjectId(employee_id)})
            if not employee:
                logger.debug(
                    f"[TASK_SERVICE] Employee {employee_id} not found during team check"
                )
                return False

            team_id = employee.get("team_id")
            if team_id:
                team = await self.db.teams.find_one({"_id": ObjectId(team_id)})
                if team and team.get("team_lead_id") == team_lead_id:
                    return True

            return False

        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error verifying employee {employee_id} in "
                f"team of lead {team_lead_id}: {str(e)}"
            )
            return False

    async def verify_project_belongs_to_team_lead(
        self,
        project_id: str,
        team_lead_id: str,
    ) -> bool:
        """
        Return True when project.assigned_to_team_lead == team_lead_id.

        Args:
            project_id: Project ID.
            team_lead_id: Team lead's user ID.
        """
        try:
            project = await self.db.projects.find_one({"_id": ObjectId(project_id)})
            if not project:
                logger.debug(
                    f"[TASK_SERVICE] Project {project_id} not found during ownership check"
                )
                return False
            return project.get("assigned_to_team_lead") == team_lead_id

        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error verifying project {project_id} ownership: {str(e)}"
            )
            return False

    async def verify_checkpoint_exists(
        self,
        project_id: str,
        checkpoint_id: str,
    ) -> bool:
        """
        Return True when checkpoint_id exists inside project.checkpoints[].

        Args:
            project_id:     Project ID.
            checkpoint_id:  Checkpoint ID to look for.
        """
        try:
            project = await self.db.projects.find_one({"_id": ObjectId(project_id)})
            if not project:
                return False

            for cp in project.get("checkpoints", []):
                if cp["checkpoint_id"] == checkpoint_id:
                    return True

            return False

        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error verifying checkpoint {checkpoint_id} in "
                f"project {project_id}: {str(e)}"
            )
            return False

    # ==================== DOCUMENT RETRIEVAL ====================

    async def get_task_by_id(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch a tasks collection document by its string ID.

        Args:
            task_id: Task document ID.

        Returns:
            Task document dict or None if not found / invalid ID.
        """
        try:
            return await self.db.tasks.find_one({"_id": ObjectId(task_id)})
        except Exception as e:
            logger.error(f"[TASK_SERVICE] Error fetching task {task_id}: {str(e)}")
            return None

    async def get_user_details(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch a users collection document by its string ID.

        Args:
            user_id: User document ID.

        Returns:
            User document dict or None if not found / invalid ID.
        """
        try:
            return await self.db.users.find_one({"_id": ObjectId(user_id)})
        except Exception as e:
            logger.error(f"[TASK_SERVICE] Error fetching user {user_id}: {str(e)}")
            return None

    async def get_project_details(self, project_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch a projects collection document by its string ID.

        Args:
            project_id: Project document ID.

        Returns:
            Project document dict or None if not found / invalid ID.
        """
        try:
            return await self.db.projects.find_one({"_id": ObjectId(project_id)})
        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error fetching project {project_id}: {str(e)}"
            )
            return None

    # ==================== CHECKPOINT EXTRACTION ====================

    def extract_checkpoint_name(
        self,
        project: Optional[Dict[str, Any]],
        checkpoint_id: Optional[str],
    ) -> Optional[str]:
        """
        Return the checkpoint name from a project document.

        Args:
            project:       Project document (may be None).
            checkpoint_id: Checkpoint ID to look up.

        Returns:
            Checkpoint name string or None.
        """
        if not checkpoint_id or not project:
            return None
        for cp in project.get("checkpoints", []):
            if cp["checkpoint_id"] == checkpoint_id:
                return cp["name"]
        return None

    def extract_checkpoint_details(
        self,
        project: Optional[Dict[str, Any]],
        checkpoint_id: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Return a checkpoint detail dict from a project document.

        Args:
            project:       Project document (may be None).
            checkpoint_id: Checkpoint ID to look up.

        Returns:
            Dict with checkpoint_id, name, percentage, status — or None.
        """
        if not checkpoint_id or not project:
            return None
        for cp in project.get("checkpoints", []):
            if cp["checkpoint_id"] == checkpoint_id:
                return {
                    "checkpoint_id": cp["checkpoint_id"],
                    "name": cp["name"],
                    "percentage": cp["percentage"],
                    "status": cp["status"],
                }
        return None

    # ==================== SIDE-EFFECT HELPERS ====================

    async def send_task_message(
        self,
        from_user_id: str,
        to_user_id: str,
        content: str,
        task_id: str,
        project_id: str,
    ) -> None:
        """
        Insert a task-related in-app notification into the messages collection.
        Non-fatal: a failure here is logged but never re-raised.

        Args:
            from_user_id: Sender user ID.
            to_user_id:   Recipient user ID.
            content:      Notification message body.
            task_id:      Related task ID.
            project_id:   Related project ID.
        """
        try:
            await self.db.messages.insert_one(
                {
                    "from_user": from_user_id,
                    "to_user": to_user_id,
                    "content": content,
                    "task_id": task_id,
                    "project_id": project_id,
                    "is_read": False,
                    "created_at": now_ist(),
                }
            )
            logger.debug(
                f"[TASK_SERVICE] Task message sent to {to_user_id} "
                f"for task {task_id}"
            )
        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Failed to send task message to "
                f"{to_user_id} for task {task_id}: {str(e)}"
            )

    async def create_audit_log(
        self,
        action_type: str,
        performed_by: str,
        user_role: str,
        details: Dict[str, Any],
    ) -> None:
        """
        Insert an audit log entry into the audit_logs collection.
        Non-fatal: a failure here is logged but never re-raised.

        Args:
            action_type:  Label like "task_created", "task_reviewed".
            performed_by: User ID who performed the action.
            user_role:    Role of that user.
            details:      Arbitrary contextual detail dict.
        """
        try:
            await self.db.audit_logs.insert_one(
                {
                    "action_type": action_type,
                    "performed_by": performed_by,
                    "user_role": user_role,
                    "details": details,
                    "timestamp": now_ist(),
                }
            )
            logger.debug(
                f"[TASK_SERVICE] Audit log created: {action_type} by {performed_by}"
            )
        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Failed to create audit log "
                f"({action_type}) by {performed_by}: {str(e)}"
            )

    # ==================== STATUS VALIDATION ====================

    def validate_status_transition(
        self,
        current_status: str,
        new_status: str,
        user_role: str,
    ) -> Tuple[bool, Optional[str]]:
        """
        Guard against invalid status transitions.

        Allowed flows:
            team_lead  : pending_review → completed | revision_needed
            employee   : assigned → in_progress
                         in_progress → pending_review
                         revision_needed → pending_review

        Args:
            current_status: Current task status string.
            new_status:     Requested next status.
            user_role:      Role of the requesting user.

        Returns:
            (True, None) when valid, (False, error_message) when invalid.
        """
        if user_role == "team_lead":
            if current_status == "pending_review" and new_status in [
                "completed",
                "revision_needed",
            ]:
                return True, None

        elif user_role == "employee":
            if current_status == "assigned" and new_status == "in_progress":
                return True, None
            if current_status == "in_progress" and new_status == "pending_review":
                return True, None
            if current_status == "revision_needed" and new_status == "pending_review":
                return True, None

        return (
            False,
            f"Invalid status transition from '{current_status}' to "
            f"'{new_status}' for {user_role}",
        )

    # ==================== TASK STATISTICS ====================

    async def get_task_statistics_for_project(
        self, project_id: str
    ) -> Dict[str, int]:
        """
        Return per-status task counts for a project.

        Args:
            project_id: Project ID.

        Returns:
            Dict with keys: total, assigned, in_progress, pending_review,
            completed, revision_needed.  All zeros on error.
        """
        _zero = {
            "total": 0,
            "assigned": 0,
            "in_progress": 0,
            "pending_review": 0,
            "completed": 0,
            "revision_needed": 0,
        }
        try:
            base = {"project_id": project_id}
            return {
                "total": await self.db.tasks.count_documents(base),
                "assigned": await self.db.tasks.count_documents(
                    {**base, "status": "assigned"}
                ),
                "in_progress": await self.db.tasks.count_documents(
                    {**base, "status": "in_progress"}
                ),
                "pending_review": await self.db.tasks.count_documents(
                    {**base, "status": "pending_review"}
                ),
                "completed": await self.db.tasks.count_documents(
                    {**base, "status": "completed"}
                ),
                "revision_needed": await self.db.tasks.count_documents(
                    {**base, "status": "revision_needed"}
                ),
            }
        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error getting statistics for project "
                f"{project_id}: {str(e)}"
            )
            return _zero

    # ==================== EMPLOYEE-SPECIFIC HELPERS ====================

    def validate_employee_status_transition(
        self,
        current_status: str,
        new_status: str,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate employee-side task status transitions.

        Allowed transitions:
            assigned        → in_progress
            in_progress     → pending_review
            revision_needed → in_progress   (re-work before re-submitting)

        NOTE: This intentionally differs from validate_status_transition() which
        is used for team-lead-side checks.  The employee flow allows
        revision_needed → in_progress so the employee can work on the task again
        before submitting.

        Args:
            current_status: Current task status.
            new_status:     Requested next status.

        Returns:
            (True, None) when valid, (False, error_message) when invalid.
        """
        # Exactly matches the original route-level valid_transitions dict
        _valid: Dict[str, List[str]] = {
            "assigned": ["in_progress"],
            "in_progress": ["pending_review"],
            "revision_needed": ["in_progress"],
        }
        allowed = _valid.get(current_status, [])
        if new_status in allowed:
            return True, None
        return (
            False,
            f"Cannot transition from '{current_status}' to '{new_status}'",
        )

    async def get_employee_task_summary(
        self,
        employee_id: str,
    ) -> Dict[str, Any]:
        """
        Build the full task-summary stats dict for an employee dashboard.

        Encapsulates all DB calls so the route handler is a single
        ``await svc.get_employee_task_summary(...)`` call.

        Args:
            employee_id: The employee's user ID string.

        Returns:
            Dict with keys:
                total_tasks, tasks_by_status, completion_rate,
                overdue_tasks, overdue_count, high_priority_tasks,
                recent_completions
        """
        from datetime import timedelta

        base = {"assigned_to": employee_id}
        _empty: Dict[str, Any] = {
            "total_tasks": 0,
            "tasks_by_status": {
                "assigned": 0,
                "in_progress": 0,
                "pending_review": 0,
                "completed": 0,
                "revision_needed": 0,
            },
            "completion_rate": 0.0,
            "overdue_tasks": [],
            "overdue_count": 0,
            "high_priority_tasks": 0,
            "recent_completions": 0,
        }

        try:
            total_tasks = await self.db.tasks.count_documents(base)

            tasks_by_status = {
                "assigned": await self.db.tasks.count_documents(
                    {**base, "status": "assigned"}
                ),
                "in_progress": await self.db.tasks.count_documents(
                    {**base, "status": "in_progress"}
                ),
                "pending_review": await self.db.tasks.count_documents(
                    {**base, "status": "pending_review"}
                ),
                "completed": await self.db.tasks.count_documents(
                    {**base, "status": "completed"}
                ),
                "revision_needed": await self.db.tasks.count_documents(
                    {**base, "status": "revision_needed"}
                ),
            }

            completion_rate = (
                round(tasks_by_status["completed"] / total_tasks * 100, 2)
                if total_tasks > 0
                else 0.0
            )

            # Overdue tasks: active with a past due_date
            now = now_ist()
            all_active = await self.db.tasks.find(
                {
                    **base,
                    "status": {"$nin": ["completed"]},
                    "due_date": {"$exists": True, "$ne": None},
                }
            ).to_list(length=None)

            overdue_tasks = []
            for task in all_active:
                if task["due_date"] < now:
                    project = await self.get_project_details(task["project_id"])
                    overdue_tasks.append(
                        {
                            "task_id": str(task["_id"]),
                            "title": task["title"],
                            "due_date": task["due_date"],
                            "days_overdue": (now - task["due_date"]).days,
                            "priority": task["priority"],
                            "project_name": (
                                project["project_name"] if project else "Unknown"
                            ),
                        }
                    )

            high_priority_tasks = await self.db.tasks.count_documents(
                {
                    **base,
                    "priority": {"$in": ["high", "critical"]},
                    "status": {"$nin": ["completed"]},
                }
            )

            seven_days_ago = now - timedelta(days=7)
            recent_completions = await self.db.tasks.count_documents(
                {
                    **base,
                    "status": "completed",
                    "completed_at": {"$gte": seven_days_ago},
                }
            )

            logger.debug(
                f"[TASK_SERVICE] Summary for employee {employee_id}: "
                f"total={total_tasks}, overdue={len(overdue_tasks)}"
            )

            return {
                "total_tasks": total_tasks,
                "tasks_by_status": tasks_by_status,
                "completion_rate": completion_rate,
                "overdue_tasks": overdue_tasks,
                "overdue_count": len(overdue_tasks),
                "high_priority_tasks": high_priority_tasks,
                "recent_completions": recent_completions,
            }

        except Exception as e:
            logger.error(
                f"[TASK_SERVICE] Error building task summary for employee "
                f"{employee_id}: {str(e)}"
            )
            return _empty