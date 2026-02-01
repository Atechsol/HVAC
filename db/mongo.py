from motor.motor_asyncio import AsyncIOMotorClient
import os
from urllib.parse import urlparse

# Get MongoDB URI from environment
mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/worknext")

# Parse the URI to extract database name
parsed_uri = urlparse(mongodb_uri)
database_name = parsed_uri.path.lstrip('/') if parsed_uri.path else "worknext"

client = AsyncIOMotorClient(mongodb_uri)
db = client[database_name]
