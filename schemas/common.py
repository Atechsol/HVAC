from pydantic import BaseModel
from typing import Generic, TypeVar, Any

T = TypeVar("T")


def ok(data: Any) -> dict:
    return {"success": True, "data": data}


def err(msg: str) -> dict:
    return {"success": False, "error": msg}
