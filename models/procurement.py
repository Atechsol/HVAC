import enum
import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import String, Text, Enum as SAEnum, ForeignKey, Numeric, Boolean, Date, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class POStatus(str, enum.Enum):
    raised = "raised"
    acknowledged = "acknowledged"
    partially_delivered = "partially_delivered"
    fully_delivered = "fully_delivered"
    cancelled = "cancelled"


class QuantityTakeoff(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "quantity_takeoffs"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    shop_drawing_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shop_drawings.id"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class ProcurementVendorQuote(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "procurement_vendor_quotes"

    takeoff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("quantity_takeoffs.id"))
    vendor_name: Mapped[str] = mapped_column(String(255))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    total_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class PurchaseOrder(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "purchase_orders"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    po_number: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    vendor_name: Mapped[str] = mapped_column(String(255))
    vendor_contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[POStatus] = mapped_column(SAEnum(POStatus), default=POStatus.raised)
    expected_delivery: Mapped[date | None] = mapped_column(Date, nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    raised_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    deleted_at: Mapped[datetime | None] = mapped_column(nullable=True)
