import enum
import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import String, Text, Enum as SAEnum, ForeignKey, Numeric, Date, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class ActivityCategory(str, enum.Enum):
    supports = "supports"
    piping_copper = "piping_copper"
    piping_chw = "piping_chw"
    nitrogen_pressure = "nitrogen_pressure"
    ducting = "ducting"
    ac_installation = "ac_installation"
    air_terminals = "air_terminals"
    cabling = "cabling"
    commissioning = "commissioning"


class ActivityStatus(str, enum.Enum):
    not_started = "not_started"
    in_progress = "in_progress"
    completed = "completed"
    delayed = "delayed"


class ProjectScheduleActivity(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "project_schedule_activities"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    category: Mapped[ActivityCategory] = mapped_column(SAEnum(ActivityCategory))
    name: Mapped[str] = mapped_column(String(255))
    planned_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    completion_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    status: Mapped[ActivityStatus] = mapped_column(
        SAEnum(ActivityStatus), default=ActivityStatus.not_started
    )


class DailyProgressLog(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "daily_progress_logs"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    activity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_schedule_activities.id")
    )
    log_date: Mapped[date] = mapped_column(Date)
    logged_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    progress_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    work_done: Mapped[str | None] = mapped_column(Text, nullable=True)
    issues: Mapped[str | None] = mapped_column(Text, nullable=True)
    photos: Mapped[list | None] = mapped_column(JSONB, nullable=True)


class WeeklyReview(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "weekly_reviews"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id"))
    review_date: Mapped[date] = mapped_column(Date)
    scheduled_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    attendees: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    planned_vs_actual: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    action_items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
