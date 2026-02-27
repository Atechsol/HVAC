"""
Employee – Task Management Routes
====================================
Gives employees (and team leads acting as employees) a read + status-update
view over their own assigned tasks.

Architecture:
    Route  →  TaskService  →  MongoDB
    - Routes handle: authentication, role guard, HTTP status, API docs.
    - TaskService handles: all DB calls, validation, side-effects.
    - No raw DB calls from route handlers.

Error-handling strategy:
    - HTTPException is always re-raised as-is (caller's status code preserved).
    - Unexpected exceptions are logged at ERROR level with full traceback and
      surfaced as HTTP 500 so the app never silently crashes.
    - Side-effects (notifications, audit logs) are non-fatal inside TaskService.

Allowed roles:
    All endpoints require role in ["employee", "team_lead"].
    The role check is done explicitly here (not via a separate dep) to match the
    original behaviour exactly.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import List, Optional
import logging

from api.v1.deps import get_current_user, get_database
from schemas.task import TaskDetailResponse, TaskResponse, TaskStatusUpdate
from services.task_service import TaskService
from utils.timezone import now_ist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/tasks", tags=["Employee - Tasks"])

# ---------------------------------------------------------------------------
# Re-usable role guard (inline, matches original behaviour)
# ---------------------------------------------------------------------------
_EMPLOYEE_ROLES = {"employee", "team_lead"}


def _require_employee_role(current_user: dict) -> None:
    """Raise 403 if the caller is not an employee or team lead."""
    if current_user["role"] not in _EMPLOYEE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required",
        )


# ---------------------------------------------------------------------------
# GET /employee/tasks/my-tasks
# ---------------------------------------------------------------------------

@router.get(
    "/my-tasks",
    response_model=List[TaskResponse],
    summary="Get My Tasks",
    description=(
        "Retrieve all tasks assigned to the authenticated employee. "
        "Supports optional filtering by status and project."
    ),
)
async def get_my_tasks(
    status_filter: Optional[str] = Query(
        None,
        description=(
            "Filter by task status: assigned | in_progress | pending_review "
            "| completed | revision_needed"
        ),
    ),
    project_id: Optional[str] = Query(None, description="Filter by project ID"),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    **Get all tasks assigned to the current employee**

    Results are sorted newest-first (by `created_at` descending).

    **Query parameters:**
    - `status_filter` *(optional)*: Filter by any task status value
    - `project_id` *(optional)*: Limit to a specific project

    **Response (200):**
    ```json
    [
        {
            "id": "<task_id>",
            "title": "Implement login page",
            "status": "in_progress",
            "priority": "high",
            "is_overdue": false,
            "days_until_due": 3,
            "assigned_by_name": "John Lead",
            "project_name": "WorkNest v2",
            "created_at": "2024-02-01T10:00:00+05:30"
        }
    ]
    ```

    **Error responses:**
    - 403: Role is not employee or team_lead
    - 500: Unexpected server error
    """
    try:
        _require_employee_role(current_user)
        employee_id = str(current_user["_id"])
        svc = TaskService(db)

        query: dict = {"assigned_to": employee_id}
        if status_filter:
            query["status"] = status_filter
        if project_id:
            query["project_id"] = project_id

        tasks = (
            await db.tasks.find(query).sort("created_at", -1).to_list(length=None)
        )
        logger.info(
            f"[EMP_TASKS] Employee {employee_id} fetched {len(tasks)} tasks"
        )

        result: List[TaskResponse] = []
        for task in tasks:
            team_lead = await svc.get_user_details(task["assigned_by"])
            project = await svc.get_project_details(task["project_id"])
            checkpoint_name = svc.extract_checkpoint_name(
                project, task.get("checkpoint_id")
            )
            is_overdue, days_until_due = svc.calculate_task_overdue(
                task.get("due_date"), task["status"]
            )

            result.append(
                TaskResponse(
                    id=str(task["_id"]),
                    title=task["title"],
                    description=task["description"],
                    assigned_to=task["assigned_to"],
                    assigned_to_name=current_user["full_name"],
                    assigned_by=task["assigned_by"],
                    assigned_by_name=(
                        team_lead["full_name"] if team_lead else "Team Lead"
                    ),
                    project_id=task["project_id"],
                    project_name=project["project_name"] if project else "Unknown",
                    checkpoint_id=task.get("checkpoint_id"),
                    checkpoint_name=checkpoint_name,
                    status=task["status"],
                    due_date=task.get("due_date"),
                    priority=task["priority"],
                    created_at=task["created_at"],
                    started_at=task.get("started_at"),
                    submitted_at=task.get("submitted_at"),
                    completed_at=task.get("completed_at"),
                    updated_at=task.get("updated_at"),
                    is_overdue=is_overdue,
                    days_until_due=days_until_due,
                )
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[EMP_TASKS] Unexpected error in get_my_tasks: {str(e)}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve tasks. Please try again later.",
        )


