import uuid
from datetime import datetime
from pydantic import BaseModel
from typing import Optional
from models.bod_boq import BodStatus


class BodCreate(BaseModel):
    content: Optional[str] = None
    s3_key: Optional[str] = None


class BodUpdate(BaseModel):
    content: Optional[str] = None
    s3_key: Optional[str] = None
    status: Optional[BodStatus] = None


class BodOut(BaseModel):
    id: uuid.UUID
    lead_id: uuid.UUID
    version: int
    content: Optional[str]
    s3_key: Optional[str]
    status: BodStatus
    finalised_at: Optional[datetime]
    created_by: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


class BoqItemCreate(BaseModel):
    description: str
    unit: Optional[str] = None
    quantity: Optional[float] = None
    bod_id: Optional[uuid.UUID] = None


class BoqItemOut(BaseModel):
    id: uuid.UUID
    lead_id: uuid.UUID
    bod_id: Optional[uuid.UUID]
    description: str
    unit: Optional[str]
    quantity: Optional[float]
    created_at: datetime

    model_config = {"from_attributes": True}


class VendorQuoteCreate(BaseModel):
    vendor_name: str
    unit_price: float
    lead_time_days: Optional[int] = None
    technical_specs: Optional[str] = None
    s3_key: Optional[str] = None


class VendorQuoteOut(BaseModel):
    id: uuid.UUID
    boq_item_id: uuid.UUID
    vendor_name: str
    unit_price: float
    lead_time_days: Optional[int]
    technical_specs: Optional[str]
    s3_key: Optional[str]
    created_by: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}
