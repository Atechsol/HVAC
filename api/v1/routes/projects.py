import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from models.project import ProjectStatus
from schemas.project import ProjectCreate, ProjectUpdate, ProjectOut, TeamMemberAdd
from schemas.common import ok
import services.project_service as svc

router = APIRouter(tags=["projects"])


@router.get("/projects")
async def list_projects(
    status: ProjectStatus | None = Query(None),
    customer_id: uuid.UUID | None = Query(None),
    manager_id: uuid.UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("projects")),
):
    projects = await svc.list_projects(db, status=status, customer_id=customer_id, manager_id=manager_id)
    return ok([ProjectOut.model_validate(p).model_dump() for p in projects])


@router.post("/projects", status_code=201)
async def create_project(
    payload: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    project = await svc.create_project(db, payload, user.id)
    return ok(ProjectOut.model_validate(project).model_dump())


@router.get("/projects/{project_id}")
async def get_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("projects")),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ok(ProjectOut.model_validate(project).model_dump())


@router.patch("/projects/{project_id}")
async def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project = await svc.update_project(db, project, payload, user.id)
    return ok(ProjectOut.model_validate(project).model_dump())


@router.post("/projects/{project_id}/close")
async def close_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project = await svc.close_project(db, project, user.id)
    return ok(ProjectOut.model_validate(project).model_dump())


@router.post("/projects/{project_id}/team-members", status_code=201)
async def add_team_member(
    project_id: uuid.UUID,
    payload: TeamMemberAdd,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    member = await svc.add_team_member(db, project_id, payload)
    return ok({"project_id": str(project_id), "user_id": str(member.user_id), "role": member.role_in_project})
