import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict
from models.inventory import MRStatus, MIRStatus


class MRCreate(BaseModel):
    po_id: Optional[uuid.UUID] = None
    items: Optional[list[Any]] = None


class MROut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    po_id: Optional[uuid.UUID]
    requested_by: uuid.UUID
    items: Optional[list]
    status: MRStatus
    created_at: datetime
    updated_at: datetime


class DeliveryCreate(BaseModel):
    po_id: Optional[uuid.UUID] = None
    mr_id: Optional[uuid.UUID] = None
    delivery_note_number: Optional[str] = None
    delivery_note_s3_key: Optional[str] = None
    items: Optional[list[Any]] = None


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    po_id: Optional[uuid.UUID]
    mr_id: Optional[uuid.UUID]
    delivery_note_number: Optional[str]
    delivery_note_s3_key: Optional[str]
    signed_by: Optional[uuid.UUID]
    signed_at: Optional[datetime]
    items: Optional[list]
    created_at: datetime
    updated_at: datetime


class MIRCreate(BaseModel):
    items: Optional[list[Any]] = None


class MIRAcknowledge(BaseModel):
    client_acknowledged_by: str


class MIROut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    delivery_id: uuid.UUID
    inspected_by: uuid.UUID
    client_acknowledged_by: Optional[str]
    client_acknowledged_at: Optional[datetime]
    items: Optional[list]
    status: MIRStatus
    created_at: datetime
    updated_at: datetime


class InventoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    description: str
    unit: Optional[str]
    qty_ordered: Decimal
    qty_received: Decimal
    qty_used: Decimal
    qty_returned: Decimal
    qty_balance: Decimal
    updated_at: datetime


class BalanceReturnCreate(BaseModel):
    items: Optional[list[Any]] = None
    notes: Optional[str] = None


class BalanceReturnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    items: Optional[list]
    returned_by: uuid.UUID
    returned_at: Optional[datetime]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime
