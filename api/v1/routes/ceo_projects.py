from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from api.v1.deps import get_current_super_admin, get_current_user, get_database
from schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectDetailResponse,
    ProjectStatusUpdate, ProjectDocumentResponse
)
from schemas.checkpoint import CheckpointResponse, CheckpointCreate, CheckpointUpdate
from bson import ObjectId
from typing import List, Optional
from datetime import datetime
import base64
import uuid

router = APIRouter(prefix="/ceo/projects", tags=["CEO - Projects"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db) -> dict:
    """Get user details"""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return user
    except:
        return None

async def get_team_details(team_id: str, db) -> dict:
    """Get team details"""
    try:
        team = await db.teams.find_one({"_id": ObjectId(team_id)})
        return team
    except:
        return None

async def validate_team_lead_assignment(team_lead_id: str, team_id: str, db) -> bool:
    """Validate that team lead is actually the lead of the specified team"""
    team = await get_team_details(team_id, db)
    if not team:
        return False
    return team.get("team_lead_id") == team_lead_id

async def check_project_name_exists(project_name: str, db, exclude_id: Optional[str] = None) -> bool:
    """Check if project name already exists"""
    query = {"project_name": project_name}
    if exclude_id:
        query["_id"] = {"$ne": ObjectId(exclude_id)}
    
    existing = await db.projects.find_one(query)
    return existing is not None

def count_completed_checkpoints(project: dict) -> int:
    """Count completed checkpoints"""
    if not project.get("checkpoints"):
        return 0
    return sum(1 for cp in project["checkpoints"] if cp["status"] == "completed")

def save_document_to_db(file_content: bytes, filename: str, file_type: str) -> str:
    """Save document as base64"""
    encoded_content = base64.b64encode(file_content).decode('utf-8')
    return f"data:{file_type};base64,{encoded_content}"

def get_file_type(filename: str) -> str:
    """Get MIME type from filename"""
    extension = filename.split('.')[-1].lower()
    mime_types = {
        'pdf': 'application/pdf',
        'doc': 'application/msword',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'xls': 'application/vnd.ms-excel',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'txt': 'text/plain',
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'png': 'image/png',
        'gif': 'image/gif'
    }
    return mime_types.get(extension, 'application/octet-stream')

# ============= PROJECT CRUD =============

@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Create a new project and assign to Team Lead (CEO only)"""
    
    # Check if project name already exists
    if await check_project_name_exists(project_data.project_name, db):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project name already exists"
        )
    
    # Validate team exists
    team = await get_team_details(project_data.team_id, db)
    if not team:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team not found"
        )
    
    if not team.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign project to inactive team"
        )
    
    # Validate team lead assignment
    if not await validate_team_lead_assignment(project_data.assigned_to_team_lead, project_data.team_id, db):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Team lead must be the lead of the specified team"
        )
    
    # Get team lead details
    team_lead = await get_user_details(project_data.assigned_to_team_lead, db)
    if not team_lead:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team lead not found"
        )
        
    checkpoints_list = []
    if project_data.checkpoints:
        for idx, cp in enumerate(project_data.checkpoints, 1):
            checkpoint_id = str(uuid.uuid4())
            checkpoints_list.append({
                "checkpoint_id": checkpoint_id,
                "name": cp.name,
                "description": cp.description,
                "percentage": cp.percentage,
                "status": "pending",
                "started_at": None,
                "completed_at": None,
                "notes": None,
                "order": idx,
                "target_date": cp.target_date,
                "created_at": datetime.utcnow(),
                "updated_at": None
            })
    
    # Create project
    new_project = {
        "project_name": project_data.project_name,
        "description": project_data.description,
        "assigned_to_team_lead": project_data.assigned_to_team_lead,
        "team_id": project_data.team_id,
        "created_by": str(current_user["_id"]),
        "checkpoints": [],  # Team Lead will create these
        "documents": [],
        "status": "assigned",  # CEO assigns, TL creates checkpoints
        "priority": project_data.priority or "medium",
        "start_date": project_data.start_date,
        "due_date": project_data.due_date,
        "completion_date": None,
        "created_at": datetime.utcnow(),
        "updated_at": None,
        "progress_percentage": 0.0,
        "total_tasks": 0,
        "completed_tasks": 0
    }
    
    result = await db.projects.insert_one(new_project)
    project_id = str(result.inserted_id)
    
    # Notify Team Lead
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": project_data.assigned_to_team_lead,
        "content": f"New project assigned: {project_data.project_name}\nPriority: {project_data.priority}\nPlease create checkpoints to begin.",
        "project_id": project_id,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "ceo_project_created",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "project_id": project_id,
            "project_name": project_data.project_name,
            "team_id": project_data.team_id,
            "team_lead_id": project_data.assigned_to_team_lead
        },
        "timestamp": datetime.utcnow()
    })
    
    return ProjectResponse(
        id=project_id,
        project_name=new_project["project_name"],
        description=new_project["description"],
        assigned_to_team_lead=new_project["assigned_to_team_lead"],
        team_lead_name=team_lead["full_name"],
        team_id=new_project["team_id"],
        team_name=team["team_name"],
        created_by=new_project["created_by"],
        created_by_name=current_user["full_name"],
        status=new_project["status"],
        priority=new_project["priority"],
        progress_percentage=new_project["progress_percentage"],
        total_tasks=new_project["total_tasks"],
        completed_tasks=new_project["completed_tasks"],
        total_checkpoints=0,
        completed_checkpoints=0,
        document_count=len(new_project["documents"]),
        start_date=new_project["start_date"],
        due_date=new_project["due_date"],
        completion_date=new_project["completion_date"],
        created_at=new_project["created_at"],
        updated_at=new_project["updated_at"]
    )

@router.get("/", response_model=List[ProjectResponse])
async def get_all_projects(
    status_filter: Optional[str] = None,
    team_id: Optional[str] = None,
    team_lead_id: Optional[str] = None,
    priority: Optional[str] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get all projects (CEO sees everything) - Optimized with ObjectId conversion"""
    
    # Build match query
    match_query = {}
    if status_filter:
        match_query["status"] = status_filter
    if team_id:
        match_query["team_id"] = team_id  # Keep as string for matching
    if team_lead_id:
        match_query["assigned_to_team_lead"] = team_lead_id  # Keep as string
    if priority:
        match_query["priority"] = priority
    
    # Use aggregation pipeline with string to ObjectId conversion
    pipeline = [
        {"$match": match_query},
        {"$sort": {"created_at": -1}},
        # Convert string IDs to ObjectIds for lookup
        {
            "$addFields": {
                "team_lead_oid": {"$toObjectId": "$assigned_to_team_lead"},
                "team_oid": {"$toObjectId": "$team_id"},
                "creator_oid": {"$toObjectId": "$created_by"}
            }
        },
        {
            "$lookup": {
                "from": "users",
                "localField": "team_lead_oid",  # Use converted ObjectId
                "foreignField": "_id",
                "as": "team_lead_info"
            }
        },
        {
            "$lookup": {
                "from": "teams",
                "localField": "team_oid",  # Use converted ObjectId
                "foreignField": "_id",
                "as": "team_info"
            }
        },
        {
            "$lookup": {
                "from": "users",
                "localField": "creator_oid",  # Use converted ObjectId
                "foreignField": "_id",
                "as": "creator_info"
            }
        },
        {"$unwind": {"path": "$team_lead_info", "preserveNullAndEmptyArrays": True}},
        {"$unwind": {"path": "$team_info", "preserveNullAndEmptyArrays": True}},
        {"$unwind": {"path": "$creator_info", "preserveNullAndEmptyArrays": True}}
    ]
    
    projects = await db.projects.aggregate(pipeline).to_list(length=None)
    
    # Process results efficiently
    result = [
        ProjectResponse(
            id=str(project["_id"]),
            project_name=project["project_name"],
            description=project.get("description"),
            assigned_to_team_lead=project["assigned_to_team_lead"],
            team_lead_name=project.get("team_lead_info", {}).get("full_name", "Unknown"),
            team_id=project["team_id"],
            team_name=project.get("team_info", {}).get("team_name", "Unknown"),
            created_by=project["created_by"],
            created_by_name=project.get("creator_info", {}).get("full_name", "Unknown"),
            status=project["status"],
            priority=project.get("priority", "medium"),
            progress_percentage=project.get("progress_percentage", 0.0),
            total_tasks=project.get("total_tasks", 0),
            completed_tasks=project.get("completed_tasks", 0),
            total_checkpoints=len(project.get("checkpoints", [])),
            completed_checkpoints=sum(
                1 for cp in project.get("checkpoints", []) 
                if cp.get("status") == "completed"
            ),
            document_count=len(project.get("documents", [])),
            start_date=project.get("start_date"),
            due_date=project.get("due_date"),
            completion_date=project.get("completion_date"),
            created_at=project["created_at"],
            updated_at=project.get("updated_at")
        )
        for project in projects
    ]
    
    return result

@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project_details(
    project_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get detailed project information with checkpoints (CEO)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Get team lead details
    team_lead = await get_user_details(project["assigned_to_team_lead"], db)
    team_lead_details = None
    if team_lead:
        team_lead_details = {
            "id": str(team_lead["_id"]),
            "email": team_lead["email"],
            "full_name": team_lead["full_name"],
            "role": team_lead["role"]
        }
    
    # Get team details
    team = await get_team_details(project["team_id"], db)
    team_details = None
    if team:
        team_details = {
            "id": str(team["_id"]),
            "team_name": team["team_name"],
            "description": team.get("description"),
            "member_count": len(team.get("members", []))
        }
    
    # Get checkpoints with calculated fields
    checkpoints = []
    for cp in project.get("checkpoints", []):
        # Calculate days until due
        days_until_due = None
        is_overdue = False
        if cp.get("target_date"):
            delta = cp["target_date"] - datetime.utcnow()
            days_until_due = delta.days
            is_overdue = days_until_due < 0 and cp["status"] != "completed"
        
        checkpoints.append(CheckpointResponse(
            checkpoint_id=cp["checkpoint_id"],
            name=cp["name"],
            description=cp.get("description"),
            percentage=cp["percentage"],
            status=cp["status"],
            started_at=cp.get("started_at"),
            completed_at=cp.get("completed_at"),
            notes=cp.get("notes"),
            order=cp.get("order", 1),
            target_date=cp.get("target_date"),
            created_at=cp["created_at"],
            updated_at=cp.get("updated_at"),
            is_overdue=is_overdue,
            days_until_due=days_until_due
        ))
    
    # Sort checkpoints by order
    checkpoints.sort(key=lambda x: x.order)
    
    # Get documents
    documents = []
    for doc in project.get("documents", []):
        uploader = await get_user_details(doc["uploaded_by"], db)
        documents.append(ProjectDocumentResponse(
            doc_id=doc["doc_id"],
            filename=doc["filename"],
            file_path=doc["file_path"],
            file_size=doc.get("file_size"),
            file_type=doc.get("file_type"),
            uploaded_by=doc["uploaded_by"],
            uploaded_by_name=uploader["full_name"] if uploader else "Unknown",
            uploaded_at=doc["uploaded_at"]
        ))
    
    return ProjectDetailResponse(
        id=str(project["_id"]),
        project_name=project["project_name"],
        description=project.get("description"),
        assigned_to_team_lead=project["assigned_to_team_lead"],
        team_lead_name=team_lead["full_name"] if team_lead else "Unknown",
        team_id=project["team_id"],
        team_name=team["team_name"] if team else "Unknown",
        created_by=project["created_by"],
        created_by_name=current_user["full_name"],
        status=project["status"],
        priority=project.get("priority", "medium"),
        progress_percentage=project.get("progress_percentage", 0.0),
        total_tasks=project.get("total_tasks", 0),
        completed_tasks=project.get("completed_tasks", 0),
        total_checkpoints=len(checkpoints),
        completed_checkpoints=count_completed_checkpoints(project),
        document_count=len(documents),
        start_date=project.get("start_date"),
        due_date=project.get("due_date"),
        completion_date=project.get("completion_date"),
        created_at=project["created_at"],
        updated_at=project.get("updated_at"),
        checkpoints=checkpoints,
        documents=documents,
        team_lead_details=team_lead_details,
        team_details=team_details
    )

@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    project_data: ProjectUpdate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Update project information (CEO only)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    update_data = {}
    
    # Update project name
    if project_data.project_name is not None:
        if await check_project_name_exists(project_data.project_name, db, exclude_id=project_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Project name already exists"
            )
        update_data["project_name"] = project_data.project_name
    
    # Update description
    if project_data.description is not None:
        update_data["description"] = project_data.description
    
    # Update team lead
    if project_data.assigned_to_team_lead is not None:
        if not await validate_team_lead_assignment(project_data.assigned_to_team_lead, project["team_id"], db):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Team lead must be the lead of the project's team"
            )
        update_data["assigned_to_team_lead"] = project_data.assigned_to_team_lead
    
    # Update status
    if project_data.status is not None:
        valid_statuses = ["assigned", "in_progress", "completed", "on_hold", "cancelled"]
        if project_data.status not in valid_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
            )
        update_data["status"] = project_data.status
        
        if project_data.status == "completed" and not project.get("completion_date"):
            update_data["completion_date"] = project_data.completion_date or datetime.utcnow()
    
    # Update priority
    if project_data.priority is not None:
        valid_priorities = ["low", "medium", "high", "critical"]
        if project_data.priority not in valid_priorities:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid priority. Must be one of: {', '.join(valid_priorities)}"
            )
        update_data["priority"] = project_data.priority
    
    # Update dates
    if project_data.start_date is not None:
        update_data["start_date"] = project_data.start_date
    
    if project_data.due_date is not None:
        update_data["due_date"] = project_data.due_date
    
    if project_data.completion_date is not None:
        update_data["completion_date"] = project_data.completion_date
    
    if update_data:
        update_data["updated_at"] = datetime.utcnow()
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {"$set": update_data}
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "ceo_project_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "updated_fields": list(update_data.keys())
            },
            "timestamp": datetime.utcnow()
        })
    
    # Get updated project
    updated_project = await db.projects.find_one({"_id": ObjectId(project_id)})
    
    # Get details
    team_lead = await get_user_details(updated_project["assigned_to_team_lead"], db)
    team = await get_team_details(updated_project["team_id"], db)
    
    return ProjectResponse(
        id=str(updated_project["_id"]),
        project_name=updated_project["project_name"],
        description=updated_project.get("description"),
        assigned_to_team_lead=updated_project["assigned_to_team_lead"],
        team_lead_name=team_lead["full_name"] if team_lead else "Unknown",
        team_id=updated_project["team_id"],
        team_name=team["team_name"] if team else "Unknown",
        created_by=updated_project["created_by"],
        created_by_name=current_user["full_name"],
        status=updated_project["status"],
        priority=updated_project.get("priority", "medium"),
        progress_percentage=updated_project.get("progress_percentage", 0.0),
        total_tasks=updated_project.get("total_tasks", 0),
        completed_tasks=updated_project.get("completed_tasks", 0),
        total_checkpoints=len(updated_project.get("checkpoints", [])),
        completed_checkpoints=count_completed_checkpoints(updated_project),
        document_count=len(updated_project.get("documents", [])),
        start_date=updated_project.get("start_date"),
        due_date=updated_project.get("due_date"),
        completion_date=updated_project.get("completion_date"),
        created_at=updated_project["created_at"],
        updated_at=updated_project.get("updated_at")
    )

