import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from dotenv import load_dotenv
from flask import (
    Flask, render_template, render_template_string, request, redirect,
    url_for, flash, session
)
from flask_mail import Mail, Message
from flask_socketio import SocketIO, join_room, leave_room, emit
from jinja2 import TemplateNotFound
from pymongo import MongoClient, ASCENDING
from werkzeug.security import generate_password_hash, check_password_hash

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

# ---------------------------------------------------------------------
# Database (MongoDB)
# ---------------------------------------------------------------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/cpp_connect")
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


db = client.get_default_database()

users    = db.users
profiles = db.profiles
messages = db.messages
matches  = db.matches

# Indexes (idempotent)
users.create_index([("email", ASCENDING)],    unique=True)
users.create_index([("username", ASCENDING)], unique=True)
profiles.create_index([("user_id", ASCENDING)], unique=True)
matches.create_index([("user1", ASCENDING), ("user2", ASCENDING)], unique=True)

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def render_view(template_name, **ctx):
    """Render template, or a minimal fallback if missing."""
    try:
        return render_template(template_name, **ctx)
    except TemplateNotFound:
        return render_template_string(
            "<h1>{{name}}</h1><p>Template not found. Route is working.</p>",
            name=template_name,
            **ctx
        )

def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def send_verification_email(email, username, token):
    verify_url = url_for('verify_email', token=token, _external=True)
    if (app.config.get('MAIL_SUPPRESS_SEND', False)
        or not app.config.get('MAIL_USERNAME')
        or not app.config.get('MAIL_PASSWORD')):
        print(f"[DEV] Verification for {email}: {verify_url}")
        return
    try:
        msg = Message(
            "Verify your CPP Connect account",
            sender=app.config["MAIL_USERNAME"],
            recipients=[email]
        )
        msg.body = f"Hi {username},\n\nClick to verify: {verify_url}\n\nThis link expires in 24 hours."
        mail.send(msg)
    except Exception as e:
        print(f"[Mail Error] {e}\n[DEV Fallback] {verify_url}")

# Small utility: get epoch ms from datetime or int/str
def to_epoch_ms(value):
    """Return epoch milliseconds for datetime/int/str inputs; None if missing."""
    if value is None:
        return None
    if isinstance(value, datetime):
        # If tz-naive, assume it's UTC
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return int(value.timestamp() * 1000)
    try:
        n = int(value)
        if n < 1_000_000_000_000:  # seconds → ms
            return n * 1000
        if n > 100_000_000_000_000:  # microseconds → ms
            return n // 1000
        return n  # already ms
    except Exception:
        return None

def get_user_from_data(data):
    """Accept both 'user' (preferred) and legacy 'username'."""
    try:
        return (data.get("user") or data.get("username") or "").strip()
    except Exception:
        return data.get("user") or data.get("username") or ""

def validate_password_requirements(password):
    """Validate password meets new requirements:
    - At least one uppercase letter
    - At least one special character
    - At least one lowercase letter
    - At least one number
    """
    if not password:
        return False, "Password is required"
    
    requirements = {
        'uppercase': bool(re.search(r'[A-Z]', password)),
        'special': bool(re.search(r'[^A-Za-z0-9]', password)),
        'lowercase': bool(re.search(r'[a-z]', password)),  # Keep as 'lowercase' for server validation
        'numbers': bool(re.search(r'[0-9]', password))
    }
    
    missing = [req for req, met in requirements.items() if not met]
    
    if missing:
        error_messages = {
            'uppercase': 'At least one uppercase letter',
            'special': 'At least one special character',
            'lowercase': 'At least one lowercase letter',
            'numbers': 'At least one number'
        }
        missing_desc = ', '.join(error_messages[req] for req in missing)
        return False, f"Password must contain: {missing_desc}"
    
    return True, "Password is valid"

# ---------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------
@app.route("/")
def index():
    return render_view("index.html")

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        email    = request.form.get('email','').strip()
        username = request.form.get('username','').strip()
        password = request.form.get('password','')

        # CPP email check
        if not re.search(r'@cpp\.edu$', email, flags=re.IGNORECASE):
            flash('Please use your CPP email address to register.', 'error')
            return render_view('signup.html')

        # Password validation
        is_valid_password, password_error = validate_password_requirements(password)
        if not is_valid_password:
            flash(password_error, 'error')
            return render_view('signup.html')

        # uniqueness
        if users.find_one({'email': {'$regex': f'^{re.escape(email)}$', '$options': 'i'}}):
            flash('An account with this email already exists.', 'error')
            return render_view('signup.html')
        if users.find_one({'username': {'$regex': f'^{re.escape(username)}$', '$options': 'i'}}):
            flash('Username already taken. Please choose another.', 'error')
            return render_view('signup.html')

        token   = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(hours=24)

        try:
            user_id = users.insert_one({
                'email': email,
                'username': username,
                'password': generate_password_hash(password),
                'verified': False,
                'verification_token': token,
                'verification_expires_at': expires,
                'created_at': datetime.now(timezone.utc)
            }).inserted_id
        except Exception as e:
            print("[SIGNUP] insert error:", repr(e))
            flash('Signup failed while saving to the database. Please try again.', 'error')
            return render_view('signup.html'), 500

        send_verification_email(email, username, token)
        flash('Registration successful! Check your email (console link in dev) to verify.', 'success')
        return redirect(url_for('login'))

    return render_view('signup.html')

