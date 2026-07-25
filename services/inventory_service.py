import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.inventory import (
    MaterialRequisition, MaterialDelivery, MIRReport, ProjectInventory,
    BalanceReturn, MRStatus, MIRStatus,
)
from schemas.inventory import (
    MRCreate, DeliveryCreate, MIRCreate, MIRAcknowledge, BalanceReturnCreate,
)
from core.audit import log_action
from models.audit import AuditAction


# ── Material Requisitions ─────────────────────────────────────────────────────

async def create_mr(
    db: AsyncSession, project_id: uuid.UUID, payload: MRCreate, requested_by: uuid.UUID
) -> MaterialRequisition:
    mr = MaterialRequisition(
        project_id=project_id,
        po_id=payload.po_id,
        requested_by=requested_by,
        items=payload.items,
        status=MRStatus.draft,
    )
    db.add(mr)
    await db.flush()
    await log_action(db, "material_requisitions", mr.id, AuditAction.created, requested_by)
    await db.commit()
    await db.refresh(mr)
    return mr


async def list_mrs(db: AsyncSession, project_id: uuid.UUID) -> list[MaterialRequisition]:
    result = await db.execute(
        select(MaterialRequisition).where(MaterialRequisition.project_id == project_id)
        .order_by(MaterialRequisition.created_at.desc())
    )
    return list(result.scalars().all())


async def get_mr(db: AsyncSession, mr_id: uuid.UUID) -> MaterialRequisition | None:
    result = await db.execute(select(MaterialRequisition).where(MaterialRequisition.id == mr_id))
    return result.scalar_one_or_none()


# ── Material Deliveries ───────────────────────────────────────────────────────

async def create_delivery(
    db: AsyncSession, project_id: uuid.UUID, payload: DeliveryCreate, signed_by: uuid.UUID
) -> MaterialDelivery:
    delivery = MaterialDelivery(
        project_id=project_id,
        po_id=payload.po_id,
        mr_id=payload.mr_id,
        delivery_note_number=payload.delivery_note_number,
        delivery_note_s3_key=payload.delivery_note_s3_key,
        items=payload.items,
        signed_by=signed_by,
        signed_at=datetime.now(timezone.utc),
    )
    db.add(delivery)
    await db.flush()
    await log_action(db, "material_deliveries", delivery.id, AuditAction.created, signed_by)
    await db.commit()
    await db.refresh(delivery)
    return delivery


async def list_deliveries(db: AsyncSession, project_id: uuid.UUID) -> list[MaterialDelivery]:
    result = await db.execute(
        select(MaterialDelivery).where(MaterialDelivery.project_id == project_id)
        .order_by(MaterialDelivery.created_at.desc())
    )
    return list(result.scalars().all())


async def get_delivery(db: AsyncSession, delivery_id: uuid.UUID) -> MaterialDelivery | None:
    result = await db.execute(
        select(MaterialDelivery).where(MaterialDelivery.id == delivery_id)
    )
    return result.scalar_one_or_none()


# ── MIR Reports ───────────────────────────────────────────────────────────────

async def create_mir(
    db: AsyncSession,
    delivery: MaterialDelivery,
    payload: MIRCreate,
    inspected_by: uuid.UUID,
) -> MIRReport:
    existing = await db.execute(
        select(MIRReport).where(MIRReport.delivery_id == delivery.id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=422, detail="MIR already exists for this delivery")
    mir = MIRReport(
        project_id=delivery.project_id,
        delivery_id=delivery.id,
        inspected_by=inspected_by,
        items=payload.items,
        status=MIRStatus.pending_acknowledgement,
    )
    db.add(mir)
    await db.flush()
    await log_action(db, "mir_reports", mir.id, AuditAction.created, inspected_by)
    await db.commit()
    await db.refresh(mir)
    return mir


async def get_mir(db: AsyncSession, mir_id: uuid.UUID) -> MIRReport | None:
    result = await db.execute(select(MIRReport).where(MIRReport.id == mir_id))
    return result.scalar_one_or_none()


async def acknowledge_mir(
    db: AsyncSession, mir: MIRReport, payload: MIRAcknowledge, changed_by: uuid.UUID
) -> MIRReport:
    mir.status = MIRStatus.acknowledged
    mir.client_acknowledged_by = payload.client_acknowledged_by
    mir.client_acknowledged_at = datetime.now(timezone.utc)
    await log_action(db, "mir_reports", mir.id, AuditAction.status_changed, changed_by,
                     new_value={"status": "acknowledged", "by": payload.client_acknowledged_by})
    await db.commit()
    await db.refresh(mir)
    return mir


# ── Project Inventory ─────────────────────────────────────────────────────────

async def get_inventory(db: AsyncSession, project_id: uuid.UUID) -> list[ProjectInventory]:
    result = await db.execute(
        select(ProjectInventory).where(ProjectInventory.project_id == project_id)
    )
    return list(result.scalars().all())


# ── Balance Returns ───────────────────────────────────────────────────────────

async def create_balance_return(
    db: AsyncSession, project_id: uuid.UUID, payload: BalanceReturnCreate, returned_by: uuid.UUID
) -> BalanceReturn:
    br = BalanceReturn(
        project_id=project_id,
        items=payload.items,
        notes=payload.notes,
        returned_by=returned_by,
        returned_at=datetime.now(timezone.utc),
    )
    db.add(br)
    await db.flush()
    await log_action(db, "balance_returns", br.id, AuditAction.created, returned_by)
    await db.commit()
    await db.refresh(br)
    return br