@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Delete project (CEO only) - Actually sets to cancelled status"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Check if project has active tasks
    active_tasks = await db.tasks.count_documents({
        "project_id": project_id,
        "status": {"$nin": ["completed", "cancelled"]}
    })
    
    if active_tasks > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot delete project with {active_tasks} active task(s). Complete or cancel tasks first."
        )
    
    # Set status to cancelled instead of deleting
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$set": {
                "status": "cancelled",
                "updated_at": datetime.utcnow()
            }
        }
    )
    
    # Notify Team Lead
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": project["assigned_to_team_lead"],
        "content": f"Project cancelled: {project['project_name']}\nCancelled by CEO.",
        "project_id": project_id,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "ceo_project_cancelled",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "project_id": project_id,
            "project_name": project["project_name"],
            "team_id": project["team_id"]
        },
        "timestamp": datetime.utcnow()
    })
    
    return {"message": "Project cancelled successfully"}


# ============= CHECKPOINT MANAGEMENT =============

@router.post("/{project_id}/checkpoints", response_model=CheckpointResponse)
async def add_checkpoint(
    project_id: str,
    checkpoint_data: CheckpointCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Add checkpoint to project (CEO only)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Generate checkpoint ID
    checkpoint_id = str(uuid.uuid4())
    
    # Calculate order (last + 1)
    existing_checkpoints = project.get("checkpoints", [])
    order = len(existing_checkpoints) + 1
    
    # Create checkpoint
    new_checkpoint = {
        "checkpoint_id": checkpoint_id,
        "name": checkpoint_data.name,
        "description": checkpoint_data.description,
        "percentage": checkpoint_data.percentage,
        "status": "pending",
        "started_at": None,
        "completed_at": None,
        "notes": None,
        "order": checkpoint_data.order if checkpoint_data.order else order,
        "target_date": checkpoint_data.target_date,
        "created_at": datetime.utcnow(),
        "updated_at": None
    }
    
    # Add checkpoint to project
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$push": {"checkpoints": new_checkpoint},
            "$set": {
                "updated_at": datetime.utcnow(),
                "status": "in_progress"  # Update status when first checkpoint is added
            }
        }
    )
    
    # Notify Team Lead
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": project["assigned_to_team_lead"],
        "content": f"New checkpoint added to project '{project['project_name']}': {checkpoint_data.name}",
        "project_id": project_id,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "ceo_checkpoint_added",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "project_id": project_id,
            "checkpoint_id": checkpoint_id,
            "checkpoint_name": checkpoint_data.name
        },
        "timestamp": datetime.utcnow()
    })
    
    # Calculate days until due
    days_until_due = None
    is_overdue = False
    if new_checkpoint.get("target_date"):
        delta = new_checkpoint["target_date"] - datetime.utcnow()
        days_until_due = delta.days
        is_overdue = days_until_due < 0
    
    return CheckpointResponse(
        checkpoint_id=checkpoint_id,
        name=new_checkpoint["name"],
        description=new_checkpoint["description"],
        percentage=new_checkpoint["percentage"],
        status=new_checkpoint["status"],
        started_at=new_checkpoint["started_at"],
        completed_at=new_checkpoint["completed_at"],
        notes=new_checkpoint["notes"],
        order=new_checkpoint["order"],
        target_date=new_checkpoint["target_date"],
        created_at=new_checkpoint["created_at"],
        updated_at=new_checkpoint["updated_at"],
        is_overdue=is_overdue,
        days_until_due=days_until_due
    )


