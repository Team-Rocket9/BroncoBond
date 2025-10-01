# ---------------------------------------------------------------------
# Database Configuration
# ---------------------------------------------------------------------
import os
from pymongo import MongoClient, ASCENDING

# Load environment
from dotenv import load_dotenv
load_dotenv()

# Database connection
MONGO_URI = os.getenv("MONGO_URI")
client = MongoClient(
    MONGO_URI,
    serverSelectionTimeoutMS=5000,
    connectTimeoutMS=5000,
    socketTimeoutMS=5000,
    waitQueueTimeoutMS=5000,
    wTimeoutMS=2500
)

try:
    client.admin.command("ping")
    print("[MongoDB] Connected.")
except Exception as e:
    print(f"[MongoDB] Connection issue: {e}")

db = client["broncoBondDB"]

# Collections
users    = db.users
profiles = db.profiles
messages = db.messages
matches  = db.matches

# Indexes (idempotent)
users.create_index([("email", ASCENDING)],    unique=True)
users.create_index([("username", ASCENDING)], unique=True)
profiles.create_index([("user_id", ASCENDING)], unique=True)
matches.create_index([("user1", ASCENDING), ("user2", ASCENDING)], unique=True)
