import enum
import uuid
from datetime import datetime
from sqlalchemy import String, Text, Enum as SAEnum, ForeignKey, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class HandoverDocType(str, enum.Enum):
    as_built_drawing = "as_built_drawing"
    equipment_manual = "equipment_manual"
    warranty_cert = "warranty_cert"
    test_report = "test_report"
    commissioning_report = "commissioning_report"
    other = "other"


class HandoverDocument(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "handover_documents"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    type: Mapped[HandoverDocType] = mapped_column(SAEnum(HandoverDocType))
    title: Mapped[str] = mapped_column(String(255))
    s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    uploaded_at: Mapped[datetime | None] = mapped_column(nullable=True)


class HandoverRecord(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "handover_records"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    final_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True
    )
    handover_doc_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(nullable=True)
    balance_materials_reconciled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class MaterialReconciliationReport(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "material_reconciliation_reports"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    prepared_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
