import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.handover import HandoverDocument, HandoverRecord, MaterialReconciliationReport
from schemas.handover import HandoverDocCreate, HandoverCreate, HandoverAcknowledge, ReconciliationCreate
from core.audit import log_action
from models.audit import AuditAction


def compute_variance(items: list[dict]) -> list[dict]:
    """
    For each item: variance = qty_received - qty_used - qty_returned.
    Pure function — no DB needed.
    """
    result = []
    for item in items:
        variance = (
            item.get("qty_received", 0)
            - item.get("qty_used", 0)
            - item.get("qty_returned", 0)
        )
        result.append({**item, "variance": variance})
    return result


# ── Handover Documents ────────────────────────────────────────────────────────

async def create_doc(
    db: AsyncSession, project_id: uuid.UUID, payload: HandoverDocCreate, uploaded_by: uuid.UUID
) -> HandoverDocument:
    doc = HandoverDocument(
        project_id=project_id,
        type=payload.type,
        title=payload.title,
        s3_key=payload.s3_key,
        uploaded_by=uploaded_by,
        uploaded_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    await db.flush()
    await log_action(db, "handover_documents", doc.id, AuditAction.created, uploaded_by,
                     new_value={"title": payload.title, "type": payload.type})
    await db.commit()
    await db.refresh(doc)
    return doc


async def list_docs(db: AsyncSession, project_id: uuid.UUID) -> list[HandoverDocument]:
    result = await db.execute(
        select(HandoverDocument).where(HandoverDocument.project_id == project_id)
        .order_by(HandoverDocument.uploaded_at.desc())
    )
    return list(result.scalars().all())


# ── Handover Record ───────────────────────────────────────────────────────────

async def create_handover(
    db: AsyncSession, project_id: uuid.UUID, payload: HandoverCreate, created_by: uuid.UUID
) -> HandoverRecord:
    existing = await db.execute(
        select(HandoverRecord).where(HandoverRecord.project_id == project_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=422, detail="Handover record already exists for this project")
    record = HandoverRecord(
        project_id=project_id,
        final_invoice_id=payload.final_invoice_id,
        handover_doc_ids=payload.handover_doc_ids,
        acknowledged_by=payload.acknowledged_by,
        created_by=created_by,
    )
    db.add(record)
    await db.flush()
    await log_action(db, "handover_records", record.id, AuditAction.created, created_by)
    await db.commit()
    await db.refresh(record)
    return record


async def get_handover(db: AsyncSession, project_id: uuid.UUID) -> HandoverRecord | None:
    result = await db.execute(
        select(HandoverRecord).where(HandoverRecord.project_id == project_id)
    )
    return result.scalar_one_or_none()


async def acknowledge_handover(
    db: AsyncSession, record: HandoverRecord, payload: HandoverAcknowledge, changed_by: uuid.UUID
) -> HandoverRecord:
    record.acknowledged_by = payload.acknowledged_by
    record.acknowledged_at = datetime.now(timezone.utc)
    await log_action(db, "handover_records", record.id, AuditAction.updated, changed_by,
                     new_value={"acknowledged_by": payload.acknowledged_by})
    await db.commit()
    await db.refresh(record)
    return record


# ── Material Reconciliation ───────────────────────────────────────────────────

async def create_reconciliation(
    db: AsyncSession, project_id: uuid.UUID, payload: ReconciliationCreate, prepared_by: uuid.UUID
) -> MaterialReconciliationReport:
    items_with_variance = compute_variance(payload.items or [])
    report = MaterialReconciliationReport(
        project_id=project_id,
        items=items_with_variance,
        prepared_by=prepared_by,
    )
    db.add(report)
    await db.flush()

    # Mark handover record as reconciled
    hr = await db.execute(
        select(HandoverRecord).where(HandoverRecord.project_id == project_id)
    )
    handover = hr.scalar_one_or_none()
    if handover:
        handover.balance_materials_reconciled = True

    await log_action(db, "material_reconciliation_reports", report.id, AuditAction.created, prepared_by)
    await db.commit()
    await db.refresh(report)
    return report
