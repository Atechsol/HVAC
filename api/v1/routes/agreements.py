import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.agreement import (
    AgreementCreate, AgreementUpdate, AgreementOut,
    MilestoneCreate, MilestoneUpdate, MilestoneOut,
)
from schemas.common import ok
import services.agreement_service as svc

router = APIRouter(tags=["agreements"])


# ── Project Agreements ────────────────────────────────────────────────────────

@router.post("/project-agreements", status_code=201)
async def create_agreement(
    payload: AgreementCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("agreements")),
):
    agreement = await svc.create_agreement(db, payload, user.id)
    return ok(AgreementOut.model_validate(agreement).model_dump())


@router.get("/project-agreements/{agreement_id}")
async def get_agreement(
    agreement_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("agreements")),
):
    agreement = await svc.get_agreement(db, agreement_id)
    if not agreement:
        raise HTTPException(status_code=404, detail="Agreement not found")
    return ok(AgreementOut.model_validate(agreement).model_dump())


@router.patch("/project-agreements/{agreement_id}")
async def update_agreement(
    agreement_id: uuid.UUID,
    payload: AgreementUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("agreements")),
):
    agreement = await svc.get_agreement(db, agreement_id)
    if not agreement:
        raise HTTPException(status_code=404, detail="Agreement not found")
    agreement = await svc.update_agreement(db, agreement, payload, user.id)
    return ok(AgreementOut.model_validate(agreement).model_dump())


# ── Milestones ────────────────────────────────────────────────────────────────

@router.get("/project-agreements/{agreement_id}/milestones")
async def list_milestones(
    agreement_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("agreements")),
):
    milestones = await svc.list_milestones(db, agreement_id)
    return ok([MilestoneOut.model_validate(m).model_dump() for m in milestones])


@router.post("/project-agreements/{agreement_id}/milestones", status_code=201)
async def create_milestone(
    agreement_id: uuid.UUID,
    payload: MilestoneCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("agreements")),
):
    agreement = await svc.get_agreement(db, agreement_id)
    if not agreement:
        raise HTTPException(status_code=404, detail="Agreement not found")
    milestone = await svc.create_milestone(db, agreement_id, payload, user.id)
    return ok(MilestoneOut.model_validate(milestone).model_dump())


@router.get("/milestones/{milestone_id}")
async def get_milestone(
    milestone_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("agreements")),
):
    milestone = await svc.get_milestone(db, milestone_id)
    if not milestone:
        raise HTTPException(status_code=404, detail="Milestone not found")
    return ok(MilestoneOut.model_validate(milestone).model_dump())


@router.patch("/milestones/{milestone_id}")
async def update_milestone(
    milestone_id: uuid.UUID,
    payload: MilestoneUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("agreements")),
):
    milestone = await svc.get_milestone(db, milestone_id)
    if not milestone:
        raise HTTPException(status_code=404, detail="Milestone not found")
    milestone = await svc.update_milestone(db, milestone, payload, user.id)
    return ok(MilestoneOut.model_validate(milestone).model_dump())


# ── Project-scoped milestone listing (Phase 4 will validate project existence) ─

@router.get("/projects/{project_id}/milestones")
async def list_project_milestones(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("agreements")),
):
    milestones = await svc.list_milestones_by_project(db, project_id)
    return ok([MilestoneOut.model_validate(m).model_dump() for m in milestones])
