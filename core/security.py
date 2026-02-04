from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
from .config import settings
from typing import List, Optional

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ============= PASSWORD FUNCTIONS =============

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

# ============= JWT FUNCTIONS =============

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        return None

# ============= ROLE VALIDATION HELPERS (SMC ONLY) =============

VALID_ROLES = ["super_admin", "team_lead", "employee"]

def validate_role(role: str) -> bool:
    """Check if role is valid"""
    return role in VALID_ROLES

def has_permission(user_role: str, required_roles: List[str]) -> bool:
    """Check if user has required role permission"""
    return user_role in required_roles

def is_super_admin(user: dict) -> bool:
    """Check if user is super admin (CEO)"""
    return user.get("role") == "super_admin"

def is_team_lead(user: dict) -> bool:
    """Check if user is team lead"""
    return user.get("role") == "team_lead"

def is_employee(user: dict) -> bool:
    """Check if user is employee"""
    return user.get("role") == "employee"

def can_assign_tasks(user: dict) -> bool:
    """Check if user can assign tasks (Super Admin or Team Lead)"""
    return user.get("role") in ["super_admin", "team_lead"]

def can_approve_leave(user: dict) -> bool:
    """Check if user can approve leave (only Super Admin/CEO)"""
    return user.get("role") == "super_admin"

def can_view_all_performance(user: dict) -> bool:
    """Check if user can view numerical performance points (only CEO)"""
    return user.get("role") == "super_admin"