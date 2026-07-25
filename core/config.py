import os
from pydantic_settings import BaseSettings
from pydantic import ConfigDict, field_validator
from typing import Optional

class Settings(BaseSettings):
    model_config = ConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore"
    )
    # Database
    DATABASE_URL: str  # postgresql+asyncpg://user:pass@host/dbname

    @field_validator("DATABASE_URL")
    @classmethod
    def _use_asyncpg_driver(cls, v: str) -> str:
        # Managed Postgres providers (e.g. Render) hand out postgres:// / postgresql://
        if v.startswith("postgres://"):
            return "postgresql+asyncpg://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            return "postgresql+asyncpg://" + v[len("postgresql://"):]
        return v

    # JWT
    JWT_SECRET: str
    JWT_REFRESH_SECRET: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173"

    # S3
    S3_ENDPOINT: str = ""
    S3_BUCKET: str
    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    S3_REGION: str = "us-east-1"

    # WhatsApp
    WHATSAPP_API_URL: str = ""
    WHATSAPP_TOKEN: str = ""

    # Email (SMTP)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""

    # SMS
    SMS_API_KEY: str = ""
    SMS_SENDER_ID: str = ""

    # Accounting sync
    ACCOUNTING_WEBHOOK_SECRET: str = ""
    ACCOUNTING_API_URL: str = ""
    ACCOUNTING_API_KEY: str = ""

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"

    # Business rules (configurable thresholds)
    OVERDUE_ESCALATION_DAYS: int = 7
    QUOTATION_FOLLOWUP_DAYS: int = 3
    SCHEDULE_DEVIATION_THRESHOLD_PCT: float = 10.0
    AMC_RENEWAL_REMINDER_DAYS: int = 60

    # App
    ENVIRONMENT: str = "development"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",")]

settings = Settings()