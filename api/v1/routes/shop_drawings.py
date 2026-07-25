import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.shop_drawing import (
    ShopDrawingCreate, ShopDrawingUpdate, ShopDrawingOut,
    ShopDrawingApprove, ShopDrawingRequestRevision,
)
from schemas.common import ok
import services.shop_drawing_service as svc
import services.project_service as proj_svc

router = APIRouter(tags=["shop_drawings"])


@router.get("/projects/{project_id}/shop-drawings")
async def list_drawings(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("shop_drawings")),
):
    drawings = await svc.list_drawings(db, project_id)
    return ok([ShopDrawingOut.model_validate(d).model_dump() for d in drawings])


@router.post("/projects/{project_id}/shop-drawings", status_code=201)
async def create_drawing(
    project_id: uuid.UUID,
    payload: ShopDrawingCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("shop_drawings")),
):
    project = await proj_svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    drawing = await svc.create_drawing(db, project_id, payload, user.id)
    return ok(ShopDrawingOut.model_validate(drawing).model_dump())


@router.get("/shop-drawings/{drawing_id}")
async def get_drawing(
    drawing_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("shop_drawings")),
):
    drawing = await svc.get_drawing(db, drawing_id)
    if not drawing:
        raise HTTPException(status_code=404, detail="Shop drawing not found")
    return ok(ShopDrawingOut.model_validate(drawing).model_dump())


@router.patch("/shop-drawings/{drawing_id}")
async def update_drawing(
    drawing_id: uuid.UUID,
    payload: ShopDrawingUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("shop_drawings")),
):
    drawing = await svc.get_drawing(db, drawing_id)
    if not drawing:
        raise HTTPException(status_code=404, detail="Shop drawing not found")
    drawing = await svc.update_drawing(db, drawing, payload, user.id)
    return ok(ShopDrawingOut.model_validate(drawing).model_dump())


@router.post("/shop-drawings/{drawing_id}/approve")
async def approve_drawing(
    drawing_id: uuid.UUID,
    payload: ShopDrawingApprove,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("shop_drawings")),
):
    drawing = await svc.get_drawing(db, drawing_id)
    if not drawing:
        raise HTTPException(status_code=404, detail="Shop drawing not found")
    drawing = await svc.approve_drawing(db, drawing, payload, user.id)
    return ok(ShopDrawingOut.model_validate(drawing).model_dump())


@router.post("/shop-drawings/{drawing_id}/request-revision")
async def request_revision(
    drawing_id: uuid.UUID,
    payload: ShopDrawingRequestRevision,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("shop_drawings")),
):
    drawing = await svc.get_drawing(db, drawing_id)
    if not drawing:
        raise HTTPException(status_code=404, detail="Shop drawing not found")
    drawing = await svc.request_revision(db, drawing, payload, user.id)
    return ok(ShopDrawingOut.model_validate(drawing).model_dump())