@router.patch("/{project_id}/checkpoints/{checkpoint_id}", response_model=CheckpointResponse)
async def update_checkpoint(
    project_id: str,
    checkpoint_id: str,
    checkpoint_data: CheckpointUpdate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Update checkpoint (CEO only)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Find checkpoint
    checkpoint_index = None
    checkpoint = None
    for idx, cp in enumerate(project.get("checkpoints", [])):
        if cp["checkpoint_id"] == checkpoint_id:
            checkpoint_index = idx
            checkpoint = cp
            break
    
    if checkpoint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Checkpoint not found"
        )
    
    # Update checkpoint fields
    update_fields = {}
    if checkpoint_data.name is not None:
        update_fields[f"checkpoints.{checkpoint_index}.name"] = checkpoint_data.name
    if checkpoint_data.description is not None:
        update_fields[f"checkpoints.{checkpoint_index}.description"] = checkpoint_data.description
    if checkpoint_data.percentage is not None:
        update_fields[f"checkpoints.{checkpoint_index}.percentage"] = checkpoint_data.percentage
    if checkpoint_data.target_date is not None:
        update_fields[f"checkpoints.{checkpoint_index}.target_date"] = checkpoint_data.target_date
    if checkpoint_data.order is not None:
        update_fields[f"checkpoints.{checkpoint_index}.order"] = checkpoint_data.order
    if checkpoint_data.notes is not None:
        update_fields[f"checkpoints.{checkpoint_index}.notes"] = checkpoint_data.notes
    
    if update_fields:
        update_fields[f"checkpoints.{checkpoint_index}.updated_at"] = datetime.utcnow()
        update_fields["updated_at"] = datetime.utcnow()
        
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {"$set": update_fields}
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "ceo_checkpoint_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "checkpoint_id": checkpoint_id,
                "updated_fields": list(update_fields.keys())
            },
            "timestamp": datetime.utcnow()
        })
    
    # Get updated project
    updated_project = await db.projects.find_one({"_id": ObjectId(project_id)})
    updated_checkpoint = None
    for cp in updated_project["checkpoints"]:
        if cp["checkpoint_id"] == checkpoint_id:
            updated_checkpoint = cp
            break
    
    # Calculate days until due
    days_until_due = None
    is_overdue = False
    if updated_checkpoint.get("target_date"):
        delta = updated_checkpoint["target_date"] - datetime.utcnow()
        days_until_due = delta.days
        is_overdue = days_until_due < 0 and updated_checkpoint["status"] != "completed"
    
    return CheckpointResponse(
        checkpoint_id=updated_checkpoint["checkpoint_id"],
        name=updated_checkpoint["name"],
        description=updated_checkpoint.get("description"),
        percentage=updated_checkpoint["percentage"],
        status=updated_checkpoint["status"],
        started_at=updated_checkpoint.get("started_at"),
        completed_at=updated_checkpoint.get("completed_at"),
        notes=updated_checkpoint.get("notes"),
        order=updated_checkpoint.get("order", 1),
        target_date=updated_checkpoint.get("target_date"),
        created_at=updated_checkpoint["created_at"],
        updated_at=updated_checkpoint.get("updated_at"),
        is_overdue=is_overdue,
        days_until_due=days_until_due
    )


