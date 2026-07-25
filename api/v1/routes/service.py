import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from models.service import ServiceCallStatus
from schemas.service import (
    ServiceCallCreate, ServiceCallUpdate, ServiceCallAssign, ServiceCallOut,
    ServiceReportCreate, ServiceReportAcknowledge, ServiceReportOut,
    AMCCreate, AMCUpdate, AMCOut,
    FeedbackCreate, FeedbackOut,
)
from schemas.common import ok
import services.service_service as svc

router = APIRouter(tags=["service"])


# ── Service Calls ─────────────────────────────────────────────────────────────

@router.post("/service-calls", status_code=201)
async def create_service_call(
    payload: ServiceCallCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("service_calls")),
):
    call = await svc.create_service_call(db, payload, user.id)
    return ok(ServiceCallOut.model_validate(call).model_dump())


@router.get("/service-calls")
async def list_service_calls(
    customer_id: Optional[uuid.UUID] = Query(None),
    status: Optional[ServiceCallStatus] = Query(None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("service_calls")),
):
    calls = await svc.list_service_calls(db, customer_id=customer_id, status=status)
    return ok([ServiceCallOut.model_validate(c).model_dump() for c in calls])


@router.get("/service-calls/{call_id}")
async def get_service_call(
    call_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("service_calls")),
):
    call = await svc.get_service_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    return ok(ServiceCallOut.model_validate(call).model_dump())


@router.patch("/service-calls/{call_id}")
async def update_service_call(
    call_id: uuid.UUID,
    payload: ServiceCallUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("service_calls")),
):
    call = await svc.get_service_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    call = await svc.update_service_call(db, call, payload, user.id)
    return ok(ServiceCallOut.model_validate(call).model_dump())


@router.post("/service-calls/{call_id}/assign")
async def assign_engineer(
    call_id: uuid.UUID,
    payload: ServiceCallAssign,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("service_calls")),
):
    call = await svc.get_service_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    call = await svc.assign_engineer(db, call, payload, user.id)
    return ok(ServiceCallOut.model_validate(call).model_dump())


@router.post("/service-calls/{call_id}/confirm-schedule")
async def confirm_schedule(
    call_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("service_calls")),
):
    call = await svc.get_service_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    call = await svc.confirm_schedule(db, call, user.id)
    return ok(ServiceCallOut.model_validate(call).model_dump())


# ── Service Reports ───────────────────────────────────────────────────────────

@router.post("/service-calls/{call_id}/service-report", status_code=201)
async def create_service_report(
    call_id: uuid.UUID,
    payload: ServiceReportCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("service_calls")),
):
    call = await svc.get_service_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    report = await svc.create_service_report(db, call, payload, user.id)
    return ok(ServiceReportOut.model_validate(report).model_dump())


@router.patch("/service-reports/{call_id}/acknowledge")
async def acknowledge_report(
    call_id: uuid.UUID,
    payload: ServiceReportAcknowledge,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("service_calls")),
):
    report = await svc.get_service_report(db, call_id)
    if not report:
        raise HTTPException(status_code=404, detail="Service report not found")
    report = await svc.acknowledge_service_report(db, report, payload, user.id)
    return ok(ServiceReportOut.model_validate(report).model_dump())


# ── AMC Contracts ─────────────────────────────────────────────────────────────

@router.post("/amc-contracts", status_code=201)
async def create_amc(
    payload: AMCCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("amc")),
):
    amc = await svc.create_amc(db, payload, user.id)
    return ok(AMCOut.model_validate(amc).model_dump())


@router.get("/customers/{customer_id}/amc-contracts")
async def list_customer_amcs(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("amc")),
):
    amcs = await svc.list_customer_amcs(db, customer_id)
    return ok([AMCOut.model_validate(a).model_dump() for a in amcs])


@router.get("/amc-contracts/{amc_id}")
async def get_amc(
    amc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("amc")),
):
    amc = await svc.get_amc(db, amc_id)
    if not amc:
        raise HTTPException(status_code=404, detail="AMC contract not found")
    return ok(AMCOut.model_validate(amc).model_dump())


@router.patch("/amc-contracts/{amc_id}")
async def update_amc(
    amc_id: uuid.UUID,
    payload: AMCUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("amc")),
):
    amc = await svc.get_amc(db, amc_id)
    if not amc:
        raise HTTPException(status_code=404, detail="AMC contract not found")
    amc = await svc.update_amc(db, amc, payload, user.id)
    return ok(AMCOut.model_validate(amc).model_dump())


# ── Feedback ──────────────────────────────────────────────────────────────────

@router.post("/service-calls/{call_id}/feedback", status_code=201)
async def create_feedback(
    call_id: uuid.UUID,
    payload: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("feedback")),
):
    call = await svc.get_service_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    feedback = await svc.create_feedback(db, call, payload, user.id)
    return ok(FeedbackOut.model_validate(feedback).model_dump())
