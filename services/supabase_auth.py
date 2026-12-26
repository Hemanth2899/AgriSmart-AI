"""Thin Supabase Auth (GoTrue) REST client + pure helpers that classify its replies.
Only the public ANON key is used. The service_role key is never needed and must never be put in this project."""
import requests


def call(base_url, anon_key, path, payload, params=None):
    r = requests.post(base_url.rstrip("/") + path, json=payload, params=params or None,
                      headers={"apikey": anon_key, "Content-Type": "application/json"}, timeout=20)
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.status_code, (body if isinstance(body, dict) else {})


def _code(body):
    return str(body.get("error_code") or body.get("error") or "").lower()


def _msg(body):
    return str(body.get("msg") or body.get("message") or body.get("error_description") or "").strip()


def classify_login(status, body):
    code, msg = _code(body), _msg(body).lower()
    if status == 200 and body.get("access_token"):
        return "ok"
    if code == "email_not_confirmed" or "not confirmed" in msg:
        return "not_confirmed"
    if status == 429 or "rate_limit" in code:
        return "rate_limited"
    if code in ("invalid_credentials", "invalid_grant") or "invalid login" in msg or status == 400:
        return "wrong_password"
    return "error"


def classify_signup(status, body):
    code, msg = _code(body), _msg(body)
    if status == 200:
        if body.get("access_token"):
            return "no_confirm", msg          # email confirmation is switched OFF in Supabase
        if body.get("identities") == []:
            return "exists", msg              # already-registered email (Supabase hides it behind an empty identities list)
        return "ok", msg
    if code in ("user_already_exists", "email_exists"):
        return "exists", msg
    if status == 429 or "rate_limit" in code:
        return "rate_limited", msg
    if code == "weak_password":
        return "weak", msg
    if code in ("email_address_invalid", "validation_failed"):
        return "invalid_email", msg
    if code == "email_address_not_authorized":
        return "not_authorized", msg
    return "error", msg
