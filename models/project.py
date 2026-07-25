import enum
import uuid
from datetime import datetime, date
from sqlalchemy import String, Boolean, Enum as SAEnum, ForeignKey, Text, Date
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class ProjectStatus(str, enum.Enum):
    onboarding = "onboarding"
    design = "design"
    procurement = "procurement"
    execution = "execution"
    commissioning = "commissioning"
    handover = "handover"
    closed = "closed"


class Project(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "projects"

    lead_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leads.id"))
    agreement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_agreements.id"), nullable=True, default=None
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"))
    project_name: Mapped[str] = mapped_column(String(255))
    site_address: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    project_manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, default=None
    )
    status: Mapped[ProjectStatus] = mapped_column(SAEnum(ProjectStatus), default=ProjectStatus.onboarding)
    advance_collected: Mapped[bool] = mapped_column(Boolean, default=False)
    shop_drawings_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(nullable=True, default=None)
    target_completion: Mapped[date | None] = mapped_column(Date, nullable=True, default=None)
    actual_completion: Mapped[datetime | None] = mapped_column(nullable=True, default=None)
    closed_at: Mapped[datetime | None] = mapped_column(nullable=True, default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(nullable=True, default=None)


class ProjectTeamMember(Base, UUIDMixin):
    __tablename__ = "project_team_members"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    role_in_project: Mapped[str | None] = mapped_column(String(100), nullable=True)
    added_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
