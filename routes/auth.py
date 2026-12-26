from flask import Blueprint, request, jsonify, current_app
from flask_login import login_user, logout_user, login_required, current_user
from services import auth_service as A
from utils import err

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

def _wrap(fn):
    try: return fn()
    except A.AuthError as e:
        r = jsonify(error=e.code, message_en=e.en, message_te=e.te, **e.extra); return r, e.status

@bp.post("/send-otp")
def send_otp():
    d = request.get_json(silent=True) or {}
    return _wrap(lambda: jsonify(A.send_code(d.get("channel"), d.get("target"))))

@bp.post("/verify-otp")
def verify_otp():
    d = request.get_json(silent=True) or {}
    def go():
        u = A.verify_code(d.get("channel"), d.get("target"), d.get("code"))
        login_user(u, remember=False)
        return jsonify(ok=True, profile_complete=bool(u.profile and u.profile.name and u.profile.district), language=u.profile.language if u.profile else "en")
    return _wrap(go)

@bp.post("/google")
def google():
    d = request.get_json(silent=True) or {}
    def go():
        u = A.google_login(d.get("credential", ""))
        login_user(u, remember=False)
        return jsonify(ok=True, profile_complete=bool(u.profile and u.profile.name and u.profile.district), language=u.profile.language if u.profile else "en")
    return _wrap(go)

@bp.get("/config")
def cfg():
    c = current_app.config
    return jsonify(google_client_id=c["GOOGLE_CLIENT_ID"], dev_otp_allowed=c["ALLOW_DEV_OTP"], sms_configured=bool(c["SMS_PROVIDER"]), env=c["APP_ENV"])

@bp.post("/logout")
@login_required
def logout():
    logout_user(); return jsonify(ok=True)

@bp.get("/me")
def me():
    if not current_user.is_authenticated: return jsonify(authenticated=False)
    return jsonify(authenticated=True, profile=current_user.profile.to_dict() if current_user.profile else None)


# ======================= Supabase email + password =======================
import os
import time
from collections import defaultdict
import requests
from extensions import db
from models import User, FarmerProfile, utcnow
from services import supabase_auth as SB

_attempts = defaultdict(list)


def _too_many(key, limit=10, window=300):
    now = time.time()
    _attempts[key] = [t for t in _attempts[key] if now - t < window]
    if len(_attempts[key]) >= limit:
        return True
    _attempts[key].append(now)
    return False


def _sb(path, payload, params=None):
    c = current_app.config
    if not (c.get("SUPABASE_URL") and c.get("SUPABASE_ANON_KEY")):
        raise A.AuthError("supabase_not_configured", "Supabase is not configured on this server (set SUPABASE_URL and SUPABASE_ANON_KEY in .env).", "ఈ సర్వర్‌లో Supabase సెట్ చేయలేదు.", 503)
    try:
        return SB.call(c["SUPABASE_URL"], c["SUPABASE_ANON_KEY"], path, payload, params)
    except requests.RequestException as e:
        print("SUPABASE ERROR:", e)
        raise A.AuthError("auth_unreachable", "Login service is not reachable right now. Try again.", "లాగిన్ సేవ ఇప్పుడు అందుబాటులో లేదు. మళ్లీ ప్రయత్నించండి.", 503)


