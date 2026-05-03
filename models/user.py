# Backend/models/user.py

import uuid
import enum
from datetime import datetime
from sqlalchemy import String, Boolean, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base, UUIDMixin, TimestampMixin


class UserRole(str, enum.Enum):
    marketing_executive = "marketing_executive"
    sales_engineer = "sales_engineer"
    finance_officer = "finance_officer"
    project_manager = "project_manager"
    site_manager = "site_manager"
    service_engineer = "service_engineer"
    service_coordinator = "service_coordinator"
    management = "management"
    system_admin = "system_admin"


class UserTeam(str, enum.Enum):
    marketing = "marketing"
    sales = "sales"
    finance = "finance"
    project = "project"
    service = "service"
    management = "management"
    it = "it"


class User(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(50))
    role: Mapped[UserRole] = mapped_column(SAEnum(UserRole))
    team: Mapped[UserTeam] = mapped_column(SAEnum(UserTeam))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)