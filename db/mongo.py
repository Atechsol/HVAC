from motor.motor_asyncio import AsyncIOMotorClient
from core.config import settings

class Database:
    client: AsyncIOMotorClient = None
    
db = Database()

# Export client for use in main.py health checks
client = db.client

async def get_database():
    """Get database instance"""
    return db.client[settings.DATABASE_NAME]

async def connect_to_mongo():
    """Connect to MongoDB"""
    global client
    try:
        db.client = AsyncIOMotorClient(settings.MONGODB_URI)
        client = db.client  # Update the exported client reference
        # Test connection
        await db.client.admin.command('ping')
        print(f"✅ Connected to MongoDB: {settings.DATABASE_NAME}")
    except Exception as e:
        print(f"❌ MongoDB connection failed: {e}")
        raise

async def close_mongo_connection():
    """Close MongoDB connection"""
    if db.client:
        db.client.close()
        print("✅ Closed MongoDB connection")