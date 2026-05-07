import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.customer import Customer
from schemas.customer import CustomerCreate, CustomerUpdate
from core.audit import log_action
from models.audit import AuditAction


async def create_customer(db: AsyncSession, payload: CustomerCreate, created_by: uuid.UUID) -> Customer:
    customer = Customer(**payload.model_dump())
    db.add(customer)
    await db.flush()
    await log_action(db, "customers", customer.id, AuditAction.created, created_by,
                     new_value=payload.model_dump())
    await db.commit()
    await db.refresh(customer)
    return customer


async def list_customers(db: AsyncSession) -> list[Customer]:
    result = await db.execute(
        select(Customer).where(Customer.deleted_at.is_(None)).order_by(Customer.created_at.desc())
    )
    return list(result.scalars().all())


async def get_customer(db: AsyncSession, customer_id: uuid.UUID) -> Customer | None:
    result = await db.execute(
        select(Customer).where(Customer.id == customer_id, Customer.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


async def update_customer(
    db: AsyncSession, customer: Customer, payload: CustomerUpdate, changed_by: uuid.UUID
) -> Customer:
    prev = {k: getattr(customer, k) for k in payload.model_fields_set}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    await log_action(db, "customers", customer.id, AuditAction.updated, changed_by,
                     previous_value=prev, new_value=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(customer)
    return customer
