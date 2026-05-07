import uuid
from datetime import date, datetime
from pydantic import BaseModel
from typing import Optional, List, Any
from models.quotation import QuotationStatus


class QuotationCreate(BaseModel):
    total_amount: float
    margin_pct: Optional[float] = None
    discount_pct: Optional[float] = None
    line_items: Optional[List[Any]] = None
    valid_until: Optional[date] = None


class QuotationUpdate(BaseModel):
    total_amount: Optional[float] = None
    margin_pct: Optional[float] = None
    discount_pct: Optional[float] = None
    line_items: Optional[List[Any]] = None
    valid_until: Optional[date] = None


class QuotationReject(BaseModel):
    rejection_reason: str


class QuotationOut(BaseModel):
    id: uuid.UUID
    lead_id: uuid.UUID
    version: int
    total_amount: float
    margin_pct: Optional[float]
    discount_pct: Optional[float]
    line_items: Optional[List[Any]]
    status: QuotationStatus
    submitted_at: Optional[datetime]
    valid_until: Optional[date]
    rejection_reason: Optional[str]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
