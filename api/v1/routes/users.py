from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from datetime import datetime
from bson import ObjectId
from db.mongo import get_database
from core.security import get_password_hash
from schemas.user import UserCreate, UserUpdate, UserResponse
from models.user import OfficeHours
from api.v1.deps import get_current_super_admin, get_current_user
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/users", tags=["User Management"])

@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    Create a new user (Only Super Admin)
    """
    # Check if user with this email already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists"
        )
    
    # Prepare user data
    user_dict = user_data.model_dump(exclude={"password"})
    user_dict["hashed_password"] = get_password_hash(user_data.password)
    user_dict["created_at"] = now_ist()
    user_dict["updated_at"] = now_ist()
    user_dict["created_by"] = str(current_user["_id"])
    user_dict["managed_teams"] = []
    
    # ✅ ADD MISSING DEFAULTS
    user_dict["is_active"] = True  # Default to active
    
    # Set default office hours if not provided
    if not user_dict.get("office_hours"):
        user_dict["office_hours"] = {"start": "09:00", "end": "18:00"}
    
    # Set default required_hours if not provided
    if not user_dict.get("required_hours"):
        user_dict["required_hours"] = 8.0
    
    # Set default base_salary if not provided
    if not user_dict.get("base_salary"):
        user_dict["base_salary"] = 0.0
    
    # Set team_id and reporting_to to None if not provided
    if "team_id" not in user_dict:
        user_dict["team_id"] = None
    if "reporting_to" not in user_dict:
        user_dict["reporting_to"] = None
    
    # Insert user
    result = await db.users.insert_one(user_dict)
    created_user = await db.users.find_one({"_id": result.inserted_id})
    
    # Create audit log
    try:
        await db.audit_logs.insert_one({
            "user_id": str(current_user["_id"]),
            "user_name": current_user["full_name"],
            "user_email": current_user["email"],
            "user_role": current_user["role"],
            "action_type": "user_created",
            "action_description": f"Created new user: {created_user['full_name']} ({created_user['email']})",
            "timestamp": now_ist(),
            "metadata": {
                "new_user_id": str(created_user["_id"]),
                "new_user_email": created_user["email"],
                "new_user_role": created_user["role"]
            }
        })
    except Exception as e:
        print(f"⚠️ Failed to create audit log: {e}")
    
    return UserResponse(
        id=str(created_user["_id"]),
        email=created_user["email"],
        full_name=created_user["full_name"],
        role=created_user["role"],
        is_active=created_user.get("is_active", True),  
        office_hours=OfficeHours(**created_user["office_hours"]),
        required_hours=created_user.get("required_hours", 8.0),
        base_salary=created_user.get("base_salary", 0.0),
        team_id=created_user.get("team_id"),
        reporting_to=created_user.get("reporting_to"),
        managed_teams=created_user.get("managed_teams", []),
        created_at=created_user["created_at"]
    )
    
@router.get("/", response_model=List[UserResponse])
async def get_all_users(
    skip: int = 0,
    limit: int = 100,
    role: str = None,
    active_only: bool = True,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get all users with filters
    - Super Admin: Can see all users
    - Team Lead: Can see only their team members
    - Employee: Can see only themselves
    """
    query = {}
    
    # Apply role-based filtering
    if current_user["role"] == "employee":
        # Employees can only see themselves
        query["_id"] = current_user["_id"]
    elif current_user["role"] == "team_lead":
        # Team leads can see their team members
        query["$or"] = [
            {"team_id": {"$in": current_user.get("managed_teams", [])}},
            {"_id": current_user["_id"]}
        ]
    # Super admin can see all users (no additional filter)
    
    # Apply additional filters
    if active_only:
        query["is_active"] = True
    if role:
        query["role"] = role
    
    # Fetch users
    users = []
    cursor = db.users.find(query).skip(skip).limit(limit).sort("created_at", -1)
    async for user in cursor:
        users.append(UserResponse(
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
        ))
    
    return users

@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get a specific user by ID
    """
    try:
        user_id_obj = ObjectId(user_id)
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID format"
        )
    
    # Check permissions
    if current_user["role"] == "employee" and str(current_user["_id"]) != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own profile"
        )
    
    user = await db.users.find_one({"_id": user_id_obj})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return UserResponse(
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

@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    user_update: UserUpdate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    Update a user (Only Super Admin)
    """
    try:
        user_id_obj = ObjectId(user_id)
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID format"
        )
    
    # Check if user exists
    existing_user = await db.users.find_one({"_id": user_id_obj})
    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    # Prepare update data
    update_data = {k: v for k, v in user_update.model_dump().items() if v is not None}

    # ✅ Check if email is being updated and if it's already taken
    if "email" in update_data:
        email_exists = await db.users.find_one({
            "email": update_data["email"],
            "_id": {"$ne": user_id_obj}  # Exclude current user
        })
        if email_exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already exists"
            )
    
    # Prepare update data
    update_data = {k: v for k, v in user_update.model_dump().items() if v is not None}
    if update_data:
        update_data["updated_at"] = now_ist()
        
        result = await db.users.update_one(
            {"_id": user_id_obj},
            {"$set": update_data}
        )
        
        if result.modified_count == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No changes made"
            )
    
    # Return updated user
    updated_user = await db.users.find_one({"_id": user_id_obj})
    
    return UserResponse(
        id=str(updated_user["_id"]),
        email=updated_user["email"],
        full_name=updated_user["full_name"],
        role=updated_user["role"],
        is_active=updated_user["is_active"],
        office_hours=OfficeHours(**updated_user.get("office_hours", {"start": "09:00", "end": "18:00"})),
        required_hours=updated_user.get("required_hours", 8.0),
        base_salary=updated_user.get("base_salary", 0.0),
        team_id=updated_user.get("team_id"),
        reporting_to=updated_user.get("reporting_to"),
        managed_teams=updated_user.get("managed_teams", []),
        created_at=updated_user.get("created_at", now_ist())
    )

@router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    soft_delete: bool = True,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    Delete a user (Only Super Admin)
    - soft_delete=True: Mark as inactive
    - soft_delete=False: Permanently delete
    """
    try:
        user_id_obj = ObjectId(user_id)
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID format"
        )
    
    user = await db.users.find_one({"_id": user_id_obj})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    if soft_delete:
        # Soft delete - mark as inactive
        await db.users.update_one(
            {"_id": user_id_obj},
            {"$set": {"is_active": False, "updated_at": now_ist()}}
        )
        return {"message": "User deactivated successfully"}
    else:
        # Hard delete
        await db.users.delete_one({"_id": user_id_obj})
        return {"message": "User permanently deleted"}