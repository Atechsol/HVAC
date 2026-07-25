import uuid
from datetime import datetime, timezone, date, timedelta
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from models.site_execution import ProjectScheduleActivity, DailyProgressLog, WeeklyReview, ActivityStatus
from schemas.site_execution import ActivityCreate, ActivityUpdate, ProgressLogCreate, WeeklyReviewCreate
from core.audit import log_action
from core.notifications import send_email
from models.audit import AuditAction
from core.config import settings


def check_deviation(planned_pct: float, actual_pct: float, threshold: float) -> bool:
    """Returns True if activity is more than threshold% behind plan."""
    return (planned_pct - actual_pct) > threshold


# ── Schedule Activities ───────────────────────────────────────────────────────

async def create_activity(
    db: AsyncSession, project_id: uuid.UUID, payload: ActivityCreate, created_by: uuid.UUID
) -> ProjectScheduleActivity:
    activity = ProjectScheduleActivity(**payload.model_dump(), project_id=project_id)
    db.add(activity)
    await db.flush()
    await log_action(db, "project_schedule_activities", activity.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(activity)
    return activity


async def list_activities(db: AsyncSession, project_id: uuid.UUID) -> list[ProjectScheduleActivity]:
    result = await db.execute(
        select(ProjectScheduleActivity).where(ProjectScheduleActivity.project_id == project_id)
        .order_by(ProjectScheduleActivity.planned_start)
    )
    return list(result.scalars().all())


async def get_activity(db: AsyncSession, activity_id: uuid.UUID) -> ProjectScheduleActivity | None:
    result = await db.execute(
        select(ProjectScheduleActivity).where(ProjectScheduleActivity.id == activity_id)
    )
    return result.scalar_one_or_none()


async def update_activity(
    db: AsyncSession, activity: ProjectScheduleActivity, payload: ActivityUpdate, changed_by: uuid.UUID
) -> ProjectScheduleActivity:
    prev = {k: str(getattr(activity, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(activity, field, value)
    await log_action(db, "project_schedule_activities", activity.id, AuditAction.updated, changed_by,
                     previous_value=prev, new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(activity)
    # Check deviation after every update
    if activity.completion_pct is not None:
        _check_and_alert_deviation(activity)
    return activity


def _check_and_alert_deviation(activity: ProjectScheduleActivity) -> None:
    """Compute planned completion pct from dates and alert if behind."""
    today = date.today()
    if not (activity.planned_start and activity.planned_end):
        return
    total_days = (activity.planned_end - activity.planned_start).days
    if total_days <= 0:
        return
    elapsed = (today - activity.planned_start).days
    planned_pct = min(100.0, (elapsed / total_days) * 100)
    actual_pct = float(activity.completion_pct or 0)
    threshold = float(settings.SCHEDULE_DEVIATION_THRESHOLD_PCT)
    if check_deviation(planned_pct, actual_pct, threshold):
        send_email(
            "pm@hvac.internal",
            f"Schedule Deviation Alert — {activity.name}",
            f"Activity '{activity.name}' is {planned_pct - actual_pct:.1f}% behind plan.",
        )


# ── Daily Progress Logs ───────────────────────────────────────────────────────

async def create_progress_log(
    db: AsyncSession, project_id: uuid.UUID, payload: ProgressLogCreate, logged_by: uuid.UUID
) -> DailyProgressLog:
    log = DailyProgressLog(
        project_id=project_id,
        activity_id=payload.activity_id,
        log_date=payload.log_date,
        logged_by=logged_by,
        progress_pct=payload.progress_pct,
        work_done=payload.work_done,
        issues=payload.issues,
        photos=payload.photos,
    )
    db.add(log)
    await db.flush()
    await log_action(db, "daily_progress_logs", log.id, AuditAction.created, logged_by)
    await db.commit()
    await db.refresh(log)
    return log


async def list_progress_logs(
    db: AsyncSession,
    project_id: uuid.UUID,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[DailyProgressLog]:
    q = select(DailyProgressLog).where(DailyProgressLog.project_id == project_id)
    if from_date:
        q = q.where(DailyProgressLog.log_date >= from_date)
    if to_date:
        q = q.where(DailyProgressLog.log_date <= to_date)
    result = await db.execute(q.order_by(DailyProgressLog.log_date.desc()))
    return list(result.scalars().all())


# ── Weekly Reviews ────────────────────────────────────────────────────────────

async def generate_weekly_summary(db: AsyncSession, project_id: uuid.UUID) -> dict:
    """Build summary dict from last 7 days of progress logs."""
    today = date.today()
    week_start = today - timedelta(days=7)
    logs = await list_progress_logs(db, project_id, from_date=week_start, to_date=today)
    activities = await list_activities(db, project_id)
    return {
        "date_range": {"from": str(week_start), "to": str(today)},
        "activities": [
            {
                "id": str(a.id),
                "name": a.name,
                "completion_pct": float(a.completion_pct or 0),
                "status": a.status,
            }
            for a in activities
        ],
        "log_count": len(logs),
        "issues": [l.issues for l in logs if l.issues],
    }


async def create_weekly_review(
    db: AsyncSession, project_id: uuid.UUID, payload: WeeklyReviewCreate, scheduled_by: uuid.UUID
) -> WeeklyReview:
    summary = await generate_weekly_summary(db, project_id)
    review = WeeklyReview(
        project_id=project_id,
        review_date=payload.review_date,
        scheduled_by=scheduled_by,
        attendees=payload.attendees,
        summary=payload.summary,
        planned_vs_actual=summary,
        action_items=payload.action_items,
    )
    db.add(review)
    await db.flush()
    await log_action(db, "weekly_reviews", review.id, AuditAction.created, scheduled_by)
    await db.commit()
    await db.refresh(review)
    return review


async def list_weekly_reviews(db: AsyncSession, project_id: uuid.UUID) -> list[WeeklyReview]:
    result = await db.execute(
        select(WeeklyReview).where(WeeklyReview.project_id == project_id)
        .order_by(WeeklyReview.review_date.desc())
    )
    return list(result.scalars().all())
