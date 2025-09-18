
import os
import re
import secrets
from datetime import datetime, timedelta

from bson import ObjectId
from dotenv import load_dotenv
from flask import (
    Flask, render_template, render_template_string, request, redirect,
    url_for, flash, session, jsonify
)
from flask_mail import Mail, Message
from jinja2 import TemplateNotFound
from pymongo import MongoClient, ASCENDING
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------------------------------------------------------------
# Load environment (falls back to sane defaults in dev)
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

# Security/session
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", os.urandom(24))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = env_bool("SESSION_COOKIE_SECURE", False)

# Mail (dev-friendly: if username/password missing, we just print the URL)
app.config["MAIL_SERVER"]   = os.getenv("MAIL_SERVER", "")
app.config["MAIL_PORT"]     = int(os.getenv("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"]  = env_bool("MAIL_USE_TLS", True)
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD", "")
app.config["MAIL_SUPPRESS_SEND"] = env_bool("MAIL_SUPPRESS_SEND", False)
mail = Mail(app)

# Configuration is now handled via .env file

# ---------------------------------------------------------------------
# Database (MongoDB)
# ---------------------------------------------------------------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/cpp_connect")
client = MongoClient(
    MONGO_URI,
    serverSelectionTimeoutMS=5000,  # cluster discovery
    connectTimeoutMS=5000,          # TCP connect
    socketTimeoutMS=5000,           # each op
    waitQueueTimeoutMS=5000,        # pool wait
    wTimeoutMS=2500                 # write concern
)
try:
    # Ping early to surface connection issues in dev
    client.admin.command("ping")
    print("[MongoDB] Connected.")
except Exception as e:
    print(f"[MongoDB] Connection issue: {e}")

# Determine DB name
db = client.get_default_database()
if db is None:
    # If URI had no default DB, fall back to 'cpp_connect'
    db = client["cpp_connect"]

users = db.users
profiles = db.profiles
messages = db.messages
matches = db.matches

# Indexes (idempotent)
users.create_index([("email", ASCENDING)], unique=True)
users.create_index([("username", ASCENDING)], unique=True)
profiles.create_index([("user_id", ASCENDING)], unique=True)
matches.create_index([("user1", ASCENDING), ("user2", ASCENDING)], unique=True)

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def render_view(template_name, **ctx):
    """Render a template if present, else return a simple fallback page.
    This keeps the app working even if some templates aren't created yet.
    """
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
        msg = Message("Verify your CPP Connect account",
                      sender=app.config["MAIL_USERNAME"],
                      recipients=[email])
        msg.body = f"Hi {username},\n\nClick to verify: {verify_url}\n\nThis link expires in 24 hours."
        mail.send(msg)
    except Exception as e:
        print(f"[Mail Error] {e}\n[DEV Fallback] {verify_url}")

# ---------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------

@app.route("/")
def index():
    return render_view("index.html")

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        print("[SIGNUP] entered")
        email = request.form.get('email','').strip()
        username = request.form.get('username','').strip()
        password = request.form.get('password','')

        # CPP email check (fast)
        if not re.search(r'@cpp\.edu$', email, flags=re.IGNORECASE):
            flash('Please use your CPP email address to register.', 'error')
            print("[SIGNUP] bad domain")
            return render_template('signup.html')

        # Uniques (fast)
        if users.find_one({'email': {'$regex': f'^{re.escape(email)}$', '$options': 'i'}}):
            flash('An account with this email already exists.', 'error')
            print("[SIGNUP] dup email")
            return render_template('signup.html')
        if users.find_one({'username': {'$regex': f'^{re.escape(username)}$', '$options': 'i'}}):
            flash('Username already taken. Please choose another.', 'error')
            print("[SIGNUP] dup username")
            return render_template('signup.html')

        token = secrets.token_urlsafe(32)
        expires = datetime.utcnow() + timedelta(hours=24)

        try:
            print("[SIGNUP] inserting...")
            user_id = users.insert_one({
                'email': email,
                'username': username,
                'password': generate_password_hash(password),
                'verified': False,
                'verification_token': token,
                'verification_expires_at': expires,
                'created_at': datetime.utcnow()
            }).inserted_id
            print("[SIGNUP] inserted", user_id)
        except Exception as e:
            # If Atlas/IP/URI hiccups, we’ll see it and still return a page
            print("[SIGNUP] insert error:", repr(e))
            flash('Signup failed while saving to the database. Please try again in a moment.', 'error')
            return render_template('signup.html'), 500

        # Email step is guaranteed non-blocking per function above
        print("[SIGNUP] sending (dev) email…")
        send_verification_email(email, username, token)
        print("[SIGNUP] email step done")

        flash('Registration successful! Check your email (console link in dev) to verify.', 'success')
        print("[SIGNUP] redirecting to login")
        return redirect(url_for('login'))

    return render_template('signup.html')

@app.route("/verify/<token>")
def verify_email(token):
    user = users.find_one({"verification_token": token})
    if not user:
        flash("Invalid verification token.", "error")
        return redirect(url_for("login"))

    if user.get("verification_expires_at") and datetime.utcnow() > user["verification_expires_at"]:
        flash("Verification link has expired. Please sign up again or request a new link.", "error")
        return redirect(url_for("login"))

    users.update_one(
        {"_id": user["_id"]},
        {"$set": {"verified": True, "verified_at": datetime.utcnow()},
         "$unset": {"verification_token": "", "verification_expires_at": ""}}
    )
    flash("Email verified! You can now log in.", "success")
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = users.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        if user and check_password_hash(user["password"], password):
            if not user.get("verified"):
                flash("Please verify your email before logging in.", "warning")
                return render_view("login.html")
            session["user_id"] = str(user["_id"])
            session["email"] = user["email"]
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
    user = users.find_one({"_id": user_id})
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
            "updated_at": datetime.utcnow(),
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

    major_filter = request.args.get("major", "").strip()
    interest_filter = request.args.get("interest", "").strip()
    cultural_filter = request.args.get("cultural", "").strip()

    query = {"user_id": {"$ne": user_id}}
    if major_filter:
        query["major"] = {"$regex": f"^{re.escape(major_filter)}$", "$options": "i"}
    if interest_filter:
        query["interests"] = {"$elemMatch": {"$regex": re.escape(interest_filter), "$options": "i"}}
    if cultural_filter:
        query["cultural_background"] = {"$regex": re.escape(cultural_filter), "$options": "i"}

    # Get profiles, then enrich with username from users
    candidate_profiles = list(profiles.find(query).limit(30))
    matches_out = []
    for p in candidate_profiles:
        u = users.find_one({"_id": p["user_id"]}, {"username": 1})
        if not u:
            continue
        enriched = {
            "user_id": str(p["user_id"]),
            "username": u.get("username", "Student"),
            "major": p.get("major"),
            "interests": p.get("interests", []),
            "hobbies": p.get("hobbies", []),
            "fun_prompts": p.get("fun_prompts", {}),
            "bio": p.get("bio", ""),
            "cultural_background": p.get("cultural_background", ""),
        }
        matches_out.append(enriched)

    # Shuffle for randomness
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
            "created_at": datetime.utcnow(),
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

    # Try to render template; if not present, show a simple list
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
        m_id = ObjectId(match_id)
    except Exception:
        flash("Invalid match.", "error")
        return redirect(url_for("my_matches"))

    match = matches.find_one({"_id": m_id})
    if not match or (match["user1"] != user_id and match["user2"] != user_id):
        flash("Access denied.", "error")
        return redirect(url_for("my_matches"))

    other_id = match["user2"] if match["user1"] == user_id else match["user1"]
    other_user = users.find_one({"_id": other_id}, {"username": 1, "email": 1})
    other_profile = profiles.find_one({"user_id": other_id})
    chat_messages = list(messages.find({"match_id": m_id}).sort("timestamp", 1))

    try:
        return render_template(
            "chat.html",
            match_id=match_id,
            other_user=other_user,
            other_profile=other_profile,
            messages=chat_messages,
        )
    except TemplateNotFound:
        # Simple fallback UI to let you see messages
        msgs = "".join(
            f"<p><strong>{'You' if msg['sender_id']==user_id else other_user.get('username','Student')}:</strong> "
            f"{msg.get('message','')} <em>({msg.get('timestamp','')})</em></p>"
            for msg in chat_messages
        )
        form = f"""
        <form action="{url_for('send_message')}" method="post">
            <input type="hidden" name="match_id" value="{match_id}"/>
            <input name="message" placeholder="Type a message" required/>
            <button type="submit">Send</button>
        </form>
        """
        return render_template_string(f"<h1>Chat</h1>{msgs}{form}")

@app.route("/send_message", methods=["POST"])
@login_required
def send_message():
    user_id = ObjectId(session["user_id"])

    # Support both JSON (fetch) and form (fallback chat page)
    data = request.get_json(silent=True) or request.form
    match_id_raw = data.get("match_id")
    text = (data.get("message") or "").strip()

    try:
        match_id = ObjectId(match_id_raw)
    except Exception:
        return jsonify({"error": "Bad match id"}), 400

    if not (1 <= len(text) <= 2000):
        return jsonify({"error": "Message must be 1–2000 chars."}), 400

    match = matches.find_one({"_id": match_id})
    if not match or (match["user1"] != user_id and match["user2"] != user_id):
        return jsonify({"error": "Access denied"}), 403

    message_id = messages.insert_one({
        "match_id": match_id,
        "sender_id": user_id,
        "message": text,
        "timestamp": datetime.utcnow()
    }).inserted_id

    # If request was form submit, redirect back to chat; else JSON
    if request.is_json:
        return jsonify({"message_id": str(message_id), "status": "success"})
    return redirect(url_for("chat", match_id=str(match_id)))

# ---------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------
if __name__ == "__main__":
    # Show where we're connecting for clarity
    print(f"[Flask] Starting with DB: {db.name}")
    app.run(debug=True, host="0.0.0.0", port=int(os.getenv("PORT", "5001")))
