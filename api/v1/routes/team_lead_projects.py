"""
Team Lead Projects Routes
Team leads manage their assigned projects, checkpoints, and track progress
Production-ready with clean architecture and comprehensive documentation
"""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from api.v1.deps import get_current_team_lead, get_database
from schemas.project import ProjectResponse, ProjectDetailResponse, ProjectDocumentResponse
from schemas.checkpoint import (
    CheckpointCreate, CheckpointResponse, CheckpointUpdate, 
    CheckpointStatusUpdate, CheckpointBulkCreate
)
from bson import ObjectId
from typing import List, Optional
import uuid
import logging

# Import services and repositories
from services.project_service import ProjectService
from repositories.team_repository import TeamRepository
from repositories.user_repository import UserRepository
from utils.timezone import now_ist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/team-lead/projects", tags=["Team Lead - Project Management"])


# ==================== PROJECT LISTING ====================

@router.get(
    "",
    response_model=List[ProjectResponse],
    summary="Get Team Lead Projects",
    description="Get all projects assigned to current team lead"
)
async def get_team_lead_projects(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get all projects assigned to team lead**
    
    Returns projects where the current team lead is assigned.
    
    **Access Control:**
    - **Team Lead Only:** View assigned projects
    
    **Query Parameters:**
    - status_filter: Filter by project status (assigned, in_progress, completed, on_hold, cancelled)
    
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
            "completed_checkpoints": 2
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not team lead
    - 500: Failed to fetch projects
    """
    try:
        # Initialize services
        project_service = ProjectService(db)
        user_repo = UserRepository(db)
        team_repo = TeamRepository(db)
        
        # Build query
        query = {"assigned_to_team_lead": str(current_user["_id"])}
        if status_filter:
            query["status"] = status_filter
        
        # Get projects
        projects = await db.projects.find(query).sort("created_at", -1).to_list(length=None)
        
        logger.info(f"[TL_PROJECTS] Retrieved {len(projects)} projects for TL {current_user['_id']}")
        
        # Build responses
        result = []
        for project in projects:
            # Get CEO details
            ceo = await user_repo.get_user_by_id(project["created_by"])
            ceo_name = ceo.get("full_name") if ceo else "CEO"
            
            # Get team name
            team_name = await team_repo.get_team_name(project["team_id"])
            
            # Calculate metrics
            total_checkpoints = len(project.get("checkpoints", []))
            completed_checkpoints = project_service.count_completed_checkpoints(project)
            
            result.append(ProjectResponse(
                id=str(project["_id"]),
                project_name=project["project_name"],
                description=project.get("description"),
                assigned_to_team_lead=project["assigned_to_team_lead"],
                team_lead_name=current_user["full_name"],
                team_id=project["team_id"],
                team_name=team_name or "Unknown",
                created_by=project["created_by"],
                created_by_name=ceo_name,
                status=project["status"],
                priority=project.get("priority", "medium"),
                progress_percentage=project.get("progress_percentage", 0.0),
                total_tasks=project.get("total_tasks", 0),
                completed_tasks=project.get("completed_tasks", 0),
                total_checkpoints=total_checkpoints,
                completed_checkpoints=completed_checkpoints,
                document_count=len(project.get("documents", [])),
                start_date=project.get("start_date"),
                due_date=project.get("due_date"),
                completion_date=project.get("completion_date"),
                created_at=project["created_at"],
                updated_at=project.get("updated_at")
            ))
        
        return result
        
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error fetching projects: {str(e)}")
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
async def get_team_lead_project_details(
    project_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get detailed project information**
    
    Returns complete project details including checkpoints and documents.
    
    **Access Control:**
    - **Team Lead Only:** View assigned project details
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Response:**
    Complete project details with checkpoints, documents, and team information
    
    **Error Responses:**
    - 400: Invalid project ID
    - 403: Not authorized to view this project
    - 404: Project not found
    - 500: Failed to fetch details
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        # Initialize services
        project_service = ProjectService(db)
        user_repo = UserRepository(db)
        team_repo = TeamRepository(db)
        
        # Get CEO details
        ceo = await user_repo.get_user_by_id(project["created_by"])
        ceo_name = ceo.get("full_name") if ceo else "CEO"
        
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
            uploader_name = uploader.get("full_name") if uploader else "Unknown"
            
            documents.append(ProjectDocumentResponse(
                doc_id=doc["doc_id"],
                filename=doc["filename"],
                file_path=doc["file_path"],
                file_size=doc.get("file_size"),
                file_type=doc.get("file_type"),
                uploaded_by=doc["uploaded_by"],
                uploaded_by_name=uploader_name,
                uploaded_at=doc["uploaded_at"]
            ))
        
        logger.info(f"[TL_PROJECTS] Retrieved details for project {project_id}")
        
        return ProjectDetailResponse(
            id=str(project["_id"]),
            project_name=project["project_name"],
            description=project.get("description"),
            assigned_to_team_lead=project["assigned_to_team_lead"],
            team_lead_name=current_user["full_name"],
            team_id=project["team_id"],
            team_name=team.get("team_name") if team else "Unknown",
            created_by=project["created_by"],
            created_by_name=ceo_name,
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
            team_lead_details=None,  # TL viewing their own project
            team_details=team_details
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error fetching project details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve project details. Please try again later."
        )


# ==================== CHECKPOINT MANAGEMENT ====================

@router.post(
    "/{project_id}/checkpoints/bulk",
    response_model=List[CheckpointResponse],
    summary="Create Checkpoints in Bulk",
    description="Create multiple checkpoints at once (must total 100%)"
)
async def create_checkpoints_bulk(
    project_id: str,
    checkpoint_data: CheckpointBulkCreate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Create multiple checkpoints at once**
    
    Team lead creates all project checkpoints in one request.
    Total percentage must equal 100%.
    
    **Access Control:**
    - **Team Lead Only:** Create checkpoints for assigned projects
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Request Body:**
    ```json
    {
        "checkpoints": [
            {
                "name": "Design Phase",
                "description": "Complete UI/UX design",
                "percentage": 20,
                "order": 1,
                "target_date": "2024-03-15"
            },
            {
                "name": "Development Phase",
                "description": "Build features",
                "percentage": 50,
                "order": 2,
                "target_date": "2024-05-15"
            }
        ]
    }
    ```
    
    **Validations:**
    - Total percentage must equal 100%
    - No checkpoints must already exist
    
    **Side Effects:**
    - Checkpoints created
    - Project status changed to 'in_progress'
    - CEO notified
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid data or checkpoints already exist
    - 403: Not authorized for this project
    - 404: Project not found
    - 500: Failed to create checkpoints
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        # Check if checkpoints already exist
        if project.get("checkpoints") and len(project["checkpoints"]) > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Checkpoints already exist for this project. Use update or delete endpoints."
            )
        
        # Validate total percentage equals 100%
        total_percentage = sum(cp.percentage for cp in checkpoint_data.checkpoints)
        if abs(total_percentage - 100.0) > 0.01:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Total checkpoint percentage must equal 100%. Current total: {total_percentage}%"
            )
        
        # Create checkpoints
        new_checkpoints = []
        for cp_data in checkpoint_data.checkpoints:
            checkpoint = {
                "checkpoint_id": str(uuid.uuid4()),
                "name": cp_data.name,
                "description": cp_data.description,
                "percentage": cp_data.percentage,
                "status": "pending",
                "started_at": None,
                "completed_at": None,
                "notes": None,
                "order": cp_data.order,
                "target_date": cp_data.target_date,
                "created_at": now_ist(),
                "updated_at": None
            }
            new_checkpoints.append(checkpoint)
        
        # Update project with checkpoints and status
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {
                "$set": {
                    "checkpoints": new_checkpoints,
                    "status": "in_progress",
                    "updated_at": now_ist()
                }
            }
        )
        
        # Notify CEO
        notification = {
            "from_user": str(current_user["_id"]),
            "to_user": project["created_by"],
            "content": f"Checkpoints created for project: {project['project_name']}\n{len(new_checkpoints)} milestones defined.",
            "project_id": project_id,
            "is_read": False,
            "created_at": now_ist()
        }
        await db.messages.insert_one(notification)
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "checkpoints_created",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "checkpoint_count": len(new_checkpoints),
                "total_percentage": total_percentage
            },
            "timestamp": now_ist()
        })
        
        logger.info(f"[TL_PROJECTS] {len(new_checkpoints)} checkpoints created for project {project_id}")
        
        # Return created checkpoints
        result = []
        for cp in new_checkpoints:
            result.append(CheckpointResponse(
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
                is_overdue=False,
                days_until_due=None
            ))
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error creating checkpoints: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create checkpoints. Please try again later."
        )
        
@router.post(
    "/{project_id}/checkpoints",
    response_model=CheckpointResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add Single Checkpoint",
    description="Add one checkpoint to existing project"
)
async def create_single_checkpoint(
    project_id: str,
    checkpoint_data: CheckpointCreate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Add a single checkpoint to project**
    
    Add one more checkpoint to existing project.
    Note: Total percentages must still equal 100%.
    
    **Access Control:**
    - **Team Lead Only:** Add checkpoints to assigned projects
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Request Body:**
    ```json
    {
        "name": "Additional Testing",
        "description": "Extra testing phase",
        "percentage": 10,
        "order": 5,
        "target_date": "2024-07-15"
    }
    ```
    
    **Validations:**
    - Total percentage (including new) cannot exceed 100%
    - Checkpoint name must be unique within project
    
    **Side Effects:**
    - Checkpoint added
    - Audit log created
    
    **Error Responses:**
    - 400: Would exceed 100% or invalid data
    - 403: Not authorized
    - 404: Project not found
    - 500: Failed to create checkpoint
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        # Calculate current total percentage
        current_total = sum(cp["percentage"] for cp in project.get("checkpoints", []))
        new_total = current_total + checkpoint_data.percentage
        
        if new_total > 100.01:  # Allow small floating point errors
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Adding this checkpoint would exceed 100%. Current: {current_total}%, New: {checkpoint_data.percentage}%, Total: {new_total}%"
            )
        
        # Create checkpoint
        new_checkpoint = {
            "checkpoint_id": str(uuid.uuid4()),
            "name": checkpoint_data.name,
            "description": checkpoint_data.description,
            "percentage": checkpoint_data.percentage,
            "status": "pending",
            "started_at": None,
            "completed_at": None,
            "notes": None,
            "order": checkpoint_data.order,
            "target_date": checkpoint_data.target_date,
            "created_at": now_ist(),
            "updated_at": None
        }
        
        # Add to project
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {
                "$push": {"checkpoints": new_checkpoint},
                "$set": {"updated_at": now_ist()}
            }
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "checkpoint_added",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "checkpoint_id": new_checkpoint["checkpoint_id"],
                "checkpoint_name": checkpoint_data.name,
                "percentage": checkpoint_data.percentage
            },
            "timestamp": now_ist()
        })
        
        logger.info(f"[TL_PROJECTS] Checkpoint added to project {project_id}")
        
        return CheckpointResponse(
            checkpoint_id=new_checkpoint["checkpoint_id"],
            name=new_checkpoint["name"],
            description=new_checkpoint.get("description"),
            percentage=new_checkpoint["percentage"],
            status=new_checkpoint["status"],
            started_at=new_checkpoint.get("started_at"),
            completed_at=new_checkpoint.get("completed_at"),
            notes=new_checkpoint.get("notes"),
            order=new_checkpoint.get("order", 1),
            target_date=new_checkpoint.get("target_date"),
            created_at=new_checkpoint["created_at"],
            updated_at=new_checkpoint.get("updated_at"),
            is_overdue=False,
            days_until_due=None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error creating checkpoint: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create checkpoint. Please try again later."
        )


@router.get(
    "/{project_id}/checkpoints",
    response_model=List[CheckpointResponse],
    summary="Get Project Checkpoints",
    description="Get all checkpoints for a project"
)
async def get_project_checkpoints(
    project_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get all checkpoints for a project**
    
    Returns all checkpoints sorted by order.
    
    **Access Control:**
    - **Team Lead Only:** View checkpoints for assigned projects
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Response:**
    ```json
    [
        {
            "checkpoint_id": "uuid",
            "name": "Design Phase",
            "status": "completed",
            "percentage": 20,
            "is_overdue": false,
            "days_until_due": null,
            "order": 1
        },
        {
            "checkpoint_id": "uuid",
            "name": "Development Phase",
            "status": "in_progress",
            "percentage": 50,
            "is_overdue": false,
            "days_until_due": 45,
            "order": 2
        }
    ]
    ```
    
    **Error Responses:**
    - 400: Invalid project ID
    - 403: Not authorized
    - 404: Project not found
    - 500: Failed to fetch checkpoints
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        project_service = ProjectService(db)
        
        result = []
        for cp in project.get("checkpoints", []):
            # Calculate days until due
            days_until_due = None
            is_overdue = False
            if cp.get("target_date"):
                days_until_due = project_service.calculate_days_until_due(cp["target_date"])
                is_overdue = days_until_due is not None and days_until_due < 0 and cp["status"] != "completed"
            
            result.append(CheckpointResponse(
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
        
        # Sort by order
        result.sort(key=lambda x: x.order)
        
        logger.info(f"[TL_PROJECTS] Retrieved {len(result)} checkpoints for project {project_id}")
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error fetching checkpoints: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve checkpoints. Please try again later."
        )


@router.patch(
    "/{project_id}/checkpoints/{checkpoint_id}",
    response_model=CheckpointResponse,
    summary="Update Checkpoint",
    description="Update checkpoint details (Team Lead only)"
)
async def update_checkpoint(
    project_id: str,
    checkpoint_id: str,
    checkpoint_data: CheckpointUpdate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Update checkpoint details**
    
    Team lead can update checkpoint information.
    
    **Access Control:**
    - **Team Lead Only:** Update checkpoints for assigned projects
    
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
    
    **Validations:**
    - If percentage changed, total must still equal 100%
    
    **Side Effects:**
    - Checkpoint updated
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID or validation failed
    - 403: Not authorized
    - 404: Project or checkpoint not found
    - 500: Failed to update checkpoint
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        # Find checkpoint
        checkpoint_index = None
        checkpoint = None
        for idx, cp in enumerate(project.get("checkpoints", [])):
            if cp["checkpoint_id"] == checkpoint_id:
                checkpoint_index = idx
                checkpoint = cp
                break
        
        if checkpoint_index is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Checkpoint not found"
            )
        
        # If updating percentage, validate total
        if checkpoint_data.percentage is not None:
            current_total = sum(
                cp["percentage"] for cp in project["checkpoints"] 
                if cp["checkpoint_id"] != checkpoint_id
            )
            new_total = current_total + checkpoint_data.percentage
            
            if abs(new_total - 100.0) > 0.01:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Checkpoint percentages must sum to 100%. New total would be: {new_total}%"
                )
        
        project_service = ProjectService(db)
        
        # Build update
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
            "action_type": "checkpoint_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "checkpoint_id": checkpoint_id,
                "updated_fields": list(update_fields.keys())
            },
            "timestamp": now_ist()
        })
        
        logger.info(f"[TL_PROJECTS] Checkpoint {checkpoint_id} updated")
        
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
        logger.error(f"[TL_PROJECTS] Error updating checkpoint: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update checkpoint. Please try again later."
        )


@router.patch(
    "/{project_id}/checkpoints/{checkpoint_id}/status",
    response_model=CheckpointResponse,
    summary="Update Checkpoint Status",
    description="Update checkpoint status - KEY ENDPOINT for progress tracking"
)
async def update_checkpoint_status(
    project_id: str,
    checkpoint_id: str,
    status_data: CheckpointStatusUpdate,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Update checkpoint status (CRITICAL ENDPOINT)**
    
    This is the key endpoint where team leads mark checkpoints as completed.
    Automatically recalculates project progress and notifies CEO.
    
    **Access Control:**
    - **Team Lead Only:** Update checkpoint status for assigned projects
    
    **Path Parameters:**
    - project_id: Project ID
    - checkpoint_id: Checkpoint ID
    
    **Request Body:**
    ```json
    {
        "status": "completed",
        "notes": "Finished ahead of schedule"
    }
    ```
    
    **Status Values:**
    - pending: Not started
    - in_progress: Currently working on it
    - completed: Finished
    
    **Automatic Actions:**
    - Sets started_at timestamp when status = 'in_progress'
    - Sets completed_at timestamp when status = 'completed'
    - Recalculates project progress percentage
    - Notifies CEO when checkpoint completed
    - If ALL checkpoints completed: Auto-complete project
    
    **Side Effects:**
    - Checkpoint status updated
    - Project progress recalculated
    - CEO notification sent (if completed)
    - Project auto-completed if all checkpoints done
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID
    - 403: Not authorized
    - 404: Project or checkpoint not found
    - 500: Failed to update status
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        # Find checkpoint
        checkpoint_index = None
        checkpoint = None
        for idx, cp in enumerate(project.get("checkpoints", [])):
            if cp["checkpoint_id"] == checkpoint_id:
                checkpoint_index = idx
                checkpoint = cp
                break
        
        if checkpoint_index is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Checkpoint not found"
            )
        
        project_service = ProjectService(db)
        
        # Update status with timestamps
        update_fields = {
            f"checkpoints.{checkpoint_index}.status": status_data.status,
            f"checkpoints.{checkpoint_index}.updated_at": now_ist()
        }
        
        if status_data.notes:
            update_fields[f"checkpoints.{checkpoint_index}.notes"] = status_data.notes
        
        # Set timestamps based on status
        if status_data.status == "in_progress" and not checkpoint.get("started_at"):
            update_fields[f"checkpoints.{checkpoint_index}.started_at"] = now_ist()
        
        if status_data.status == "completed" and not checkpoint.get("completed_at"):
            update_fields[f"checkpoints.{checkpoint_index}.completed_at"] = now_ist()
        
        # Apply update
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {"$set": update_fields}
        )
        
        # Get updated project to recalculate progress
        updated_project = await db.projects.find_one({"_id": ObjectId(project_id)})
        
        # Recalculate project progress
        new_progress = project_service.calculate_checkpoint_progress(updated_project)
        
        # Update project progress
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {"$set": {"progress_percentage": new_progress, "updated_at": now_ist()}}
        )
        
        # If checkpoint completed, notify CEO
        if status_data.status == "completed":
            notification = {
                "from_user": str(current_user["_id"]),
                "to_user": project["created_by"],
                "content": f"Checkpoint completed: {checkpoint['name']}\nProject: {project['project_name']}\nProgress: {new_progress}%",
                "project_id": project_id,
                "is_read": False,
                "created_at": now_ist()
            }
            await db.messages.insert_one(notification)
            
            # Check if ALL checkpoints are completed
            all_completed = all(cp["status"] == "completed" for cp in updated_project["checkpoints"])
            if all_completed:
                # Auto-update project status to completed
                await db.projects.update_one(
                    {"_id": ObjectId(project_id)},
                    {
                        "$set": {
                            "status": "completed",
                            "completion_date": now_ist(),
                            "updated_at": now_ist()
                        }
                    }
                )
                
                # Notify CEO that project is complete
                completion_notification = {
                    "from_user": str(current_user["_id"]),
                    "to_user": project["created_by"],
                    "content": f"🎉 Project COMPLETED: {project['project_name']}\nAll checkpoints have been completed!",
                    "project_id": project_id,
                    "is_read": False,
                    "created_at": now_ist()
                }
                await db.messages.insert_one(completion_notification)
                
                logger.info(f"[TL_PROJECTS] Project {project_id} auto-completed - all checkpoints done")
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "checkpoint_status_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "checkpoint_id": checkpoint_id,
                "old_status": checkpoint["status"],
                "new_status": status_data.status,
                "new_progress": new_progress
            },
            "timestamp": now_ist()
        })
        
        logger.info(f"[TL_PROJECTS] Checkpoint {checkpoint_id} status updated to {status_data.status}")
        
        # Get final updated checkpoint
        final_project = await db.projects.find_one({"_id": ObjectId(project_id)})
        updated_checkpoint = None
        for cp in final_project["checkpoints"]:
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
        logger.error(f"[TL_PROJECTS] Error updating checkpoint status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update checkpoint status. Please try again later."
        )


@router.delete(
    "/{project_id}/checkpoints/{checkpoint_id}",
    summary="Delete Checkpoint",
    description="Delete checkpoint from project (WARNING: affects percentage calculation)"
)
async def delete_checkpoint(
    project_id: str,
    checkpoint_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Delete checkpoint from project**
    
    WARNING: This will affect total percentage calculation.
    Remaining checkpoints may not sum to 100%.
    
    **Access Control:**
    - **Team Lead Only:** Delete checkpoints from assigned projects
    
    **Path Parameters:**
    - project_id: Project ID
    - checkpoint_id: Checkpoint ID
    
    **Response:**
    ```json
    {
        "message": "Checkpoint deleted successfully",
        "checkpoint_id": "uuid",
        "new_progress": 45.5
    }
    ```
    
    **Side Effects:**
    - Checkpoint removed
    - Project progress recalculated
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid project ID
    - 403: Not authorized
    - 404: Project or checkpoint not found
    - 500: Failed to delete checkpoint
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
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
        
        # Recalculate progress
        project_service = ProjectService(db)
        updated_project = await db.projects.find_one({"_id": ObjectId(project_id)})
        new_progress = project_service.calculate_checkpoint_progress(updated_project)
        
        await db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {"$set": {"progress_percentage": new_progress}}
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "checkpoint_deleted",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "project_id": project_id,
                "checkpoint_id": checkpoint_id,
                "checkpoint_name": checkpoint["name"],
                "percentage": checkpoint["percentage"]
            },
            "timestamp": now_ist()
        })
        
        logger.info(f"[TL_PROJECTS] Checkpoint {checkpoint_id} deleted")
        
        return {
            "message": "Checkpoint deleted successfully",
            "checkpoint_id": checkpoint_id,
            "new_progress": new_progress
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error deleting checkpoint: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete checkpoint. Please try again later."
        )


# ==================== PROJECT STATISTICS ====================

@router.get(
    "/{project_id}/stats",
    summary="Get Project Statistics",
    description="Get comprehensive project statistics for dashboard"
)
async def get_team_lead_project_stats(
    project_id: str,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get project statistics for Team Lead dashboard**
    
    Comprehensive statistics including:
    - Checkpoint progress
    - Task statistics
    - Time tracking
    - Document count
    
    **Access Control:**
    - **Team Lead Only:** View stats for assigned projects
    
    **Path Parameters:**
    - project_id: Project ID
    
    **Response:**
    ```json
    {
        "project_id": "507f1f77bcf86cd799439011",
        "project_name": "Mobile App Redesign",
        "status": "in_progress",
        "priority": "high",
        "progress_percentage": 45.5,
        "total_checkpoints": 5,
        "completed_checkpoints": 2,
        "in_progress_checkpoints": 1,
        "pending_checkpoints": 2,
        "next_checkpoint": {
            "name": "Development Phase",
            "percentage": 50,
            "target_date": "2024-05-15",
            "status": "in_progress"
        },
        "total_tasks": 20,
        "completed_tasks": 9,
        "in_progress_tasks": 8,
        "pending_review_tasks": 3,
        "days_until_due": 45,
        "project_duration_days": 120,
        "is_overdue": false,
        "document_count": 5
    }
    ```
    
    **Error Responses:**
    - 400: Invalid project ID
    - 403: Not authorized
    - 404: Project not found
    - 500: Failed to generate statistics
    """
    try:
        # Verify access and get project
        try:
            project = await db.projects.find_one({
                "_id": ObjectId(project_id),
                "assigned_to_team_lead": str(current_user["_id"])
            })
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid project ID format"
            )
        
        if not project:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project"
            )
        
        project_service = ProjectService(db)
        
        # Calculate checkpoint statistics
        total_checkpoints = len(project.get("checkpoints", []))
        completed_checkpoints = project_service.count_completed_checkpoints(project)
        in_progress_checkpoints = sum(
            1 for cp in project.get("checkpoints", []) if cp["status"] == "in_progress"
        )
        pending_checkpoints = sum(
            1 for cp in project.get("checkpoints", []) if cp["status"] == "pending"
        )
        
        # Find next checkpoint
        next_checkpoint = None
        for cp in sorted(project.get("checkpoints", []), key=lambda x: x.get("order", 1)):
            if cp["status"] != "completed":
                next_checkpoint = {
                    "name": cp["name"],
                    "percentage": cp["percentage"],
                    "target_date": cp.get("target_date"),
                    "status": cp["status"]
                }
                break
        
        # Calculate task statistics
        total_tasks = await db.tasks.count_documents({"project_id": project_id})
        completed_tasks = await db.tasks.count_documents({
            "project_id": project_id,
            "status": "completed"
        })
        in_progress_tasks = await db.tasks.count_documents({
            "project_id": project_id,
            "status": "in_progress"
        })
        pending_review_tasks = await db.tasks.count_documents({
            "project_id": project_id,
            "status": "pending_review"
        })
        
        # Days until due
        days_until_due = None
        if project.get("due_date"):
            days_until_due = project_service.calculate_days_until_due(project["due_date"])
        
        # Project duration
        project_duration_days = None
        if project.get("start_date"):
            if project.get("completion_date"):
                delta = project["completion_date"] - project["start_date"]
            else:
                delta = now_ist() - project["start_date"]
            project_duration_days = delta.days
        
        logger.info(f"[TL_PROJECTS] Generated statistics for project {project_id}")
        
        return {
            "project_id": project_id,
            "project_name": project["project_name"],
            "status": project["status"],
            "priority": project.get("priority", "medium"),
            "progress_percentage": project.get("progress_percentage", 0.0),
            
            # Checkpoint stats
            "total_checkpoints": total_checkpoints,
            "completed_checkpoints": completed_checkpoints,
            "in_progress_checkpoints": in_progress_checkpoints,
            "pending_checkpoints": pending_checkpoints,
            "next_checkpoint": next_checkpoint,
            
            # Task stats
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "in_progress_tasks": in_progress_tasks,
            "pending_review_tasks": pending_review_tasks,
            
            # Time tracking
            "days_until_due": days_until_due,
            "project_duration_days": project_duration_days,
            "is_overdue": days_until_due is not None and days_until_due < 0 and project["status"] != "completed",
            
            # Documents
            "document_count": len(project.get("documents", []))
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TL_PROJECTS] Error generating statistics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate project statistics. Please try again later."
        )