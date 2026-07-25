import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.handover import (
    HandoverDocCreate, HandoverDocOut,
    HandoverCreate, HandoverOut, HandoverAcknowledge,
    ReconciliationCreate, ReconciliationOut,
)
from schemas.common import ok
import services.handover_service as svc
import services.project_service as proj_svc

router = APIRouter(tags=["handover"])


@router.post("/projects/{project_id}/handover-documents", status_code=201)
async def upload_handover_doc(
    project_id: uuid.UUID,
    payload: HandoverDocCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("handover")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    doc = await svc.create_doc(db, project_id, payload, user.id)
    return ok(HandoverDocOut.model_validate(doc).model_dump())


@router.get("/projects/{project_id}/handover-documents")
async def list_handover_docs(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("handover")),
):
    docs = await svc.list_docs(db, project_id)
    return ok([HandoverDocOut.model_validate(d).model_dump() for d in docs])


@router.post("/projects/{project_id}/handover", status_code=201)
async def create_handover(
    project_id: uuid.UUID,
    payload: HandoverCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("handover")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    record = await svc.create_handover(db, project_id, payload, user.id)
    return ok(HandoverOut.model_validate(record).model_dump())


@router.get("/projects/{project_id}/handover")
async def get_handover(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("handover")),
):
    record = await svc.get_handover(db, project_id)
    if not record:
        raise HTTPException(status_code=404, detail="Handover record not found")
    return ok(HandoverOut.model_validate(record).model_dump())


@router.post("/projects/{project_id}/handover/acknowledge")
async def acknowledge_handover(
    project_id: uuid.UUID,
    payload: HandoverAcknowledge,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("handover")),
):
    record = await svc.get_handover(db, project_id)
    if not record:
        raise HTTPException(status_code=404, detail="Handover record not found")
    record = await svc.acknowledge_handover(db, record, payload, user.id)
    return ok(HandoverOut.model_validate(record).model_dump())


@router.post("/projects/{project_id}/material-reconciliation", status_code=201)
async def create_reconciliation(
    project_id: uuid.UUID,
    payload: ReconciliationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("handover")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    report = await svc.create_reconciliation(db, project_id, payload, user.id)
    return ok(ReconciliationOut.model_validate(report).model_dump())
