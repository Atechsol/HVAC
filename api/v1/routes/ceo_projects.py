# Backend/api/v1/routes/ceo_projects.py

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from api.v1.deps import get_current_super_admin, get_current_user, get_database
from schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectDetailResponse,
    ProjectStatusUpdate, ProjectDocumentResponse
)
from schemas.checkpoint import CheckpointResponse, CheckpointCreate, CheckpointUpdate
from bson import ObjectId
from typing import List, Optional
from datetime import datetime
import uuid
from utils.timezone import now_ist
from services.project_service import ProjectService
from services.document_service import DocumentService
from repositories.team_repository import TeamRepository
from repositories.user_repository import UserRepository
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ceo/projects", tags=["CEO - Project Management"])


# ============= PROJECT CRUD =============

@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create New Project",
    description="Create a new project and assign to Team Lead"
)
async def create_project(
    project_data: ProjectCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Create a new project and assign to Team Lead**
    
    CEO creates projects and assigns them to team leads for execution.
    
    **Access Control:**
    - **CEO Only:** Create projects
    
    **Request Body:**
    ```json
    {
        "project_name": "Mobile App Redesign",
        "description": "Complete redesign of mobile application",
        "assigned_to_team_lead": "507f191e810c19729de860ea",
        "team_id": "507f191e810c19729de860eb",
        "priority": "high",
        "start_date": "2024-02-01",
        "due_date": "2024-05-31"
    }
    ```
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "project_name": "Mobile App Redesign",
        "status": "assigned",
        "priority": "high",
        "team_lead_name": "Jane Smith",
        "team_name": "Development Team A",
        "progress_percentage": 0.0
    }
    ```
    
    **Validations:**
    - Project name must be unique
    - Team must exist and be active
    - Team lead must be assigned to specified team
    
    **Side Effects:**
    - Notification sent to team lead
    - Audit log created
    
    **Error Responses:**
    - 400: Project name exists or invalid team lead
    - 404: Team or team lead not found
    - 500: Failed to create project
    """
    try:
        project_service = ProjectService(db)
        team_repo = TeamRepository(db)
        user_repo = UserRepository(db)
        
        # Check if project name already exists
        name_exists = await project_service.check_project_name_exists(project_data.project_name)
        if name_exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Project name already exists"
            )
        
        # Validate team exists
        team = await team_repo.get_team_by_id(project_data.team_id)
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
        is_valid, error = await project_service.validate_team_lead_assignment(
            project_data.assigned_to_team_lead,
            project_data.team_id
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error
            )
        
        # Get team lead details
        team_lead = await user_repo.get_user_by_id(project_data.assigned_to_team_lead)
        if not team_lead:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Team lead not found"
            )
        
        # Create project
        new_project = {
            "project_name": project_data.project_name,
            "description": project_data.description,
            "assigned_to_team_lead": project_data.assigned_to_team_lead,
            "team_id": project_data.team_id,
            "created_by": str(current_user["_id"]),
            "checkpoints": [],
            "documents": [],
            "status": "assigned",
            "priority": project_data.priority or "medium",
            "start_date": project_data.start_date,
            "due_date": project_data.due_date,
            "completion_date": None,
            "created_at": now_ist(),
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
            "created_at": now_ist()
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Project created: {project_id} by CEO {current_user['_id']}")
        
        return ProjectResponse(
            id=project_id,
            project_name=new_project["project_name"],
            description=new_project["description"],
            assigned_to_team_lead=new_project["assigned_to_team_lead"],
            team_lead_name=team_lead.get("full_name"),
            team_id=new_project["team_id"],
            team_name=team.get("team_name"),
            created_by=new_project["created_by"],
            created_by_name=current_user["full_name"],
            status=new_project["status"],
            priority=new_project["priority"],
            progress_percentage=new_project["progress_percentage"],
            total_tasks=new_project["total_tasks"],
            completed_tasks=new_project["completed_tasks"],
            total_checkpoints=0,
            completed_checkpoints=0,
            document_count=0,
            start_date=new_project["start_date"],
            due_date=new_project["due_date"],
            completion_date=new_project["completion_date"],
            created_at=new_project["created_at"],
            updated_at=new_project["updated_at"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error creating project: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create project. Please try again later."
        )


@router.get(
    "",
    response_model=List[ProjectResponse],
    summary="Get All Projects",
    description="Get all projects with optional filtering"
)
async def get_all_projects(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    team_id: Optional[str] = Query(None, description="Filter by team ID"),
    team_lead_id: Optional[str] = Query(None, description="Filter by team lead ID"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get all projects (CEO sees everything)**
    
    Returns all projects in the system with optional filters.
    
    **Access Control:**
    - **CEO Only:** View all projects
    
    **Query Parameters:**
    - status_filter: Filter by status (assigned, in_progress, completed, on_hold, cancelled)
    - team_id: Filter by team ID
    - team_lead_id: Filter by team lead ID
    - priority: Filter by priority (low, medium, high, critical)
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "project_name": "Mobile App Redesign",
            "status": "in_progress",
            "priority": "high",
            "progress_percentage": 45.5,
            "total_checkpoints": 5,
            "completed_checkpoints": 2,
            "team_lead_name": "Jane Smith",
            "team_name": "Development Team A"
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 500: Failed to fetch projects
    """
    try:
        project_service = ProjectService(db)
        
        # Build match query
        match_query = {}
        if status_filter:
            match_query["status"] = status_filter
        if team_id:
            match_query["team_id"] = team_id
        if team_lead_id:
            match_query["assigned_to_team_lead"] = team_lead_id
        if priority:
            match_query["priority"] = priority
        
        # Use aggregation pipeline with ObjectId conversion
        pipeline = [
            {"$match": match_query},
            {"$sort": {"created_at": -1}},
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
                    "localField": "team_lead_oid",
                    "foreignField": "_id",
                    "as": "team_lead_info"
                }
            },
            {
                "$lookup": {
                    "from": "teams",
                    "localField": "team_oid",
                    "foreignField": "_id",
                    "as": "team_info"
                }
            },
            {
                "$lookup": {
                    "from": "users",
                    "localField": "creator_oid",
                    "foreignField": "_id",
                    "as": "creator_info"
                }
            },
            {"$unwind": {"path": "$team_lead_info", "preserveNullAndEmptyArrays": True}},
            {"$unwind": {"path": "$team_info", "preserveNullAndEmptyArrays": True}},
            {"$unwind": {"path": "$creator_info", "preserveNullAndEmptyArrays": True}}
        ]
        
        projects = await db.projects.aggregate(pipeline).to_list(length=None)
        
        # Process results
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
        
        logger.info(f"[CEO_PROJECTS] Retrieved {len(result)} projects")
        return result
        
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error fetching projects: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve projects. Please try again later."
        )


@router.get(
    "/{project_id}",
    response_model=ProjectDetailResponse,
    summary="Get Project Details",
    description="Get detailed project information with checkpoints"
)
async def get_project_details(
    project_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get detailed project information**
    
    Returns complete project details including checkpoints, documents, and team information.
    
    **Access Control:**
    - **CEO Only:** View any project details
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "project_name": "Mobile App Redesign",
        "status": "in_progress",
        "priority": "high",
        "progress_percentage": 45.5,
        "checkpoints": [
            {
                "checkpoint_id": "uuid",
                "name": "Design Phase",
                "status": "completed",
                "percentage": 20,
                "is_overdue": false
            }
        ],
        "documents": [...],
        "team_lead_details": {...},
        "team_details": {...}
    }
    ```
    
    **Error Responses:**
    - 400: Invalid project ID
    - 404: Project not found
    - 500: Failed to fetch details
    """
    try:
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
        
        user_repo = UserRepository(db)
        team_repo = TeamRepository(db)
        project_service = ProjectService(db)
        
        # Get team lead details
        team_lead = await user_repo.get_user_by_id(project["assigned_to_team_lead"])
        team_lead_details = None
        if team_lead:
            team_lead_details = {
                "id": str(team_lead["_id"]),
                "email": team_lead.get("email"),
                "full_name": team_lead.get("full_name"),
                "role": team_lead.get("role")
            }
        
        # Get team details
        team = await team_repo.get_team_by_id(project["team_id"])
        team_details = None
        if team:
            member_count = await team_repo.get_team_member_count(project["team_id"])
            team_details = {
                "id": str(team["_id"]),
                "team_name": team.get("team_name"),
                "description": team.get("description"),
                "member_count": member_count
            }
        
        # Get checkpoints with calculated fields
        checkpoints = []
        for cp in project.get("checkpoints", []):
            # Calculate days until due
            days_until_due = None
            is_overdue = False
            if cp.get("target_date"):
                days_until_due = project_service.calculate_days_until_due(cp["target_date"])
                is_overdue = days_until_due is not None and days_until_due < 0 and cp["status"] != "completed"
            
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
            uploader = await user_repo.get_user_by_id(doc["uploaded_by"])
            documents.append(ProjectDocumentResponse(
                doc_id=doc["doc_id"],
                filename=doc["filename"],
                file_path=doc["file_path"],
                file_size=doc.get("file_size"),
                file_type=doc.get("file_type"),
                uploaded_by=doc["uploaded_by"],
                uploaded_by_name=uploader.get("full_name") if uploader else "Unknown",
                uploaded_at=doc["uploaded_at"]
            ))
        
        logger.info(f"[CEO_PROJECTS] Retrieved details for project {project_id}")
        
        return ProjectDetailResponse(
            id=str(project["_id"]),
            project_name=project["project_name"],
            description=project.get("description"),
            assigned_to_team_lead=project["assigned_to_team_lead"],
            team_lead_name=team_lead.get("full_name") if team_lead else "Unknown",
            team_id=project["team_id"],
            team_name=team.get("team_name") if team else "Unknown",
            created_by=project["created_by"],
            created_by_name=current_user["full_name"],
            status=project["status"],
            priority=project.get("priority", "medium"),
            progress_percentage=project.get("progress_percentage", 0.0),
            total_tasks=project.get("total_tasks", 0),
            completed_tasks=project.get("completed_tasks", 0),
            total_checkpoints=len(checkpoints),
            completed_checkpoints=project_service.count_completed_checkpoints(project),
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error fetching project details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve project details. Please try again later."
        )
        
# ============= UPDATE PROJECT =============

@router.patch(
    "/{project_id}",
    response_model=ProjectResponse,
    summary="Update Project",
    description="Update project information (CEO only)"
)
async def update_project(
    project_id: str,
    project_data: ProjectUpdate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Update project information**
    
    CEO can update project details including name, description, status, priority, and dates.
    
    **Access Control:**
    - **CEO Only:** Update projects
    
    **Path Parameters:**
    - project_id: Project ID to update
    
    **Request Body:**
    ```json
    {
        "project_name": "Updated Project Name",
        "description": "Updated description",
        "status": "in_progress",
        "priority": "critical",
        "due_date": "2024-07-31"
    }
    ```
    
    **Response:**
    Returns updated project details
    
    **Validations:**
    - Project name must be unique (if changed)
    - Status transitions must be valid
    - Priority must be valid value
    - Completion date auto-set when status = completed
    
    **Side Effects:**
    - Notification sent to team lead
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID or validation failed
    - 404: Project not found
    - 500: Failed to update project
    """
    try:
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
        
        project_service = ProjectService(db)
        team_repo = TeamRepository(db)
        user_repo = UserRepository(db)
        
        update_data = {}
        update_summary_parts = []
        
        # Update project name
        if project_data.project_name is not None:
            name_exists = await project_service.check_project_name_exists(
                project_data.project_name,
                exclude_id=project_id
            )
            if name_exists:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Project name already exists"
                )
            update_data["project_name"] = project_data.project_name
            update_summary_parts.append(f"Name changed to '{project_data.project_name}'")
        
        # Update description
        if project_data.description is not None:
            update_data["description"] = project_data.description
            update_summary_parts.append("Description updated")
        
        # Update team lead
        if project_data.assigned_to_team_lead is not None:
            is_valid, error = await project_service.validate_team_lead_assignment(
                project_data.assigned_to_team_lead,
                project["team_id"]
            )
            if not is_valid:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error
                )
            update_data["assigned_to_team_lead"] = project_data.assigned_to_team_lead
            update_summary_parts.append("Team lead reassigned")
        
        # Update status
        if project_data.status is not None:
            is_valid, error = project_service.validate_status_change(
                project["status"],
                project_data.status
            )
            if not is_valid:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error
                )
            update_data["status"] = project_data.status
            update_summary_parts.append(f"Status changed to '{project_data.status}'")
            
            # Auto-set completion date when completed
            if project_data.status == "completed" and not project.get("completion_date"):
                update_data["completion_date"] = project_data.completion_date or now_ist()
        
        # Update priority
        if project_data.priority is not None:
            is_valid, error = project_service.validate_priority(project_data.priority)
            if not is_valid:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error
                )
            update_data["priority"] = project_data.priority
            update_summary_parts.append(f"Priority changed to '{project_data.priority}'")
        
        # Update dates
        if project_data.start_date is not None:
            update_data["start_date"] = project_data.start_date
            update_summary_parts.append("Start date updated")
        
        if project_data.due_date is not None:
            update_data["due_date"] = project_data.due_date
            update_summary_parts.append("Due date updated")
        
        if project_data.completion_date is not None:
            update_data["completion_date"] = project_data.completion_date
        
        if not update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )
        
        # Perform update
        update_data["updated_at"] = now_ist()
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {"$set": update_data}
        )
        
        # Notify Team Lead
        update_summary = ", ".join(update_summary_parts)
        notification = {
            "from_user": str(current_user["_id"]),
            "to_user": project["assigned_to_team_lead"],
            "content": f"Project '{project['project_name']}' updated by CEO.\nChanges: {update_summary}",
            "project_id": project_id,
            "is_read": False,
            "created_at": now_ist()
        }
        await db.messages.insert_one(notification)
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "ceo_project_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "updated_fields": list(update_data.keys()),
                "changes": update_summary
            },
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Project {project_id} updated by CEO {current_user['_id']}")
        
        # Get updated project
        updated_project = await db.projects.find_one({"_id": ObjectId(project_id)})
        
        # Build response
        team_lead = await user_repo.get_user_by_id(updated_project["assigned_to_team_lead"])
        team = await team_repo.get_team_by_id(updated_project["team_id"])
        
        return ProjectResponse(
            id=str(updated_project["_id"]),
            project_name=updated_project["project_name"],
            description=updated_project.get("description"),
            assigned_to_team_lead=updated_project["assigned_to_team_lead"],
            team_lead_name=team_lead.get("full_name") if team_lead else "Unknown",
            team_id=updated_project["team_id"],
            team_name=team.get("team_name") if team else "Unknown",
            created_by=updated_project["created_by"],
            created_by_name=current_user["full_name"],
            status=updated_project["status"],
            priority=updated_project.get("priority", "medium"),
            progress_percentage=updated_project.get("progress_percentage", 0.0),
            total_tasks=updated_project.get("total_tasks", 0),
            completed_tasks=updated_project.get("completed_tasks", 0),
            total_checkpoints=len(updated_project.get("checkpoints", [])),
            completed_checkpoints=project_service.count_completed_checkpoints(updated_project),
            document_count=len(updated_project.get("documents", [])),
            start_date=updated_project.get("start_date"),
            due_date=updated_project.get("due_date"),
            completion_date=updated_project.get("completion_date"),
            created_at=updated_project["created_at"],
            updated_at=updated_project.get("updated_at")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error updating project: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update project. Please try again later."
        )


