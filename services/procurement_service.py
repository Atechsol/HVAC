import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models.procurement import QuantityTakeoff, ProcurementVendorQuote, PurchaseOrder, POStatus
from schemas.procurement import TakeoffCreate, VendorQuoteCreate, POCreate, POStatusUpdate
from core.audit import log_action
from core.gates import assert_po_gates, assert_vendor_quotes_min_three, GateViolation
from core.notifications import send_email
from models.audit import AuditAction


# ── Quantity Takeoffs ─────────────────────────────────────────────────────────

async def create_takeoff(
    db: AsyncSession, project_id: uuid.UUID, payload: TakeoffCreate, created_by: uuid.UUID
) -> QuantityTakeoff:
    takeoff = QuantityTakeoff(**payload.model_dump(), project_id=project_id, created_by=created_by)
    db.add(takeoff)
    await db.flush()
    await log_action(db, "quantity_takeoffs", takeoff.id, AuditAction.created, created_by,
                     new_value=payload.model_dump(mode="json"))
    await db.commit()
    await db.refresh(takeoff)
    return takeoff


async def list_takeoffs(db: AsyncSession, project_id: uuid.UUID) -> list[QuantityTakeoff]:
    result = await db.execute(
        select(QuantityTakeoff).where(QuantityTakeoff.project_id == project_id)
        .order_by(QuantityTakeoff.category)
    )
    return list(result.scalars().all())


async def get_takeoff(db: AsyncSession, takeoff_id: uuid.UUID) -> QuantityTakeoff | None:
    result = await db.execute(select(QuantityTakeoff).where(QuantityTakeoff.id == takeoff_id))
    return result.scalar_one_or_none()


# ── Vendor Quotes ─────────────────────────────────────────────────────────────

async def add_vendor_quote(
    db: AsyncSession, takeoff_id: uuid.UUID, payload: VendorQuoteCreate, created_by: uuid.UUID
) -> ProcurementVendorQuote:
    quote = ProcurementVendorQuote(
        **payload.model_dump(), takeoff_id=takeoff_id, created_by=created_by
    )
    db.add(quote)
    await db.flush()
    await log_action(db, "procurement_vendor_quotes", quote.id, AuditAction.created, created_by,
                     new_value={"vendor": payload.vendor_name})
    await db.commit()
    await db.refresh(quote)
    return quote


async def list_vendor_quotes(
    db: AsyncSession, takeoff_id: uuid.UUID
) -> list[ProcurementVendorQuote]:
    result = await db.execute(
        select(ProcurementVendorQuote).where(ProcurementVendorQuote.takeoff_id == takeoff_id)
    )
    return list(result.scalars().all())


async def select_vendor_quote(
    db: AsyncSession, quote: ProcurementVendorQuote, changed_by: uuid.UUID
) -> ProcurementVendorQuote:
    # Deselect all others for same takeoff
    all_q = await list_vendor_quotes(db, quote.takeoff_id)
    for q in all_q:
        q.is_selected = False
    quote.is_selected = True
    await log_action(db, "procurement_vendor_quotes", quote.id, AuditAction.updated, changed_by,
                     new_value={"is_selected": True})
    await db.commit()
    await db.refresh(quote)
    return quote


# ── Purchase Orders ───────────────────────────────────────────────────────────

async def _next_po_number(db: AsyncSession) -> str:
    result = await db.execute(select(func.count()).select_from(PurchaseOrder))
    count = result.scalar() or 0
    return f"PO-{count + 1:05d}"


async def create_po(
    db: AsyncSession,
    project_id: uuid.UUID,
    payload: POCreate,
    created_by: uuid.UUID,
) -> PurchaseOrder:
    # Hard gates — both must pass
    try:
        await assert_po_gates(db, project_id)
    except GateViolation as e:
        raise HTTPException(status_code=403, detail=str(e))

    po_number = await _next_po_number(db)
    po = PurchaseOrder(
        **payload.model_dump(),
        project_id=project_id,
        po_number=po_number,
        status=POStatus.raised,
        raised_at=datetime.now(timezone.utc),
        created_by=created_by,
    )
    db.add(po)
    await db.flush()
    await log_action(db, "purchase_orders", po.id, AuditAction.created, created_by,
                     new_value={"po_number": po_number, "vendor": payload.vendor_name})
    await db.commit()
    await db.refresh(po)
    send_email("pm@hvac.internal", "PO Raised", f"Purchase Order {po_number} raised")
    return po


async def list_pos(db: AsyncSession, project_id: uuid.UUID) -> list[PurchaseOrder]:
    result = await db.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.project_id == project_id,
            PurchaseOrder.deleted_at.is_(None),
        ).order_by(PurchaseOrder.raised_at.desc())
    )
    return list(result.scalars().all())


async def get_po(db: AsyncSession, po_id: uuid.UUID) -> PurchaseOrder | None:
    result = await db.execute(
        select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


async def update_po_status(
    db: AsyncSession, po: PurchaseOrder, payload: POStatusUpdate, changed_by: uuid.UUID
) -> PurchaseOrder:
    prev_status = po.status
    po.status = payload.status
    await log_action(db, "purchase_orders", po.id, AuditAction.status_changed, changed_by,
                     previous_value={"status": prev_status},
                     new_value={"status": payload.status})
    await db.commit()
    await db.refresh(po)
    return po


async def approve_po(
    db: AsyncSession, po: PurchaseOrder, approved_by: uuid.UUID
) -> PurchaseOrder:
    po.approved_by = approved_by
    await log_action(db, "purchase_orders", po.id, AuditAction.approved, approved_by,
                     new_value={"approved_by": str(approved_by)})
    await db.commit()
    await db.refresh(po)
    return po
