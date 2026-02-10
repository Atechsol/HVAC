import asyncio
import os
import logging
from datetime import datetime

from db.mongo import get_database
from core.security import get_password_hash

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("seed")

ENV = os.getenv("ENVIRONMENT", "dev")

DEV_USERS = [
    {
        "email": os.getenv("DEV_ADMIN_EMAIL"),
        "password": os.getenv("DEV_ADMIN_PASSWORD"),
        "full_name": "Dev Admin",
        "role": "super_admin",
    }
]


async def seed_dev_users():

    if ENV not in ["dev", "local"]:
        logger.warning("Seeding blocked outside dev/local environment")
        return

    db = await get_database()

    async with await db.client.start_session() as session:
        async with session.start_transaction():

            for user in DEV_USERS:

                if not user["email"] or not user["password"]:
                    logger.warning("Skipping user — missing env credentials")
                    continue

                exists = await db.users.find_one({"email": user["email"]})

                if exists:
                    logger.info(f"User exists: {user['email']}")
                    continue

                user_doc = {
                    "email": user["email"],
                    "full_name": user["full_name"],
                    "role": user["role"],
                    "hashed_password": get_password_hash(user["password"]),
                    "is_active": True,
                    "managed_teams": [],
                    "team_id": None,
                    "reporting_to": None,
                    "office_hours": {"start": "09:00", "end": "18:00"},
                    "required_hours": 8,
                    "base_salary": 0,
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow(),
                    "created_by": "seed_script"
                }

                await db.users.insert_one(user_doc, session=session)

                logger.info(f"Seeded user: {user['email']}")


if __name__ == "__main__":
    asyncio.run(seed_dev_users())
