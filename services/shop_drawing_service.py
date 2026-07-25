import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models.shop_drawing import ShopDrawing, ShopDrawingStatus
from models.project import Project
from schemas.shop_drawing import ShopDrawingCreate, ShopDrawingUpdate, ShopDrawingApprove, ShopDrawingRequestRevision
from core.audit import log_action
from core.notifications import send_email
from models.audit import AuditAction


async def create_drawing(
    db: AsyncSession,
    project_id: uuid.UUID,
    payload: ShopDrawingCreate,
    submitted_by: uuid.UUID,
) -> ShopDrawing:
    result = await db.execute(
        select(func.max(ShopDrawing.version)).where(ShopDrawing.project_id == project_id)
    )
    max_ver = result.scalar() or 0
    drawing = ShopDrawing(
        project_id=project_id,
        version=max_ver + 1,
        title=payload.title,
        description=payload.description,
        s3_key=payload.s3_key,
        status=ShopDrawingStatus.submitted,
        submitted_by=submitted_by,
        submitted_at=datetime.now(timezone.utc),
    )
    db.add(drawing)
    await db.flush()
    await log_action(db, "shop_drawings", drawing.id, AuditAction.created, submitted_by,
                     new_value={"title": payload.title, "version": drawing.version})
    await db.commit()
    await db.refresh(drawing)
    send_email("pm@hvac.internal", "Shop Drawing Submitted",
               f"Drawing '{drawing.title}' v{drawing.version} submitted for project {project_id}")
    return drawing


async def list_drawings(db: AsyncSession, project_id: uuid.UUID) -> list[ShopDrawing]:
    result = await db.execute(
        select(ShopDrawing).where(ShopDrawing.project_id == project_id)
        .order_by(ShopDrawing.version.desc())
    )
    return list(result.scalars().all())


async def get_drawing(db: AsyncSession, drawing_id: uuid.UUID) -> ShopDrawing | None:
    result = await db.execute(select(ShopDrawing).where(ShopDrawing.id == drawing_id))
    return result.scalar_one_or_none()


async def update_drawing(
    db: AsyncSession, drawing: ShopDrawing, payload: ShopDrawingUpdate, changed_by: uuid.UUID
) -> ShopDrawing:
    if drawing.status == ShopDrawingStatus.approved:
        raise HTTPException(status_code=422, detail="Approved drawings are immutable")
    prev = {k: str(getattr(drawing, k)) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(drawing, field, value)
    await log_action(db, "shop_drawings", drawing.id, AuditAction.updated, changed_by,
                     previous_value=prev,
                     new_value=payload.model_dump(exclude_unset=True, mode="json"))
    await db.commit()
    await db.refresh(drawing)
    return drawing


async def approve_drawing(
    db: AsyncSession,
    drawing: ShopDrawing,
    payload: ShopDrawingApprove,
    changed_by: uuid.UUID,
) -> ShopDrawing:
    drawing.status = ShopDrawingStatus.approved
    drawing.reviewed_by = payload.reviewed_by
    drawing.reviewed_at = datetime.now(timezone.utc)
    drawing.review_notes = payload.review_notes

    # Hard gate update: set project.shop_drawings_approved = True
    proj_result = await db.execute(
        select(Project).where(Project.id == drawing.project_id)
    )
    project = proj_result.scalar_one_or_none()
    if project:
        project.shop_drawings_approved = True

    await log_action(db, "shop_drawings", drawing.id, AuditAction.approved, changed_by,
                     previous_value={"status": "under_review"},
                     new_value={"status": "approved", "reviewed_by": payload.reviewed_by})
    await db.commit()
    await db.refresh(drawing)
    send_email("sales@hvac.internal", "Shop Drawing Approved",
               f"Drawing '{drawing.title}' approved by {payload.reviewed_by}")
    return drawing


async def request_revision(
    db: AsyncSession,
    drawing: ShopDrawing,
    payload: ShopDrawingRequestRevision,
    changed_by: uuid.UUID,
) -> ShopDrawing:
    drawing.status = ShopDrawingStatus.revision_required
    drawing.review_notes = payload.review_notes
    drawing.reviewed_at = datetime.now(timezone.utc)
    await log_action(db, "shop_drawings", drawing.id, AuditAction.status_changed, changed_by,
                     previous_value={"status": "under_review"},
                     new_value={"status": "revision_required"})
    await db.commit()
    await db.refresh(drawing)
    return drawing
