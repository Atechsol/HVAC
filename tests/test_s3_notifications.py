def test_project_daily_key_format():
    from core.s3 import project_daily_key
    key = project_daily_key("proj-123", "2026-05-03", "photo.jpg")
    assert key == "projects/proj-123/daily/2026-05-03/photo.jpg"


def test_notification_stubs_return_true():
    from core.notifications import send_whatsapp, send_email, send_sms
    assert send_whatsapp("group-1", "test message") is True
    assert send_email("user@example.com", "Subject", "Body") is True
    assert send_sms("+1234567890", "SMS text") is True


def test_s3_client_builds_without_error():
    import os
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
    os.environ.setdefault("JWT_SECRET", "s")
    os.environ.setdefault("JWT_REFRESH_SECRET", "r")
    os.environ.setdefault("S3_BUCKET", "test-bucket")
    os.environ.setdefault("S3_ACCESS_KEY", "key")
    os.environ.setdefault("S3_SECRET_KEY", "secret")
    from core.s3 import _client
    client = _client()
    assert client is not None
