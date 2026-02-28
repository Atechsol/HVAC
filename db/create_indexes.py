"""
Create database indexes for optimal query performance
"""

import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def create_all_indexes():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    db = client.worknest
    
    print("📊 Creating indexes for optimal performance...")
    
    # ============================================
    # MESSAGES COLLECTION INDEXES
    # ============================================
    print("Creating message indexes...")
    
    # For sender/receiver queries
    await db.messages.create_index([("from_user", 1)])
    await db.messages.create_index([("to_user", 1)])
    
    # For conversation queries
    await db.messages.create_index([
        ("from_user", 1),
        ("to_user", 1),
        ("created_at", -1)
    ])
    
    # For read/unread status
    await db.messages.create_index([("is_read", 1)])
    
    # For context queries
    await db.messages.create_index([("task_id", 1)])
    await db.messages.create_index([("project_id", 1)])
    await db.messages.create_index([("leave_request_id", 1)])
    
    # For thread queries
    await db.messages.create_index([("parent_id", 1)])
    
    print("✅ Message indexes created")
    
    # ============================================
    # USERS COLLECTION INDEXES
    # ============================================
    print("Creating user indexes...")
    
    await db.users.create_index([("_id", 1)])
    await db.users.create_index([("email", 1)], unique=True)
    await db.users.create_index([("role", 1)])
    await db.users.create_index([("team_id", 1)])
    await db.users.create_index([("is_active", 1)])
    
    print("✅ User indexes created")
    
    # ============================================
    # TASKS COLLECTION INDEXES
    # ============================================
    print("Creating task indexes...")
    
    await db.tasks.create_index([("assigned_to", 1)])
    await db.tasks.create_index([("project_id", 1)])
    await db.tasks.create_index([("status", 1)])
    await db.tasks.create_index([("due_date", 1)])
    
    # Compound index for task queries
    await db.tasks.create_index([
        ("assigned_to", 1),
        ("status", 1),
        ("due_date", 1)
    ])
    
    print("✅ Task indexes created")
    
    # ============================================
    # PROJECTS COLLECTION INDEXES
    # ============================================
    print("Creating project indexes...")
    
    await db.projects.create_index([("team_id", 1)])
    await db.projects.create_index([("status", 1)])
    await db.projects.create_index([("created_by", 1)])
    
    print("✅ Project indexes created")
    
    # ============================================
    # LEAVE REQUESTS COLLECTION INDEXES
    # ============================================
    print("Creating leave request indexes...")
    
    await db.leave_requests.create_index([("employee_id", 1)])
    await db.leave_requests.create_index([("team_lead_id", 1)])
    await db.leave_requests.create_index([("status", 1)])
    await db.leave_requests.create_index([("start_date", 1), ("end_date", 1)])
    await db.leave_requests.create_index([("leave_type", 1)])
    
    # Compound index for calendar queries
    await db.leave_requests.create_index([
        ("status", 1),
        ("start_date", 1),
        ("end_date", 1)
    ])
    
    print("✅ Leave request indexes created")
    
    # ============================================
    # PUBLIC HOLIDAYS COLLECTION INDEXES
    # ============================================
    print("Creating holiday indexes...")
    
    await db.public_holidays.create_index([("date", 1)])
    await db.public_holidays.create_index([("is_active", 1)])
    await db.public_holidays.create_index([("is_optional", 1)])
    
    # Compound index for calendar queries
    await db.public_holidays.create_index([
        ("date", 1),
        ("is_active", 1)
    ])
    
    print("✅ Holiday indexes created")
    
    # ============================================
    # LEAVE BALANCES COLLECTION INDEXES
    # ============================================
    print("Creating leave balance indexes...")
    
    await db.leave_balances.create_index([
        ("user_id", 1),
        ("year", 1)
    ], unique=True)
    
    print("✅ Leave balance indexes created")
    
    print("\n🎉 All indexes created successfully!")
    print("Your database is now optimized for high-performance queries!")
    
    client.close()

if __name__ == "__main__":
    asyncio.run(create_all_indexes())