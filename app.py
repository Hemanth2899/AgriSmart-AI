import os
from flask import Flask, jsonify, request
from config import Config
from extensions import db, migrate, login_manager

def create_app(config=Config):
    app = Flask(__name__); app.config.from_object(config)
    if app.config["APP_ENV"] == "production" and app.config["SECRET_KEY"].startswith("dev-only"):
        raise RuntimeError("Set a strong SECRET_KEY in production")
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    db.init_app(app); migrate.init_app(app, db); login_manager.init_app(app)
    from models import User, FertilizerProduct
    from services.knowledge import FERT_SEED

    @login_manager.user_loader
    def load_user(uid): return db.session.get(User, int(uid))

    @login_manager.unauthorized_handler
    def unauth():
        if request.path.startswith("/api/"): return jsonify(error="auth_required", message_en="Please log in.", message_te="దయచేసి లాగిన్ అవ్వండి."), 401
        from flask import redirect; return redirect("/login")

    @app.before_request
    def csrf_guard():  # custom header cannot be sent cross-site by plain forms -> blocks CSRF on cookie sessions
        if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.path.startswith("/api/") and request.headers.get("X-Requested-With") != "AgriSmart":
            return jsonify(error="csrf", message_en="Invalid request.", message_te="చెల్లని అభ్యర్థన."), 403

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff"); r.headers.setdefault("X-Frame-Options", "DENY"); r.headers.setdefault("Referrer-Policy", "same-origin"); return r

    for code in (404, 413, 500):
        def h(e, code=code):
            if request.path.startswith("/api/") or request.path.startswith("/media/"):
                return jsonify(error=f"http_{code}", message_en="Not found or too large." if code != 500 else "Server error.", message_te="కనుగొనబడలేదు లేదా చాలా పెద్దది." if code != 500 else "సర్వర్ లోపం."), code
            return (f"<h3>{code}</h3><a href='/'>Home</a>", code)
        app.register_error_handler(code, h)

    from routes.pages import bp as pages; from routes.auth import bp as auth; from routes.farm import bp as farm; from routes.ai import bp as ai; from routes.data import bp as data; from routes.inspection import bp as inspection
    for b in (pages, auth, farm, ai, data, inspection): app.register_blueprint(b)

    def setup_db():
        db.create_all()
        for n, te, comp, pen, pte, sen, ste in FERT_SEED:
            if not FertilizerProduct.query.filter_by(name=n).first():
                db.session.add(FertilizerProduct(name=n, name_te=te, composition=comp, purpose_en=pen, purpose_te=pte, safety_en=sen, safety_te=ste, source_note="Standard fertilizer grades"))
        db.session.commit()

    @app.cli.command("init-db")
    def init_db():
        """Create tables and seed fertilizer products. For MySQL in production prefer: flask db init/migrate/upgrade."""
        setup_db(); print("Database ready.")

    @app.cli.command("notify-all")
    def notify_all():
        """Create alerts and email them for every farmer. Run daily (Task Scheduler / cron)."""
        from routes.data import generate_notifications
        n = 0
        for u in User.query.filter_by(is_active_flag=True).all():
            if u.profile:
                try:
                    generate_notifications(u, background=False); n += 1
                except Exception as e:
                    db.session.rollback(); print("notify error for user", u.id, e)
        print("Checked", n, "farmers")

    with app.app_context():
        setup_db()

    return app

app = create_app()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=app.config["APP_ENV"] != "production")