import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.lead import Lead, LeadStatus
from models.quotation import Quotation, QuotationStatus
from schemas.lead import LeadCreate, LeadUpdate
from core.audit import log_action
from models.audit import AuditAction


async def create_lead(db: AsyncSession, payload: LeadCreate, created_by: uuid.UUID) -> Lead:
    lead = Lead(**payload.model_dump(), created_by=created_by)
    db.add(lead)
    await db.flush()
    await log_action(db, "leads", lead.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(lead)
    return lead


async def list_leads(
    db: AsyncSession,
    status: LeadStatus | None = None,
    assigned_to: uuid.UUID | None = None,
    after_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[Lead]:
    q = select(Lead).where(Lead.deleted_at.is_(None))
    if status:
        q = q.where(Lead.status == status)
    if assigned_to:
        q = q.where(Lead.assigned_to == assigned_to)
    if after_id:
        q = q.where(Lead.id > after_id)
    q = q.order_by(Lead.created_at.desc()).limit(limit)
    result = await db.execute(q)
    return list(result.scalars().all())


async def get_lead(db: AsyncSession, lead_id: uuid.UUID) -> Lead | None:
    result = await db.execute(
        select(Lead).where(Lead.id == lead_id, Lead.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


async def update_lead(
    db: AsyncSession, lead: Lead, payload: LeadUpdate, changed_by: uuid.UUID
) -> Lead:
    prev = {k: str(getattr(lead, k)) if getattr(lead, k) is not None else None
            for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(lead, field, value)
    await log_action(db, "leads", lead.id, AuditAction.updated, changed_by,
                     previous_value=prev, new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(lead)
    return lead


async def update_lead_status(
    db: AsyncSession,
    lead: Lead,
    new_status: LeadStatus,
    changed_by: uuid.UUID,
    lost_reason: str | None = None,
) -> Lead:
    if new_status == LeadStatus.lost:
        if not lost_reason or not lost_reason.strip():
            raise HTTPException(status_code=422, detail="lost_reason required when marking lead as lost")
        lead.lost_reason = lost_reason
        lead.lost_at = datetime.now(timezone.utc)

    if new_status == LeadStatus.won:
        result = await db.execute(
            select(Quotation).where(
                Quotation.lead_id == lead.id,
                Quotation.status == QuotationStatus.accepted,
            )
        )
        accepted = result.scalar_one_or_none()
        if not accepted:
            raise HTTPException(status_code=422, detail="Lead cannot be won without an accepted quotation")
        lead.converted_at = datetime.now(timezone.utc)

    prev_status = lead.status
    lead.status = new_status
    await log_action(db, "leads", lead.id, AuditAction.status_changed, changed_by,
                     previous_value={"status": prev_status},
                     new_value={"status": new_status})
    await db.commit()
    await db.refresh(lead)
    return lead


async def soft_delete_lead(db: AsyncSession, lead: Lead, deleted_by: uuid.UUID) -> None:
    lead.deleted_at = datetime.now(timezone.utc)
    await log_action(db, "leads", lead.id, AuditAction.deleted, deleted_by)
    await db.commit()
