from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
import asyncio
from db.mongo import db, client
from dotenv import load_dotenv
from api.v1.routes.users import router as users_router
import os

load_dotenv()

WorkNext = FastAPI(
    title="WorkNext Backend API",
    description="Production-ready FastAPI backend with MongoDB",
    version="1.0.0"
)

# Include routers
WorkNext.include_router(users_router)

# Rate limiting
limiter = Limiter(key_func=get_remote_address)
WorkNext.state.limiter = limiter
WorkNext.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
WorkNext.add_middleware(SlowAPIMiddleware)

# CORS middleware
WorkNext.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Add your frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security headers middleware
@WorkNext.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    return response

# Trusted host middleware (for production)
if os.getenv("ENVIRONMENT") == "production":
    WorkNext.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["yourdomain.com", "*.yourdomain.com"]  # Replace with your actual domain
    )

async def check_db_connection():
    """Check MongoDB connection"""
    try:
        # Ping the database
        await client.admin.command('ping')
        return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False

@WorkNext.get("/")
@limiter.limit("10/minute")
async def health(request: Request):
    dbStatus = await check_db_connection()
    return {
        "status": "ok" if dbStatus else "error",
        "database": "connected" if dbStatus else "disconnected",
        "timestamp": "2026-02-01T00:00:00Z"  # Using current date from context
    }

@WorkNext.get("/health/db")
@limiter.limit("5/minute")
async def dbHealth(request: Request):
    """Dedicated database health check"""
    try:
        await client.admin.command('ping')
        # Get some basic stats
        stats = await db.command("dbStats")
        return {
            "status": "healthy",
            "database": db.name,
            "collections": stats.get("collections", 0),
            "objects": stats.get("objects", 0),
            "dataSize": stats.get("dataSize", 0)
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database unhealthy: {str(e)}")