@app.route("/verify/<token>")
def verify_email(token):
    user = users.find_one({"verification_token": token})
    if not user:
        flash("Invalid verification token.", "error")
        return redirect(url_for("login"))

    expires_at = user.get("verification_expires_at")
    if expires_at:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_at:
            flash("Verification link has expired. Please sign up again or request a new link.", "error")
            return redirect(url_for("login"))

    users.update_one(
        {"_id": user["_id"]},
        {"$set": {"verified": True, "verified_at": datetime.now(timezone.utc)},
         "$unset": {"verification_token": "", "verification_expires_at": ""}}
    )
    flash("Email verified! You can now log in.", "success")
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email    = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = users.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        if user and check_password_hash(user["password"], password):
            if not user.get("verified"):
                flash("Please verify your email before logging in.", "warning")
                return render_view("login.html")
            session["user_id"]  = str(user["_id"])
            session["email"]    = user["email"]
            session["username"] = user.get("username", "")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_view("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    user_id = ObjectId(session["user_id"])
    user    = users.find_one({"_id": user_id})
    profile = profiles.find_one({"user_id": user_id})
    return render_view("dashboard.html", user=user, profile=profile)

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_id = ObjectId(session["user_id"])
    if request.method == "POST":
        profile_data = {
            "user_id": user_id,
            "bio": request.form.get("bio", "").strip(),
            "major": request.form.get("major", "").strip(),
            "interests": request.form.getlist("interests") or [],
            "hobbies": request.form.getlist("hobbies") or [],
            "cultural_background": request.form.get("cultural_background", "").strip(),
            "year": request.form.get("year", "").strip(),
            "fun_prompts": {
                "prompt1": request.form.get("prompt1", "").strip(),
                "prompt2": request.form.get("prompt2", "").strip(),
                "prompt3": request.form.get("prompt3", "").strip(),
            },
            "updated_at": datetime.now(timezone.utc),
        }
        profiles.update_one({"user_id": user_id}, {"$set": profile_data}, upsert=True)
        flash("Profile updated successfully!", "success")
        return redirect(url_for("dashboard"))
    profile_doc = profiles.find_one({"user_id": user_id})
    return render_view("profile.html", profile=profile_doc)

@app.route("/find_matches")
@login_required
def find_matches():
    user_id = ObjectId(session["user_id"])
    user_profile = profiles.find_one({"user_id": user_id})
    if not user_profile:
        flash("Please complete your profile first.", "warning")
        return redirect(url_for("profile"))

    major_filter    = request.args.get("major", "").strip()
    interest_filter = request.args.get("interest", "").strip()
    cultural_filter = request.args.get("cultural", "").strip()

    query = {"user_id": {"$ne": user_id}}
    if major_filter:
        query["major"] = {"$regex": f"^{re.escape(major_filter)}$", "$options": "i"}
    if interest_filter:
        query["interests"] = {"$elemMatch": {"$regex": re.escape(interest_filter), "$options": "i"}}
    if cultural_filter:
        query["cultural_background"] = {"$regex": re.escape(cultural_filter), "$options": "i"}

    candidate_profiles = list(profiles.find(query).limit(30))
    matches_out = []
    for p in candidate_profiles:
        u = users.find_one({"_id": p["user_id"]}, {"username": 1})
        if not u:
            continue
        matches_out.append({
            "user_id": str(p["user_id"]),
            "username": u.get("username", "Student"),
            "major": p.get("major"),
            "interests": p.get("interests", []),
            "hobbies": p.get("hobbies", []),
            "fun_prompts": p.get("fun_prompts", {}),
            "bio": p.get("bio", ""),
            "cultural_background": p.get("cultural_background", ""),
        })

    import random
    random.shuffle(matches_out)
    matches_out = matches_out[:12]
    return render_view("find_matches.html", matches=matches_out)

@app.route("/match/<user_id>")
@login_required
def create_match(user_id):
    current_user_id = ObjectId(session["user_id"])
    try:
        target_user_id = ObjectId(user_id)
    except Exception:
        flash("Invalid user ID.", "error")
        return redirect(url_for("find_matches"))

    existing = matches.find_one({
        "$or": [
            {"user1": current_user_id, "user2": target_user_id},
            {"user1": target_user_id, "user2": current_user_id},
        ]
    })
    if not existing:
        matches.insert_one({
            "user1": current_user_id,
            "user2": target_user_id,
            "created_at": datetime.now(timezone.utc),
            "status": "active",
        })
        flash("Match created! You can now start chatting.", "success")
    else:
        flash("You are already matched with this user.", "info")
    return redirect(url_for("my_matches"))

@app.route("/my_matches")
@login_required
def my_matches():
    user_id = ObjectId(session["user_id"])
    user_matches = list(matches.find({
        "$or": [{"user1": user_id}, {"user2": user_id}]
    }))

    details = []
    for m in user_matches:
        other_id = m["user2"] if m["user1"] == user_id else m["user1"]
        other_user = users.find_one({"_id": other_id}, {"username": 1, "email": 1})
        other_profile = profiles.find_one({"user_id": other_id}) or {}
        details.append({
            "match_id": str(m["_id"]),
            "other_user": {"id": str(other_id), "username": other_user.get("username") if other_user else "Student"},
            "profile": other_profile,
        })

    try:
        return render_template("my_matches.html", matches=details)
    except TemplateNotFound:
        items = "".join(
            f"<li>{d['other_user']['username']} - "
            f"<a href='{url_for('chat', match_id=d['match_id'])}'>Chat</a></li>"
            for d in details
        )
        return render_template_string(f"<h1>My Matches</h1><ul>{items or '<li>No matches yet.</li>'}</ul>")

@app.route("/chat/<match_id>")
@login_required
def chat(match_id):
    user_id = ObjectId(session["user_id"])
    try:
        match = matches.find_one({"_id": ObjectId(match_id)})
        if not match:
            flash("Match not found.", "error")
            return redirect(url_for("my_matches"))
        if match["user1"] != user_id and match["user2"] != user_id:
            flash("You don't have access to this chat.", "error")
            return redirect(url_for("my_matches"))

        other_user_id = match["user2"] if match["user1"] == user_id else match["user1"]
        other_user = users.find_one({"_id": other_user_id}, {"username": 1, "email": 1})
        other_profile = profiles.find_one({"user_id": other_user_id}) or {}

        recent_messages = list(messages.find({"room": match_id}).sort("timestamp", 1).limit(30))

        recent_view = [{
            "user": m.get("user", ""),
            "msg": m.get("msg", ""),
            "timestamp": to_epoch_ms(m.get("timestamp"))
        } for m in recent_messages]

        return render_template(
            "chat.html",
            match_id=match_id,
            other_user=other_user or {"username": "Unknown User"},
            other_profile=other_profile,
            messages=recent_view
        )
    except Exception as e:
        print(f"[CHAT ERROR] {e}")
        flash("Invalid match ID.", "error")
        return redirect(url_for("my_matches"))

# ---------------------------------------------------------------------
# Socket.IO Events — standardized on 'user'; epoch-ms timestamps
# ---------------------------------------------------------------------
def emit_history(room):
    try:
        history = list(messages.find({"room": room}).sort("timestamp", -1).limit(50))
        history.reverse()
        out = []
        for m in history:
            kind = m.get("type", "chat")  # "status" for system rows, default "chat"
            out.append({
                "kind": kind,
                "user": m.get("user") or m.get("username") or "",
                "room": m.get("room"),
                "msg":  m.get("msg") or "",
                "timestamp": to_epoch_ms(m.get("timestamp"))
            })
        emit("history", out, to=request.sid)
    except Exception:
        emit("history", [], to=request.sid)

@socketio.on("join")
def handle_join(data):
    try:
        room = (data.get("room") or "").strip()
        user = (data.get("user") or "").strip()
        if not room or not user:
            emit("error", {"msg": "Missing room or user"}, to=request.sid)
            return

        join_room(room) 
        presence[request.sid] = {"user": user, "room": room}
        emit_history(room)
        emit("status", {"msg": f"{user} has joined the chat."}, room=room)
    except Exception as e:
        print(f"[SOCKET ERROR] Join failed: {e}")
        emit("error", {"msg": "Failed to join room"}, to=request.sid)

@socketio.on("leave")
def handle_leave(data):
    try:
        room = (data.get("room") or "").strip()
        user = (data.get("user") or "").strip()
        if not room or not user:
            return
        presence.pop(request.sid, None)
        leave_room(room)
        emit("status", {"msg": f"{user} has left the chat."}, room=room, include_self=False)
    except Exception as e:
        print(f"[SOCKET ERROR] Leave failed: {e}")

@socketio.on("disconnect")
def handle_disconnect():
    info = presence.pop(request.sid, None)
    if info:
        emit("status", {"msg": f"{info['user']} has left the chat."},
             room=info["room"], include_self=False)

@socketio.on("chat message")
def handle_chat_message(data):
    try:
        user = get_user_from_data(data)
        room = (data.get("room") or "").strip()
        msg  = (data.get("msg") or "").strip()
        if not all([user, room, msg]):
            emit("error", {"msg": "Missing required message data"}, to=request.sid)
            return

        # Persist; keep datetime in DB for nice sorting/indexing
        now_dt = datetime.now(timezone.utc)
        messages.insert_one({
            "user": user, 
            "room": room,
            "msg":  msg,
            "timestamp": now_dt
        })

        # Broadcast normalized payload with epoch-ms for JS Date()
        emit("chat message", {
            "user": user,
            "msg":  msg,
            "timestamp": to_epoch_ms(now_dt)
        }, room=room)
    except Exception as e:
        pass

# ---------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------
if __name__ == "__main__":
    print(f"[Flask] Starting with DB: {db.name}")
    socketio.run(app, debug=True, 
    host="0.0.0.0", 
    port=5001
    )