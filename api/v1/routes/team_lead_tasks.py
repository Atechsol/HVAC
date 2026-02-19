from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_team_lead, get_current_user, get_database
from schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskDetailResponse, TaskReviewUpdate
from bson import ObjectId
from typing import List, Optional
from datetime import datetime
import uuid
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/team-lead/tasks", tags=["Team Lead - Tasks"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db) -> dict:
    """Get user details"""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return user
    except:
        return None

async def get_project_details(project_id: str, db) -> dict:
    """Get project details"""
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
        return project
    except:
        return None

async def verify_employee_in_team(employee_id: str, team_lead_id: str, db) -> bool:
    """Verify that employee is in team lead's team"""
    employee = await get_user_details(employee_id, db)
    if not employee:
        return False
    
    # Check if employee's team is managed by this team lead
    if employee.get("team_id"):
        team = await db.teams.find_one({"_id": ObjectId(employee["team_id"])})
        if team and team.get("team_lead_id") == team_lead_id:
            return True
    
    return False

async def verify_project_belongs_to_team_lead(project_id: str, team_lead_id: str, db) -> bool:
    """Verify that project is assigned to this team lead"""
    project = await get_project_details(project_id, db)
    if not project:
        return False
    return project.get("assigned_to_team_lead") == team_lead_id

async def verify_checkpoint_exists(project_id: str, checkpoint_id: str, db) -> bool:
    """Verify checkpoint exists in project"""
    project = await get_project_details(project_id, db)
    if not project:
        return False
    
    for cp in project.get("checkpoints", []):
        if cp["checkpoint_id"] == checkpoint_id:
            return True
    return False

async def update_project_task_counts(project_id: str, db):
    """Update project's task counts"""
    total_tasks = await db.tasks.count_documents({"project_id": project_id})
    completed_tasks = await db.tasks.count_documents({
        "project_id": project_id,
        "status": "completed"
    })
    
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$set": {
                "total_tasks": total_tasks,
                "completed_tasks": completed_tasks,
                "updated_at": now_ist()
            }
        }
    )

# ============= TASK CRUD =============

@router.post("/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    task_data: TaskCreate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Create a new task and assign to Employee (Team Lead only)"""
    
    # Verify project belongs to this team lead
    if not await verify_project_belongs_to_team_lead(task_data.project_id, str(current_user["_id"]), db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only create tasks for projects assigned to you"
        )
    
    # Verify employee is in team lead's team
    if not await verify_employee_in_team(task_data.assigned_to, str(current_user["_id"]), db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee must be in your team"
        )
    
    # Verify employee exists and is active
    employee = await get_user_details(task_data.assigned_to, db)
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found"
        )
    
    if not employee.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign task to inactive employee"
        )
    
    # Verify checkpoint if provided
    if task_data.checkpoint_id:
        if not await verify_checkpoint_exists(task_data.project_id, task_data.checkpoint_id, db):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Checkpoint not found in this project"
            )
    
    # Get project details
    project = await get_project_details(task_data.project_id, db)
    
    # Create task
    new_task = {
        "title": task_data.title,
        "description": task_data.description,
        "assigned_to": task_data.assigned_to,
        "assigned_by": str(current_user["_id"]),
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
        "updated_at": None
    }
    
    result = await db.tasks.insert_one(new_task)
    task_id = str(result.inserted_id)
    
    # Update project task counts
    await update_project_task_counts(task_data.project_id, db)
    
    # Notify employee
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": task_data.assigned_to,
        "content": f"New task assigned: {task_data.title}\nProject: {project['project_name']}\nDue: {task_data.due_date.strftime('%Y-%m-%d') if task_data.due_date else 'No deadline'}",
        "task_id": task_id,
        "project_id": task_data.project_id,
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "task_created",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "task_id": task_id,
            "task_title": task_data.title,
            "assigned_to": task_data.assigned_to,
            "project_id": task_data.project_id
        },
        "timestamp": now_ist()
    })
    
    # Get checkpoint name if exists
    checkpoint_name = None
    if task_data.checkpoint_id:
        for cp in project.get("checkpoints", []):
            if cp["checkpoint_id"] == task_data.checkpoint_id:
                checkpoint_name = cp["name"]
                break
    
    return TaskResponse(
        id=task_id,
        title=new_task["title"],
        description=new_task["description"],
        assigned_to=new_task["assigned_to"],
        assigned_to_name=employee["full_name"],
        assigned_by=new_task["assigned_by"],
        assigned_by_name=current_user["full_name"],
        project_id=new_task["project_id"],
        project_name=project["project_name"],
        checkpoint_id=new_task["checkpoint_id"],
        checkpoint_name=checkpoint_name,
        status=new_task["status"],
        due_date=new_task["due_date"],
        priority=new_task["priority"],
        created_at=new_task["created_at"],
        started_at=new_task["started_at"],
        submitted_at=new_task["submitted_at"],
        completed_at=new_task["completed_at"],
        updated_at=new_task["updated_at"]
    )

