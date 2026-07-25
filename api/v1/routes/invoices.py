import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.agreement import InvoiceCreate, InvoiceUpdate, InvoiceOut, PaymentCreate, PaymentOut
from schemas.common import ok
import services.invoice_service as svc

router = APIRouter(tags=["invoices"])


# ── Invoices ──────────────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/invoices")
async def list_invoices(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("invoices")),
):
    invoices = await svc.list_invoices(db, project_id)
    return ok([InvoiceOut.model_validate(i).model_dump() for i in invoices])


@router.post("/projects/{project_id}/invoices", status_code=201)
async def create_invoice(
    project_id: uuid.UUID,
    payload: InvoiceCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("invoices")),
):
    invoice = await svc.create_invoice(db, payload, user.id, project_id=project_id)
    return ok(InvoiceOut.model_validate(invoice).model_dump())


@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("invoices")),
):
    invoice = await svc.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return ok(InvoiceOut.model_validate(invoice).model_dump())


@router.patch("/invoices/{invoice_id}")
async def update_invoice(
    invoice_id: uuid.UUID,
    payload: InvoiceUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("invoices")),
):
    invoice = await svc.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    invoice = await svc.update_invoice(db, invoice, payload, user.id)
    return ok(InvoiceOut.model_validate(invoice).model_dump())


# ── Payments ──────────────────────────────────────────────────────────────────

@router.post("/invoices/{invoice_id}/payments", status_code=201)
async def record_payment(
    invoice_id: uuid.UUID,
    payload: PaymentCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("payments")),
):
    invoice = await svc.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    payment = await svc.record_payment(db, invoice, payload, user.id)
    return ok(PaymentOut.model_validate(payment).model_dump())


@router.get("/invoices/{invoice_id}/payments")
async def list_payments(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("invoices")),
):
    invoice = await svc.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    payments = await svc.list_payments(db, invoice_id)
    return ok([PaymentOut.model_validate(p).model_dump() for p in payments])
