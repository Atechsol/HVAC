# HVAC project service — replaces WorkNest project_service
import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.project import Project, ProjectStatus, ProjectTeamMember
from schemas.project import ProjectCreate, ProjectUpdate, TeamMemberAdd
from core.audit import log_action
from core.gates import assert_project_close_gates, GateViolation, assert_lead_won_has_accepted_quotation
from core.notifications import send_email
from models.audit import AuditAction


async def create_project(
    db: AsyncSession, payload: ProjectCreate, created_by: uuid.UUID
) -> Project:
    project = Project(**payload.model_dump(), status=ProjectStatus.onboarding)
    db.add(project)
    await db.flush()
    await log_action(db, "projects", project.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(project)
    return project


async def list_projects(
    db: AsyncSession,
    status: ProjectStatus | None = None,
    customer_id: uuid.UUID | None = None,
    manager_id: uuid.UUID | None = None,
) -> list[Project]:
    q = select(Project).where(Project.deleted_at.is_(None))
    if status:
        q = q.where(Project.status == status)
    if customer_id:
        q = q.where(Project.customer_id == customer_id)
    if manager_id:
        q = q.where(Project.project_manager_id == manager_id)
    result = await db.execute(q.order_by(Project.created_at.desc()))
    return list(result.scalars().all())


async def get_project(db: AsyncSession, project_id: uuid.UUID) -> Project | None:
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


async def update_project(
    db: AsyncSession, project: Project, payload: ProjectUpdate, changed_by: uuid.UUID
) -> Project:
    prev = {k: str(getattr(project, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    await log_action(db, "projects", project.id, AuditAction.updated, changed_by,
                     previous_value=prev,
                     new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(project)
    return project


async def close_project(db: AsyncSession, project: Project, changed_by: uuid.UUID) -> Project:
    try:
        await assert_project_close_gates(db, project.id)
    except GateViolation as e:
        raise HTTPException(status_code=403, detail=str(e))
    project.status = ProjectStatus.closed
    project.closed_at = datetime.now(timezone.utc)
    await log_action(db, "projects", project.id, AuditAction.status_changed, changed_by,
                     previous_value={"status": "handover"},
                     new_value={"status": ProjectStatus.closed})
    await db.commit()
    await db.refresh(project)
    return project


async def add_team_member(
    db: AsyncSession, project_id: uuid.UUID, payload: TeamMemberAdd
) -> ProjectTeamMember:
    member = ProjectTeamMember(
        project_id=project_id,
        user_id=payload.user_id,
        role_in_project=payload.role_in_project,
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return member


async def create_project_from_lead(
    db: AsyncSession,
    lead_id: uuid.UUID,
    customer_id: uuid.UUID,
    project_name: str,
    created_by: uuid.UUID,
) -> Project:
    """Auto-create project when lead is set to won."""
    try:
        await assert_lead_won_has_accepted_quotation(db, lead_id)
    except GateViolation as e:
        raise HTTPException(status_code=403, detail=str(e))
    project = Project(
        lead_id=lead_id,
        customer_id=customer_id,
        project_name=project_name,
        status=ProjectStatus.onboarding,
    )
    db.add(project)
    await db.flush()
    await log_action(db, "projects", project.id, AuditAction.created, created_by,
                     new_value={"lead_id": str(lead_id), "auto_created": True})
    send_email("pm@hvac.internal", "New Project Created",
               f"Project '{project_name}' auto-created from won lead {lead_id}")
    return project


# placeholder below — original WorkNest content removed
"""

from typing import Optional, Dict, Any, List, Tuple
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
from datetime import datetime
from repositories.team_repository import TeamRepository
from utils.timezone import now_ist
import logging

logger = logging.getLogger(__name__)


class ProjectService:
    """Service for project business logic and validations"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.team_repo = TeamRepository(db)
    
    # ==================== PROJECT VALIDATION ====================
    
    async def check_project_name_exists(
        self,
        project_name: str,
        exclude_id: Optional[str] = None
    ) -> bool:
        """
        Check if project name already exists.
        
        Args:
            project_name: Project name to check
            exclude_id: Project ID to exclude (for updates)
            
        Returns:
            True if name exists, False otherwise
        """
        try:
            query = {"project_name": project_name}
            if exclude_id:
                query["_id"] = {"$ne": ObjectId(exclude_id)}
            
            existing = await self.db.projects.find_one(query)
            exists = existing is not None
            
            if exists:
                logger.warning(f"[PROJECT_SERVICE] Project name '{project_name}' already exists")
            
            return exists
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error checking project name: {str(e)}")
            return False
    
    async def validate_team_lead_assignment(
        self,
        team_lead_id: str,
        team_id: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate that team lead is assigned to the specified team.
        
        Args:
            team_lead_id: Team lead user ID
            team_id: Team ID
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            # Verify team exists
            team_exists = await self.team_repo.verify_team_exists(team_id)
            if not team_exists:
                return False, "Team not found or inactive"
            
            # Verify team lead assignment
            is_valid = await self.team_repo.verify_team_lead_assignment(team_lead_id, team_id)
            
            if not is_valid:
                return False, "Team lead must be the lead of the specified team"
            
            logger.debug(f"[PROJECT_SERVICE] Team lead validation passed for TL {team_lead_id} and team {team_id}")
            return True, None
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error validating team lead: {str(e)}")
            return False, "Failed to validate team lead assignment"
    
    # ==================== CHECKPOINT OPERATIONS ====================
    
    def count_completed_checkpoints(self, project: Dict[str, Any]) -> int:
        """
        Count completed checkpoints in a project.
        
        Args:
            project: Project document
            
        Returns:
            Number of completed checkpoints
        """
        try:
            if not project.get("checkpoints"):
                return 0
            
            completed = sum(1 for cp in project["checkpoints"] if cp.get("status") == "completed")
            
            logger.debug(f"[PROJECT_SERVICE] Project has {completed} completed checkpoints")
            return completed
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error counting checkpoints: {str(e)}")
            return 0
    
    def calculate_checkpoint_progress(self, project: Dict[str, Any]) -> float:
        """
        Calculate overall project progress based on checkpoints.
        
        Args:
            project: Project document
            
        Returns:
            Progress percentage (0-100)
        """
        try:
            checkpoints = project.get("checkpoints", [])
            if not checkpoints:
                return 0.0
            
            total_weight = sum(cp.get("percentage", 0) for cp in checkpoints)
            completed_weight = sum(
                cp.get("percentage", 0) 
                for cp in checkpoints 
                if cp.get("status") == "completed"
            )
            
            if total_weight == 0:
                return 0.0
            
            progress = (completed_weight / total_weight) * 100
            
            logger.debug(f"[PROJECT_SERVICE] Calculated progress: {progress:.2f}%")
            return round(progress, 2)
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error calculating progress: {str(e)}")
            return 0.0
    
    def calculate_days_until_due(self, due_date: datetime) -> Optional[int]:
        """
        Calculate days until project due date.
        
        Args:
            due_date: Project due date
            
        Returns:
            Number of days (negative if overdue) or None
        """
        try:
            if not due_date:
                return None
            
            delta = due_date - now_ist()
            return delta.days
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error calculating days until due: {str(e)}")
            return None
    
    def is_project_overdue(self, project: Dict[str, Any]) -> bool:
        """
        Check if project is overdue.
        
        Args:
            project: Project document
            
        Returns:
            True if overdue, False otherwise
        """
        try:
            if project.get("status") in ["completed", "cancelled"]:
                return False
            
            due_date = project.get("due_date")
            if not due_date:
                return False
            
            return due_date < now_ist()
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error checking overdue: {str(e)}")
            return False
    
    # ==================== PROJECT STATISTICS ====================
    
    async def get_project_statistics(self, project_id: str) -> Optional[Dict[str, Any]]:
        """
        Get comprehensive statistics for a project.
        
        Args:
            project_id: Project ID
            
        Returns:
            Dictionary with project statistics
        """
        try:
            project = await self.db.projects.find_one({"_id": ObjectId(project_id)})
            if not project:
                return None
            
            # Calculate various stats
            total_checkpoints = len(project.get("checkpoints", []))
            completed_checkpoints = self.count_completed_checkpoints(project)
            progress = self.calculate_checkpoint_progress(project)
            is_overdue = self.is_project_overdue(project)
            days_until_due = self.calculate_days_until_due(project.get("due_date"))
            
            # Get task statistics
            total_tasks = project.get("total_tasks", 0)
            completed_tasks = project.get("completed_tasks", 0)
            
            stats = {
                "project_id": project_id,
                "project_name": project["project_name"],
                "status": project["status"],
                "priority": project.get("priority", "medium"),
                "total_checkpoints": total_checkpoints,
                "completed_checkpoints": completed_checkpoints,
                "checkpoint_progress": progress,
                "total_tasks": total_tasks,
                "completed_tasks": completed_tasks,
                "is_overdue": is_overdue,
                "days_until_due": days_until_due,
                "start_date": project.get("start_date"),
                "due_date": project.get("due_date"),
                "completion_date": project.get("completion_date")
            }
            
            logger.info(f"[PROJECT_SERVICE] Generated statistics for project {project_id}")
            return stats
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error getting project statistics: {str(e)}")
            return None
    
    async def get_dashboard_statistics(self) -> Dict[str, Any]:
        """
        Get CEO dashboard statistics for all projects.
        
        Returns:
            Dictionary with dashboard statistics
        """
        try:
            # Get all projects
            all_projects = await self.db.projects.find({}).to_list(length=None)
            
            # Count by status
            total_projects = len(all_projects)
            assigned_projects = sum(1 for p in all_projects if p["status"] == "assigned")
            in_progress_projects = sum(1 for p in all_projects if p["status"] == "in_progress")
            completed_projects = sum(1 for p in all_projects if p["status"] == "completed")
            on_hold_projects = sum(1 for p in all_projects if p["status"] == "on_hold")
            cancelled_projects = sum(1 for p in all_projects if p["status"] == "cancelled")
            
            # Count by priority (active projects only)
            active_projects = [p for p in all_projects if p["status"] not in ["completed", "cancelled"]]
            critical_projects = sum(1 for p in active_projects if p.get("priority") == "critical")
            high_priority_projects = sum(1 for p in active_projects if p.get("priority") == "high")
            
            # Calculate average completion
            total_progress = sum(p.get("progress_percentage", 0.0) for p in all_projects)
            average_completion = (total_progress / total_projects) if total_projects > 0 else 0.0
            
            # Find overdue projects
            overdue_projects = []
            for project in all_projects:
                if self.is_project_overdue(project):
                    days_overdue = abs(self.calculate_days_until_due(project["due_date"]))
                    overdue_projects.append({
                        "project_id": str(project["_id"]),
                        "project_name": project["project_name"],
                        "due_date": project["due_date"],
                        "days_overdue": days_overdue,
                        "priority": project.get("priority", "medium")
                    })
            
            # Sort overdue by days (most overdue first)
            overdue_projects.sort(key=lambda x: x["days_overdue"], reverse=True)
            
            stats = {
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
                "overdue_projects": overdue_projects,
                "overdue_count": len(overdue_projects)
            }
            
            logger.info(f"[PROJECT_SERVICE] Generated dashboard statistics: {total_projects} total projects")
            return stats
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error getting dashboard statistics: {str(e)}")
            return {
                "total_projects": 0,
                "projects_by_status": {},
                "projects_by_priority": {},
                "average_completion_rate": 0.0,
                "overdue_projects": [],
                "overdue_count": 0
            }
    
    async def get_team_lead_performance(self) -> List[Dict[str, Any]]:
        """
        Get performance statistics for all team leads.
        
        Returns:
            List of team lead performance data
        """
        try:
            # Get all team leads
            team_leads = await self.db.users.find({
                "role": "team_lead",
                "is_active": True
            }).to_list(length=None)
            
            team_lead_stats = []
            
            for tl in team_leads:
                tl_id = str(tl["_id"])
                
                # Get all projects assigned to this team lead
                tl_projects = await self.db.projects.find({
                    "assigned_to_team_lead": tl_id,
                    "status": {"$nin": ["cancelled"]}
                }).to_list(length=None)
                
                total_tl_projects = len(tl_projects)
                completed_tl_projects = sum(1 for p in tl_projects if p["status"] == "completed")
                
                # Calculate average progress
                if total_tl_projects > 0:
                    total_progress = sum(p.get("progress_percentage", 0.0) for p in tl_projects)
                    avg_tl_progress = total_progress / total_tl_projects
                else:
                    avg_tl_progress = 0.0
                
                # Count overdue projects
                overdue_count = sum(1 for p in tl_projects if self.is_project_overdue(p))
                
                team_lead_stats.append({
                    "team_lead_id": tl_id,
                    "team_lead_name": tl.get("full_name", "Unknown"),
                    "total_projects": total_tl_projects,
                    "completed_projects": completed_tl_projects,
                    "in_progress_projects": total_tl_projects - completed_tl_projects,
                    "average_progress": round(avg_tl_progress, 2),
                    "overdue_projects": overdue_count
                })
            
            # Sort by total projects (descending)
            team_lead_stats.sort(key=lambda x: x["total_projects"], reverse=True)
            
            logger.info(f"[PROJECT_SERVICE] Generated performance stats for {len(team_lead_stats)} team leads")
            return team_lead_stats
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error getting team lead performance: {str(e)}")
            return []
    
    # ==================== PROJECT QUERIES ====================
    
    async def get_projects_by_status(self, status: str) -> List[Dict[str, Any]]:
        """
        Get all projects with a specific status.
        
        Args:
            status: Project status
            
        Returns:
            List of project documents
        """
        try:
            projects = await self.db.projects.find({
                "status": status
            }).sort("created_at", -1).to_list(length=None)
            
            logger.debug(f"[PROJECT_SERVICE] Found {len(projects)} projects with status '{status}'")
            return projects
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error getting projects by status: {str(e)}")
            return []
    
    async def get_projects_by_team(self, team_id: str) -> List[Dict[str, Any]]:
        """
        Get all projects assigned to a team.
        
        Args:
            team_id: Team ID
            
        Returns:
            List of project documents
        """
        try:
            projects = await self.db.projects.find({
                "team_id": team_id
            }).sort("created_at", -1).to_list(length=None)
            
            logger.debug(f"[PROJECT_SERVICE] Found {len(projects)} projects for team {team_id}")
            return projects
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error getting projects by team: {str(e)}")
            return []
    
    async def get_projects_by_team_lead(self, team_lead_id: str) -> List[Dict[str, Any]]:
        """
        Get all projects assigned to a team lead.
        
        Args:
            team_lead_id: Team lead user ID
            
        Returns:
            List of project documents
        """
        try:
            projects = await self.db.projects.find({
                "assigned_to_team_lead": team_lead_id
            }).sort("created_at", -1).to_list(length=None)
            
            logger.debug(f"[PROJECT_SERVICE] Found {len(projects)} projects for team lead {team_lead_id}")
            return projects
            
        except Exception as e:
            logger.error(f"[PROJECT_SERVICE] Error getting projects by team lead: {str(e)}")
            return []
    
    # ==================== STATUS VALIDATION ====================
    
    def validate_status_change(
        self,
        current_status: str,
        new_status: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate if status change is allowed.
        
        Args:
            current_status: Current project status
            new_status: New project status
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        valid_statuses = ["assigned", "in_progress", "completed", "on_hold", "cancelled"]
        
        if new_status not in valid_statuses:
            return False, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Define allowed transitions
        allowed_transitions = {
            "assigned": ["in_progress", "on_hold", "cancelled"],
            "in_progress": ["completed", "on_hold", "cancelled"],
            "on_hold": ["in_progress", "cancelled"],
            "completed": [],  # Cannot change from completed
            "cancelled": []   # Cannot change from cancelled
        }
        
        if current_status not in allowed_transitions:
            return False, "Invalid current status"
        
        if new_status not in allowed_transitions[current_status]:
            return False, f"Cannot change status from '{current_status}' to '{new_status}'"
        
        return True, None
    
    def validate_priority(self, priority: str) -> Tuple[bool, Optional[str]]:
        """
        Validate project priority.
        
        Args:
            priority: Priority value
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        valid_priorities = ["low", "medium", "high", "critical"]
        
        if priority not in valid_priorities:
            return False, f"Invalid priority. Must be one of: {', '.join(valid_priorities)}"
        
        return True, None