@router.get("/", response_model=List[TaskResponse])
async def get_team_lead_tasks(
    project_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    assigned_to: Optional[str] = None,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get all tasks created by this Team Lead"""
    
    query = {"assigned_by": str(current_user["_id"])}
    
    if project_id:
        # Verify project access
        if not await verify_project_belongs_to_team_lead(project_id, str(current_user["_id"]), db):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have access to this project"
            )
        query["project_id"] = project_id
    
    if status_filter:
        query["status"] = status_filter
    
    if assigned_to:
        # Verify employee is in team
        if not await verify_employee_in_team(assigned_to, str(current_user["_id"]), db):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Employee not in your team"
            )
        query["assigned_to"] = assigned_to
    
    tasks = await db.tasks.find(query).sort("created_at", -1).to_list(length=None)
    
    result = []
    for task in tasks:
        # Get employee details
        employee = await get_user_details(task["assigned_to"], db)
        
        # Get project details
        project = await get_project_details(task["project_id"], db)
        
        # Get checkpoint name if exists
        checkpoint_name = None
        if task.get("checkpoint_id") and project:
            for cp in project.get("checkpoints", []):
                if cp["checkpoint_id"] == task["checkpoint_id"]:
                    checkpoint_name = cp["name"]
                    break
        
        # Calculate overdue status
        is_overdue = False
        days_until_due = None
        if task.get("due_date") and task["status"] not in ["completed"]:
            delta = task["due_date"] - now_ist()
            days_until_due = delta.days
            is_overdue = days_until_due < 0
        
        result.append(TaskResponse(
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
            days_until_due=days_until_due
        ))
    
    return result

@router.get("/pending-review", response_model=List[TaskResponse])
async def get_tasks_pending_review(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get all tasks waiting for Team Lead review"""
    
    tasks = await db.tasks.find({
        "assigned_by": str(current_user["_id"]),
        "status": "pending_review"
    }).sort("submitted_at", 1).to_list(length=None)  # Oldest first
    
    result = []
    for task in tasks:
        employee = await get_user_details(task["assigned_to"], db)
        project = await get_project_details(task["project_id"], db)
        
        checkpoint_name = None
        if task.get("checkpoint_id") and project:
            for cp in project.get("checkpoints", []):
                if cp["checkpoint_id"] == task["checkpoint_id"]:
                    checkpoint_name = cp["name"]
                    break
        
        result.append(TaskResponse(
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
            updated_at=task.get("updated_at")
        ))
    
    return result

@router.get("/{task_id}", response_model=TaskDetailResponse)
async def get_task_details(
    task_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get detailed task information"""
    
    try:
        task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid task ID"
        )
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Verify team lead owns this task
    if task["assigned_by"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this task"
        )
    
    # Get all details
    employee = await get_user_details(task["assigned_to"], db)
    project = await get_project_details(task["project_id"], db)
    
    # Get reviewer details if reviewed
    reviewer = None
    reviewer_name = None
    if task.get("reviewed_by"):
        reviewer = await get_user_details(task["reviewed_by"], db)
        reviewer_name = reviewer["full_name"] if reviewer else "Unknown"
    
    # Get checkpoint details
    checkpoint_name = None
    checkpoint_details = None
    if task.get("checkpoint_id") and project:
        for cp in project.get("checkpoints", []):
            if cp["checkpoint_id"] == task["checkpoint_id"]:
                checkpoint_name = cp["name"]
                checkpoint_details = {
                    "checkpoint_id": cp["checkpoint_id"],
                    "name": cp["name"],
                    "percentage": cp["percentage"],
                    "status": cp["status"]
                }
                break
    
    # Calculate overdue
    is_overdue = False
    days_until_due = None
    if task.get("due_date") and task["status"] not in ["completed"]:
        delta = task["due_date"] - now_ist()
        days_until_due = delta.days
        is_overdue = days_until_due < 0
    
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
            "status": project["status"] if project else None
        },
        checkpoint_details=checkpoint_details
    )

@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: str,
    task_data: TaskUpdate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Update task details (Team Lead only)"""
    
    try:
        task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid task ID"
        )
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Verify ownership
    if task["assigned_by"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this task"
        )
    
    update_data = {}
    
    if task_data.title is not None:
        update_data["title"] = task_data.title
    
    if task_data.description is not None:
        update_data["description"] = task_data.description
    
    if task_data.assigned_to is not None:
        # Verify new employee is in team
        if not await verify_employee_in_team(task_data.assigned_to, str(current_user["_id"]), db):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Employee must be in your team"
            )
        update_data["assigned_to"] = task_data.assigned_to
    
    if task_data.checkpoint_id is not None:
        # Allow empty string to remove checkpoint
        if task_data.checkpoint_id == "":
            update_data["checkpoint_id"] = None
        else:
            # Verify checkpoint exists only if provided
            if not await verify_checkpoint_exists(task["project_id"], task_data.checkpoint_id, db):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Checkpoint not found in this project"
                )
            update_data["checkpoint_id"] = task_data.checkpoint_id
    
    if task_data.due_date is not None:
        update_data["due_date"] = task_data.due_date
    
    if task_data.priority is not None:
        update_data["priority"] = task_data.priority
    
    if update_data:
        update_data["updated_at"] = now_ist()
        await db.tasks.update_one(
            {"_id": ObjectId(task_id)},
            {"$set": update_data}
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "task_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "task_id": task_id,
                "updated_fields": list(update_data.keys())
            },
            "timestamp": now_ist()
        })
    
    # Get updated task
    updated_task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    employee = await get_user_details(updated_task["assigned_to"], db)
    project = await get_project_details(updated_task["project_id"], db)
    
    checkpoint_name = None
    if updated_task.get("checkpoint_id") and project:
        for cp in project.get("checkpoints", []):
            if cp["checkpoint_id"] == updated_task["checkpoint_id"]:
                checkpoint_name = cp["name"]
                break
    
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
        updated_at=updated_task.get("updated_at")
    )