# ---------------------------------------------------------------------------
# GET /employee/tasks/my-tasks/active
# ---------------------------------------------------------------------------

@router.get(
    "/my-tasks/active",
    response_model=List[TaskResponse],
    summary="Get My Active Tasks",
    description=(
        "Retrieve tasks in `assigned` or `in_progress` status for the "
        "current employee. Sorted by due date ascending (nearest deadline first)."
    ),
)
async def get_my_active_tasks(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    **Get active (not yet submitted) tasks for the current employee**

    Only returns tasks with status `assigned` or `in_progress`.
    Sorted by `due_date` ascending so the most urgent task appears first.

    **Response (200):**
    ```json
    [
        {
            "id": "<task_id>",
            "title": "Fix navigation bug",
            "status": "assigned",
            "priority": "critical",
            "due_date": "2024-03-01T00:00:00",
            "is_overdue": false,
            "days_until_due": 2,
            "project_name": "WorkNest v2"
        }
    ]
    ```

    **Error responses:**
    - 403: Role is not employee or team_lead
    - 500: Unexpected server error
    """
    try:
        _require_employee_role(current_user)
        employee_id = str(current_user["_id"])
        svc = TaskService(db)

        tasks = (
            await db.tasks.find(
                {
                    "assigned_to": employee_id,
                    "status": {"$in": ["assigned", "in_progress"]},
                }
            )
            .sort("due_date", 1)  # Nearest deadline first
            .to_list(length=None)
        )
        logger.info(
            f"[EMP_TASKS] Employee {employee_id} has {len(tasks)} active tasks"
        )

        result: List[TaskResponse] = []
        for task in tasks:
            team_lead = await svc.get_user_details(task["assigned_by"])
            project = await svc.get_project_details(task["project_id"])
            checkpoint_name = svc.extract_checkpoint_name(
                project, task.get("checkpoint_id")
            )
            # Active tasks are never "completed", so both is_overdue paths apply
            is_overdue, days_until_due = svc.calculate_task_overdue(
                task.get("due_date"), task["status"]
            )

            result.append(
                TaskResponse(
                    id=str(task["_id"]),
                    title=task["title"],
                    description=task["description"],
                    assigned_to=task["assigned_to"],
                    assigned_to_name=current_user["full_name"],
                    assigned_by=task["assigned_by"],
                    assigned_by_name=(
                        team_lead["full_name"] if team_lead else "Team Lead"
                    ),
                    project_id=task["project_id"],
                    project_name=project["project_name"] if project else "Unknown",
                    checkpoint_id=task.get("checkpoint_id"),
                    checkpoint_name=checkpoint_name,
                    status=task["status"],
                    due_date=task.get("due_date"),
                    priority=task["priority"],
                    created_at=task["created_at"],
                    started_at=task.get("started_at"),
                    submitted_at=task.get("submitted_at"),
                    completed_at=task.get("completed_at"),
                    updated_at=task.get("updated_at"),
                    is_overdue=is_overdue,
                    days_until_due=days_until_due,
                )
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[EMP_TASKS] Unexpected error in get_my_active_tasks: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve active tasks. Please try again later.",
        )


# ---------------------------------------------------------------------------
# GET /employee/tasks/my-tasks/stats/summary
# NOTE: must be registered BEFORE /my-tasks/{task_id} to avoid path conflict
# ---------------------------------------------------------------------------

@router.get(
    "/my-tasks/stats/summary",
    summary="Get My Task Summary",
    description=(
        "Return aggregated task statistics for the employee dashboard: "
        "counts per status, completion rate, overdue tasks, high-priority "
        "active count, and recent completions (last 7 days)."
    ),
)
async def get_my_task_summary(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    **Get task summary statistics for the employee dashboard**

    **Response (200):**
    ```json
    {
        "total_tasks": 25,
        "tasks_by_status": {
            "assigned": 3,
            "in_progress": 4,
            "pending_review": 2,
            "completed": 14,
            "revision_needed": 2
        },
        "completion_rate": 56.0,
        "overdue_tasks": [
            {
                "task_id": "<id>",
                "title": "Fix auth bug",
                "due_date": "2024-02-10T00:00:00",
                "days_overdue": 5,
                "priority": "high",
                "project_name": "WorkNest v2"
            }
        ],
        "overdue_count": 1,
        "high_priority_tasks": 4,
        "recent_completions": 3
    }
    ```

    **Error responses:**
    - 403: Role is not employee or team_lead
    - 500: Unexpected server error
    """
    try:
        _require_employee_role(current_user)
        employee_id = str(current_user["_id"])
        svc = TaskService(db)

        summary = await svc.get_employee_task_summary(employee_id)
        logger.info(
            f"[EMP_TASKS] Summary fetched for employee {employee_id}: "
            f"total={summary['total_tasks']}, overdue={summary['overdue_count']}"
        )
        return summary

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[EMP_TASKS] Unexpected error in get_my_task_summary: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve task summary. Please try again later.",
        )


