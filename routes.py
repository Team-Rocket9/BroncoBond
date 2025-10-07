from flask import (
    render_template, render_template_string, request, redirect,
    url_for, flash, session
)
from jinja2 import TemplateNotFound
import helpers
import re
import secrets
from datetime import datetime, timedelta, timezone
from bson import ObjectId
from werkzeug.security import generate_password_hash, check_password_hash

# Import database
import database

# ---------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------
def register_routes(app):
    @app.route("/")
    def index():
        return helpers.render_view("index.html")

    @app.route('/signup', methods=['GET', 'POST'])
    def signup():
        if request.method == 'POST':
            email    = request.form.get('email','').strip()
            username = request.form.get('username','').strip()
            password = request.form.get('password','')

            # CPP email check
            if not re.search(r'@cpp\.edu$', email, flags=re.IGNORECASE):
                flash('Please use your CPP email address to register.', 'error')
                return helpers.render_view('signup.html')

            # Password validation
            is_valid_password, password_error = helpers.validate_password_requirements(password)
            if not is_valid_password:
                flash(password_error, 'error')
                return helpers.render_view('signup.html')

            # uniqueness
            if database.users.find_one({'email': {'$regex': f'^{re.escape(email)}$', '$options': 'i'}}):
                flash('An account with this email already exists.', 'error')
                return helpers.render_view('signup.html')
            if database.users.find_one({'username': {'$regex': f'^{re.escape(username)}$', '$options': 'i'}}):
                flash('Username already taken. Please choose another.', 'error')
                return helpers.render_view('signup.html')

            token   = secrets.token_urlsafe(32)
            expires = datetime.now(timezone.utc) + timedelta(hours=24)

            try:
                user_id = database.users.insert_one({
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
                return helpers.render_view('signup.html'), 500

            helpers.send_verification_email(email, username, token)
            flash('Registration successful! Check your email (console link in dev) to verify.', 'success')
            return redirect(url_for('login'))

        return helpers.render_view('signup.html')

    @app.route("/verify/<token>")
    def verify_email(token):
        user = database.users.find_one({"verification_token": token})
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

        database.users.update_one(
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
            user = database.users.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
            if user and check_password_hash(user["password"], password):
                if not user.get("verified"):
                    flash("Please verify your email before logging in.", "warning")
                    return helpers.render_view("login.html")
                session["user_id"]  = str(user["_id"])
                session["email"]    = user["email"]
                session["username"] = user.get("username", "")
                return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "error")
        return helpers.render_view("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("index"))

    @app.route("/dashboard")
    @helpers.login_required
    def dashboard():
        user_id = ObjectId(session["user_id"])
        user    = database.users.find_one({"_id": user_id})
        profile = database.profiles.find_one({"user_id": user_id})
        return helpers.render_view("dashboard.html", user=user, profile=profile)

    @app.route("/profile", methods=["GET", "POST"])
    @helpers.login_required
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
            database.profiles.update_one({"user_id": user_id}, {"$set": profile_data}, upsert=True)
            flash("Profile updated successfully!", "success")
            return redirect(url_for("dashboard"))
        profile_doc = database.profiles.find_one({"user_id": user_id})
        return helpers.render_view("profile.html", profile=profile_doc)

    @app.route("/find_matches")
    @helpers.login_required
    def find_matches():
        user_id = ObjectId(session["user_id"])
        user_profile = database.profiles.find_one({"user_id": user_id})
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

        candidate_profiles = list(database.profiles.find(query).limit(30))
        matches_out = []
        for p in candidate_profiles:
            u = database.users.find_one({"_id": p["user_id"]}, {"username": 1})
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
        return helpers.render_view("find_matches.html", matches=matches_out)

    @app.route("/match/<user_id>")
    @helpers.login_required
    def create_match(user_id):
        current_user_id = ObjectId(session["user_id"])
        try:
            target_user_id = ObjectId(user_id)
        except Exception:
            flash("Invalid user ID.", "error")
            return redirect(url_for("find_matches"))

        existing = database.matches.find_one({
            "$or": [
                {"user1": current_user_id, "user2": target_user_id},
                {"user1": target_user_id, "user2": current_user_id},
            ]
        })
        if not existing:
            database.matches.insert_one({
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
    @helpers.login_required
    def my_matches():
        user_id = ObjectId(session["user_id"])
        user_matches = list(database.matches.find({
            "$or": [{"user1": user_id}, {"user2": user_id}]
        }))

        details = []
        for m in user_matches:
            other_id = m["user2"] if m["user1"] == user_id else m["user1"]
            other_user = database.users.find_one({"_id": other_id}, {"username": 1, "email": 1})
            other_profile = database.profiles.find_one({"user_id": other_id}) or {}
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
    @helpers.login_required
    def chat(match_id):
        user_id = ObjectId(session["user_id"])
        try:
            match = database.matches.find_one({"_id": ObjectId(match_id)})
            if not match:
                flash("Match not found.", "error")
                return redirect(url_for("my_matches"))
            if match["user1"] != user_id and match["user2"] != user_id:
                flash("You don't have access to this chat.", "error")
                return redirect(url_for("my_matches"))

            other_user_id = match["user2"] if match["user1"] == user_id else match["user1"]
            other_user = database.users.find_one({"_id": other_user_id}, {"username": 1, "email": 1})
            other_profile = database.profiles.find_one({"user_id": other_user_id}) or {}

            recent_messages = list(database.messages.find({"room": match_id}).sort("timestamp", 1).limit(30))

            recent_view = [{
                "user": m.get("user", ""),
                "msg": m.get("msg", ""),
                "timestamp": helpers.to_epoch_ms(m.get("timestamp"))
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

