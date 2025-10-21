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
            flash('Registration successful! Check your email to verify.', 'success')
            return redirect(url_for('login'))

        return helpers.render_view('signup.html')

    # --- IMPORTANT: Two-step verification (GET shows button; POST verifies) ---
    @app.route("/verify/<token>", methods=["GET", "POST"])
    def verify_email(token):
        # Look up the user by the token
        user = database.users.find_one({"verification_token": token})
        if not user:
            return helpers.render_view("verify.html", status="invalid")

        # Expiry check (normalize to aware datetime)
        expires_at = user.get("verification_expires_at")
        if expires_at:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires_at:
                return helpers.render_view("verify.html", status="expired")

        if request.method == "GET":
            # DO NOT verify on GET (email scanners hit GET).
            # Show a confirm page with a one-time nonce stored in session.
            nonce = secrets.token_urlsafe(16)
            session["verify_nonce"] = nonce
            return helpers.render_view("verify.html", status="confirm", token=token, nonce=nonce)

        # POST: must include the correct nonce (human action)
        form_nonce = request.form.get("nonce", "")
        if not form_nonce or form_nonce != session.get("verify_nonce"):
            flash("Verification failed. Please try again from the email link.", "error")
            # regenerate a fresh nonce so they can try again cleanly
            new_nonce = secrets.token_urlsafe(16)
            session["verify_nonce"] = new_nonce
            return helpers.render_view("verify.html", status="confirm", token=token, nonce=new_nonce), 400

        # One-time use: clear the nonce and mark verified
        session.pop("verify_nonce", None)
        database.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {"verified": True, "verified_at": datetime.now(timezone.utc)},
                "$unset": {"verification_token": "", "verification_expires_at": ""}
            }
        )
        return helpers.render_view("verify.html", status="success")

    @app.route("/verify/resend", methods=["GET", "POST"])
    def resend_verification():
        if request.method == "GET":
            return helpers.render_view("verify.html", status="resend_form")

        email = request.form.get("email", "").strip()
        # enforce @cpp.edu for resend too
        if not re.search(r'@cpp\.edu$', email, flags=re.IGNORECASE):
            flash('Please enter your CPP email address.', 'error')
            return helpers.render_view("verify.html", status="resend_form")

        user = database.users.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        # Do not disclose whether the user exists or is already verified
        if not user or user.get("verified"):
            return helpers.render_view("verify.html", status="resent")

        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(hours=24)
        database.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"verification_token": token, "verification_expires_at": expires}}
        )

        username = user.get("username") or email.split("@")[0]
        try:
            helpers.send_verification_email(email, username, token)
        except Exception as e:
            print("[RESEND] send error:", repr(e))
        return helpers.render_view("verify.html", status="resent")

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

    @app.route("/deleteaccount", methods=["GET", "POST"])
    @helpers.login_required
    def deleteaccount():
        user_id = ObjectId(session["user_id"])
        
        if request.method == "POST":
            try:
                # Collect all matches involving the user
                user_matches = list(database.matches_pairs.find({
                    "$or": [{"user1_id": user_id}, {"user2_id": user_id}]
                }, {"_id": 1}))
                # Collect Room IDs
                room_ids = [str(m["_id"]) for m in user_matches]
                
                # Delete chat messages
                if room_ids:
                    database.messages.delete_many({"room": {"$in": room_ids}})
                    
                # Delete matches
                if user_matches:
                    database.matches_pairs.delete_many({
                        "$or": [{"user1_id": user_id}, {"user2_id": user_id}]
                    })
                    
                # Delete profile
                database.profiles.delete_one({"user_id": user_id})
                
                # Delete user account
                database.users.delete_one({"_id": user_id})
                
                session.clear()
                flash("Your account and all associated data have been deleted.", "success")
                return redirect(url_for("index"))
            except Exception as e:
                print(f"[DELETE ACCOUNT ERROR] {e}")
                flash("An error occurred while deleting your account. Please try again.", "error")
                return redirect(url_for("profile"))

        return helpers.render_view("deleteaccount.html")
    
    @app.route("/resetpassword", methods=["GET", "POST"])
    def resetpassword():
        if request.method == "POST":
            email = request.form.get("email", "").strip()
            
            # CPP email check
            if not re.search(r'@cpp\.edu$', email, flags=re.IGNORECASE):
                flash('Please use your CPP email address.', 'error')
                return helpers.render_view('resetpassword.html')
            
            # Find user by email
            user = database.users.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
            if not user:
                # Don't disclose whether user exists or not for security
                flash("If an account with that email exists, a reset link has been sent.", "info")
                return helpers.render_view("resetpassword.html")
            
            # Invalidate any existing reset tokens for this user
            database.tokens.delete_many({"user_id": user["_id"]})
            
            # Generate token and expiry (1 hour)
            token = secrets.token_urlsafe(32)
            expires = datetime.now(timezone.utc) + timedelta(hours=1)

            # Save in database
            database.tokens.insert_one({
                "token": token,
                "user_id": user["_id"],
                "expires_at": expires
            })

            # Send email
            username = user.get("username") or email.split("@")[0]
            helpers.send_reset_password_email(email, username, token)
            flash("If an account with that email exists, a reset link has been sent.", "info")
            return helpers.render_view("resetpassword.html")
        
        return helpers.render_view("resetpassword.html")
    
    @app.route("/resetpassword/<token>", methods=["GET", "POST"])
    def resetpasswordlink(token):
        # Invalid/Expiry Check
        record = database.tokens.find_one({"token": token})
        if not record:
            flash("Invalid or expired link.", "error")
            return redirect(url_for("login"))
        expires = record.get("expires_at")
        if expires:
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires:
                flash("Link expired. Please request a new one.", "error")
                return redirect(url_for("resetpassword"))
            
        # Password Check and Update    
        if request.method == "POST":
            old_password = request.form.get("old_password", "")
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            # Verify Old Password
            user = database.users.find_one({"_id": record["user_id"]})
            if not user:
                flash("User not found.", "error")
                return redirect(url_for("login"))
            if not check_password_hash(user["password"], old_password):
                flash("Old password is incorrect.", "error")
                return helpers.render_view("resetpasswordlink.html")
            # New/Confirm Password Match
            if new_password != confirm_password:
                flash("New password and confirmation do not match.", "error")
                return helpers.render_view("resetpasswordlink.html")
            
            # Password Requirements
            ok, msg = helpers.validate_password_requirements(new_password)
            if not ok:
                flash(msg, "error")
                return helpers.render_view("resetpasswordlink.html")
            
            # Save New Password
            database.users.update_one(
                {"_id": record["user_id"]},
                {"$set": {"password": generate_password_hash(new_password)}}
            )
            database.tokens.delete_one({"token": token})
            
            flash("Password has been reset successfully.", "success")
            return redirect(url_for("login"))

        return helpers.render_view("resetpasswordlink.html")

    @app.route("/profile", methods=["GET", "POST"])
    @helpers.login_required
    def profile():
        user_id = ObjectId(session["user_id"])
        if request.method == "POST":
            new_username = request.form.get("username", "").strip()
            database.users.update_one(
                {"_id": user_id},
                {"$set": {"username": new_username}}
            )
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
        user = database.users.find_one({"_id": user_id})
        profile_doc = database.profiles.find_one({"user_id": user_id})
        return helpers.render_view("profile.html", user=user, profile=profile_doc)

    @app.route("/match/<user_id>")
    @helpers.login_required
    def create_match(user_id):
        # Manual matching is disabled - redirect to dashboard
        flash("Manual matching is not available. Please wait for weekly automatic matches.", "info")
        return redirect(url_for("dashboard"))

    @app.route("/my_matches")
    @helpers.login_required
    def my_matches():
        user_id = ObjectId(session["user_id"])
        user_matches = list(database.matches_pairs.find({
            "$or": [{"user1_id": user_id}, {"user2_id": user_id}]
        }))

        details = []
        for m in user_matches:
            other_id = m["user2_id"] if m["user1_id"] == user_id else m["user1_id"]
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
            match = database.matches_pairs.find_one({"_id": ObjectId(match_id)})
            if not match:
                flash("Match not found.", "error")
                return redirect(url_for("my_matches"))
            if match["user1_id"] != user_id and match["user2_id"] != user_id:
                flash("You don't have access to this chat.", "error")
                return redirect(url_for("my_matches"))

            other_user_id = match["user2_id"] if match["user1_id"] == user_id else match["user1_id"]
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