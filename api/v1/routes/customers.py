import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db.postgres import get_db
from api.v1.deps import require_read, require_write
from models.user import User
from schemas.customer import CustomerCreate, CustomerUpdate, CustomerOut
from schemas.common import ok
import services.customer_service as svc

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("")
async def list_customers(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("customers")),
):
    customers = await svc.list_customers(db)
    return ok([CustomerOut.model_validate(c).model_dump() for c in customers])


@router.post("", status_code=201)
async def create_customer(
    payload: CustomerCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("customers")),
):
    customer = await svc.create_customer(db, payload, user.id)
    return ok(CustomerOut.model_validate(customer).model_dump())


@router.get("/{customer_id}")
async def get_customer(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("customers")),
):
    customer = await svc.get_customer(db, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return ok(CustomerOut.model_validate(customer).model_dump())


@router.patch("/{customer_id}")
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write("customers")),
):
    customer = await svc.get_customer(db, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer = await svc.update_customer(db, customer, payload, user.id)
    return ok(CustomerOut.model_validate(customer).model_dump())


@router.get("/{customer_id}/projects")
async def customer_projects(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("customers")),
):
    customer = await svc.get_customer(db, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    # Phase 4 will populate this
    return ok([])


@router.get("/{customer_id}/service-calls")
async def customer_service_calls(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_read("customers")),
):
    customer = await svc.get_customer(db, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    # Phase 9 will populate this
    return ok([])
