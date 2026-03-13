# Backend/main.py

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
from api.v1.routes import leave_policy, leave_calendar
from api.v1.routes import employee_leave, team_lead_leave, ceo_leave
from api.v1.routes import activity, performance
from api.v1.routes import messages, notes
from api.v1.routes import agent_websocket

# ============= ADD THESE IMPORTS =============
from websocket.message_websocket_manager import manager as message_manager
from websocket.heartbeat_service import HeartbeatService

# Initialize heartbeat service
heartbeat_service = None
# ============================================

# Lifespan context manager for startup/shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ============= MODIFY STARTUP SECTION =============
    # Startup
    await connect_to_mongo()
    print("✅ Connected to MongoDB")
    print(f"✅ Environment: {settings.ENVIRONMENT}")
    print(f"✅ Database: {db.client.get_database().name}")
    
    # Start heartbeat service for WebSocket connections
    global heartbeat_service
    heartbeat_service = HeartbeatService(
        connection_manager=message_manager,
        ping_interval=30,  # Ping every 30 seconds
        timeout_minutes=5   # Disconnect after 5 minutes inactivity
    )
    await heartbeat_service.start()
    print("✅ WebSocket Heartbeat Service started")
    # ================================================
    
    yield
    
    # ============= MODIFY SHUTDOWN SECTION =============
    # Shutdown
    if heartbeat_service:
        await heartbeat_service.stop()
        print("✅ WebSocket Heartbeat Service stopped")
    
    await close_mongo_connection()
    print("✅ Closed MongoDB connection")
    # ==================================================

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

@app.middleware("http")
async def handle_proxy_and_cors(request: Request, call_next):
    """
    Universal middleware to handle:
    1. Reverse proxy headers (X-Forwarded-*)
    2. CORS for mixed HTTP/HTTPS environments
    """
    # Handle proxy headers from Nginx/Cloudflare/etc
    forwarded_proto = (
        request.headers.get("X-Forwarded-Proto") or 
        request.headers.get("X-Forwarded-Protocol") or
        request.headers.get("CloudFront-Forwarded-Proto")
    )
    forwarded_host = request.headers.get("X-Forwarded-Host") or request.headers.get("Host")
    
    # Update request scope with proxy information
    if forwarded_proto:
        request.scope["scheme"] = forwarded_proto
    
    if forwarded_host:
        port = 443 if forwarded_proto == "https" else 80
        request.scope["server"] = (forwarded_host, port)
    
    # Process request
    response = await call_next(request)
    
    # Enhanced CORS handling
    origin = request.headers.get("origin")
    if origin:
        # Check if origin is allowed (with smart matching)
        allowed = False
        for allowed_origin in settings.cors_origins_list:
            if origin == allowed_origin:
                allowed = True
                break
            # Also allow if domain matches but protocol differs
            origin_domain = origin.replace("https://", "").replace("http://", "")
            allowed_domain = allowed_origin.replace("https://", "").replace("http://", "")
            if origin_domain == allowed_domain:
                allowed = True
                break
        
        if allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Requested-With"
    
    return response

# ==================== INCLUDE ROUTERS ====================

# Authentication & Users
app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")

# Teams & Attendance
app.include_router(teams.router, prefix="/api/v1")
app.include_router(attendance.router, prefix="/api/v1")

# Projects (Team Lead & CEO)
app.include_router(team_lead_projects.router, prefix="/api/v1") 
app.include_router(ceo_projects.router, prefix="/api/v1") 

# Tasks (Team Lead & Employee)
app.include_router(team_lead_tasks.router, prefix="/api/v1")
app.include_router(employee_tasks.router, prefix="/api/v1")

# Leave Management (Employee, Team Lead, CEO)
app.include_router(leave_policy.router, prefix="/api/v1")  
app.include_router(leave_calendar.router, prefix="/api/v1")

app.include_router(employee_leave.router, prefix="/api/v1") 
app.include_router(team_lead_leave.router, prefix="/api/v1")
app.include_router(ceo_leave.router, prefix="/api/v1")

# Activity Tracking & Performance
app.include_router(activity.router, prefix="/api/v1") 
app.include_router(performance.router, prefix="/api/v1")

# Communication
app.include_router(messages.router, prefix="/api/v1")  
app.include_router(notes.router, prefix="/api/v1")

# WebSocket for Desktop Agent 
app.include_router(agent_websocket.router, prefix="/api/v1")

# ==================== HEALTH CHECK ENDPOINTS ====================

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
        "database": db_status,
        "timezone": "IST (UTC+5:30)"
    }

@app.get("/health")
@limiter.limit("20/minute")
async def health_check(request: Request):
    """Detailed health check"""
    try:
        await db.client.admin.command('ping')
        
        # Check activity_sessions collection
        activity_count = await db.get_database().activity_sessions.count_documents({})
        
        # ============= ADD WEBSOCKET STATS =============
        # Get WebSocket connection stats
        ws_stats = message_manager.get_connection_stats()
        heartbeat_stats = heartbeat_service.get_heartbeat_stats() if heartbeat_service else {}
        # =============================================
        
        return {
            "status": "healthy",
            "service": "WorkNest EOS",
            "version": "1.0.0",
            "environment": settings.ENVIRONMENT,
            "database": "connected",
            "timezone": "IST (UTC+5:30)",
            "collections": {
                "activity_sessions": activity_count
            },
            # ============= ADD THESE =============
            "websocket": {
                "connections": ws_stats,
                "heartbeat": heartbeat_stats
            }
            # ====================================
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

@app.get("/api/v1/info")
@limiter.limit("20/minute")
async def api_info(request: Request):
    """API information and available endpoints"""
    return {
        "service": "WorkNest EOS Backend",
        "version": "1.0.0",
        "timezone": "IST (UTC+5:30)",
        "endpoints": {
            "auth": "/api/v1/auth",
            "users": "/api/v1/users",
            "teams": "/api/v1/teams",
            "attendance": "/api/v1/attendance",
            "activity": "/api/v1/activity",
            "performance": "/api/v1/performance",
            "messages": "/api/v1/messages",  # ← Messages API
            "websocket": "ws://your-domain/api/v1/messages/ws/<JWT_TOKEN>",  # ← Updated
            "agent_websocket": "ws://your-domain/api/v1/agent/ws?token=<JWT>"
        },
        "docs": {
            "swagger": "/docs",
            "redoc": "/redoc"
        }
    }