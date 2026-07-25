import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select


class GateViolation(Exception):
    """Workflow gate not met. Callers should catch and return HTTP 403."""
    pass


def check_po_gates(project) -> str | None:
    """Pure check — returns error string or None. No DB needed."""
    if not project.shop_drawings_approved:
        return "shop_drawings_approved must be true before raising POs"
    if not project.advance_collected:
        return "advance_collected must be true before raising POs"
    return None


async def assert_po_gates(db: AsyncSession, project_id: uuid.UUID) -> None:
    from models.project import Project
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise GateViolation("Project not found")
    error = check_po_gates(project)
    if error:
        raise GateViolation(error)


async def assert_vendor_quotes_min_three(db: AsyncSession, takeoff_id: uuid.UUID) -> None:
    from models.procurement import ProcurementVendorQuote
    from sqlalchemy import func
    result = await db.execute(
        select(func.count()).select_from(ProcurementVendorQuote)
        .where(ProcurementVendorQuote.takeoff_id == takeoff_id)
    )
    count = result.scalar() or 0
    if count < 3:
        raise GateViolation(f"Minimum 3 vendor quotes required; only {count} exist")


async def assert_project_close_gates(db: AsyncSession, project_id: uuid.UUID) -> None:
    from models.handover import HandoverRecord
    from models.agreement import Invoice, InvoiceType, InvoiceStatus

    hr = await db.execute(
        select(HandoverRecord).where(HandoverRecord.project_id == project_id)
    )
    record = hr.scalar_one_or_none()
    if not record:
        raise GateViolation("handover record does not exist")

    fi = await db.execute(
        select(Invoice).where(
            Invoice.project_id == project_id,
            Invoice.type == InvoiceType.final,
        )
    )
    final_inv = fi.scalar_one_or_none()
    if not final_inv or final_inv.status != InvoiceStatus.fully_paid:
        raise GateViolation("final invoice is not fully_paid")

    if not record.balance_materials_reconciled:
        raise GateViolation("balance_materials_reconciled must be true")


async def assert_lead_won_has_accepted_quotation(db: AsyncSession, lead_id: uuid.UUID) -> None:
    from models.quotation import Quotation, QuotationStatus
    result = await db.execute(
        select(Quotation).where(
            Quotation.lead_id == lead_id,
            Quotation.status == QuotationStatus.accepted,
        )
    )
    if not result.scalar_one_or_none():
        raise GateViolation("lead cannot be set to won without an accepted quotation")
