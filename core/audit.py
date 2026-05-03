from sqlalchemy.ext.asyncio import AsyncSession
from models.audit import AuditLog, AuditAction
import uuid


async def log_action(
    db: AsyncSession,
    entity_type: str,
    entity_id: uuid.UUID,
    action: AuditAction,
    changed_by: uuid.UUID,
    previous_value: dict | None = None,
    new_value: dict | None = None,
    ip_address: str | None = None,
) -> None:
    entry = AuditLog(
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        changed_by=changed_by,
        previous_value=previous_value,
        new_value=new_value,
        ip_address=ip_address,
    )
    db.add(entry)
    # Caller commits — log_action only stages the row