# ============= DELETE PROJECT =============

@router.delete(
    "/{project_id}",
    summary="Cancel Project",
    description="Cancel project (soft delete - sets status to cancelled)"
)
async def delete_project(
    project_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Cancel project (soft delete)**
    
    Sets project status to 'cancelled' instead of hard deletion.
    Cannot cancel if there are active tasks.
    
    **Access Control:**
    - **CEO Only:** Cancel projects
    
    **Path Parameters:**
    - project_id: Project ID to cancel
    
    **Response:**
    ```json
    {
        "message": "Project cancelled successfully",
        "project_id": "507f1f77bcf86cd799439011",
        "project_name": "Mobile App Redesign"
    }
    ```
    
    **Validations:**
    - Cannot cancel if project has active tasks
    - Must complete or cancel all tasks first
    
    **Side Effects:**
    - Project status set to 'cancelled'
    - Notification sent to team lead
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID or has active tasks
    - 404: Project not found
    - 500: Failed to cancel project
    """
    try:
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
                detail=f"Cannot cancel project with {active_tasks} active task(s). Complete or cancel tasks first."
            )
        
        # Set status to cancelled
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {
                "$set": {
                    "status": "cancelled",
                    "updated_at": now_ist()
                }
            }
        )
        
        # Notify Team Lead
        notification = {
            "from_user": str(current_user["_id"]),
            "to_user": project["assigned_to_team_lead"],
            "content": f"Project '{project['project_name']}' has been cancelled by CEO.",
            "project_id": project_id,
            "is_read": False,
            "created_at": now_ist()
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Project {project_id} cancelled by CEO {current_user['_id']}")
        
        return {
            "message": "Project cancelled successfully",
            "project_id": project_id,
            "project_name": project["project_name"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error cancelling project: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel project. Please try again later."
        )


# ============= CHECKPOINT MANAGEMENT =============

@router.post(
    "/{project_id}/checkpoints",
    response_model=CheckpointResponse,
    summary="Add Checkpoint",
    description="Add checkpoint to project (CEO only)"
)
async def add_checkpoint(
    project_id: str,
    checkpoint_data: CheckpointCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Add checkpoint to project**
    
    CEO can add checkpoints to track project milestones.
    
    **Access Control:**
    - **CEO Only:** Add checkpoints
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Request Body:**
    ```json
    {
        "name": "Design Phase",
        "description": "Complete UI/UX design",
        "percentage": 20,
        "target_date": "2024-03-15",
        "order": 1
    }
    ```
    
    **Response:**
    ```json
    {
        "checkpoint_id": "uuid",
        "name": "Design Phase",
        "status": "pending",
        "percentage": 20,
        "is_overdue": false,
        "days_until_due": 45
    }
    ```
    
    **Side Effects:**
    - Checkpoint added to project
    - Project status updated to 'in_progress' if first checkpoint
    - Notification sent to team lead
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID
    - 404: Project not found
    - 500: Failed to add checkpoint
    """
    try:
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
        
        project_service = ProjectService(db)
        
        # Generate checkpoint ID
        checkpoint_id = str(uuid.uuid4())
        
        # Calculate order (last + 1)
        existing_checkpoints = project.get("checkpoints", [])
        order = checkpoint_data.order if checkpoint_data.order else len(existing_checkpoints) + 1
        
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
            "order": order,
            "target_date": checkpoint_data.target_date,
            "created_at": now_ist(),
            "updated_at": None
        }
        
        # Add checkpoint to project
        update_fields = {
            "updated_at": now_ist()
        }
        
        # Update status to in_progress if first checkpoint
        if len(existing_checkpoints) == 0:
            update_fields["status"] = "in_progress"
        
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {
                "$push": {"checkpoints": new_checkpoint},
                "$set": update_fields
            }
        )
        
        # Notify Team Lead
        notification = {
            "from_user": str(current_user["_id"]),
            "to_user": project["assigned_to_team_lead"],
            "content": f"New checkpoint added to project '{project['project_name']}': {checkpoint_data.name}",
            "project_id": project_id,
            "is_read": False,
            "created_at": now_ist()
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Checkpoint added to project {project_id}")
        
        # Calculate days until due
        days_until_due = None
        is_overdue = False
        if new_checkpoint.get("target_date"):
            days_until_due = project_service.calculate_days_until_due(new_checkpoint["target_date"])
            is_overdue = days_until_due is not None and days_until_due < 0
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error adding checkpoint: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add checkpoint. Please try again later."
        )


