import enum
import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import Enum as SAEnum, ForeignKey, Numeric, String, Text, Date
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class MilestoneStatus(str, enum.Enum):
    pending = "pending"
    invoiced = "invoiced"
    partially_paid = "partially_paid"
    fully_paid = "fully_paid"
    overdue = "overdue"


class InvoiceType(str, enum.Enum):
    proforma = "proforma"
    progressive = "progressive"
    final = "final"
    amc = "amc"
    service = "service"


class InvoiceStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"
    partially_paid = "partially_paid"
    fully_paid = "fully_paid"
    overdue = "overdue"


class PaymentMode(str, enum.Enum):
    bank_transfer = "bank_transfer"
    cheque = "cheque"
    cash = "cash"
    upi = "upi"
    other = "other"


class ProjectAgreement(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "project_agreements"

    lead_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leads.id"))
    quotation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("quotations.id"))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"))
    # project_id FK deferred to Phase 4 when projects table exists
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, default=None)
    total_value: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    signed_at: Mapped[datetime | None] = mapped_column(nullable=True, default=None)
    s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class PaymentMilestone(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "payment_milestones"

    agreement_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("project_agreements.id"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, default=None)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    trigger_event: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[MilestoneStatus] = mapped_column(
        SAEnum(MilestoneStatus), default=MilestoneStatus.pending
    )


class Invoice(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "invoices"

    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, default=None)
    milestone_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_milestones.id"), nullable=True, default=None
    )
    invoice_number: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    type: Mapped[InvoiceType] = mapped_column(SAEnum(InvoiceType))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    status: Mapped[InvoiceStatus] = mapped_column(SAEnum(InvoiceStatus), default=InvoiceStatus.draft)
    issued_at: Mapped[datetime | None] = mapped_column(nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    overdue_escalated_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class Payment(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "payments"

    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, default=None)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    payment_date: Mapped[date] = mapped_column(Date)
    mode: Mapped[PaymentMode] = mapped_column(SAEnum(PaymentMode))
    reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
