import enum
import uuid
from datetime import date, datetime
from sqlalchemy import String, Text, Integer, Numeric, Date, Enum as SAEnum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class QuotationStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"
    under_negotiation = "under_negotiation"
    accepted = "accepted"
    rejected = "rejected"


class Quotation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "quotations"

    lead_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leads.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2))
    margin_pct: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    discount_pct: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    line_items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[QuotationStatus] = mapped_column(
        SAEnum(QuotationStatus), default=QuotationStatus.draft
    )
    submitted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
