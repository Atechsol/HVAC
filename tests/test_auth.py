import pytest
import uuid
from core.security import hash_password, verify_password, create_access_token, decode_access_token


def test_hash_and_verify_password():
    hashed = hash_password("secret123")
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_create_and_decode_token():
    token = create_access_token({"sub": str(uuid.uuid4()), "role": "system_admin"})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["role"] == "system_admin"


def test_invalid_token_returns_none():
    assert decode_access_token("not-a-real-token") is None


def test_rbac_can_read():
    from core.rbac import can_read
    from models.user import UserRole
    assert can_read(UserRole.system_admin, "leads") is True
    assert can_read(UserRole.management, "leads") is True  # management reads *
    assert can_read(UserRole.service_engineer, "leads") is False  # no lead access


def test_rbac_can_write():
    from core.rbac import can_write
    from models.user import UserRole
    assert can_write(UserRole.system_admin, "anything") is True
    assert can_write(UserRole.management, "leads") is False  # management read-only
    assert can_write(UserRole.sales_engineer, "leads") is True
    assert can_write(UserRole.finance_officer, "leads") is False
