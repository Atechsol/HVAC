import uuid
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.agreement import ProjectAgreement, PaymentMilestone, Invoice, InvoiceType, InvoiceStatus
from schemas.agreement import AgreementCreate, AgreementUpdate, MilestoneCreate, MilestoneUpdate
from core.audit import log_action
from core.notifications import send_email
from models.audit import AuditAction
from services.invoice_service import _next_invoice_number


async def create_agreement(
    db: AsyncSession, payload: AgreementCreate, created_by: uuid.UUID
) -> ProjectAgreement:
    agreement = ProjectAgreement(
        **payload.model_dump(),
        created_by=created_by,
    )
    db.add(agreement)
    await db.flush()

    # Auto-generate proforma invoice when agreement is created
    invoice_number = await _next_invoice_number(db)
    proforma = Invoice(
        project_id=None,
        milestone_id=None,
        invoice_number=invoice_number,
        type=InvoiceType.proforma,
        amount=payload.total_value,
        amount_paid=Decimal("0"),
        status=InvoiceStatus.draft,
        created_by=created_by,
    )
    db.add(proforma)
    await db.flush()

    await log_action(db, "project_agreements", agreement.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await log_action(db, "invoices", proforma.id, AuditAction.created, created_by,
                     new_value={"invoice_number": invoice_number, "type": "proforma"})

    await db.commit()
    await db.refresh(agreement)

    send_email("finance@hvac.internal", "New Project Agreement",
               f"Agreement {agreement.id} created. Proforma invoice {invoice_number} generated.")
    return agreement


async def get_agreement(db: AsyncSession, agreement_id: uuid.UUID) -> ProjectAgreement | None:
    result = await db.execute(
        select(ProjectAgreement).where(ProjectAgreement.id == agreement_id)
    )
    return result.scalar_one_or_none()


async def update_agreement(
    db: AsyncSession, agreement: ProjectAgreement, payload: AgreementUpdate, changed_by: uuid.UUID
) -> ProjectAgreement:
    prev = {k: str(getattr(agreement, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(agreement, field, value)
    await log_action(db, "project_agreements", agreement.id, AuditAction.updated, changed_by,
                     previous_value=prev,
                     new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(agreement)
    return agreement


# ── Milestones ────────────────────────────────────────────────────────────────

async def create_milestone(
    db: AsyncSession, agreement_id: uuid.UUID, payload: MilestoneCreate, created_by: uuid.UUID
) -> PaymentMilestone:
    milestone = PaymentMilestone(
        agreement_id=agreement_id,
        **payload.model_dump(),
    )
    db.add(milestone)
    await db.flush()
    await log_action(db, "payment_milestones", milestone.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(milestone)
    return milestone


async def list_milestones(
    db: AsyncSession, agreement_id: uuid.UUID
) -> list[PaymentMilestone]:
    result = await db.execute(
        select(PaymentMilestone).where(PaymentMilestone.agreement_id == agreement_id)
        .order_by(PaymentMilestone.due_date.asc())
    )
    return list(result.scalars().all())


async def list_milestones_by_project(
    db: AsyncSession, project_id: uuid.UUID
) -> list[PaymentMilestone]:
    result = await db.execute(
        select(PaymentMilestone).where(PaymentMilestone.project_id == project_id)
        .order_by(PaymentMilestone.due_date.asc())
    )
    return list(result.scalars().all())


async def get_milestone(db: AsyncSession, milestone_id: uuid.UUID) -> PaymentMilestone | None:
    result = await db.execute(
        select(PaymentMilestone).where(PaymentMilestone.id == milestone_id)
    )
    return result.scalar_one_or_none()


async def update_milestone(
    db: AsyncSession, milestone: PaymentMilestone, payload: MilestoneUpdate, changed_by: uuid.UUID
) -> PaymentMilestone:
    prev = {k: str(getattr(milestone, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(milestone, field, value)
    await log_action(db, "payment_milestones", milestone.id, AuditAction.updated, changed_by,
                     previous_value=prev,
                     new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(milestone)
    return milestone
