import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.bod_boq import (
    BodCreate, BodUpdate, BodOut,
    BoqItemCreate, BoqItemOut,
    VendorQuoteCreate, VendorQuoteOut,
)
from schemas.common import ok
import services.bod_boq_service as svc
import services.lead_service as lead_svc

router = APIRouter(tags=["bod-boq"])


# ── BOD ──────────────────────────────────────────────────────────────────────

@router.get("/leads/{lead_id}/bod")
async def list_bods(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("bod_boq")),
):
    bods = await svc.list_bods(db, lead_id)
    return ok([BodOut.model_validate(b).model_dump() for b in bods])


@router.post("/leads/{lead_id}/bod", status_code=201)
async def create_bod(
    lead_id: uuid.UUID,
    payload: BodCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("bod_boq")),
):
    lead = await lead_svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    bod = await svc.create_bod(db, lead_id, payload, user.id)
    return ok(BodOut.model_validate(bod).model_dump())


@router.get("/bod/{bod_id}")
async def get_bod(
    bod_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("bod_boq")),
):
    bod = await svc.get_bod(db, bod_id)
    if not bod:
        raise HTTPException(status_code=404, detail="BOD not found")
    return ok(BodOut.model_validate(bod).model_dump())


@router.patch("/bod/{bod_id}")
async def update_bod(
    bod_id: uuid.UUID,
    payload: BodUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("bod_boq")),
):
    bod = await svc.get_bod(db, bod_id)
    if not bod:
        raise HTTPException(status_code=404, detail="BOD not found")
    bod = await svc.update_bod(db, bod, payload, user.id)
    return ok(BodOut.model_validate(bod).model_dump())


# ── BOQ Items ─────────────────────────────────────────────────────────────────

@router.get("/leads/{lead_id}/boq-items")
async def list_boq_items(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("bod_boq")),
):
    items = await svc.list_boq_items(db, lead_id)
    return ok([BoqItemOut.model_validate(i).model_dump() for i in items])


@router.post("/leads/{lead_id}/boq-items", status_code=201)
async def create_boq_item(
    lead_id: uuid.UUID,
    payload: BoqItemCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("bod_boq")),
):
    lead = await lead_svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    item = await svc.create_boq_item(db, lead_id, payload)
    return ok(BoqItemOut.model_validate(item).model_dump())


# ── Vendor Quotes ─────────────────────────────────────────────────────────────

@router.get("/boq-items/{boq_item_id}/vendor-quotes")
async def list_vendor_quotes(
    boq_item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("vendor_quotes")),
):
    quotes = await svc.list_vendor_quotes(db, boq_item_id)
    return ok([VendorQuoteOut.model_validate(q).model_dump() for q in quotes])


@router.post("/boq-items/{boq_item_id}/vendor-quotes", status_code=201)
async def create_vendor_quote(
    boq_item_id: uuid.UUID,
    payload: VendorQuoteCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("vendor_quotes")),
):
    quote = await svc.create_vendor_quote(db, boq_item_id, payload, user.id)
    return ok(VendorQuoteOut.model_validate(quote).model_dump())