@router.delete("/{project_id}/checkpoints/{checkpoint_id}")
async def delete_checkpoint(
    project_id: str,
    checkpoint_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Delete checkpoint (CEO only)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Find checkpoint
    checkpoint = None
    for cp in project.get("checkpoints", []):
        if cp["checkpoint_id"] == checkpoint_id:
            checkpoint = cp
            break
    
    if not checkpoint:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Checkpoint not found"
        )
    
    # Remove checkpoint
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$pull": {"checkpoints": {"checkpoint_id": checkpoint_id}},
            "$set": {"updated_at": datetime.utcnow()}
        }
    )
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "ceo_checkpoint_deleted",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "project_id": project_id,
            "checkpoint_id": checkpoint_id,
            "checkpoint_name": checkpoint["name"]
        },
        "timestamp": datetime.utcnow()
    })
    
    return {"message": "Checkpoint deleted successfully"}

# ============= DOCUMENT MANAGEMENT =============

@router.post("/{project_id}/documents", response_model=ProjectDocumentResponse)
async def upload_project_document(
    project_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Upload document to project (CEO only)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Read file content
    file_content = await file.read()
    file_size = len(file_content)
    
    # Check file size (5MB limit)
    MAX_FILE_SIZE = 5 * 1024 * 1024
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size exceeds 5MB limit. Current size: {file_size / (1024*1024):.2f}MB"
        )
    
    # Get file type
    file_type = get_file_type(file.filename)
    
    # Save document
    file_path = save_document_to_db(file_content, file.filename, file_type)
    
    # Create document record
    doc_id = str(uuid.uuid4())
    new_document = {
        "doc_id": doc_id,
        "filename": file.filename,
        "file_path": file_path,
        "file_size": file_size,
        "file_type": file_type,
        "uploaded_by": str(current_user["_id"]),
        "uploaded_at": datetime.utcnow()
    }
    
    # Add to project
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$push": {"documents": new_document},
            "$set": {"updated_at": datetime.utcnow()}
        }
    )
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "ceo_project_document_uploaded",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "project_id": project_id,
            "filename": file.filename,
            "file_size": file_size
        },
        "timestamp": datetime.utcnow()
    })
    
    return ProjectDocumentResponse(
        doc_id=doc_id,
        filename=file.filename,
        file_path=file_path,
        file_size=file_size,
        file_type=file_type,
        uploaded_by=str(current_user["_id"]),
        uploaded_by_name=current_user["full_name"],
        uploaded_at=new_document["uploaded_at"]
    )

