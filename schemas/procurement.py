import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict
from models.procurement import POStatus


class TakeoffCreate(BaseModel):
    category: str
    description: Optional[str] = None
    unit: Optional[str] = None
    quantity: Optional[Decimal] = None
    shop_drawing_id: Optional[uuid.UUID] = None


class TakeoffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    shop_drawing_id: Optional[uuid.UUID]
    category: str
    description: Optional[str]
    unit: Optional[str]
    quantity: Optional[Decimal]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class VendorQuoteCreate(BaseModel):
    vendor_name: str
    unit_price: Decimal
    total_price: Optional[Decimal] = None
    lead_time_days: Optional[int] = None
    s3_key: Optional[str] = None


class VendorQuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    takeoff_id: uuid.UUID
    vendor_name: str
    unit_price: Decimal
    total_price: Optional[Decimal]
    lead_time_days: Optional[int]
    s3_key: Optional[str]
    is_selected: bool
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class POCreate(BaseModel):
    vendor_name: str
    vendor_contact: Optional[str] = None
    items: Optional[list[Any]] = None
    total_amount: Decimal
    expected_delivery: Optional[date] = None


class POStatusUpdate(BaseModel):
    status: POStatus


class POOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    po_number: str
    vendor_name: str
    vendor_contact: Optional[str]
    items: Optional[list]
    total_amount: Decimal
    status: POStatus
    expected_delivery: Optional[date]
    approved_by: Optional[uuid.UUID]
    raised_at: Optional[datetime]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
