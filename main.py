from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import settings
from db.postgres import engine
from models.base import Base
from api.v1.routes import (
    auth, customers, leads, bod_boq, quotations,
    agreements, invoices, projects, shop_drawings,
    procurement, inventory, site_execution, handover, service,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.ENVIRONMENT == "development":
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="HVAC Operations API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(customers.router, prefix="/api/v1")
app.include_router(leads.router, prefix="/api/v1")
app.include_router(bod_boq.router, prefix="/api/v1")
app.include_router(quotations.router, prefix="/api/v1")
app.include_router(agreements.router, prefix="/api/v1")
app.include_router(invoices.router, prefix="/api/v1")
app.include_router(projects.router, prefix="/api/v1")
app.include_router(shop_drawings.router, prefix="/api/v1")
app.include_router(procurement.router, prefix="/api/v1")
app.include_router(inventory.router, prefix="/api/v1")
app.include_router(site_execution.router, prefix="/api/v1")
app.include_router(handover.router, prefix="/api/v1")
app.include_router(service.router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok"}