import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write, require_roles
from models.user import User, UserRole
from models.lead import LeadStatus
from schemas.lead import LeadCreate, LeadUpdate, LeadStatusUpdate, LeadOut
from schemas.common import ok
import services.lead_service as svc

router = APIRouter(prefix="/leads", tags=["leads"])


@router.get("")
async def list_leads(
    status: LeadStatus | None = Query(None),
    assigned_to: uuid.UUID | None = Query(None),
    after_id: uuid.UUID | None = Query(None),
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("leads")),
):
    leads = await svc.list_leads(db, status=status, assigned_to=assigned_to,
                                  after_id=after_id, limit=limit)
    return ok([LeadOut.model_validate(l).model_dump() for l in leads])


@router.post("", status_code=201)
async def create_lead(
    payload: LeadCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("leads")),
):
    lead = await svc.create_lead(db, payload, user.id)
    return ok(LeadOut.model_validate(lead).model_dump())


@router.get("/{lead_id}")
async def get_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("leads")),
):
    lead = await svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return ok(LeadOut.model_validate(lead).model_dump())


@router.patch("/{lead_id}")
async def update_lead(
    lead_id: uuid.UUID,
    payload: LeadUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("leads")),
):
    lead = await svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    lead = await svc.update_lead(db, lead, payload, user.id)
    return ok(LeadOut.model_validate(lead).model_dump())


@router.patch("/{lead_id}/status")
async def update_lead_status(
    lead_id: uuid.UUID,
    payload: LeadStatusUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("leads")),
):
    lead = await svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    lead = await svc.update_lead_status(db, lead, payload.status, user.id, payload.lost_reason)
    return ok(LeadOut.model_validate(lead).model_dump())


@router.delete("/{lead_id}", status_code=204)
async def delete_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.system_admin)),
):
    lead = await svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    await svc.soft_delete_lead(db, lead, user.id)
