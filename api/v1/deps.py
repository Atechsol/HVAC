from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from db.postgres import get_db
from core.security import decode_access_token
from core.rbac import can_read, can_write
from models.user import User, UserRole
import uuid

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    user_id = payload.get("sub")
    result = await db.execute(
        select(User).where(User.id == uuid.UUID(user_id), User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


def require_read(module: str):
    async def dep(user: User = Depends(get_current_user)) -> User:
        if not can_read(user.role, module):
            raise HTTPException(status_code=403, detail=f"No read access to {module}")
        return user
    return dep


def require_write(module: str):
    async def dep(user: User = Depends(get_current_user)) -> User:
        if not can_write(user.role, module):
            raise HTTPException(status_code=403, detail=f"No write access to {module}")
        return user
    return dep


def require_roles(*roles: UserRole):
    async def dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient role")
        return user
    return dep