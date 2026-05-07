import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models.bod_boq import BodDocument, BodStatus, BoqItem, VendorQuote
from schemas.bod_boq import BodCreate, BodUpdate, BoqItemCreate, VendorQuoteCreate
from core.audit import log_action
from models.audit import AuditAction


# ── BOD ──────────────────────────────────────────────────────────────────────

async def create_bod(
    db: AsyncSession, lead_id: uuid.UUID, payload: BodCreate, created_by: uuid.UUID
) -> BodDocument:
    result = await db.execute(
        select(func.max(BodDocument.version)).where(BodDocument.lead_id == lead_id)
    )
    max_ver = result.scalar() or 0
    bod = BodDocument(**payload.model_dump(), lead_id=lead_id, created_by=created_by,
                      version=max_ver + 1)
    db.add(bod)
    await db.flush()
    await log_action(db, "bod_documents", bod.id, AuditAction.created, created_by,
                     new_value=payload.model_dump())
    await db.commit()
    await db.refresh(bod)
    return bod


async def list_bods(db: AsyncSession, lead_id: uuid.UUID) -> list[BodDocument]:
    result = await db.execute(
        select(BodDocument).where(BodDocument.lead_id == lead_id)
        .order_by(BodDocument.version.desc())
    )
    return list(result.scalars().all())


async def get_bod(db: AsyncSession, bod_id: uuid.UUID) -> BodDocument | None:
    result = await db.execute(select(BodDocument).where(BodDocument.id == bod_id))
    return result.scalar_one_or_none()


async def update_bod(
    db: AsyncSession, bod: BodDocument, payload: BodUpdate, changed_by: uuid.UUID
) -> BodDocument:
    prev = {k: getattr(bod, k) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(bod, field, value)
    if payload.status == BodStatus.finalised and not bod.finalised_at:
        bod.finalised_at = datetime.now(timezone.utc)
    await log_action(db, "bod_documents", bod.id, AuditAction.updated, changed_by,
                     previous_value=prev, new_value=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(bod)
    return bod


# ── BOQ Items ─────────────────────────────────────────────────────────────────

async def create_boq_item(
    db: AsyncSession, lead_id: uuid.UUID, payload: BoqItemCreate
) -> BoqItem:
    item = BoqItem(**payload.model_dump(), lead_id=lead_id)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def list_boq_items(db: AsyncSession, lead_id: uuid.UUID) -> list[BoqItem]:
    result = await db.execute(
        select(BoqItem).where(BoqItem.lead_id == lead_id).order_by(BoqItem.created_at)
    )
    return list(result.scalars().all())


# ── Vendor Quotes ─────────────────────────────────────────────────────────────

async def create_vendor_quote(
    db: AsyncSession, boq_item_id: uuid.UUID, payload: VendorQuoteCreate, created_by: uuid.UUID
) -> VendorQuote:
    quote = VendorQuote(**payload.model_dump(), boq_item_id=boq_item_id, created_by=created_by)
    db.add(quote)
    await db.commit()
    await db.refresh(quote)
    return quote


async def list_vendor_quotes(db: AsyncSession, boq_item_id: uuid.UUID) -> list[VendorQuote]:
    result = await db.execute(
        select(VendorQuote).where(VendorQuote.boq_item_id == boq_item_id)
        .order_by(VendorQuote.unit_price)
    )
    return list(result.scalars().all())
