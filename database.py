# ---------------------------------------------------------------------
# Database Configuration
# ---------------------------------------------------------------------
import os
from pymongo import MongoClient, ReturnDocument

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
matches_pairs  = db.matches_pairs


# Indexes (idempotent)
users.create_index([("email", 1)], unique=True)
users.create_index([("username", 1)])
profiles.create_index([("user_id", 1)], unique=True)
matches_pairs.create_index([("user1", 1), ("user2", 1)], unique=True)
matches_pairs.create_index([("week_id", 1)], unique=True)

def get_next_counter(name, num_users):
    """increaments and returns a persistent counter value"""
    result = db.counters.find_one_and_update(
        {"_id": name},
        {"$inc": {"value": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER
    )

    current_value = result["value"]
    if current_value >= num_users:
        db.counters.update_one({"_id": name}, {"$set": {"value": 0}})
        current_value=0

    return current_value
