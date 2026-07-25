import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict
from models.agreement import MilestoneStatus, InvoiceType, InvoiceStatus, PaymentMode


# ── Agreements ───────────────────────────────────────────────────────────────

class AgreementCreate(BaseModel):
    lead_id: uuid.UUID
    quotation_id: uuid.UUID
    customer_id: uuid.UUID
    total_value: Decimal
    signed_at: Optional[datetime] = None
    s3_key: Optional[str] = None


class AgreementUpdate(BaseModel):
    project_id: Optional[uuid.UUID] = None
    signed_at: Optional[datetime] = None
    s3_key: Optional[str] = None
    total_value: Optional[Decimal] = None


class AgreementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lead_id: uuid.UUID
    quotation_id: uuid.UUID
    customer_id: uuid.UUID
    project_id: Optional[uuid.UUID]
    total_value: Decimal
    signed_at: Optional[datetime]
    s3_key: Optional[str]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Milestones ────────────────────────────────────────────────────────────────

class MilestoneCreate(BaseModel):
    name: str
    description: Optional[str] = None
    percentage: Optional[Decimal] = None
    amount: Decimal
    due_date: Optional[date] = None
    trigger_event: Optional[str] = None
    project_id: Optional[uuid.UUID] = None


class MilestoneUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    percentage: Optional[Decimal] = None
    amount: Optional[Decimal] = None
    due_date: Optional[date] = None
    trigger_event: Optional[str] = None
    status: Optional[MilestoneStatus] = None
    project_id: Optional[uuid.UUID] = None


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agreement_id: uuid.UUID
    project_id: Optional[uuid.UUID]
    name: str
    description: Optional[str]
    percentage: Optional[Decimal]
    amount: Decimal
    due_date: Optional[date]
    trigger_event: Optional[str]
    status: MilestoneStatus
    created_at: datetime
    updated_at: datetime


# ── Invoices ──────────────────────────────────────────────────────────────────

class InvoiceCreate(BaseModel):
    invoice_number: Optional[str] = None  # auto-generated if omitted
    milestone_id: Optional[uuid.UUID] = None
    type: InvoiceType
    amount: Decimal
    due_date: Optional[date] = None


class InvoiceUpdate(BaseModel):
    due_date: Optional[date] = None
    issued_at: Optional[datetime] = None


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: Optional[uuid.UUID]
    milestone_id: Optional[uuid.UUID]
    invoice_number: str
    type: InvoiceType
    amount: Decimal
    amount_paid: Decimal
    status: InvoiceStatus
    issued_at: Optional[datetime]
    due_date: Optional[date]
    overdue_escalated_at: Optional[datetime]
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Payments ──────────────────────────────────────────────────────────────────

class PaymentCreate(BaseModel):
    amount: Decimal
    payment_date: date
    mode: PaymentMode
    reference: Optional[str] = None
    notes: Optional[str] = None


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_id: uuid.UUID
    project_id: Optional[uuid.UUID]
    amount: Decimal
    payment_date: date
    mode: PaymentMode
    reference: Optional[str]
    notes: Optional[str]
    recorded_by: uuid.UUID
    created_at: datetime
