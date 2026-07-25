import uuid
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.site_execution import (
    ActivityCreate, ActivityUpdate, ActivityOut,
    ProgressLogCreate, ProgressLogOut,
    WeeklyReviewCreate, WeeklyReviewOut,
)
from schemas.common import ok
import services.site_execution_service as svc
import services.project_service as proj_svc

router = APIRouter(tags=["site_execution"])


@router.get("/projects/{project_id}/schedule")
async def list_schedule(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("projects")),
):
    activities = await svc.list_activities(db, project_id)
    return ok([ActivityOut.model_validate(a).model_dump() for a in activities])


@router.post("/projects/{project_id}/schedule", status_code=201)
async def create_activity(
    project_id: uuid.UUID,
    payload: ActivityCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    activity = await svc.create_activity(db, project_id, payload, user.id)
    return ok(ActivityOut.model_validate(activity).model_dump())


@router.patch("/schedule-activities/{activity_id}")
async def update_activity(
    activity_id: uuid.UUID,
    payload: ActivityUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    activity = await svc.get_activity(db, activity_id)
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found")
    activity = await svc.update_activity(db, activity, payload, user.id)
    return ok(ActivityOut.model_validate(activity).model_dump())


@router.post("/projects/{project_id}/daily-progress", status_code=201)
async def create_progress_log(
    project_id: uuid.UUID,
    payload: ProgressLogCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("daily_progress")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    log = await svc.create_progress_log(db, project_id, payload, user.id)
    return ok(ProgressLogOut.model_validate(log).model_dump())


@router.get("/projects/{project_id}/daily-progress")
async def list_progress_logs(
    project_id: uuid.UUID,
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("projects")),
):
    logs = await svc.list_progress_logs(db, project_id, from_date=from_date, to_date=to_date)
    return ok([ProgressLogOut.model_validate(l).model_dump() for l in logs])


@router.post("/projects/{project_id}/weekly-reviews", status_code=201)
async def create_weekly_review(
    project_id: uuid.UUID,
    payload: WeeklyReviewCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("projects")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    review = await svc.create_weekly_review(db, project_id, payload, user.id)
    return ok(WeeklyReviewOut.model_validate(review).model_dump())


@router.get("/projects/{project_id}/weekly-reviews")
async def list_weekly_reviews(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("projects")),
):
    reviews = await svc.list_weekly_reviews(db, project_id)
    return ok([WeeklyReviewOut.model_validate(r).model_dump() for r in reviews])
