import uuid
from pydantic import BaseModel, EmailStr
from typing import Optional
from models.customer import CustomerType


class CustomerCreate(BaseModel):
    name: str
    type: CustomerType
    contact_name: str
    email: Optional[str] = None
    phone: str
    address: Optional[str] = None
    whatsapp_group_id: Optional[str] = None


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[CustomerType] = None
    contact_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    whatsapp_group_id: Optional[str] = None


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    type: CustomerType
    contact_name: str
    email: Optional[str]
    phone: str
    address: Optional[str]
    whatsapp_group_id: Optional[str]

    model_config = {"from_attributes": True}
