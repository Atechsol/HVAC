import enum
import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import String, Text, Enum as SAEnum, ForeignKey, Numeric, Integer, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class ServiceCallType(str, enum.Enum):
    warranty = "warranty"
    amc = "amc"
    breakdown = "breakdown"
    paid_visit = "paid_visit"


class ServiceCallStatus(str, enum.Enum):
    registered = "registered"
    scheduled = "scheduled"
    in_progress = "in_progress"
    completed = "completed"
    closed = "closed"


class ServiceReportStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"
    acknowledged = "acknowledged"


class AMCStatus(str, enum.Enum):
    active = "active"
    expired = "expired"
    cancelled = "cancelled"


class ServiceCall(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "service_calls"

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id"), nullable=True
    )
    type: Mapped[ServiceCallType] = mapped_column(SAEnum(ServiceCallType))
    complaint: Mapped[str | None] = mapped_column(Text, nullable=True)
    equipment_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_time: Mapped[datetime | None] = mapped_column(nullable=True)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    status: Mapped[ServiceCallStatus] = mapped_column(
        SAEnum(ServiceCallStatus), default=ServiceCallStatus.registered
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    schedule_confirmed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    deleted_at: Mapped[datetime | None] = mapped_column(nullable=True)


class ServiceReport(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "service_reports"

    service_call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("service_calls.id")
    )
    engineer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    work_done: Mapped[str | None] = mapped_column(Text, nullable=True)
    parts_used: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    recommendations: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_signature: Mapped[str | None] = mapped_column(String(500), nullable=True)
    client_acknowledged_at: Mapped[datetime | None] = mapped_column(nullable=True)
    status: Mapped[ServiceReportStatus] = mapped_column(
        SAEnum(ServiceReportStatus), default=ServiceReportStatus.draft
    )


class AMCContract(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "amc_contracts"

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id"), nullable=True
    )
    start_date: Mapped[date] = mapped_column()
    end_date: Mapped[date] = mapped_column()
    coverage_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    annual_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    scheduled_visits: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[AMCStatus] = mapped_column(SAEnum(AMCStatus), default=AMCStatus.active)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class ServiceFeedback(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "service_feedback"

    service_call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("service_calls.id")
    )
    rating: Mapped[int] = mapped_column(Integer)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    logged_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    logged_at: Mapped[datetime | None] = mapped_column(nullable=True)

    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_service_feedback_rating"),
    )