@bp.post("/email/signup")
def email_signup():
    d = request.get_json(silent=True) or {}

    def go():
        email = A.normalize("email", d.get("email"))
        pw = d.get("password") or ""
        if not 8 <= len(pw) <= 72:
            raise A.AuthError("weak_password", "Password must be 8 to 72 characters.", "పాస్‌వర్డ్ 8 నుండి 72 అక్షరాలు ఉండాలి.")
        if _too_many(f"signup:{request.remote_addr}"):
            raise A.AuthError("too_many", "Too many attempts. Try again in a few minutes.", "చాలా ప్రయత్నాలు. కొన్ని నిమిషాల తర్వాత ప్రయత్నించండి.", 429)
        base_url = os.environ.get("APP_URL", "https://agrismart-ai-7ore.onrender.com").rstrip("/")
        redirect = base_url + "/api/auth/email-confirmed"
        status, body = _sb("/auth/v1/signup", {"email": email, "password": pw}, {"redirect_to": redirect})
        kind, msg = SB.classify_signup(status, body)
        if kind == "exists":
            if not User.query.filter_by(email=email).first():
                u = User(email=email, is_verified=False)
                db.session.add(u)
                db.session.flush()
                db.session.add(FarmerProfile(user_id=u.id, contact_email=email))
                db.session.commit()
            raise A.AuthError("email_exists", "This email is already registered. Please log in.", "ఈ ఈమెయిల్ ఇప్పటికే నమోదైంది. లాగిన్ అవ్వండి.", 409)
        if kind == "rate_limited":
            raise A.AuthError("email_rate_limited", "Too many emails were sent. Wait a while and try again.", "చాలా ఈమెయిల్‌లు పంపారు. కొంత సేపు ఆగి మళ్లీ ప్రయత్నించండి.", 429)
        if kind == "weak":
            raise A.AuthError("weak_password", "Password is too weak. Use a longer one with letters and numbers.", "పాస్‌వర్డ్ బలహీనంగా ఉంది. అక్షరాలు, అంకెలతో పొడవైనది ఇవ్వండి.")
        if kind == "invalid_email":
            raise A.AuthError("bad_email", "Enter a valid email address.", "సరైన ఈమెయిల్ చిరునామా ఇవ్వండి.")
        if kind == "not_authorized":
            raise A.AuthError("email_not_authorized", "Supabase's default mail service cannot send to this address. Set up custom SMTP in Supabase (see the setup guide).", "Supabase డిఫాల్ట్ మెయిల్ ఈ చిరునామాకు పంపదు. Supabaseలో custom SMTP సెట్ చేయండి.", 502)
        if kind == "error":
            raise A.AuthError("signup_failed", "Sign up failed: " + (msg or "unknown error"), "సైన్ అప్ విఫలమైంది.", 502)
        if not User.query.filter_by(email=email).first():
            u = User(email=email, is_verified=False)
            db.session.add(u)
            db.session.flush()
            db.session.add(FarmerProfile(user_id=u.id, contact_email=email))
            db.session.commit()
        if kind == "no_confirm":
            raise A.AuthError("confirm_off", "Account created, but email confirmation is OFF in Supabase. Turn on Authentication > Providers > Email > Confirm email.", "ఖాతా తయారైంది, కానీ Supabaseలో Confirm email ఆఫ్‌లో ఉంది. దాన్ని ఆన్ చేయండి.", 500)
        return jsonify(ok=True, message_en="We sent a confirmation link to your email. Open it, then come back here and log in with your email and password.",
                       message_te="మీ ఈమెయిల్‌కు ధృవీకరణ లింక్ పంపాం. దాన్ని తెరిచి, తిరిగి ఇక్కడకు వచ్చి మీ ఈమెయిల్, పాస్‌వర్డ్‌తో లాగిన్ అవ్వండి.")
    return _wrap(go)


