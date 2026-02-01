from fastapi import APIRouter, HTTPException, Request
from typing import List, Optional
from datetime import datetime
from bson import ObjectId
from db.mongo import db
from slowapi import Limiter
from slowapi.util import get_remote_address
from models.user import UserCreate, UserUpdate, UserResponse, UserStats

# Initialize rate limiter for this router
limiter = Limiter(key_func=get_remote_address)

router = APIRouter(
    prefix="/users",
    tags=["users"],
    responses={404: {"description": "Not found"}},
)

@router.post("/", response_model=UserResponse)
@limiter.limit("10/minute")
async def createUser(request: Request, user: UserCreate):
    """Create a new user"""
    # Check if user with this email already exists
    existing_user = await db.users.find_one({"email": user.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this email already exists")

    user_dict = user.dict()
    user_dict["createdAt"] = datetime.utcnow()
    user_dict["updatedAt"] = datetime.utcnow()

    result = await db.users.insert_one(user_dict)
    created_user = await db.users.find_one({"_id": result.inserted_id})

    return UserResponse(**created_user)

@router.get("/", response_model=List[UserResponse])
@limiter.limit("20/minute")
async def getUsers(request: Request, skip: int = 0, limit: int = 10, activeOnly: bool = True):
    """Get all users with pagination"""
    query = {"isActive": True} if activeOnly else {}

    users = []
    cursor = db.users.find(query).skip(skip).limit(limit).sort("createdAt", -1)
    async for user in cursor:
        users.append(UserResponse(**user))

    return users

@router.get("/{user_id}", response_model=UserResponse)
@limiter.limit("30/minute")
async def getUser(request: Request, user_id: str):
    """Get a specific user by ID"""
    try:
        user_id_obj = ObjectId(user_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid user ID format")

    user = await db.users.find_one({"_id": user_id_obj})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserResponse(**user)

@router.put("/{user_id}", response_model=UserResponse)
@limiter.limit("10/minute")
async def updateUser(request: Request, user_id: str, user_update: UserUpdate):
    """Update a user"""
    try:
        user_id_obj = ObjectId(user_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid user ID format")

    # Check if user exists
    existing_user = await db.users.find_one({"_id": user_id_obj})
    if not existing_user:
        raise HTTPException(status_code=404, detail="User not found")

    # Check if email is being updated and if it's already taken
    if user_update.email and user_update.email != existing_user["email"]:
        email_exists = await db.users.find_one({"email": user_update.email, "_id": {"$ne": user_id_obj}})
        if email_exists:
            raise HTTPException(status_code=400, detail="Email already taken")

    # Prepare update data
    update_data = {k: v for k, v in user_update.dict().items() if v is not None}
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()

        result = await db.users.update_one(
            {"_id": user_id_obj},
            {"$set": update_data}
        )

        if result.modified_count == 0:
            raise HTTPException(status_code=400, detail="No changes made")

    # Return updated user
    updated_user = await db.users.find_one({"_id": user_id_obj})
    return UserResponse(**updated_user)

@router.delete("/{user_id}")
@limiter.limit("5/minute")
async def deleteUser(request: Request, user_id: str, softDelete: bool = True):
    """Delete a user (soft delete by default)"""
    try:
        user_id_obj = ObjectId(user_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid user ID format")

    user = await db.users.find_one({"_id": user_id_obj})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if softDelete:
        # Soft delete - mark as inactive
        result = await db.users.update_one(
            {"_id": user_id_obj},
            {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}}
        )
        return {"message": "User deactivated successfully"}
    else:
        # Hard delete
        result = await db.users.delete_one({"_id": user_id_obj})
        return {"message": "User permanently deleted"}

@router.get("/search/email/{email}", response_model=UserResponse)
@limiter.limit("20/minute")
async def getUserByEmail(request: Request, email: str):
    """Get user by email"""
    user = await db.users.find_one({"email": email, "isActive": True})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserResponse(**user)

@router.get("/stats/count", response_model=UserStats)
@limiter.limit("10/minute")
async def getUserStats(request: Request):
    """Get user statistics"""
    totalUsers = await db.users.count_documents({})
    activeUsers = await db.users.count_documents({"isActive": True})
    inactiveUsers = await db.users.count_documents({"isActive": False})

    return UserStats(
        totalUsers=totalUsers,
        activeUsers=activeUsers,
        inactiveUsers=inactiveUsers
    )