@router.patch(
    "/{project_id}/checkpoints/{checkpoint_id}",
    response_model=CheckpointResponse,
    summary="Update Checkpoint",
    description="Update checkpoint details (CEO only)"
)
async def update_checkpoint(
    project_id: str,
    checkpoint_id: str,
    checkpoint_data: CheckpointUpdate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Update checkpoint details**
    
    CEO can update checkpoint information.
    
    **Access Control:**
    - **CEO Only:** Update checkpoints
    
    **Path Parameters:**
    - project_id: Project ID
    - checkpoint_id: Checkpoint ID
    
    **Request Body:**
    ```json
    {
        "name": "Updated Checkpoint Name",
        "description": "Updated description",
        "percentage": 25,
        "target_date": "2024-03-20",
        "notes": "Additional notes"
    }
    ```
    
    **Response:**
    Returns updated checkpoint details
    
    **Side Effects:**
    - Checkpoint updated
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID
    - 404: Project or checkpoint not found
    - 500: Failed to update checkpoint
    """
    try:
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
        
        project_service = ProjectService(db)
        
        # Build update fields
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
        
        if not update_fields:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )
        
        update_fields[f"checkpoints.{checkpoint_index}.updated_at"] = now_ist()
        update_fields["updated_at"] = now_ist()
        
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Checkpoint {checkpoint_id} updated")
        
        # Get updated checkpoint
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
            days_until_due = project_service.calculate_days_until_due(updated_checkpoint["target_date"])
            is_overdue = days_until_due is not None and days_until_due < 0 and updated_checkpoint["status"] != "completed"
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error updating checkpoint: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update checkpoint. Please try again later."
        )


@router.delete(
    "/{project_id}/checkpoints/{checkpoint_id}",
    summary="Delete Checkpoint",
    description="Delete checkpoint from project (CEO only)"
)
async def delete_checkpoint(
    project_id: str,
    checkpoint_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Delete checkpoint from project**
    
    **Access Control:**
    - **CEO Only:** Delete checkpoints
    
    **Path Parameters:**
    - project_id: Project ID
    - checkpoint_id: Checkpoint ID
    
    **Response:**
    ```json
    {
        "message": "Checkpoint deleted successfully",
        "checkpoint_id": "uuid"
    }
    ```
    
    **Side Effects:**
    - Checkpoint removed from project
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID
    - 404: Project or checkpoint not found
    - 500: Failed to delete checkpoint
    """
    try:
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
                "$set": {"updated_at": now_ist()}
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Checkpoint {checkpoint_id} deleted")
        
        return {
            "message": "Checkpoint deleted successfully",
            "checkpoint_id": checkpoint_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error deleting checkpoint: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete checkpoint. Please try again later."
        )


# ============= DOCUMENT MANAGEMENT =============

@router.post(
    "/{project_id}/documents",
    response_model=ProjectDocumentResponse,
    summary="Upload Project Document",
    description="Upload document to project (CEO only)"
)
async def upload_project_document(
    project_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Upload document to project**
    
    Upload files (PDF, DOC, XLS, images, etc.) to project.
    
    **Access Control:**
    - **CEO Only:** Upload documents
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Request:**
    - File upload (multipart/form-data)
    - Max size: 5MB
    - Allowed types: pdf, doc, docx, xls, xlsx, txt, jpg, jpeg, png, gif, csv, zip
    
    **Response:**
    ```json
    {
        "doc_id": "uuid",
        "filename": "requirements.pdf",
        "file_size": 245678,
        "file_type": "application/pdf",
        "uploaded_by": "ceo_id",
        "uploaded_by_name": "CEO Name",
        "uploaded_at": "2024-01-15T10:30:00Z"
    }
    ```
    
    **Side Effects:**
    - Document saved to project
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid file type or size exceeds limit
    - 404: Project not found
    - 500: Failed to upload document
    """
    try:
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
        
        document_service = DocumentService()
        
        # Read file content
        file_content = await file.read()
        file_size = len(file_content)
        
        # Validate file
        is_valid, error = document_service.validate_file(file.filename, file_size)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error
            )
        
        # Create document record
        document = document_service.create_document_record(
            filename=file.filename,
            file_content=file_content,
            uploaded_by=str(current_user["_id"])
        )
        
        # Add to project
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {
                "$push": {"documents": document},
                "$set": {"updated_at": now_ist()}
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Document uploaded to project {project_id}: {file.filename}")
        
        return ProjectDocumentResponse(
            doc_id=document["doc_id"],
            filename=document["filename"],
            file_path=document["file_path"],
            file_size=document["file_size"],
            file_type=document["file_type"],
            uploaded_by=document["uploaded_by"],
            uploaded_by_name=current_user["full_name"],
            uploaded_at=document["uploaded_at"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error uploading document: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload document. Please try again later."
        )


@router.delete(
    "/{project_id}/documents/{doc_id}",
    summary="Delete Project Document",
    description="Delete document from project (CEO only)"
)
async def delete_project_document(
    project_id: str,
    doc_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Delete document from project**
    
    **Access Control:**
    - **CEO Only:** Delete documents
    
    **Path Parameters:**
    - project_id: Project ID
    - doc_id: Document ID
    
    **Response:**
    ```json
    {
        "message": "Document deleted successfully",
        "doc_id": "uuid",
        "filename": "requirements.pdf"
    }
    ```
    
    **Side Effects:**
    - Document removed from project
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID
    - 404: Project or document not found
    - 500: Failed to delete document
    """
    try:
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
                "$set": {"updated_at": now_ist()}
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
            "timestamp": now_ist()
        })
        
        logger.info(f"[CEO_PROJECTS] Document deleted from project {project_id}: {document['filename']}")
        
        return {
            "message": "Document deleted successfully",
            "doc_id": doc_id,
            "filename": document["filename"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error deleting document: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete document. Please try again later."
        )


# ============= DASHBOARD & ANALYTICS =============

@router.get(
    "/dashboard/overview",
    summary="Get CEO Dashboard Overview",
    description="Get comprehensive dashboard statistics for all projects"
)
async def get_ceo_dashboard_overview(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get CEO dashboard overview with project statistics**
    
    Comprehensive dashboard with:
    - Project counts by status
    - Projects by priority
    - Average completion rate
    - Team lead performance
    - Overdue projects
    
    **Access Control:**
    - **CEO Only:** View dashboard
    
    **Response:**
    ```json
    {
        "total_projects": 45,
        "projects_by_status": {
            "assigned": 5,
            "in_progress": 20,
            "completed": 15,
            "on_hold": 3,
            "cancelled": 2
        },
        "projects_by_priority": {
            "critical": 3,
            "high": 8
        },
        "average_completion_rate": 67.5,
        "team_lead_performance": [
            {
                "team_lead_id": "id",
                "team_lead_name": "Jane Smith",
                "total_projects": 10,
                "completed_projects": 6,
                "in_progress_projects": 4,
                "average_progress": 72.5,
                "overdue_projects": 1
            }
        ],
        "overdue_projects": [
            {
                "project_id": "id",
                "project_name": "Mobile App",
                "due_date": "2024-01-15",
                "days_overdue": 5,
                "priority": "high"
            }
        ],
        "overdue_count": 3
    }
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 500: Failed to generate dashboard
    """
    try:
        project_service = ProjectService(db)
        
        # Get dashboard statistics
        dashboard_stats = await project_service.get_dashboard_statistics()
        
        # Get team lead performance
        team_lead_performance = await project_service.get_team_lead_performance()
        
        # Combine results
        result = {
            **dashboard_stats,
            "team_lead_performance": team_lead_performance
        }
        
        logger.info(f"[CEO_PROJECTS] Dashboard overview generated for CEO {current_user['_id']}")
        
        return result
        
    except Exception as e:
        logger.error(f"[CEO_PROJECTS] Error generating dashboard: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate dashboard overview. Please try again later."
        )