import enum
import uuid
from datetime import datetime
from sqlalchemy import String, Text, Enum as SAEnum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class LeadSource(str, enum.Enum):
    social_media = "social_media"
    google = "google"
    referral = "referral"
    architect = "architect"
    pmc = "pmc"
    contractor = "contractor"
    field_sales = "field_sales"
    tender = "tender"
    other = "other"


class LeadStatus(str, enum.Enum):
    new = "new"
    site_visit_scheduled = "site_visit_scheduled"
    bod_in_progress = "bod_in_progress"
    quotation_submitted = "quotation_submitted"
    negotiation = "negotiation"
    won = "won"
    lost = "lost"


class Lead(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "leads"

    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=True
    )
    source: Mapped[LeadSource] = mapped_column(SAEnum(LeadSource))
    contact_name: Mapped[str] = mapped_column(String(255))
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    documents: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    status: Mapped[LeadStatus] = mapped_column(
        SAEnum(LeadStatus), default=LeadStatus.new
    )
    lost_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    lost_at: Mapped[datetime | None] = mapped_column(nullable=True)
    converted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(nullable=True)
