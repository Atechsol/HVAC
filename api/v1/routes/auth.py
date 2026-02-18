from fastapi import APIRouter, Depends, HTTPException, status, Request
from db.mongo import get_database
from core.security import verify_password, create_access_token
from schemas.user import UserLogin, UserResponse, Token
from models.user import OfficeHours
from datetime import datetime
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/login", response_model=Token)
async def login(user_data: UserLogin, request: Request, db = Depends(get_database)):
    user = await db.users.find_one({"email": user_data.email})
    
    if not user or not verify_password(user_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    
    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled"
        )
    
    access_token = create_access_token(data={"sub": str(user["_id"]), "role": user["role"]})
    
    # ==================== CREATE AUDIT LOG FOR LOGIN ====================
    try:
        await db.audit_logs.insert_one({
            "user_id": str(user["_id"]),
            "user_name": user["full_name"],
            "user_email": user["email"],
            "user_role": user["role"],
            "action_type": "login",
            "action_description": f"{user['full_name']} logged in successfully",
            "ip_address": request.client.host if hasattr(request, 'client') and request.client else "unknown",
            "timestamp": now_ist(),
            "metadata": {
                "email": user["email"],
                "role": user["role"]
            }
        })
    except Exception as e:
        # Don't fail login if audit log fails
        print(f"⚠️ Failed to create audit log: {e}")
    # ==================== END OF AUDIT LOG ====================
    
    # Prepare user response
    user_response = UserResponse(
        id=str(user["_id"]),
        email=user["email"],
        full_name=user["full_name"],
        role=user["role"],
        is_active=user["is_active"],
        office_hours=OfficeHours(**user.get("office_hours", {"start": "09:00", "end": "18:00"})),
        required_hours=user.get("required_hours", 8.0),
        base_salary=user.get("base_salary", 0.0),
        team_id=user.get("team_id"),
        reporting_to=user.get("reporting_to"),
        managed_teams=user.get("managed_teams", []),
        created_at=user.get("created_at", now_ist())
    )
    
    return Token(
        access_token=access_token,
        token_type="bearer",
        user=user_response
    )

@router.post("/logout")
async def logout():
    return {"message": "Logged out successfully"}