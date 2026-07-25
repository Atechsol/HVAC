import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict
from models.shop_drawing import ShopDrawingStatus


class ShopDrawingCreate(BaseModel):
    title: str
    description: Optional[str] = None
    s3_key: Optional[str] = None


class ShopDrawingUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    s3_key: Optional[str] = None
    status: Optional[ShopDrawingStatus] = None
    review_notes: Optional[str] = None


class ShopDrawingApprove(BaseModel):
    reviewed_by: str
    review_notes: Optional[str] = None


class ShopDrawingRequestRevision(BaseModel):
    review_notes: str


class ShopDrawingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    version: int
    title: str
    description: Optional[str]
    s3_key: Optional[str]
    status: ShopDrawingStatus
    submitted_by: uuid.UUID
    submitted_at: Optional[datetime]
    reviewed_by: Optional[str]
    reviewed_at: Optional[datetime]
    review_notes: Optional[str]
    created_at: datetime
    updated_at: datetime
