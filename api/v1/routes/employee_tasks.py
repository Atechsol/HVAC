from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_user, get_database
from schemas.task import TaskResponse, TaskDetailResponse, TaskStatusUpdate
from bson import ObjectId
from typing import List, Optional
from datetime import datetime
from datetime import timedelta

router = APIRouter(prefix="/employee/tasks", tags=["Employee - Tasks"])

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

# ============= EMPLOYEE TASK VIEWS =============

@router.get("/my-tasks", response_model=List[TaskResponse])
async def get_my_tasks(
    status_filter: Optional[str] = None,
    project_id: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get all tasks assigned to current employee"""
    
    # Only employees can access this
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
    query = {"assigned_to": str(current_user["_id"])}
    
    if status_filter:
        query["status"] = status_filter
    
    if project_id:
        query["project_id"] = project_id
    
    tasks = await db.tasks.find(query).sort("created_at", -1).to_list(length=None)
    
    result = []
    for task in tasks:
        # Get team lead details
        team_lead = await get_user_details(task["assigned_by"], db)
        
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
            delta = task["due_date"] - datetime.utcnow()
            days_until_due = delta.days
            is_overdue = days_until_due < 0
        
        result.append(TaskResponse(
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
            days_until_due=days_until_due
        ))
    
    return result

@router.get("/my-tasks/active", response_model=List[TaskResponse])
async def get_my_active_tasks(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get active tasks (assigned or in_progress) for employee"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
    tasks = await db.tasks.find({
        "assigned_to": str(current_user["_id"]),
        "status": {"$in": ["assigned", "in_progress"]}
    }).sort("due_date", 1).to_list(length=None)  # Sort by due date
    
    result = []
    for task in tasks:
        team_lead = await get_user_details(task["assigned_by"], db)
        project = await get_project_details(task["project_id"], db)
        
        checkpoint_name = None
        if task.get("checkpoint_id") and project:
            for cp in project.get("checkpoints", []):
                if cp["checkpoint_id"] == task["checkpoint_id"]:
                    checkpoint_name = cp["name"]
                    break
        
        is_overdue = False
        days_until_due = None
        if task.get("due_date"):
            delta = task["due_date"] - datetime.utcnow()
            days_until_due = delta.days
            is_overdue = days_until_due < 0
        
        result.append(TaskResponse(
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
            days_until_due=days_until_due
        ))
    
    return result

@router.get("/my-tasks/{task_id}", response_model=TaskDetailResponse)
async def get_my_task_details(
    task_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get detailed information about a specific task"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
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
    
    # Verify task is assigned to current user
    if task["assigned_to"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this task"
        )
    
    # Get all details
    team_lead = await get_user_details(task["assigned_by"], db)
    project = await get_project_details(task["project_id"], db)
    
    # Get reviewer details if reviewed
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
        delta = task["due_date"] - datetime.utcnow()
        days_until_due = delta.days
        is_overdue = days_until_due < 0
    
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
            "status": project["status"] if project else None
        },
        checkpoint_details=checkpoint_details
    )

@router.patch("/my-tasks/{task_id}/status", response_model=TaskDetailResponse)
async def update_my_task_status(
    task_id: str,
    status_data: TaskStatusUpdate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Update task status (Employee only)
    Employee can mark task as 'in_progress' or 'pending_review'
    """
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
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
    
    # Verify task is assigned to current user
    if task["assigned_to"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this task"
        )
    
    # Validate status transitions
    current_status = task["status"]
    new_status = status_data.status
    
    # Valid transitions for employee
    valid_transitions = {
        "assigned": ["in_progress"],
        "in_progress": ["pending_review"],
        "revision_needed": ["in_progress"],  # After team lead sends back
    }
    
    if current_status not in valid_transitions or new_status not in valid_transitions[current_status]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot transition from '{current_status}' to '{new_status}'"
        )
    
    # Update task
    update_data = {
        "status": new_status,
        "updated_at": datetime.utcnow()
    }
    
    if status_data.employee_notes:
        update_data["employee_notes"] = status_data.employee_notes
    
    # Set timestamps
    if new_status == "in_progress" and not task.get("started_at"):
        update_data["started_at"] = datetime.utcnow()
    
    if new_status == "pending_review":
        update_data["submitted_at"] = datetime.utcnow()
    
    await db.tasks.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": update_data}
    )
    
    # Notify Team Lead when submitted for review
    if new_status == "pending_review":
        team_lead = await get_user_details(task["assigned_by"], db)
        project = await get_project_details(task["project_id"], db)
        
        notification = {
            "from_user": str(current_user["_id"]),
            "to_user": task["assigned_by"],
            "content": f"📋 Task submitted for review: {task['title']}\nProject: {project['project_name'] if project else 'Unknown'}\nNotes: {status_data.employee_notes or 'No notes'}",
            "task_id": task_id,
            "project_id": task["project_id"],
            "is_read": False,
            "created_at": datetime.utcnow()
        }
        await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "employee_task_status_updated",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "task_id": task_id,
            "old_status": current_status,
            "new_status": new_status
        },
        "timestamp": datetime.utcnow()
    })
    
    # Get updated task
    updated_task = await db.tasks.find_one({"_id": ObjectId(task_id)})
    team_lead = await get_user_details(updated_task["assigned_by"], db)
    project = await get_project_details(updated_task["project_id"], db)
    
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
    
    reviewer_name = None
    if updated_task.get("reviewed_by"):
        reviewer = await get_user_details(updated_task["reviewed_by"], db)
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
            "status": project["status"] if project else None
        },
        checkpoint_details=checkpoint_details
    )