# ---------------------------------------------------------------------------
# GET /employee/tasks/my-tasks/{task_id}
# ---------------------------------------------------------------------------

@router.get(
    "/my-tasks/{task_id}",
    response_model=TaskDetailResponse,
    summary="Get My Task Details",
    description=(
        "Retrieve full details for a single task assigned to the current "
        "employee, including review notes, feedback, and checkpoint details."
    ),
)
async def get_my_task_details(
    task_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    **Get detailed information about a specific task (employee view)**

    **Path parameter:**
    - `task_id`: MongoDB ObjectId of the task

    **Response (200):**
    ```json
    {
        "id": "<task_id>",
        "title": "Implement login page",
        "description": "Build the login UI with form validation",
        "status": "revision_needed",
        "review_notes": "Please fix the error handling in the login form.",
        "reviewed_by_name": "John Lead",
        "reviewed_at": "2024-02-22T15:00:00+05:30",
        "employee_notes": "Used React Hook Form",
        "project_details": {
            "project_id": "<id>",
            "project_name": "WorkNest v2",
            "status": "active"
        },
        "checkpoint_details": null,
        "is_overdue": true,
        "days_until_due": -2
    }
    ```

    **Error responses:**
    - 403: Role not allowed / task not assigned to you
    - 404: Task not found
    - 500: Unexpected server error
    """
    try:
        _require_employee_role(current_user)
        employee_id = str(current_user["_id"])
        svc = TaskService(db)

        task = await svc.get_task_by_id(task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )

        # Employee can only view their own tasks
        if task["assigned_to"] != employee_id:
            logger.warning(
                f"[EMP_TASKS] Employee {employee_id} tried to view task "
                f"{task_id} assigned to {task['assigned_to']}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this task",
            )

        team_lead = await svc.get_user_details(task["assigned_by"])
        project = await svc.get_project_details(task["project_id"])

        # Reviewer name (populated only after review)
        reviewer_name: Optional[str] = None
        if task.get("reviewed_by"):
            reviewer = await svc.get_user_details(task["reviewed_by"])
            reviewer_name = reviewer["full_name"] if reviewer else "Unknown"

        checkpoint_name = svc.extract_checkpoint_name(project, task.get("checkpoint_id"))
        checkpoint_details = svc.extract_checkpoint_details(
            project, task.get("checkpoint_id")
        )
        is_overdue, days_until_due = svc.calculate_task_overdue(
            task.get("due_date"), task["status"]
        )

        logger.info(
            f"[EMP_TASKS] Task {task_id} details fetched by employee {employee_id}"
        )

        return TaskDetailResponse(
            id=str(task["_id"]),
            title=task["title"],
            description=task["description"],
            assigned_to=task["assigned_to"],
            assigned_to_name=current_user["full_name"],
            assigned_by=task["assigned_by"],
            assigned_by_name=team_lead["full_name"] if team_lead else "Team Lead",
            project_id=task["project_id"],
            project_name=project["project_name"] if project else "Unknown",
            checkpoint_id=task.get("checkpoint_id"),
            checkpoint_name=checkpoint_name,
            status=task["status"],
            due_date=task.get("due_date"),
            priority=task["priority"],
            created_at=task["created_at"],
            started_at=task.get("started_at"),
            submitted_at=task.get("submitted_at"),
            completed_at=task.get("completed_at"),
            updated_at=task.get("updated_at"),
            is_overdue=is_overdue,
            days_until_due=days_until_due,
            review_notes=task.get("review_notes"),
            reviewed_by=task.get("reviewed_by"),
            reviewed_by_name=reviewer_name,
            reviewed_at=task.get("reviewed_at"),
            employee_notes=task.get("employee_notes"),
            project_details={
                "project_id": task["project_id"],
                "project_name": project["project_name"] if project else "Unknown",
                "status": project["status"] if project else None,
            },
            checkpoint_details=checkpoint_details,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[EMP_TASKS] Unexpected error in get_my_task_details for "
            f"{task_id}: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve task details. Please try again later.",
        )


# ---------------------------------------------------------------------------
# PATCH /employee/tasks/my-tasks/{task_id}/status
# ---------------------------------------------------------------------------

@router.patch(
    "/my-tasks/{task_id}/status",
    response_model=TaskDetailResponse,
    summary="Update My Task Status",
    description=(
        "Employee advances their task through the workflow by updating its "
        "status. When submitted for review the team lead is notified."
    ),
)
async def update_my_task_status(
    task_id: str,
    status_data: TaskStatusUpdate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    **Update task status (Employee only)**

    **Allowed status transitions:**
    | Current status   | Can move to     |
    |------------------|-----------------|
    | `assigned`       | `in_progress`   |
    | `in_progress`    | `pending_review`|
    | `revision_needed`| `in_progress`   |

    **Request body:**
    ```json
    {
        "status": "pending_review",
        "employee_notes": "All acceptance criteria met, tested on Chrome + FF."
    }
    ```

    **Side-effects:**
    - When `status` → `pending_review`: team lead receives an in-app notification.
    - An audit log entry is always written.
    - `started_at` is stamped on the **first** transition to `in_progress`.
    - `submitted_at` is stamped on every transition to `pending_review`.

    **Response (200):** Full `TaskDetailResponse` reflecting the new state.

    **Error responses:**
    - 400: Invalid status transition
    - 403: Role not allowed / task not assigned to you
    - 404: Task not found
    - 500: Unexpected server error
    """
    try:
        _require_employee_role(current_user)
        employee_id = str(current_user["_id"])
        svc = TaskService(db)

        task = await svc.get_task_by_id(task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )

        # Employee can only update their own tasks
        if task["assigned_to"] != employee_id:
            logger.warning(
                f"[EMP_TASKS] Employee {employee_id} tried to update status of "
                f"task {task_id} assigned to {task['assigned_to']}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to update this task",
            )

        current_task_status = task["status"]
        new_status = status_data.status

        # Validate transition (uses employee-specific rules)
        is_valid, error_msg = svc.validate_employee_status_transition(
            current_task_status, new_status
        )
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg,
            )

        # Build update payload
        update_data: dict = {
            "status": new_status,
            "updated_at": now_ist(),
        }

        if status_data.employee_notes:
            update_data["employee_notes"] = status_data.employee_notes

        # Stamps — only set started_at on the very first in_progress transition
        if new_status == "in_progress" and not task.get("started_at"):
            update_data["started_at"] = now_ist()

        if new_status == "pending_review":
            update_data["submitted_at"] = now_ist()

        await db.tasks.update_one({"_id": task["_id"]}, {"$set": update_data})
        logger.info(
            f"[EMP_TASKS] Task {task_id} status updated by employee "
            f"{employee_id}: {current_task_status} → {new_status}"
        )

        # --- Notify team lead when task is submitted for review ---
        if new_status == "pending_review":
            project = await svc.get_project_details(task["project_id"])
            project_name = project["project_name"] if project else "Unknown"
            await svc.send_task_message(
                from_user_id=employee_id,
                to_user_id=task["assigned_by"],
                content=(
                    f"📋 Task submitted for review: {task['title']}\n"
                    f"Project: {project_name}\n"
                    f"Notes: {status_data.employee_notes or 'No notes'}"
                ),
                task_id=task_id,
                project_id=task["project_id"],
            )

        # --- Audit log ---
        await svc.create_audit_log(
            action_type="employee_task_status_updated",
            performed_by=employee_id,
            user_role=current_user["role"],
            details={
                "task_id": task_id,
                "old_status": current_task_status,
                "new_status": new_status,
            },
        )

        # --- Return full detail of updated task ---
        updated_task = await svc.get_task_by_id(task_id)
        team_lead = await svc.get_user_details(updated_task["assigned_by"])
        project = await svc.get_project_details(updated_task["project_id"])
        checkpoint_name = svc.extract_checkpoint_name(
            project, updated_task.get("checkpoint_id")
        )
        checkpoint_details = svc.extract_checkpoint_details(
            project, updated_task.get("checkpoint_id")
        )

        reviewer_name: Optional[str] = None
        if updated_task.get("reviewed_by"):
            reviewer = await svc.get_user_details(updated_task["reviewed_by"])
            reviewer_name = reviewer["full_name"] if reviewer else "Unknown"

        return TaskDetailResponse(
            id=str(updated_task["_id"]),
            title=updated_task["title"],
            description=updated_task["description"],
            assigned_to=updated_task["assigned_to"],
            assigned_to_name=current_user["full_name"],
            assigned_by=updated_task["assigned_by"],
            assigned_by_name=team_lead["full_name"] if team_lead else "Team Lead",
            project_id=updated_task["project_id"],
            project_name=project["project_name"] if project else "Unknown",
            checkpoint_id=updated_task.get("checkpoint_id"),
            checkpoint_name=checkpoint_name,
            status=updated_task["status"],
            due_date=updated_task.get("due_date"),
            priority=updated_task["priority"],
            created_at=updated_task["created_at"],
            started_at=updated_task.get("started_at"),
            submitted_at=updated_task.get("submitted_at"),
            completed_at=updated_task.get("completed_at"),
            updated_at=updated_task.get("updated_at"),
            review_notes=updated_task.get("review_notes"),
            reviewed_by=updated_task.get("reviewed_by"),
            reviewed_by_name=reviewer_name,
            reviewed_at=updated_task.get("reviewed_at"),
            employee_notes=updated_task.get("employee_notes"),
            project_details={
                "project_id": updated_task["project_id"],
                "project_name": project["project_name"] if project else "Unknown",
                "status": project["status"] if project else None,
            },
            checkpoint_details=checkpoint_details,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[EMP_TASKS] Unexpected error in update_my_task_status for "
            f"{task_id}: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update task status. Please try again later.",
        )