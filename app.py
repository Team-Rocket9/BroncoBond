import os
from dotenv import load_dotenv
from flask import Flask
from flask_mail import Mail
from flask_socketio import SocketIO
import database
import routes
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.base import STATE_RUNNING
from matching import generate_matches_pairs, generate_matches_groups
import helpers
import atexit
import chat

# ---------------------------------------------------------------------
# Load environment
# ---------------------------------------------------------------------
load_dotenv()

def env_bool(name, default=False):
    val = os.getenv(name)
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")

#------------------------------------------------------------------------------
# Background Scheduler
#------------------------------------------------------------------------------
def start_scheduler(app: Flask):
    # avoid double-starts
    if getattr(app, "_scheduler_started", False):
        return

    scheduler = BackgroundScheduler(timezone="America/Los_Angeles")

    # Pair matching - every Friday at midnight
    if not scheduler.get_job("weekly_pair_matches"):
        scheduler.add_job(
            generate_matches_pairs,
            "cron",
            day_of_week="fri",
            hour=0,
            minute=0,
            id="weekly_pair_matches",
            replace_existing=True,
        )
    
    # Group matching - every Tuesday at midnight
    if not scheduler.get_job("weekly_group_matches"):
        scheduler.add_job(
            generate_matches_groups,
            "cron",
            day_of_week="tue",
            hour=0,
            minute=0,
            id="weekly_group_matches",
            replace_existing=True,
        )
    
    # Clean up expired tokens daily
    if not scheduler.get_job("cleanup_expired_tokens"):
        scheduler.add_job(
            helpers.cleanup_expired_tokens,
            "cron",
            hour=2,
            minute=0,
            id="cleanup_expired_tokens",
            replace_existing=True,
        )

    scheduler.start()
    app._scheduler_started = True
    app._scheduler = scheduler
    print("Scheduler started — pair matching every Friday at 12:00 AM PT, group matching every Tuesday at 12:00 AM PT, cleanup tokens daily at 2:00 AM PT")

    # shutdown ONCE when process exits
    def _shutdown():
        try:
            if scheduler.state == STATE_RUNNING:
                scheduler.shutdown(wait=False)
        except Exception:
            pass

    atexit.register(_shutdown)

# ---------------------------------------------------------------------
# App + Config
# ---------------------------------------------------------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", os.urandom(24))

# Security/session
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = env_bool("SESSION_COOKIE_SECURE", False)

# Mail (dev-friendly: if creds missing, we just print the URL)
app.config["EMAIL_MODE"]    = os.getenv("EMAIL_MODE", "")
app.config["MAIL_SERVER"]   = os.getenv("MAIL_SERVER", "")
app.config["MAIL_PORT"]     = int(os.getenv("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"]  = env_bool("MAIL_USE_TLS", True)
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD", "")
app.config["MAIL_SUPPRESS_SEND"] = env_bool("MAIL_SUPPRESS_SEND", False)

# --- Presence (sid -> user/room) for clean disconnect messages
presence = {}
mail = Mail(app)

# use redis for message queue (used in the server-side socketio)
use_redis = env_bool("USE_REDIS", False)
if use_redis:
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
else:
    redis_url = None
socketio = SocketIO(app, 
                    async_mode="eventlet",
                    cors_allowed_origins="*",
                    message_queue=redis_url)


print("SocketIO async_mode:", socketio.async_mode, flush=True)
print("SocketIO message_queue:", (redis_url or "(disabled)"), flush=True)

# Import database collections
users = database.users
profiles = database.profiles
messages = database.messages
matches_pairs = database.matches_pairs
tokens = database.tokens

# Register routes
routes.register_routes(app)

# Register socket handlers
chat.register_socket_handlers(socketio, presence)

#start scheduler
#start_scheduler(app)

# ---------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------
if __name__ == "__main__":
    print(f"[Flask] Starting with DB: {database.db.name}")
    # use_reloader=False avoids a second process that could re-start the scheduler
    socketio.run(app, debug=True, host="0.0.0.0", port=5001, use_reloader=False)