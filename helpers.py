from datetime import datetime, timezone
import re
from flask import render_template, render_template_string, redirect, url_for, session
from flask_mail import Message
from jinja2 import TemplateNotFound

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
    """Send verification email. Requires app and mail to be imported."""
    from app import app, mail  # Import here to avoid circular imports
    verify_url = url_for('verify_email', token=token, _external=True)
    if (app.config.get('MAIL_SUPPRESS_SEND', False)
        or not app.config.get('MAIL_USERNAME')
        or not app.config.get('MAIL_PASSWORD')):
        print(f"[DEV] Verification for {email}: {verify_url}")
        return
    try:
        msg = Message(
            "Verify your BroncoBond account",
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

#needs to be updated
def get_user_from_data(data):
    """Accept both 'user' (preferred) and legacy 'username'."""
    try:
        user_value = data.get("user") or data.get("username") or ""
        return str(user_value).strip()
    except Exception:
        user_value = data.get("user") or data.get("username") or ""
        return str(user_value) if user_value is not None else ""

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