import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models.quotation import Quotation, QuotationStatus
from schemas.quotation import QuotationCreate, QuotationUpdate
from core.audit import log_action
from core.notifications import send_email
from models.audit import AuditAction


async def create_quotation(
    db: AsyncSession, lead_id: uuid.UUID, payload: QuotationCreate, created_by: uuid.UUID
) -> Quotation:
    result = await db.execute(
        select(func.max(Quotation.version)).where(Quotation.lead_id == lead_id)
    )
    max_ver = result.scalar() or 0
    quotation = Quotation(
        **payload.model_dump(),
        lead_id=lead_id,
        created_by=created_by,
        version=max_ver + 1,
    )
    db.add(quotation)
    await db.flush()
    await log_action(db, "quotations", quotation.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(quotation)
    return quotation


async def list_quotations(db: AsyncSession, lead_id: uuid.UUID) -> list[Quotation]:
    result = await db.execute(
        select(Quotation).where(Quotation.lead_id == lead_id)
        .order_by(Quotation.version.desc())
    )
    return list(result.scalars().all())


async def get_quotation(db: AsyncSession, quotation_id: uuid.UUID) -> Quotation | None:
    result = await db.execute(select(Quotation).where(Quotation.id == quotation_id))
    return result.scalar_one_or_none()


async def update_quotation(
    db: AsyncSession, quotation: Quotation, payload: QuotationUpdate, changed_by: uuid.UUID
) -> Quotation:
    if quotation.status != QuotationStatus.draft:
        raise HTTPException(
            status_code=422,
            detail="Submitted quotations are immutable — create a new version instead"
        )
    prev = {k: getattr(quotation, k) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(quotation, field, value)
    await log_action(db, "quotations", quotation.id, AuditAction.updated, changed_by,
                     previous_value=prev, new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(quotation)
    return quotation


async def submit_quotation(
    db: AsyncSession, quotation: Quotation, changed_by: uuid.UUID
) -> Quotation:
    if quotation.status != QuotationStatus.draft:
        raise HTTPException(status_code=422, detail=f"Cannot submit a quotation with status '{quotation.status}'")
    quotation.status = QuotationStatus.submitted
    quotation.submitted_at = datetime.now(timezone.utc)
    await log_action(db, "quotations", quotation.id, AuditAction.status_changed, changed_by,
                     previous_value={"status": QuotationStatus.draft},
                     new_value={"status": QuotationStatus.submitted})
    await db.commit()
    await db.refresh(quotation)
    # Notification stub — Celery job will handle follow-up reminder scheduling (Phase 10)
    send_email("sales@hvac.internal", "Quotation Submitted",
               f"Quotation {quotation.id} v{quotation.version} submitted for lead {quotation.lead_id}")
    return quotation


async def accept_quotation(
    db: AsyncSession, quotation: Quotation, changed_by: uuid.UUID
) -> Quotation:
    if quotation.status not in (QuotationStatus.submitted, QuotationStatus.under_negotiation):
        raise HTTPException(status_code=422, detail="Only submitted or under-negotiation quotations can be accepted")
    quotation.status = QuotationStatus.accepted
    await log_action(db, "quotations", quotation.id, AuditAction.status_changed, changed_by,
                     previous_value={"status": quotation.status},
                     new_value={"status": QuotationStatus.accepted})
    await db.commit()
    await db.refresh(quotation)
    # Project agreement creation triggered in Phase 3
    return quotation


async def reject_quotation(
    db: AsyncSession, quotation: Quotation, rejection_reason: str, changed_by: uuid.UUID
) -> Quotation:
    if not rejection_reason.strip():
        raise HTTPException(status_code=422, detail="rejection_reason required")
    quotation.status = QuotationStatus.rejected
    quotation.rejection_reason = rejection_reason
    await log_action(db, "quotations", quotation.id, AuditAction.rejected, changed_by,
                     new_value={"rejection_reason": rejection_reason})
    await db.commit()
    await db.refresh(quotation)
    return quotation