@router.patch("/{task_id}/review", response_model=TaskDetailResponse)
async def review_task(
    task_id: str,
    review_data: TaskReviewUpdate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    Review and validate task (Team Lead only - MANUAL VALIDATION)
    This is where Team Lead marks task as completed or sends back for revision
    """
    
    try:
        task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid task ID"
        )
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Verify ownership
    if task["assigned_by"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to review this task"
        )
    
    # Task must be in pending_review status
    if task["status"] != "pending_review":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task must be in 'pending_review' status. Current status: {task['status']}"
        )
    
    # Update task
    update_data = {
        "status": review_data.status,
        "review_notes": review_data.review_notes,
        "reviewed_by": str(current_user["_id"]),
        "reviewed_at": now_ist(),
        "updated_at": now_ist()
    }
    
    if review_data.status == "completed":
        update_data["completed_at"] = now_ist()
    
    await db.tasks.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": update_data}
    )
    
    # Update project task counts
    await update_project_task_counts(task["project_id"], db)
    
    # Notify employee
    employee = await get_user_details(task["assigned_to"], db)
    project = await get_project_details(task["project_id"], db)
    
    if review_data.status == "completed":
        notification_content = f"✅ Task COMPLETED: {task['title']}\nReview: {review_data.review_notes or 'No notes'}"
    else:
        notification_content = f"🔄 Task needs revision: {task['title']}\nFeedback: {review_data.review_notes or 'Please review and resubmit'}"
    
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": task["assigned_to"],
        "content": notification_content,
        "task_id": task_id,
        "project_id": task["project_id"],
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "task_reviewed",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "task_id": task_id,
            "review_status": review_data.status,
            "has_notes": review_data.review_notes is not None
        },
        "timestamp": now_ist()
    })
    
    # Get updated task
    updated_task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    
    checkpoint_name = None
    checkpoint_details = None
    if updated_task.get("checkpoint_id") and project:
        for cp in project.get("checkpoints", []):
            if cp["checkpoint_id"] == updated_task["checkpoint_id"]:
                checkpoint_name = cp["name"]
                checkpoint_details = {
                    "checkpoint_id": cp["checkpoint_id"],
                    "name": cp["name"],
                    "percentage": cp["percentage"],
                    "status": cp["status"]
                }
                break
    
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
            "status": project["status"] if project else None
        },
        checkpoint_details=checkpoint_details
    )

@router.delete("/{task_id}")
async def delete_task(
    task_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Delete task (Team Lead only)"""
    
    try:
        task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid task ID"
        )
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Verify ownership
    if task["assigned_by"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this task"
        )
    
    # Delete task
    await db.tasks.delete_one({"_id": ObjectId(task_id)})
    
    # Update project task counts
    await update_project_task_counts(task["project_id"], db)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "task_deleted",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "task_id": task_id,
            "task_title": task["title"],
            "project_id": task["project_id"]
        },
        "timestamp": now_ist()
    })
    
    return {"message": "Task deleted successfully"}