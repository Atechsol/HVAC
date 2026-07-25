import uuid
from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict
from models.handover import HandoverDocType


class HandoverDocCreate(BaseModel):
    type: HandoverDocType
    title: str
    s3_key: Optional[str] = None


class HandoverDocOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    type: HandoverDocType
    title: str
    s3_key: Optional[str]
    uploaded_by: uuid.UUID
    uploaded_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class HandoverCreate(BaseModel):
    final_invoice_id: Optional[uuid.UUID] = None
    handover_doc_ids: Optional[list[str]] = None
    acknowledged_by: Optional[str] = None


class HandoverAcknowledge(BaseModel):
    acknowledged_by: str


class HandoverOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    final_invoice_id: Optional[uuid.UUID]
    handover_doc_ids: Optional[list]
    acknowledged_by: Optional[str]
    acknowledged_at: Optional[datetime]
    balance_materials_reconciled: bool
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ReconciliationCreate(BaseModel):
    items: Optional[list[Any]] = None


class ReconciliationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    items: Optional[list]
    prepared_by: uuid.UUID
    reviewed_by: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime
