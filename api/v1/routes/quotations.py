import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.quotation import QuotationCreate, QuotationUpdate, QuotationReject, QuotationOut
from schemas.common import ok
import services.quotation_service as svc
import services.lead_service as lead_svc

router = APIRouter(tags=["quotations"])


@router.get("/leads/{lead_id}/quotations")
async def list_quotations(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("quotations")),
):
    quotations = await svc.list_quotations(db, lead_id)
    return ok([QuotationOut.model_validate(q).model_dump() for q in quotations])


@router.post("/leads/{lead_id}/quotations", status_code=201)
async def create_quotation(
    lead_id: uuid.UUID,
    payload: QuotationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("quotations")),
):
    lead = await lead_svc.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    quotation = await svc.create_quotation(db, lead_id, payload, user.id)
    return ok(QuotationOut.model_validate(quotation).model_dump())


@router.get("/quotations/{quotation_id}")
async def get_quotation(
    quotation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("quotations")),
):
    quotation = await svc.get_quotation(db, quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    return ok(QuotationOut.model_validate(quotation).model_dump())


@router.patch("/quotations/{quotation_id}")
async def update_quotation(
    quotation_id: uuid.UUID,
    payload: QuotationUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("quotations")),
):
    quotation = await svc.get_quotation(db, quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    quotation = await svc.update_quotation(db, quotation, payload, user.id)
    return ok(QuotationOut.model_validate(quotation).model_dump())


@router.get("/quotations/{quotation_id}/versions")
async def list_quotation_versions(
    quotation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("quotations")),
):
    quotation = await svc.get_quotation(db, quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    all_versions = await svc.list_quotations(db, quotation.lead_id)
    return ok([QuotationOut.model_validate(q).model_dump() for q in all_versions])


@router.post("/quotations/{quotation_id}/submit")
async def submit_quotation(
    quotation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("quotations")),
):
    quotation = await svc.get_quotation(db, quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    quotation = await svc.submit_quotation(db, quotation, user.id)
    return ok(QuotationOut.model_validate(quotation).model_dump())


@router.post("/quotations/{quotation_id}/accept")
async def accept_quotation(
    quotation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("quotations")),
):
    quotation = await svc.get_quotation(db, quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    quotation = await svc.accept_quotation(db, quotation, user.id)
    return ok(QuotationOut.model_validate(quotation).model_dump())


@router.post("/quotations/{quotation_id}/reject")
async def reject_quotation(
    quotation_id: uuid.UUID,
    payload: QuotationReject,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("quotations")),
):
    quotation = await svc.get_quotation(db, quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    quotation = await svc.reject_quotation(db, quotation, payload.rejection_reason, user.id)
    return ok(QuotationOut.model_validate(quotation).model_dump())
