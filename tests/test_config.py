import os
import pytest

def test_settings_defaults():
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
    os.environ.setdefault("JWT_SECRET", "test-secret")
    os.environ.setdefault("JWT_REFRESH_SECRET", "test-refresh")
    os.environ.setdefault("S3_BUCKET", "test-bucket")
    os.environ.setdefault("S3_ACCESS_KEY", "key")
    os.environ.setdefault("S3_SECRET_KEY", "secret")
    from core.config import Settings
    s = Settings()
    assert s.ALGORITHM == "HS256"
    assert s.OVERDUE_ESCALATION_DAYS == 7
    assert s.QUOTATION_FOLLOWUP_DAYS == 3
    assert s.SCHEDULE_DEVIATION_THRESHOLD_PCT == 10.0
    assert s.AMC_RENEWAL_REMINDER_DAYS == 60

def test_cors_origins_list_splits_on_comma():
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://x:x@localhost/x"
    os.environ["JWT_SECRET"] = "s"
    os.environ["JWT_REFRESH_SECRET"] = "r"
    os.environ["S3_BUCKET"] = "b"
    os.environ["S3_ACCESS_KEY"] = "k"
    os.environ["S3_SECRET_KEY"] = "sk"
    os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://localhost:3000"
    from core.config import Settings
    s = Settings()
    assert len(s.cors_origins_list) == 2
    assert "http://localhost:5173" in s.cors_origins_list