@router.delete("/{project_id}/documents/{doc_id}")
async def delete_project_document(
    project_id: str,
    doc_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Delete document from project (CEO only)"""
    
    try:
        project = await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )
    
    # Find document
    document = None
    for doc in project.get("documents", []):
        if doc["doc_id"] == doc_id:
            document = doc
            break
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    # Remove document
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$pull": {"documents": {"doc_id": doc_id}},
            "$set": {"updated_at": datetime.utcnow()}
        }
    )
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "ceo_project_document_deleted",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "project_id": project_id,
            "doc_id": doc_id,
            "filename": document["filename"]
        },
        "timestamp": datetime.utcnow()
    })
    
    return {"message": "Document deleted successfully"}

# ============= DASHBOARD & ANALYTICS =============

@router.get("/dashboard/overview")
async def get_ceo_dashboard_overview(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get CEO dashboard overview with all project statistics"""
    
    # Total projects by status
    total_projects = await db.projects.count_documents({})
    assigned_projects = await db.projects.count_documents({"status": "assigned"})
    in_progress_projects = await db.projects.count_documents({"status": "in_progress"})
    completed_projects = await db.projects.count_documents({"status": "completed"})
    on_hold_projects = await db.projects.count_documents({"status": "on_hold"})
    cancelled_projects = await db.projects.count_documents({"status": "cancelled"})
    
    # Projects by priority
    critical_projects = await db.projects.count_documents({"priority": "critical", "status": {"$nin": ["completed", "cancelled"]}})
    high_priority_projects = await db.projects.count_documents({"priority": "high", "status": {"$nin": ["completed", "cancelled"]}})
    
    # Calculate overall completion rate
    all_projects = await db.projects.find({}).to_list(length=None)
    total_progress = sum(p.get("progress_percentage", 0.0) for p in all_projects)
    average_completion = (total_progress / total_projects) if total_projects > 0 else 0.0
    
    # Team Lead performance
    team_leads = await db.users.find({"role": "team_lead", "is_active": True}).to_list(length=None)
    team_lead_stats = []
    
    for tl in team_leads:
        tl_projects = await db.projects.find({
            "assigned_to_team_lead": str(tl["_id"]),
            "status": {"$nin": ["cancelled"]}
        }).to_list(length=None)
        
        total_tl_projects = len(tl_projects)
        completed_tl_projects = sum(1 for p in tl_projects if p["status"] == "completed")
        avg_tl_progress = sum(p.get("progress_percentage", 0.0) for p in tl_projects) / total_tl_projects if total_tl_projects > 0 else 0.0
        
        team_lead_stats.append({
            "team_lead_id": str(tl["_id"]),
            "team_lead_name": tl["full_name"],
            "total_projects": total_tl_projects,
            "completed_projects": completed_tl_projects,
            "average_progress": round(avg_tl_progress, 2)
        })
    
    # Overdue projects
    overdue_projects = []
    for project in all_projects:
        if project.get("due_date") and project["status"] not in ["completed", "cancelled"]:
            if project["due_date"] < datetime.utcnow():
                overdue_projects.append({
                    "project_id": str(project["_id"]),
                    "project_name": project["project_name"],
                    "due_date": project["due_date"],
                    "days_overdue": (datetime.utcnow() - project["due_date"]).days
                })
    
    return {
        "total_projects": total_projects,
        "projects_by_status": {
            "assigned": assigned_projects,
            "in_progress": in_progress_projects,
            "completed": completed_projects,
            "on_hold": on_hold_projects,
            "cancelled": cancelled_projects
        },
        "projects_by_priority": {
            "critical": critical_projects,
            "high": high_priority_projects
        },
        "average_completion_rate": round(average_completion, 2),
        "team_lead_performance": team_lead_stats,
        "overdue_projects": overdue_projects,
        "overdue_count": len(overdue_projects)
    }