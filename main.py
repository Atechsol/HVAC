from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from contextlib import asynccontextmanager


from db.mongo import connect_to_mongo, close_mongo_connection, db
from core.config import settings
from api.v1.routes import auth, users, teams, attendance
from api.v1.routes import team_lead_projects, ceo_projects
from api.v1.routes import team_lead_tasks, employee_tasks
from api.v1.routes import employee_leave, team_lead_leave, ceo_leave
from api.v1.routes import activity, performance
from api.v1.routes import messages, notes
from api.v1.routes import agent_websocket

# Lifespan context manager for startup/shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await connect_to_mongo()
    yield
    # Shutdown
    await close_mongo_connection()

app = FastAPI(
    title="WorkNest EOS Backend",
    description="Strategic Marketing Co - Employee Operating System",
    version="1.0.0",
    lifespan=lifespan
)

# Rate limiting
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    return response

# Include routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(teams.router, prefix="/api/v1")
app.include_router(attendance.router, prefix="/api/v1")
app.include_router(team_lead_projects.router, prefix="/api/v1") 
app.include_router(ceo_projects.router, prefix="/api/v1") 
app.include_router(team_lead_tasks.router, prefix="/api/v1")
app.include_router(employee_tasks.router, prefix="/api/v1")
app.include_router(employee_leave.router, prefix="/api/v1") 
app.include_router(team_lead_leave.router, prefix="/api/v1")
app.include_router(ceo_leave.router, prefix="/api/v1")
app.include_router(activity.router, prefix="/api/v1") 
app.include_router(performance.router, prefix="/api/v1")
app.include_router(messages.router, prefix="/api/v1")  
app.include_router(notes.router, prefix="/api/v1")
app.include_router(agent_websocket.router, prefix="/api/v1")

# Health check endpoints
@app.get("/")
@limiter.limit("10/minute")
async def root(request: Request):
    """Root health check"""
    try:
        await db.client.admin.command('ping')
        db_status = "connected"
    except Exception as e:
        print(f"Health check error: {e}")
        db_status = "disconnected"
    
    return {
        "status": "ok" if db_status == "connected" else "error",
        "service": "WorkNest EOS Backend",
        "version": "1.0.0",
        "database": db_status
    }

@app.get("/health")
@limiter.limit("20/minute")
async def health_check(request: Request):
    """Detailed health check"""
    try:
        await db.client.admin.command('ping')
        return {
            "status": "healthy",
            "service": "WorkNest EOS",
            "environment": settings.ENVIRONMENT,
            "database": "connected"
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "WorkNest EOS",
                "error": str(e)
            }
        )