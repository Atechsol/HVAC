import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.inventory import (
    MRCreate, MROut,
    DeliveryCreate, DeliveryOut,
    MIRCreate, MIRAcknowledge, MIROut,
    InventoryOut,
    BalanceReturnCreate, BalanceReturnOut,
)
from schemas.common import ok
import services.inventory_service as svc
import services.project_service as proj_svc

router = APIRouter(tags=["inventory"])


# ── Material Requisitions ─────────────────────────────────────────────────────

@router.get("/projects/{project_id}/material-requisitions")
async def list_mrs(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("material_receipts")),
):
    mrs = await svc.list_mrs(db, project_id)
    return ok([MROut.model_validate(m).model_dump() for m in mrs])


@router.post("/projects/{project_id}/material-requisitions", status_code=201)
async def create_mr(
    project_id: uuid.UUID,
    payload: MRCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("material_receipts")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    mr = await svc.create_mr(db, project_id, payload, user.id)
    return ok(MROut.model_validate(mr).model_dump())


# ── Material Deliveries ───────────────────────────────────────────────────────

@router.get("/projects/{project_id}/deliveries")
async def list_deliveries(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("material_receipts")),
):
    deliveries = await svc.list_deliveries(db, project_id)
    return ok([DeliveryOut.model_validate(d).model_dump() for d in deliveries])


@router.post("/projects/{project_id}/deliveries", status_code=201)
async def create_delivery(
    project_id: uuid.UUID,
    payload: DeliveryCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("material_receipts")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    delivery = await svc.create_delivery(db, project_id, payload, user.id)
    return ok(DeliveryOut.model_validate(delivery).model_dump())


# ── MIR Reports ───────────────────────────────────────────────────────────────

@router.post("/deliveries/{delivery_id}/mir", status_code=201)
async def create_mir(
    delivery_id: uuid.UUID,
    payload: MIRCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("material_receipts")),
):
    delivery = await svc.get_delivery(db, delivery_id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    mir = await svc.create_mir(db, delivery, payload, user.id)
    return ok(MIROut.model_validate(mir).model_dump())


@router.patch("/mir/{mir_id}/acknowledge")
async def acknowledge_mir(
    mir_id: uuid.UUID,
    payload: MIRAcknowledge,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("material_receipts")),
):
    mir = await svc.get_mir(db, mir_id)
    if not mir:
        raise HTTPException(status_code=404, detail="MIR not found")
    mir = await svc.acknowledge_mir(db, mir, payload, user.id)
    return ok(MIROut.model_validate(mir).model_dump())


# ── Inventory + Balance Returns ───────────────────────────────────────────────

@router.get("/projects/{project_id}/inventory")
async def get_inventory(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("inventory")),
):
    items = await svc.get_inventory(db, project_id)
    return ok([InventoryOut.model_validate(i).model_dump() for i in items])


@router.post("/projects/{project_id}/balance-returns", status_code=201)
async def create_balance_return(
    project_id: uuid.UUID,
    payload: BalanceReturnCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("material_receipts")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    br = await svc.create_balance_return(db, project_id, payload, user.id)
    return ok(BalanceReturnOut.model_validate(br).model_dump())
