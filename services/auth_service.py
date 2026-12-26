"""OTP issuing/verification. Codes are stored only as HMAC hashes. Real delivery via MSG91/Twilio (SMS) or SMTP (email).
Development-only demo OTPs are returned ONLY when ALLOW_DEV_OTP=true and APP_ENV!=production, and are flagged dev_mode."""
import hmac, hashlib, secrets, re, smtplib
from datetime import timedelta
from email.message import EmailMessage
import requests
from flask import current_app
from extensions import db
from models import AuthToken, User, FarmerProfile, utcnow

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

class AuthError(Exception):
    def __init__(self, code, en, te, status=400, extra=None):
        self.code, self.en, self.te, self.status, self.extra = code, en, te, status, extra or {}

def normalize(channel, target):
    target = (target or "").strip()
    if channel == "sms":
        digits = re.sub(r"\D", "", target)
        if digits.startswith("91") and len(digits) == 12: digits = digits[2:]
        if not PHONE_RE.match(digits):
            raise AuthError("bad_phone", "Enter a valid 10-digit Indian mobile number.", "సరైన 10 అంకెల భారత మొబైల్ నంబర్ ఇవ్వండి.")
        return digits
    if channel == "email":
        target = target.lower()
        if not EMAIL_RE.match(target) or len(target) > 190:
            raise AuthError("bad_email", "Enter a valid email address.", "సరైన ఈమెయిల్ చిరునామా ఇవ్వండి.")
        return target
    raise AuthError("bad_channel", "Unsupported channel.", "ఈ విధానం మద్దతు లేదు.")

def _hash(code, target):
    return hmac.new(current_app.config["SECRET_KEY"].encode(), f"{target}:{code}".encode(), hashlib.sha256).hexdigest()

def _send_sms(phone, code):
    c = current_app.config; prov = c["SMS_PROVIDER"]
    if prov == "msg91" and c["MSG91_AUTHKEY"] and c["MSG91_TEMPLATE_ID"]:
        r = requests.post("https://control.msg91.com/api/v5/otp", params={"template_id": c["MSG91_TEMPLATE_ID"], "mobile": "91" + phone, "authkey": c["MSG91_AUTHKEY"], "otp": code}, timeout=15)
        return r.ok and r.json().get("type") == "success"
    if prov == "twilio" and c["TWILIO_ACCOUNT_SID"] and c["TWILIO_AUTH_TOKEN"] and c["TWILIO_FROM"]:
        r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{c['TWILIO_ACCOUNT_SID']}/Messages.json",
                          data={"To": "+91" + phone, "From": c["TWILIO_FROM"], "Body": f"AgriSmart AI code: {code}. Valid 5 minutes."},
                          auth=(c["TWILIO_ACCOUNT_SID"], c["TWILIO_AUTH_TOKEN"]), timeout=15)
        return r.status_code in (200, 201)
    return None  # not configured

def _send_email(addr, code):
    c = current_app.config
    if not (c["SMTP_HOST"] and c["SMTP_USER"] and c["SMTP_PASSWORD"]): return None
    m = EmailMessage(); m["Subject"] = "AgriSmart AI verification code"; m["From"] = c["SMTP_FROM"] or c["SMTP_USER"]; m["To"] = addr
    m.set_content(f"Your AgriSmart AI verification code is {code}. It is valid for 5 minutes.\nమీ AgriSmart AI ధృవీకరణ కోడ్: {code}")
    with smtplib.SMTP(c["SMTP_HOST"], c["SMTP_PORT"], timeout=15) as s:
        s.starttls(); s.login(c["SMTP_USER"], c["SMTP_PASSWORD"]); s.send_message(m)
    return True

