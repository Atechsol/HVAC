import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.procurement import (
    TakeoffCreate, TakeoffOut,
    VendorQuoteCreate, VendorQuoteOut,
    POCreate, POStatusUpdate, POOut,
)
from schemas.common import ok
import services.procurement_service as svc
import services.project_service as proj_svc

router = APIRouter(tags=["procurement"])


# ── Quantity Takeoffs ─────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/quantity-takeoffs")
async def list_takeoffs(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("procurement")),
):
    takeoffs = await svc.list_takeoffs(db, project_id)
    return ok([TakeoffOut.model_validate(t).model_dump() for t in takeoffs])


@router.post("/projects/{project_id}/quantity-takeoffs", status_code=201)
async def create_takeoff(
    project_id: uuid.UUID,
    payload: TakeoffCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("procurement")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    takeoff = await svc.create_takeoff(db, project_id, payload, user.id)
    return ok(TakeoffOut.model_validate(takeoff).model_dump())


# ── Vendor Quotes ─────────────────────────────────────────────────────────────

@router.get("/takeoffs/{takeoff_id}/vendor-quotes")
async def list_vendor_quotes(
    takeoff_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("procurement")),
):
    quotes = await svc.list_vendor_quotes(db, takeoff_id)
    return ok([VendorQuoteOut.model_validate(q).model_dump() for q in quotes])


@router.post("/takeoffs/{takeoff_id}/vendor-quotes", status_code=201)
async def add_vendor_quote(
    takeoff_id: uuid.UUID,
    payload: VendorQuoteCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("procurement")),
):
    takeoff = await svc.get_takeoff(db, takeoff_id)
    if not takeoff:
        raise HTTPException(status_code=404, detail="Takeoff not found")
    quote = await svc.add_vendor_quote(db, takeoff_id, payload, user.id)
    return ok(VendorQuoteOut.model_validate(quote).model_dump())


@router.patch("/vendor-quotes/{quote_id}/select")
async def select_vendor_quote(
    quote_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("procurement")),
):
    from sqlalchemy import select as sa_select
    from models.procurement import ProcurementVendorQuote
    result = await db.execute(
        sa_select(ProcurementVendorQuote).where(ProcurementVendorQuote.id == quote_id)
    )
    quote = result.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=404, detail="Vendor quote not found")
    quote = await svc.select_vendor_quote(db, quote, user.id)
    return ok(VendorQuoteOut.model_validate(quote).model_dump())


# ── Purchase Orders ───────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/purchase-orders")
async def list_pos(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("purchase_orders")),
):
    pos = await svc.list_pos(db, project_id)
    return ok([POOut.model_validate(p).model_dump() for p in pos])


@router.post("/projects/{project_id}/purchase-orders", status_code=201)
async def create_po(
    project_id: uuid.UUID,
    payload: POCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("purchase_orders")),
):
    # Gate enforcement is inside create_po service (raises 403 on violation)
    po = await svc.create_po(db, project_id, payload, user.id)
    return ok(POOut.model_validate(po).model_dump())


@router.get("/purchase-orders/{po_id}")
async def get_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("purchase_orders")),
):
    po = await svc.get_po(db, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return ok(POOut.model_validate(po).model_dump())


@router.patch("/purchase-orders/{po_id}/status")
async def update_po_status(
    po_id: uuid.UUID,
    payload: POStatusUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("purchase_orders")),
):
    po = await svc.get_po(db, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    po = await svc.update_po_status(db, po, payload, user.id)
    return ok(POOut.model_validate(po).model_dump())


@router.post("/purchase-orders/{po_id}/approve")
async def approve_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("purchase_orders")),
):
    po = await svc.get_po(db, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    po = await svc.approve_po(db, po, user.id)
    return ok(POOut.model_validate(po).model_dump())