@bp.post("/email/login")
def email_login():
    d = request.get_json(silent=True) or {}

    def go():
        if not (d.get("email") or "").strip() or not d.get("password"):
            raise A.AuthError("missing", "Enter your email and password.", "మీ ఈమెయిల్, పాస్‌వర్డ్ ఇవ్వండి.")
        email = A.normalize("email", d.get("email"))
        if _too_many(f"login:{request.remote_addr}:{email}"):
            raise A.AuthError("too_many", "Too many attempts. Try again in a few minutes.", "చాలా ప్రయత్నాలు. కొన్ని నిమిషాల తర్వాత ప్రయత్నించండి.", 429)
        u = User.query.filter_by(email=email).first()
        if not u:
            raise A.AuthError("email_not_found", "This email does not exist. Please sign up first.", "ఈ ఈమెయిల్ లేదు. ముందు సైన్ అప్ అవ్వండి.", 404)
        status, body = _sb("/auth/v1/token", {"email": email, "password": d["password"]}, {"grant_type": "password"})
        kind = SB.classify_login(status, body)
        if kind == "ok":
            if not (body.get("user") or {}).get("email_confirmed_at"):
                raise A.AuthError("email_not_confirmed", "Please confirm your email first. Check your inbox and spam folder.", "ముందు మీ ఈమెయిల్ ధృవీకరించండి. ఇన్‌బాక్స్, స్పామ్ చూడండి.", 403)
            u.is_verified = True
            u.last_login = utcnow()
            db.session.commit()
            login_user(u, remember=False)
            prof = u.profile
            return jsonify(ok=True, profile_complete=bool(prof and prof.name and prof.district), language=prof.language if prof else "en")
        if kind == "not_confirmed":
            raise A.AuthError("email_not_confirmed", "Please confirm your email first. Check your inbox and spam folder.", "ముందు మీ ఈమెయిల్ ధృవీకరించండి. ఇన్‌బాక్స్, స్పామ్ చూడండి.", 403)
        if kind == "rate_limited":
            raise A.AuthError("too_many", "Too many attempts. Try again in a few minutes.", "చాలా ప్రయత్నాలు. కొన్ని నిమిషాల తర్వాత ప్రయత్నించండి.", 429)
        if kind == "wrong_password":
            raise A.AuthError("wrong_password", "Wrong password. Try again. (If you signed up with Google or phone, use that option.)", "పాస్‌వర్డ్ తప్పు. మళ్లీ ప్రయత్నించండి. (Google లేదా ఫోన్‌తో చేరితే అదే వాడండి.)", 401)
        raise A.AuthError("login_failed", "Login failed. Please try again.", "లాగిన్ విఫలమైంది. మళ్లీ ప్రయత్నించండి.", 502)
    return _wrap(go)


@bp.post("/email/resend")
def email_resend():
    d = request.get_json(silent=True) or {}

    def go():
        email = A.normalize("email", d.get("email"))
        if _too_many(f"resend:{request.remote_addr}:{email}", limit=3):
            raise A.AuthError("too_many", "Too many requests. Wait a few minutes.", "చాలా అభ్యర్థనలు. కొన్ని నిమిషాలు ఆగండి.", 429)
        status, body = _sb("/auth/v1/resend", {"type": "signup", "email": email})
        if status == 429:
            raise A.AuthError("email_rate_limited", "Too many emails were sent. Wait a while and try again.", "చాలా ఈమెయిల్‌లు పంపారు. కొంత సేపు ఆగి మళ్లీ ప్రయత్నించండి.", 429)
        return jsonify(ok=True, message_en="If this email is waiting for confirmation, a new link was sent.", message_te="ఈ ఈమెయిల్ ధృవీకరణ కోసం ఎదురుచూస్తుంటే కొత్త లింక్ పంపాం.")
    return _wrap(go)


@bp.get("/email-confirmed")
def email_confirmed():
    if current_user.is_authenticated:
        logout_user()
    base_url = os.environ.get("APP_URL", "https://agrismart-ai-7ore.onrender.com").rstrip("/")
    login_url = f"{base_url}/login"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Email Confirmed - AgriSmart AI</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body class="bg-light d-flex align-items-center justify-content-center p-3" style="min-height:100vh;">
  <div class="card shadow-sm p-4 text-center" style="max-width:420px; width:100%; border-radius:20px;">
    <div style="font-size:3rem; color:#1b7f3b;">&#10004;</div>
    <h3 class="mt-2 fw-bold text-success">Confirmed Successfully!</h3>
    <p class="text-muted">Your email has been verified. You can now log in to your AgriSmart AI account.</p>
    <a href="{login_url}" onclick="window.location.replace('{login_url}'); return false;" class="btn btn-success w-100 py-2 mt-2" style="border-radius:12px;">Back to Login</a>
  </div>
</body>
</html>"""