# ---------------------------------------------------------------------
# Database Configuration
# ---------------------------------------------------------------------
import os
from pymongo import MongoClient, ReturnDocument, errors
from dotenv import load_dotenv

load_dotenv()

# Detect test environment (set TESTING=1 in pytest)
TESTING = os.getenv("TESTING") == "1"

# ---------------------------------------------------------------------
# MongoDB Connection
# ---------------------------------------------------------------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("DB_NAME", "broncoBondDB")

# Connect unless we’re in test mode (tests will mock 'database')
if not TESTING:
    try:
        client = MongoClient(
            MONGO_URI,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=5000,
            waitQueueTimeoutMS=5000,
            wTimeoutMS=2500
        )
        client.admin.command("ping")
        print("[MongoDB] Connected.")
    except Exception as e:
        print(f"[MongoDB] Connection issue: {e}")
else:
    # Fake a client for testing (no real DB)
    client = MongoClient(MONGO_URI, connect=False)
    print("[MongoDB] TESTING mode — no DB operations will run.")

db = client[DB_NAME]

# ---------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------
users = db.users
profiles = db.profiles
messages = db.messages
matches_pairs = db.matches_pairs
matches_groups = db.matches_groups
tokens = db.tokens

# ---------------------------------------------------------------------
# Indexes (idempotent)
# ---------------------------------------------------------------------
if not TESTING:
    try:
        # These will only be created in dev/prod
        users.create_index([("email", 1)], name="email_1", unique=True)
        users.create_index([("username", 1)], name="username_1", unique=True)
        profiles.create_index([("user_id", 1)], name="user_id_1", unique=True)
        matches_pairs.create_index(
            [("user1_id", 1), ("user2_id", 1)], name="user_pair_1", unique=True
        )
        matches_pairs.create_index([("week_id", 1)], name="week_id_1")
        matches_groups.create_index([("week_id", 1)], name="groups_week_id_1")
        matches_groups.create_index([("user_ids", 1)], name="groups_user_ids_1")
        tokens.create_index([("token", 1)], name="token_1", unique=True)
        tokens.create_index([("expires_at", 1)], name="expires_at_1")
    except errors.OperationFailure as e:
        print(f"[MongoDB] Index creation skipped: {e}")

# ---------------------------------------------------------------------
# Counter utility
# ---------------------------------------------------------------------
def get_next_counter(name, num_users):
    """Increments and returns a persistent counter value, cycling to 0 after reaching num_users."""
    result = db.counters.find_one_and_update(
        {"_id": name},
        {"$inc": {"value": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER
    )

    current_value = result["value"]
    if current_value >= num_users:
        db.counters.update_one({"_id": name}, {"$set": {"value": 0}})
        current_value = 0

    return current_value