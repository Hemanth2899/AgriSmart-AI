from flask import Blueprint, render_template, redirect, url_for, send_from_directory, abort, current_app
from flask_login import login_required, current_user

bp = Blueprint("pages", __name__)
PROTECTED = {"dashboard": "dashboard.html", "profile": "profile.html", "fields": "fields.html", "soil": "soil.html", "crop-recommendation": "crop_recommendation.html",
             "disease": "disease.html", "fertilizer": "fertilizer.html", "crop-calendar": "crop_calendar.html", "irrigation": "irrigation.html", "weather": "weather.html",
             "market": "market.html", "assistant": "assistant.html", "notifications": "notifications.html", "reports": "reports.html", "register": "register.html"}

@bp.get("/")
def index(): return render_template("index.html")
@bp.get("/login")
def login_page():
    if current_user.is_authenticated: return redirect(url_for("pages.page", name="dashboard"))
    return render_template("login.html")
@bp.get("/<name>")
@login_required
def page(name):
    if name not in PROTECTED: abort(404)
    return render_template(PROTECTED[name], active=name)
@bp.get("/media/<int:uid>/<path:rest>")
@login_required
def media(uid, rest):
    if uid != current_user.id: abort(404)
    return send_from_directory(current_app.config["UPLOAD_DIR"], f"{uid}/{rest}")
