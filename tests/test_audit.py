import pytest
import uuid
from models.audit import AuditAction
from core.audit import log_action


def test_audit_action_enum_values():
    """Verify all required enum values exist."""
    assert AuditAction.created == "created"
    assert AuditAction.updated == "updated"
    assert AuditAction.deleted == "deleted"
    assert AuditAction.status_changed == "status_changed"
    assert AuditAction.approved == "approved"
    assert AuditAction.rejected == "rejected"


def test_log_action_is_coroutine():
    """log_action must be an async function."""
    import asyncio
    assert asyncio.iscoroutinefunction(log_action)


def test_audit_log_model_has_required_fields():
    """Verify AuditLog has all required columns."""
    from models.audit import AuditLog
    columns = {col.name for col in AuditLog.__table__.columns}
    required = {"id", "entity_type", "entity_id", "action", "changed_by",
                "previous_value", "new_value", "ip_address", "created_at"}
    assert required.issubset(columns)
