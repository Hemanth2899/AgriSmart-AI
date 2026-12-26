"""Email copies of in-app notifications, sent to the farmer's REGISTERED email (only if it is verified and they have not opted out)."""
import smtplib
import threading
from email.message import EmailMessage
from flask import current_app


def build_digest(items, te):
    """items: list of (title_en, title_te, body_en, body_te). Returns (subject, body). One email per run, never one per alert."""
    pick = (lambda i: (i[1], i[3])) if te else (lambda i: (i[0], i[2]))
    if len(items) == 1:
        title, body = pick(items[0])
        subject = "AgriSmart AI: " + title
        text = body
    else:
        subject = f"AgriSmart AI: {len(items)} కొత్త హెచ్చరికలు" if te else f"AgriSmart AI: {len(items)} new alerts"
        text = "\n\n".join(f"• {pick(i)[0]}\n  {pick(i)[1]}" for i in items)
    footer = ("\n\n— AgriSmart AI\nఈ ఈమెయిల్ హెచ్చరికలు ఆపాలంటే: ప్రొఫైల్ → నోటిఫికేషన్లలో 'email' ఎంపికను తీసివేయండి." if te
              else "\n\n— AgriSmart AI\nTo stop these emails: Profile → Notifications → untick 'email'.")
    return subject, text + footer


def send_mail(to, subject, body):
    c = current_app.config
    if not (c.get("SMTP_HOST") and c.get("SMTP_USER") and c.get("SMTP_PASSWORD")):
        print("EMAIL NOT SENT: SMTP_HOST / SMTP_USER / SMTP_PASSWORD are not set in .env")
        return False
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, c.get("SMTP_FROM") or c["SMTP_USER"], to
    m.set_content(body)
    try:
        with smtplib.SMTP(c["SMTP_HOST"], c["SMTP_PORT"], timeout=30) as s:
            s.starttls()
            s.login(c["SMTP_USER"], c["SMTP_PASSWORD"])
            s.send_message(m)
        return True
    except Exception as e:
        print("EMAIL SEND ERROR:", e)
        return False


def notify_user_email(user, items, background=True):
    prof = user.profile
    prefs = (prof.notif_prefs if prof else None) or {}
    if prefs.get("email", True) is False or not user.is_verified:
        return False
    to = user.email or (prof.contact_email if prof else None)
    if not to or not items:
        return False
    subject, body = build_digest(items, bool(prof and prof.language == "te"))
    if not background:
        return send_mail(to, subject, body)
    app = current_app._get_current_object()

    def run():
        with app.app_context():
            send_mail(to, subject, body)
    threading.Thread(target=run, daemon=True).start()
    return True