import uuid
from datetime import datetime, timezone, date
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.service import (
    ServiceCall, ServiceReport, AMCContract, ServiceFeedback,
    ServiceCallStatus, ServiceReportStatus, AMCStatus,
)
from models.user import User, UserRole
from schemas.service import (
    ServiceCallCreate, ServiceCallUpdate, ServiceCallAssign,
    ServiceReportCreate, ServiceReportAcknowledge,
    AMCCreate, AMCUpdate, FeedbackCreate,
)
from core.audit import log_action
from core.notifications import send_email, send_whatsapp
from models.audit import AuditAction
from core.config import settings


# ── Service Calls ─────────────────────────────────────────────────────────────

async def create_service_call(
    db: AsyncSession, payload: ServiceCallCreate, created_by: uuid.UUID
) -> ServiceCall:
    call = ServiceCall(**payload.model_dump(), created_by=created_by)
    db.add(call)
    await db.flush()
    await log_action(db, "service_calls", call.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(call)
    return call


async def list_service_calls(
    db: AsyncSession,
    customer_id: uuid.UUID | None = None,
    status: ServiceCallStatus | None = None,
) -> list[ServiceCall]:
    q = select(ServiceCall).where(ServiceCall.deleted_at.is_(None))
    if customer_id:
        q = q.where(ServiceCall.customer_id == customer_id)
    if status:
        q = q.where(ServiceCall.status == status)
    result = await db.execute(q.order_by(ServiceCall.created_at.desc()))
    return list(result.scalars().all())


async def get_service_call(db: AsyncSession, call_id: uuid.UUID) -> ServiceCall | None:
    result = await db.execute(
        select(ServiceCall).where(ServiceCall.id == call_id, ServiceCall.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


async def update_service_call(
    db: AsyncSession, call: ServiceCall, payload: ServiceCallUpdate, changed_by: uuid.UUID
) -> ServiceCall:
    prev = {k: str(getattr(call, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(call, field, value)
    await log_action(db, "service_calls", call.id, AuditAction.updated, changed_by,
                     previous_value=prev, new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(call)
    return call


async def assign_engineer(
    db: AsyncSession, call: ServiceCall, payload: ServiceCallAssign, changed_by: uuid.UUID
) -> ServiceCall:
    # Gate: assigned engineer must have role = service_engineer
    result = await db.execute(select(User).where(User.id == payload.engineer_id))
    engineer = result.scalar_one_or_none()
    if not engineer or engineer.role != UserRole.service_engineer:
        raise HTTPException(
            status_code=422,
            detail="Assigned user must have role service_engineer"
        )
    call.assigned_to = payload.engineer_id
    await log_action(db, "service_calls", call.id, AuditAction.updated, changed_by,
                     new_value={"assigned_to": str(payload.engineer_id)})
    await db.commit()
    await db.refresh(call)
    send_whatsapp(str(payload.engineer_id), f"Service call {call.id} assigned to you")
    return call


async def confirm_schedule(
    db: AsyncSession, call: ServiceCall, changed_by: uuid.UUID
) -> ServiceCall:
    call.status = ServiceCallStatus.scheduled
    call.schedule_confirmed_at = datetime.now(timezone.utc)
    await log_action(db, "service_calls", call.id, AuditAction.status_changed, changed_by,
                     new_value={"status": "scheduled"})
    await db.commit()
    await db.refresh(call)
    send_whatsapp(str(call.customer_id), f"Service visit confirmed for {call.scheduled_at}")
    return call


# ── Service Reports ───────────────────────────────────────────────────────────

async def create_service_report(
    db: AsyncSession, call: ServiceCall, payload: ServiceReportCreate, engineer_id: uuid.UUID
) -> ServiceReport:
    report = ServiceReport(
        service_call_id=call.id,
        engineer_id=engineer_id,
        work_done=payload.work_done,
        parts_used=payload.parts_used,
        recommendations=payload.recommendations,
        status=ServiceReportStatus.draft,
    )
    db.add(report)
    await db.flush()
    await log_action(db, "service_reports", report.id, AuditAction.created, engineer_id)
    await db.commit()
    await db.refresh(report)
    return report


async def get_service_report(db: AsyncSession, call_id: uuid.UUID) -> ServiceReport | None:
    result = await db.execute(
        select(ServiceReport).where(ServiceReport.service_call_id == call_id)
    )
    return result.scalar_one_or_none()


async def acknowledge_service_report(
    db: AsyncSession, report: ServiceReport, payload: ServiceReportAcknowledge, changed_by: uuid.UUID
) -> ServiceReport:
    if payload.client_signature:
        report.client_signature = payload.client_signature
    report.client_acknowledged_at = datetime.now(timezone.utc)
    report.status = ServiceReportStatus.acknowledged
    await log_action(db, "service_reports", report.id, AuditAction.status_changed, changed_by,
                     new_value={"status": "acknowledged"})
    await db.commit()
    await db.refresh(report)
    return report


# ── AMC Contracts ─────────────────────────────────────────────────────────────

async def create_amc(
    db: AsyncSession, payload: AMCCreate, created_by: uuid.UUID
) -> AMCContract:
    amc = AMCContract(**payload.model_dump(), created_by=created_by)
    db.add(amc)
    await db.flush()
    await log_action(db, "amc_contracts", amc.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(amc)
    return amc


async def get_amc(db: AsyncSession, amc_id: uuid.UUID) -> AMCContract | None:
    result = await db.execute(select(AMCContract).where(AMCContract.id == amc_id))
    return result.scalar_one_or_none()


async def list_customer_amcs(db: AsyncSession, customer_id: uuid.UUID) -> list[AMCContract]:
    result = await db.execute(
        select(AMCContract).where(AMCContract.customer_id == customer_id)
        .order_by(AMCContract.end_date.desc())
    )
    return list(result.scalars().all())


async def update_amc(
    db: AsyncSession, amc: AMCContract, payload: AMCUpdate, changed_by: uuid.UUID
) -> AMCContract:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(amc, field, value)
    await log_action(db, "amc_contracts", amc.id, AuditAction.updated, changed_by,
                     new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(amc)
    return amc


async def check_amc_expiry(db: AsyncSession) -> list[AMCContract]:
    """Nightly job: flip active AMCs past end_date to expired."""
    today = date.today()
    result = await db.execute(
        select(AMCContract).where(
            AMCContract.status == AMCStatus.active,
            AMCContract.end_date < today,
        )
    )
    expired = list(result.scalars().all())
    for amc in expired:
        amc.status = AMCStatus.expired
        send_email("service@hvac.internal", "AMC Expired",
                   f"AMC {amc.id} for customer {amc.customer_id} has expired")
    if expired:
        await db.commit()
    return expired


# ── Service Feedback ──────────────────────────────────────────────────────────

async def create_feedback(
    db: AsyncSession, call: ServiceCall, payload: FeedbackCreate, logged_by: uuid.UUID
) -> ServiceFeedback:
    feedback = ServiceFeedback(
        service_call_id=call.id,
        rating=payload.rating,
        comments=payload.comments,
        logged_by=logged_by,
        logged_at=datetime.now(timezone.utc),
    )
    db.add(feedback)
    await db.flush()
    await log_action(db, "service_feedback", feedback.id, AuditAction.created, logged_by,
                     new_value={"rating": payload.rating})
    await db.commit()
    await db.refresh(feedback)
    return feedback
