"""
Team Lead – Task Management Routes
====================================
Provides full CRUD + review workflow for tasks assigned by a Team Lead.

Architecture:
    Route  →  TaskService  →  MongoDB
    - Routes handle: authentication, HTTP status, request validation, API docs.
    - TaskService handles: validation logic, document fetching, side-effects.
    - No raw DB calls from the route handlers (zero coupling).

Error-handling strategy:
    - HTTPException is always re-raised as-is (preserves caller's status code).
    - Unexpected exceptions log the traceback at ERROR level and return HTTP 500.
    - Side-effects (notifications, audit logs) are non-fatal inside TaskService.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import List, Optional
import logging

from api.v1.deps import get_current_team_lead, get_database
from schemas.task import (
    TaskCreate,
    TaskDetailResponse,
    TaskResponse,
    TaskReviewUpdate,
    TaskUpdate,
)
from services.task_service import TaskService
from utils.timezone import now_ist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/team-lead/tasks", tags=["Team Lead - Tasks"])


# ---------------------------------------------------------------------------
# POST /team-lead/tasks/
# ---------------------------------------------------------------------------

@router.post(
    "/",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Task",
    description=(
        "Create a new task and assign it to an employee. "
        "Only the authenticated Team Lead can call this endpoint. "
        "The project must be assigned to this Team Lead and the employee must "
        "belong to the Team Lead's team."
    ),
)
async def create_task(
    task_data: TaskCreate,
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **Create and assign a task to an employee (Team Lead only)**

    **Request body:**
    ```json
    {
        "title": "Implement login page",
        "description": "Build the login UI with form validation",
        "assigned_to": "<employee_user_id>",
        "project_id": "<project_id>",
        "checkpoint_id": "<checkpoint_id_or_null>",
        "due_date": "2024-03-01T00:00:00",
        "priority": "high"
    }
    ```

    **Response (201):**
    ```json
    {
        "id": "<task_id>",
        "title": "Implement login page",
        "description": "Build the login UI with form validation",
        "assigned_to": "<employee_user_id>",
        "assigned_to_name": "Jane Doe",
        "assigned_by": "<team_lead_user_id>",
        "assigned_by_name": "John Lead",
        "project_id": "<project_id>",
        "project_name": "WorkNest v2",
        "checkpoint_id": null,
        "checkpoint_name": null,
        "status": "assigned",
        "due_date": "2024-03-01T00:00:00",
        "priority": "high",
        "created_at": "2024-02-01T10:00:00+05:30",
        "started_at": null,
        "submitted_at": null,
        "completed_at": null,
        "updated_at": null
    }
    ```

    **Error responses:**
    - 403: Project not assigned to you / Employee not in your team
    - 404: Employee not found / Checkpoint not found
    - 400: Employee is inactive
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        # --- Guard: project belongs to this team lead ---
        if not await svc.verify_project_belongs_to_team_lead(
            task_data.project_id, team_lead_id
        ):
            logger.warning(
                f"[TASKS] Team lead {team_lead_id} tried to create task for "
                f"project {task_data.project_id} — not their project"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only create tasks for projects assigned to you",
            )

        # --- Guard: employee is in this team lead's team ---
        if not await svc.verify_employee_in_team(task_data.assigned_to, team_lead_id):
            logger.warning(
                f"[TASKS] Employee {task_data.assigned_to} is not in team of "
                f"lead {team_lead_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Employee must be in your team",
            )

        # --- Guard: employee exists and is active ---
        employee = await svc.get_user_details(task_data.assigned_to)
        if not employee:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Employee not found",
            )
        if not employee.get("is_active"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot assign task to inactive employee",
            )

        # --- Guard: checkpoint exists (when provided) ---
        if task_data.checkpoint_id:
            if not await svc.verify_checkpoint_exists(
                task_data.project_id, task_data.checkpoint_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Checkpoint not found in this project",
                )

        # --- Fetch project for name/notification ---
        project = await svc.get_project_details(task_data.project_id)

        # --- Build task document ---
        new_task = {
            "title": task_data.title,
            "description": task_data.description,
            "assigned_to": task_data.assigned_to,
            "assigned_by": team_lead_id,
            "project_id": task_data.project_id,
            "checkpoint_id": task_data.checkpoint_id,
            "status": "assigned",
            "due_date": task_data.due_date,
            "priority": task_data.priority,
            "created_at": now_ist(),
            "started_at": None,
            "submitted_at": None,
            "completed_at": None,
            "review_notes": None,
            "reviewed_by": None,
            "reviewed_at": None,
            "employee_notes": None,
            "updated_at": None,
        }

        result = await db.tasks.insert_one(new_task)
        task_id = str(result.inserted_id)
        logger.info(
            f"[TASKS] Task {task_id} created by lead {team_lead_id} "
            f"for employee {task_data.assigned_to}"
        )

        # --- Sync project task counts ---
        await svc.update_project_task_counts(task_data.project_id)

        # --- Send in-app notification to employee ---
        due_label = (
            task_data.due_date.strftime("%Y-%m-%d") if task_data.due_date else "No deadline"
        )
        project_name = project["project_name"] if project else "Unknown"
        await svc.send_task_message(
            from_user_id=team_lead_id,
            to_user_id=task_data.assigned_to,
            content=(
                f"New task assigned: {task_data.title}\n"
                f"Project: {project_name}\n"
                f"Due: {due_label}"
            ),
            task_id=task_id,
            project_id=task_data.project_id,
        )

        # --- Audit log ---
        await svc.create_audit_log(
            action_type="task_created",
            performed_by=team_lead_id,
            user_role=current_user["role"],
            details={
                "task_id": task_id,
                "task_title": task_data.title,
                "assigned_to": task_data.assigned_to,
                "project_id": task_data.project_id,
            },
        )

        # --- Build response ---
        checkpoint_name = svc.extract_checkpoint_name(project, task_data.checkpoint_id)

        return TaskResponse(
            id=task_id,
            title=new_task["title"],
            description=new_task["description"],
            assigned_to=new_task["assigned_to"],
            assigned_to_name=employee["full_name"],
            assigned_by=new_task["assigned_by"],
            assigned_by_name=current_user["full_name"],
            project_id=new_task["project_id"],
            project_name=project_name,
            checkpoint_id=new_task["checkpoint_id"],
            checkpoint_name=checkpoint_name,
            status=new_task["status"],
            due_date=new_task["due_date"],
            priority=new_task["priority"],
            created_at=new_task["created_at"],
            started_at=new_task["started_at"],
            submitted_at=new_task["submitted_at"],
            completed_at=new_task["completed_at"],
            updated_at=new_task["updated_at"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TASKS] Unexpected error in create_task: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create task. Please try again later.",
        )


# ---------------------------------------------------------------------------
# GET /team-lead/tasks/
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=List[TaskResponse],
    summary="List Team Lead Tasks",
    description=(
        "Retrieve all tasks created by the authenticated Team Lead. "
        "Supports optional filtering by project, status, and assigned employee."
    ),
)
async def get_team_lead_tasks(
    project_id: Optional[str] = Query(None, description="Filter by project ID"),
    status_filter: Optional[str] = Query(None, description="Filter by task status"),
    assigned_to: Optional[str] = Query(None, description="Filter by employee user ID"),
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **List all tasks assigned by this Team Lead**

    **Query parameters:**
    - `project_id` *(optional)*: Only tasks from this project
    - `status_filter` *(optional)*: `assigned` | `in_progress` | `pending_review`
      | `completed` | `revision_needed`
    - `assigned_to` *(optional)*: Only tasks assigned to this employee

    **Response (200):**
    ```json
    [
        {
            "id": "<task_id>",
            "title": "Implement login page",
            "status": "in_progress",
            "priority": "high",
            "is_overdue": false,
            "days_until_due": 5,
            ...
        }
    ]
    ```

    **Error responses:**
    - 403: Requested project not assigned to you / Employee not in your team
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        query: dict = {"assigned_by": team_lead_id}

        if project_id:
            if not await svc.verify_project_belongs_to_team_lead(
                project_id, team_lead_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have access to this project",
                )
            query["project_id"] = project_id

        if status_filter:
            query["status"] = status_filter

        if assigned_to:
            if not await svc.verify_employee_in_team(assigned_to, team_lead_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Employee not in your team",
                )
            query["assigned_to"] = assigned_to

        tasks = (
            await db.tasks.find(query).sort("created_at", -1).to_list(length=1000)
        )
        logger.info(
            f"[TASKS] Team lead {team_lead_id} fetched {len(tasks)} tasks"
        )

        result: List[TaskResponse] = []
        for task in tasks:
            employee = await svc.get_user_details(task["assigned_to"])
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
                    assigned_to_name=employee["full_name"] if employee else "Unknown",
                    assigned_by=task["assigned_by"],
                    assigned_by_name=current_user["full_name"],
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
            f"[TASKS] Unexpected error in get_team_lead_tasks: {str(e)}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve tasks. Please try again later.",
        )


# ---------------------------------------------------------------------------
# GET /team-lead/tasks/pending-review
# ---------------------------------------------------------------------------

@router.get(
    "/pending-review",
    response_model=List[TaskResponse],
    summary="Get Tasks Pending Review",
    description=(
        "Retrieve all tasks submitted by employees that are waiting for Team "
        "Lead review. Ordered oldest-first (FIFO) to encourage timely review."
    ),
)
async def get_tasks_pending_review(
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **Get all tasks awaiting Team Lead review**

    Tasks in `pending_review` status are returned sorted by submission time
    (oldest first) so the Team Lead sees the queue in priority order.

    **Response (200):**
    ```json
    [
        {
            "id": "<task_id>",
            "title": "Fix navigation bug",
            "status": "pending_review",
            "submitted_at": "2024-02-20T14:30:00+05:30",
            "assigned_to_name": "Jane Doe",
            "project_name": "WorkNest v2",
            ...
        }
    ]
    ```

    **Error responses:**
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        tasks = (
            await db.tasks.find(
                {"assigned_by": team_lead_id, "status": "pending_review"}
            )
            .sort("submitted_at", 1)  # Oldest first
            .to_list(length=1000)
        )
        logger.info(
            f"[TASKS] Team lead {team_lead_id} has {len(tasks)} tasks pending review"
        )

        result: List[TaskResponse] = []
        for task in tasks:
            employee = await svc.get_user_details(task["assigned_to"])
            project = await svc.get_project_details(task["project_id"])
            checkpoint_name = svc.extract_checkpoint_name(
                project, task.get("checkpoint_id")
            )

            result.append(
                TaskResponse(
                    id=str(task["_id"]),
                    title=task["title"],
                    description=task["description"],
                    assigned_to=task["assigned_to"],
                    assigned_to_name=employee["full_name"] if employee else "Unknown",
                    assigned_by=task["assigned_by"],
                    assigned_by_name=current_user["full_name"],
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
                )
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[TASKS] Unexpected error in get_tasks_pending_review: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve pending review tasks. Please try again later.",
        )


# ---------------------------------------------------------------------------
# GET /team-lead/tasks/{task_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{task_id}",
    response_model=TaskDetailResponse,
    summary="Get Task Details",
    description=(
        "Retrieve full details for a single task including review notes, "
        "employee notes, reviewer information, and checkpoint details."
    ),
)
async def get_task_details(
    task_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **Get detailed information for a specific task**

    Returns all task fields including review history, employee notes, and
    linked checkpoint details.

    **Path parameter:**
    - `task_id`: MongoDB ObjectId of the task

    **Response (200):**
    ```json
    {
        "id": "<task_id>",
        "title": "Implement login page",
        "description": "Build the login UI with form validation",
        "status": "completed",
        "review_notes": "Looks great, well done!",
        "reviewed_by": "<team_lead_id>",
        "reviewed_by_name": "John Lead",
        "reviewed_at": "2024-02-25T16:00:00+05:30",
        "employee_notes": "Used React Hook Form for validation",
        "project_details": {
            "project_id": "<project_id>",
            "project_name": "WorkNest v2",
            "status": "active"
        },
        "checkpoint_details": {
            "checkpoint_id": "<cp_id>",
            "name": "Phase 1",
            "percentage": 25,
            "status": "in_progress"
        },
        ...
    }
    ```

    **Error responses:**
    - 400: Invalid task ID format
    - 403: Task not assigned by you
    - 404: Task not found
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        task = await svc.get_task_by_id(task_id)
        if task is None:
            # get_task_by_id returns None for both invalid ID and not-found
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )

        # --- Authorization: task must have been created by this team lead ---
        if task["assigned_by"] != team_lead_id:
            logger.warning(
                f"[TASKS] Team lead {team_lead_id} attempted to view task "
                f"{task_id} owned by {task['assigned_by']}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this task",
            )

        employee = await svc.get_user_details(task["assigned_to"])
        project = await svc.get_project_details(task["project_id"])

        # Reviewer details (when task has been reviewed)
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

        logger.info(f"[TASKS] Task {task_id} details fetched by lead {team_lead_id}")

        return TaskDetailResponse(
            id=str(task["_id"]),
            title=task["title"],
            description=task["description"],
            assigned_to=task["assigned_to"],
            assigned_to_name=employee["full_name"] if employee else "Unknown",
            assigned_by=task["assigned_by"],
            assigned_by_name=current_user["full_name"],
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
            f"[TASKS] Unexpected error in get_task_details for {task_id}: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve task details. Please try again later.",
        )


# ---------------------------------------------------------------------------
# PATCH /team-lead/tasks/{task_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Update Task",
    description=(
        "Partially update task metadata (title, description, assignee, "
        "checkpoint, due date, priority). Only the Team Lead who created "
        "the task may update it."
    ),
)
async def update_task(
    task_id: str,
    task_data: TaskUpdate,
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **Update task metadata (Team Lead only)**

    All fields are optional — only include the fields you want to change.

    **Request body:**
    ```json
    {
        "title": "Updated title",
        "priority": "critical",
        "due_date": "2024-04-01T00:00:00",
        "assigned_to": "<new_employee_id>",
        "checkpoint_id": "<checkpoint_id_or_empty_string_to_remove>"
    }
    ```

    **Response (200):** Updated `TaskResponse`

    **Notes:**
    - Send `"checkpoint_id": ""` (empty string) to remove an existing checkpoint.
    - Changing `assigned_to` is validated against your team members.

    **Error responses:**
    - 403: Task not owned by you / Employee not in team
    - 404: Task not found / Checkpoint not found
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        task = await svc.get_task_by_id(task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )

        if task["assigned_by"] != team_lead_id:
            logger.warning(
                f"[TASKS] Team lead {team_lead_id} attempted to update task "
                f"{task_id} owned by {task['assigned_by']}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to update this task",
            )

        update_data: dict = {}

        if task_data.title is not None:
            update_data["title"] = task_data.title

        if task_data.description is not None:
            update_data["description"] = task_data.description

        if task_data.assigned_to is not None:
            if not await svc.verify_employee_in_team(task_data.assigned_to, team_lead_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Employee must be in your team",
                )
            update_data["assigned_to"] = task_data.assigned_to

        if task_data.checkpoint_id is not None:
            if task_data.checkpoint_id == "":
                # Empty string means "remove checkpoint"
                update_data["checkpoint_id"] = None
            else:
                if not await svc.verify_checkpoint_exists(
                    task["project_id"], task_data.checkpoint_id
                ):
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Checkpoint not found in this project",
                    )
                update_data["checkpoint_id"] = task_data.checkpoint_id

        if task_data.due_date is not None:
            update_data["due_date"] = task_data.due_date

        if task_data.priority is not None:
            update_data["priority"] = task_data.priority

        if update_data:
            update_data["updated_at"] = now_ist()
            await db.tasks.update_one(
                {"_id": task["_id"]},
                {"$set": update_data},
            )
            logger.info(
                f"[TASKS] Task {task_id} updated by lead {team_lead_id}; "
                f"fields: {list(update_data.keys())}"
            )
            await svc.create_audit_log(
                action_type="task_updated",
                performed_by=team_lead_id,
                user_role=current_user["role"],
                details={
                    "task_id": task_id,
                    "updated_fields": list(update_data.keys()),
                },
            )
        else:
            logger.debug(f"[TASKS] No changes provided for task {task_id}")

        # --- Return fresh task ---
        updated_task = await svc.get_task_by_id(task_id)
        employee = await svc.get_user_details(updated_task["assigned_to"])
        project = await svc.get_project_details(updated_task["project_id"])
        checkpoint_name = svc.extract_checkpoint_name(
            project, updated_task.get("checkpoint_id")
        )

        return TaskResponse(
            id=str(updated_task["_id"]),
            title=updated_task["title"],
            description=updated_task["description"],
            assigned_to=updated_task["assigned_to"],
            assigned_to_name=employee["full_name"] if employee else "Unknown",
            assigned_by=updated_task["assigned_by"],
            assigned_by_name=current_user["full_name"],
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
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[TASKS] Unexpected error in update_task for {task_id}: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update task. Please try again later.",
        )


# ---------------------------------------------------------------------------
# PATCH /team-lead/tasks/{task_id}/review
# ---------------------------------------------------------------------------

@router.patch(
    "/{task_id}/review",
    response_model=TaskDetailResponse,
    summary="Review Task",
    description=(
        "Manually validate a submitted task. The Team Lead can mark it as "
        "`completed` or send it back as `revision_needed`. "
        "Task must be in `pending_review` status."
    ),
)
async def review_task(
    task_id: str,
    review_data: TaskReviewUpdate,
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **Review and validate a submitted task (Team Lead only)**

    This is the **manual validation step** in the workflow:
    `in_progress → pending_review → completed | revision_needed`

    **Request body:**
    ```json
    {
        "status": "completed",
        "review_notes": "Good work, all acceptance criteria met."
    }
    ```
    or
    ```json
    {
        "status": "revision_needed",
        "review_notes": "Please fix the error handling in the login form."
    }
    ```

    **Response (200):** Full `TaskDetailResponse` with review information

    **Error responses:**
    - 400: Task is not in `pending_review` status
    - 403: Task not owned by you
    - 404: Task not found
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        task = await svc.get_task_by_id(task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )

        if task["assigned_by"] != team_lead_id:
            logger.warning(
                f"[TASKS] Team lead {team_lead_id} attempted to review task "
                f"{task_id} owned by {task['assigned_by']}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to review this task",
            )

        if task["status"] != "pending_review":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Task must be in 'pending_review' status. "
                    f"Current status: {task['status']}"
                ),
            )

        # --- Apply review ---
        review_update: dict = {
            "status": review_data.status,
            "review_notes": review_data.review_notes,
            "reviewed_by": team_lead_id,
            "reviewed_at": now_ist(),
            "updated_at": now_ist(),
        }
        if review_data.status == "completed":
            review_update["completed_at"] = now_ist()

        await db.tasks.update_one(
            {"_id": task["_id"]},
            {"$set": review_update},
        )
        logger.info(
            f"[TASKS] Task {task_id} reviewed by lead {team_lead_id}: "
            f"{review_data.status}"
        )

        # --- Sync project task counts ---
        await svc.update_project_task_counts(task["project_id"])

        # --- Notify employee ---
        if review_data.status == "completed":
            notification_content = (
                f"✅ Task COMPLETED: {task['title']}\n"
                f"Review: {review_data.review_notes or 'No notes'}"
            )
        else:
            notification_content = (
                f"🔄 Task needs revision: {task['title']}\n"
                f"Feedback: {review_data.review_notes or 'Please review and resubmit'}"
            )
        await svc.send_task_message(
            from_user_id=team_lead_id,
            to_user_id=task["assigned_to"],
            content=notification_content,
            task_id=task_id,
            project_id=task["project_id"],
        )

        # --- Audit log ---
        await svc.create_audit_log(
            action_type="task_reviewed",
            performed_by=team_lead_id,
            user_role=current_user["role"],
            details={
                "task_id": task_id,
                "review_status": review_data.status,
                "has_notes": review_data.review_notes is not None,
            },
        )

        # --- Return full detail of updated task ---
        updated_task = await svc.get_task_by_id(task_id)
        employee = await svc.get_user_details(updated_task["assigned_to"])
        project = await svc.get_project_details(updated_task["project_id"])
        checkpoint_name = svc.extract_checkpoint_name(
            project, updated_task.get("checkpoint_id")
        )
        checkpoint_details = svc.extract_checkpoint_details(
            project, updated_task.get("checkpoint_id")
        )

        return TaskDetailResponse(
            id=str(updated_task["_id"]),
            title=updated_task["title"],
            description=updated_task["description"],
            assigned_to=updated_task["assigned_to"],
            assigned_to_name=employee["full_name"] if employee else "Unknown",
            assigned_by=updated_task["assigned_by"],
            assigned_by_name=current_user["full_name"],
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
            reviewed_by_name=current_user["full_name"],
            reviewed_at=updated_task.get("reviewed_at"),
            employee_notes=updated_task.get("employee_notes"),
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
            f"[TASKS] Unexpected error in review_task for {task_id}: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to review task. Please try again later.",
        )


# ---------------------------------------------------------------------------
# DELETE /team-lead/tasks/{task_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/{task_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete Task",
    description=(
        "Permanently delete a task. Only the Team Lead who originally created "
        "the task may delete it. Project task counts are re-synced after deletion."
    ),
)
async def delete_task(
    task_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db=Depends(get_database),
):
    """
    **Delete a task (Team Lead only)**

    **Path parameter:**
    - `task_id`: MongoDB ObjectId of the task to delete

    **Response (200):**
    ```json
    {
        "message": "Task deleted successfully",
        "task_id": "<task_id>"
    }
    ```

    **Error responses:**
    - 403: Task not created by you
    - 404: Task not found
    - 500: Unexpected server error
    """
    try:
        team_lead_id = str(current_user["_id"])
        svc = TaskService(db)

        task = await svc.get_task_by_id(task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )

        if task["assigned_by"] != team_lead_id:
            logger.warning(
                f"[TASKS] Team lead {team_lead_id} attempted to delete task "
                f"{task_id} owned by {task['assigned_by']}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to delete this task",
            )

        await db.tasks.delete_one({"_id": task["_id"]})
        logger.info(f"[TASKS] Task {task_id} deleted by lead {team_lead_id}")

        # --- Sync project task counts ---
        await svc.update_project_task_counts(task["project_id"])

        # --- Audit log ---
        await svc.create_audit_log(
            action_type="task_deleted",
            performed_by=team_lead_id,
            user_role=current_user["role"],
            details={
                "task_id": task_id,
                "task_title": task["title"],
                "project_id": task["project_id"],
            },
        )

        return {"message": "Task deleted successfully", "task_id": task_id}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[TASKS] Unexpected error in delete_task for {task_id}: {str(e)}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete task. Please try again later.",
        )