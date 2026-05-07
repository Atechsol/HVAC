import enum
import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, Numeric, Enum as SAEnum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class BodStatus(str, enum.Enum):
    draft = "draft"
    shared_with_client = "shared_with_client"
    finalised = "finalised"


class BodDocument(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "bod_documents"

    lead_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leads.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[BodStatus] = mapped_column(SAEnum(BodStatus), default=BodStatus.draft)
    finalised_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class BoqItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "boq_items"

    lead_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leads.id"))
    bod_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bod_documents.id"), nullable=True
    )
    description: Mapped[str] = mapped_column(String(500))
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)


class VendorQuote(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "vendor_quotes"

    boq_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("boq_items.id"))
    vendor_name: Mapped[str] = mapped_column(String(255))
    unit_price: Mapped[float] = mapped_column(Numeric(14, 4))
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    technical_specs: Mapped[str | None] = mapped_column(Text, nullable=True)
    s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
