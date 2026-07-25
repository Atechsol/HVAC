import enum
import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import String, Text, Enum as SAEnum, ForeignKey, Numeric, Computed
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class MRStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"
    fulfilled = "fulfilled"


class MIRStatus(str, enum.Enum):
    pending_acknowledgement = "pending_acknowledgement"
    acknowledged = "acknowledged"


class MaterialRequisition(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "material_requisitions"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    po_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("purchase_orders.id"), nullable=True
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[MRStatus] = mapped_column(SAEnum(MRStatus), default=MRStatus.draft)


class MaterialDelivery(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "material_deliveries"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    po_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("purchase_orders.id"), nullable=True
    )
    mr_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("material_requisitions.id"), nullable=True
    )
    delivery_note_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    delivery_note_s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    signed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    signed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    items: Mapped[list | None] = mapped_column(JSONB, nullable=True)


class MIRReport(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "mir_reports"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("material_deliveries.id")
    )
    inspected_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    client_acknowledged_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_acknowledged_at: Mapped[datetime | None] = mapped_column(nullable=True)
    items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[MIRStatus] = mapped_column(
        SAEnum(MIRStatus), default=MIRStatus.pending_acknowledgement
    )


class ProjectInventory(Base, UUIDMixin):
    __tablename__ = "project_inventory"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    description: Mapped[str] = mapped_column(String(500))
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    qty_received: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    qty_used: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    qty_returned: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    qty_balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 3),
        Computed("qty_received - qty_used - qty_returned", persisted=True),
    )
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)


class BalanceReturn(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "balance_returns"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    returned_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    returned_at: Mapped[datetime | None] = mapped_column(nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
