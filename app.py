import os
from dotenv import load_dotenv
from flask import Flask
from flask_mail import Mail
from flask_socketio import SocketIO
import helpers
import database

# ---------------------------------------------------------------------
# Load environment
# ---------------------------------------------------------------------
load_dotenv()

def env_bool(name, default=False):
    val = os.getenv(name)
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")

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
app.config["MAIL_SERVER"]   = os.getenv("MAIL_SERVER", "")
app.config["MAIL_PORT"]     = int(os.getenv("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"]  = env_bool("MAIL_USE_TLS", True)
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD", "")
app.config["MAIL_SUPPRESS_SEND"] = env_bool("MAIL_SUPPRESS_SEND", False)

# --- Presence (sid -> user/room) for clean disconnect messages
presence = {}
mail = Mail(app)
socketio = SocketIO(app, cors_allowed_origins="*")
print("async_mode:", socketio.async_mode) 

# Import database collections
users = database.users
profiles = database.profiles
messages = database.messages
matches = database.matches

# Import routes and chat handlers
import routes
import chat

# Register routes
routes.register_routes(app)

# ---------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------
if __name__ == "__main__":
    print(f"[Flask] Starting with DB: {database.db.name}")
    socketio.run(app, debug=True, 
    host="0.0.0.0", 
    port=5001
    )