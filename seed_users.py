import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

# Add parent directory to path for proper imports
sys.path.append(str(Path(__file__).parent))

from db.mongo import connect_to_mongo, close_mongo_connection, get_database
from core.security import get_password_hash
from core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("seed")


def get_admin_user():
    """
    Get Admin user credentials from environment or use defaults.
    """
    admin_email = getattr(settings, "ADMIN_EMAIL", None) 
    admin_password = getattr(settings, "ADMIN_PASSWORD", None) 
    admin_name = getattr(settings, "ADMIN_NAME", None) 
    
    return {
        "email": admin_email,
        "password": admin_password,
        "full_name": admin_name,
        "role": "super_admin",
    }


async def seed_admin():
    """
    Seed the Admin (super_admin) user.
    Idempotent - safe to run multiple times.
    """
    logger.info(f"🌱 Starting Admin user seeding")
    logger.info(f"   Environment: {settings.ENVIRONMENT}")
    
    try:
        # Step 1: Initialize database connection
        logger.info("📡 Connecting to MongoDB...")
        await connect_to_mongo()
        
        # Step 2: Get database instance
        db = await get_database()
        
        # Step 3: Get Admin user details
        admin_user = get_admin_user()
        
        # Validate required fields
        if not admin_user.get("email") or not admin_user.get("password"):
            logger.error("❌ Admin email/password not configured")
            return
        
        # Step 4: Check if Admin already exists
        exists = await db.users.find_one({"email": admin_user["email"]})
        
        if exists:
            logger.info(f"✓ Admin user already exists: {admin_user['email']}")
            logger.info(f"   Name: {exists.get('full_name')}")
            logger.info(f"   Role: {exists.get('role')}")
            logger.info(f"   Created: {exists.get('created_at')}")
            return
        
        # Step 5: Create Admin user document
        async with await db.client.start_session() as session:
            async with session.start_transaction():
                
                admin_doc = {
                    "email": admin_user["email"],
                    "full_name": admin_user["full_name"],
                    "role": admin_user["role"],
                    "hashed_password": get_password_hash(admin_user["password"]),
                    "is_active": True,
                    "managed_teams": [],
                    "team_id": None,
                    "reporting_to": None,
                    "office_hours": {
                        "start": "09:00",
                        "end": "18:00"
                    },
                    "required_hours": 8.0,
                    "base_salary": 0.0,
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow(),
                    "created_by": "seed_script"
                }
                
                # Insert Admin user
                result = await db.users.insert_one(admin_doc, session=session)
                
                logger.info("=" * 60)
                logger.info(f"✅ Admin user created successfully!")
                logger.info(f"   • Email: {admin_user['email']}")
                logger.info(f"   • Name: {admin_user['full_name']}")
                logger.info(f"   • Role: {admin_user['role']}")
                logger.info(f"   • ID: {result.inserted_id}")
                logger.info(f"   • Environment: {settings.ENVIRONMENT}")
                logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"❌ Admin seeding failed: {str(e)}", exc_info=True)
        raise
    
    finally:
        # Step 6: Always close connection
        logger.info("🔌 Closing database connection...")
        await close_mongo_connection()


async def verify_admin():
    """
    Verify Admin user exists in database.
    Run: python seed_users.py --verify
    """
    try:
        await connect_to_mongo()
        db = await get_database()
        
        admin_user = await db.users.find_one({"role": "super_admin"})
        
        if admin_user:
            logger.info("=" * 60)
            logger.info("✅ Admin user found:")
            logger.info(f"   • Email: {admin_user.get('email')}")
            logger.info(f"   • Name: {admin_user.get('full_name')}")
            logger.info(f"   • Role: {admin_user.get('role')}")
            logger.info(f"   • Active: {admin_user.get('is_active')}")
            logger.info(f"   • Created: {admin_user.get('created_at')}")
            logger.info("=" * 60)
        else:
            logger.warning("⚠️  No Admin user found in database")
        
    except Exception as e:
        logger.error(f"❌ Verification failed: {e}")
    finally:
        await close_mongo_connection()


if __name__ == "__main__":
    # Support for verification mode
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        asyncio.run(verify_admin())
    else:
        asyncio.run(seed_admin())