def send_code(channel, target):
    c = current_app.config; now = utcnow()
    target = normalize(channel, target)
    last = AuthToken.query.filter_by(channel=channel, target=target).order_by(AuthToken.id.desc()).first()
    if last and (now - last.created_at).total_seconds() < c["OTP_RESEND_COOLDOWN"]:
        wait = int(c["OTP_RESEND_COOLDOWN"] - (now - last.created_at).total_seconds()) + 1
        raise AuthError("cooldown", f"Please wait {wait}s before requesting another code.", f"మరో కోడ్ కోసం {wait} సెకన్లు వేచి ఉండండి.", 429, {"retry_after": wait})
    sent = AuthToken.query.filter(AuthToken.channel == channel, AuthToken.target == target, AuthToken.created_at > now - timedelta(hours=1)).count()
    if sent >= c["OTP_MAX_SENDS_PER_HOUR"]:
        raise AuthError("too_many", "Too many codes requested. Try again in an hour.", "చాలా కోడ్‌లు అడిగారు. ఒక గంట తర్వాత ప్రయత్నించండి.", 429)
    code = f"{secrets.randbelow(10**6):06d}"
    delivered = _send_sms(target, code) if channel == "sms" else _send_email(target, code)
    dev = False
    if delivered is None:
        if not c["ALLOW_DEV_OTP"]:
            raise AuthError("provider_not_configured", "OTP delivery is not configured on this server.", "ఈ సర్వర్‌లో OTP పంపే సేవ సెట్ చేయలేదు.", 503)
        dev = True
    elif delivered is False:
        raise AuthError("delivery_failed", "Could not send the code. Please try again.", "కోడ్ పంపలేకపోయాం. మళ్లీ ప్రయత్నించండి.", 502)
    db.session.add(AuthToken(channel=channel, target=target, code_hash=_hash(code, target), expires_at=now + timedelta(seconds=c["OTP_TTL_SECONDS"]), dev_mode=dev))
    db.session.commit()
    out = {"sent": True, "target": target, "expires_in": c["OTP_TTL_SECONDS"], "dev_mode": dev}
    if dev:
        out["dev_otp"] = code
        out["dev_warning"] = "DEVELOPMENT ONLY: this is a demo code shown on screen. No SMS/email was sent and this is NOT real verification."
    return out

def verify_code(channel, target, code):
    c = current_app.config; target = normalize(channel, target); now = utcnow()
    tok = AuthToken.query.filter_by(channel=channel, target=target, consumed=False).order_by(AuthToken.id.desc()).first()
    if not tok or tok.expires_at < now:
        raise AuthError("expired", "Code expired. Request a new one.", "కోడ్ గడువు ముగిసింది. కొత్తది అడగండి.")
    if tok.attempts >= c["OTP_MAX_ATTEMPTS"]:
        raise AuthError("locked", "Too many wrong attempts. Request a new code.", "చాలా తప్పు ప్రయత్నాలు. కొత్త కోడ్ అడగండి.", 429)
    tok.attempts += 1
    if not hmac.compare_digest(tok.code_hash, _hash((code or "").strip(), target)):
        db.session.commit()
        raise AuthError("wrong_code", "Incorrect code.", "కోడ్ తప్పు.")
    tok.consumed = True
    col = "phone" if channel == "sms" else "email"
    user = User.query.filter_by(**{col: target}).first()
    if not user:
        user = User(**{col: target}); db.session.add(user); db.session.flush()
        db.session.add(FarmerProfile(user_id=user.id, **({"contact_phone": target} if col == "phone" else {"contact_email": target})))
    user.is_verified = True; user.last_login = now
    tok.user_id = user.id; db.session.commit()
    return user

def google_login(credential):
    cid = current_app.config["GOOGLE_CLIENT_ID"]
    if not cid: raise AuthError("google_not_configured", "Google sign-in is not configured.", "Google లాగిన్ సెట్ చేయలేదు.", 503)
    from google.oauth2 import id_token
    from google.auth.transport import requests as greq
    try:
        info = id_token.verify_oauth2_token(credential, greq.Request(), cid)
    except Exception:
        raise AuthError("google_invalid", "Google sign-in could not be verified.", "Google ధృవీకరణ విఫలమైంది.", 401)
    if not info.get("email_verified"): raise AuthError("google_unverified", "Google email is not verified.", "Google ఈమెయిల్ ధృవీకరించబడలేదు.", 401)
    sub, email = info["sub"], info["email"].lower()
    user = User.query.filter_by(google_sub=sub).first() or User.query.filter_by(email=email).first()
    if not user:
        user = User(email=email, google_sub=sub); db.session.add(user); db.session.flush()
        db.session.add(FarmerProfile(user_id=user.id, name=info.get("name"), contact_email=email))
    user.google_sub = user.google_sub or sub; user.email = user.email or email
    user.is_verified = True; user.last_login = utcnow(); db.session.commit()
    return user