@router.get("/my-tasks/stats/summary")
async def get_my_task_summary(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get task summary statistics for employee dashboard"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
    # Count tasks by status
    total_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"])
    })
    
    assigned_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "status": "assigned"
    })
    
    in_progress_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "status": "in_progress"
    })
    
    pending_review_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "status": "pending_review"
    })
    
    completed_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "status": "completed"
    })
    
    revision_needed_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "status": "revision_needed"
    })
    
    # Calculate completion rate
    completion_rate = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0.0
    
    # Find overdue tasks
    overdue_tasks = []
    all_active_tasks = await db.tasks.find({
        "assigned_to": str(current_user["_id"]),
        "status": {"$nin": ["completed"]},
        "due_date": {"$exists": True, "$ne": None}
    }).to_list(length=None)
    
    for task in all_active_tasks:
        if task["due_date"] < datetime.utcnow():
            project = await get_project_details(task["project_id"], db)
            overdue_tasks.append({
                "task_id": str(task["_id"]),
                "title": task["title"],
                "due_date": task["due_date"],
                "days_overdue": (datetime.utcnow() - task["due_date"]).days,
                "priority": task["priority"],
                "project_name": project["project_name"] if project else "Unknown"
            })
    
    # Tasks by priority
    high_priority_tasks = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "priority": {"$in": ["high", "critical"]},
        "status": {"$nin": ["completed"]}
    })
    
    # Recent completions (last 7 days)
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    recent_completions = await db.tasks.count_documents({
        "assigned_to": str(current_user["_id"]),
        "status": "completed",
        "completed_at": {"$gte": seven_days_ago}
    })
    
    return {
        "total_tasks": total_tasks,
        "tasks_by_status": {
            "assigned": assigned_tasks,
            "in_progress": in_progress_tasks,
            "pending_review": pending_review_tasks,
            "completed": completed_tasks,
            "revision_needed": revision_needed_tasks
        },
        "completion_rate": round(completion_rate, 2),
        "overdue_tasks": overdue_tasks,
        "overdue_count": len(overdue_tasks),
        "high_priority_tasks": high_priority_tasks,
        "recent_completions": recent_completions
    }