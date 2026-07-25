import uuid
from datetime import datetime, timezone, date
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models.agreement import Invoice, InvoiceStatus, InvoiceType, Payment
from schemas.agreement import InvoiceCreate, InvoiceUpdate, PaymentCreate
from core.audit import log_action
from core.notifications import send_email
from models.audit import AuditAction


def compute_invoice_status(amount: float, amount_paid: float, due_date_past: bool) -> str:
    if amount_paid >= amount:
        return "fully_paid"
    if amount_paid > 0:
        return "partially_paid"
    if due_date_past:
        return "overdue"
    return "draft"


def _recompute_status(invoice: Invoice) -> InvoiceStatus:
    now_date = datetime.now(timezone.utc).date()
    due_past = bool(invoice.due_date and invoice.due_date < now_date)
    status_str = compute_invoice_status(
        float(invoice.amount), float(invoice.amount_paid), due_past
    )
    return InvoiceStatus(status_str)


async def _next_invoice_number(db: AsyncSession) -> str:
    result = await db.execute(select(func.count()).select_from(Invoice))
    count = result.scalar() or 0
    return f"INV-{count + 1:05d}"


async def create_invoice(
    db: AsyncSession,
    payload: InvoiceCreate,
    created_by: uuid.UUID,
    project_id: uuid.UUID | None = None,
) -> Invoice:
    invoice_number = payload.invoice_number or await _next_invoice_number(db)
    invoice = Invoice(
        project_id=project_id,
        milestone_id=payload.milestone_id,
        invoice_number=invoice_number,
        type=payload.type,
        amount=payload.amount,
        amount_paid=Decimal("0"),
        status=InvoiceStatus.draft,
        due_date=payload.due_date,
        created_by=created_by,
    )
    db.add(invoice)
    await db.flush()
    await log_action(db, "invoices", invoice.id, AuditAction.created, created_by,
                     new_value={"invoice_number": invoice_number, "amount": str(payload.amount)})
    await db.commit()
    await db.refresh(invoice)
    return invoice


async def list_invoices(db: AsyncSession, project_id: uuid.UUID) -> list[Invoice]:
    result = await db.execute(
        select(Invoice).where(Invoice.project_id == project_id)
        .order_by(Invoice.created_at.desc())
    )
    return list(result.scalars().all())


async def get_invoice(db: AsyncSession, invoice_id: uuid.UUID) -> Invoice | None:
    result = await db.execute(select(Invoice).where(Invoice.id == invoice_id))
    return result.scalar_one_or_none()


async def update_invoice(
    db: AsyncSession, invoice: Invoice, payload: InvoiceUpdate, changed_by: uuid.UUID
) -> Invoice:
    prev = {k: str(getattr(invoice, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(invoice, field, value)
    invoice.status = _recompute_status(invoice)
    await log_action(db, "invoices", invoice.id, AuditAction.updated, changed_by,
                     previous_value=prev,
                     new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(invoice)
    return invoice


async def record_payment(
    db: AsyncSession,
    invoice: Invoice,
    payload: PaymentCreate,
    recorded_by: uuid.UUID,
) -> Payment:
    if invoice.status == InvoiceStatus.fully_paid:
        raise HTTPException(status_code=422, detail="Invoice already fully paid")

    payment = Payment(
        invoice_id=invoice.id,
        project_id=invoice.project_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        mode=payload.mode,
        reference=payload.reference,
        notes=payload.notes,
        recorded_by=recorded_by,
    )
    db.add(payment)
    await db.flush()

    invoice.amount_paid = (invoice.amount_paid or Decimal("0")) + payload.amount
    invoice.status = _recompute_status(invoice)

    await log_action(db, "invoices", invoice.id, AuditAction.updated, recorded_by,
                     previous_value={"amount_paid": str(invoice.amount_paid - payload.amount)},
                     new_value={"amount_paid": str(invoice.amount_paid), "status": invoice.status})
    await db.commit()
    await db.refresh(payment)
    await db.refresh(invoice)

    if invoice.status == InvoiceStatus.fully_paid:
        send_email("finance@hvac.internal", "Invoice Fully Paid",
                   f"Invoice {invoice.invoice_number} marked fully paid")

    return payment


async def list_payments(db: AsyncSession, invoice_id: uuid.UUID) -> list[Payment]:
    result = await db.execute(
        select(Payment).where(Payment.invoice_id == invoice_id)
        .order_by(Payment.payment_date.desc())
    )
    return list(result.scalars().all())
