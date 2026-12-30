from functools import wraps
import time

from flask import Blueprint, Response, jsonify, redirect, render_template, request, session
from psycopg2.extras import RealDictCursor

from services import inspection_service as INS

bp = Blueprint("inspection", __name__)

GOV_IDLE_TIMEOUT = 60 * 60 * 2  # 2 hours idle timeout

ROLE_HOME = {
    "super_admin": "/inspection/super-admin",
    "district_admin": "/inspection/district-admin",
    "sachivalayam_staff": "/inspection/staff",
}


def _client_ip() -> str:
    fwd = request.headers.get("X-Forwarded-For", "")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return (request.remote_addr or "")[:64]


def _err(e: INS.InspectionError):
    return jsonify(ok=False, error=e.code, message=e.message), e.status


def _read_purge_flag() -> bool:
    q = (request.args.get("purge_data") or "").strip().lower()
    if q in ("1", "true", "yes"):
        return True
    if q in ("0", "false", "no"):
        return False
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return False
    val = payload.get("purge_data", False)
    if isinstance(val, str):
        return val.strip().lower() in ("1", "true", "yes")
    return bool(val)


def _load_verified_gov_user():
    gov_sess = session.get("gov_user")
    if not gov_sess or not gov_sess.get("user_id"):
        return None
    now = time.time()
    if now - gov_sess.get("last_activity", 0) > GOV_IDLE_TIMEOUT:
        session.pop("gov_user", None)
        return None
    with INS.get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            ctx = INS.get_gov_user_context(cur, gov_sess["user_id"])
            if not ctx or not ctx["is_active"]:
                session.pop("gov_user", None)
                return None
            if ctx["role_code"] == "sachivalayam_staff":
                if not gov_sess.get("staff_id_verified") or not ctx.get("active_staff_id_masked"):
                    session.pop("gov_user", None)
                    return None
    gov_sess["last_activity"] = now
    session["gov_user"] = gov_sess
    session.modified = True
    return dict(ctx)


def gov_required(roles=None):
    allowed = set(roles) if roles else None

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                ctx = _load_verified_gov_user()
            except INS.InspectionError as e:
                if request.path.startswith("/api/"):
                    return _err(e)
                return render_template("inspection/login.html", pending_staff=None, init_error=e.message), e.status

            if not ctx:
                if request.path.startswith("/api/"):
                    return jsonify(ok=False, error="gov_auth_required", message="Please sign in via Government Staff Login."), 401
                return redirect("/inspection/login")

            if allowed and ctx["role_code"] not in allowed:
                if request.path.startswith("/api/"):
                    return jsonify(ok=False, error="forbidden", message="You are not authorized to access this resource."), 403
                return redirect(ROLE_HOME.get(ctx["role_code"], "/inspection/login"))

            return fn(ctx, *args, **kwargs)

        return wrapper

    return decorator


# ============================ PAGE ROUTES ============================

@bp.get("/inspection")
@bp.get("/inspection/")
def inspection_root():
    try:
        ctx = _load_verified_gov_user()
    except INS.InspectionError:
        ctx = None
    if ctx:
        return redirect(ROLE_HOME.get(ctx["role_code"], "/inspection/login"))
    return redirect("/inspection/login")


@bp.get("/inspection/login")
def inspection_login_page():
    try:
        ctx = _load_verified_gov_user()
    except INS.InspectionError as e:
        return render_template("inspection/login.html", pending_staff=None, init_error=e.message)
    if ctx:
        return redirect(ROLE_HOME.get(ctx["role_code"], "/inspection/login"))
    return render_template("inspection/login.html", pending_staff=session.get("gov_pending"), init_error=None)


@bp.get("/inspection/super-admin")
@gov_required(["super_admin"])
def super_admin_page(ctx):
    return render_template("inspection/super_admin.html", gov_user=ctx)


@bp.get("/inspection/district-admin")
@gov_required(["district_admin"])
def district_admin_page(ctx):
    return render_template("inspection/district_admin.html", gov_user=ctx)


@bp.get("/inspection/staff")
@gov_required(["sachivalayam_staff"])
def staff_dashboard_page(ctx):
    return render_template("inspection/staff_dashboard.html", gov_user=ctx)


# ============================ AUTH APIs ==============================

@bp.post("/api/inspection/auth/login")
def api_gov_login():
    data = request.get_json(silent=True) or {}
    ip = _client_ip()
    try:
        email = INS.normalize_email(data.get("email"))
        password = data.get("password") or ""
        if not password:
            raise INS.InspectionError("missing_password", "Enter your password.")

        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if INS.is_rate_limited(cur, ["gov_login_failed"], ip, email, max_attempts=8, window_minutes=5):
                    raise INS.InspectionError("too_many_attempts", "Too many failed login attempts. Try again in 5 minutes.", 429)

        ok, auth_res = INS.supabase_password_login(email, password)
        if not ok:
            with INS.get_db() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    INS.log_audit(cur, None, None, "gov_login_failed", "government_users", None, {"email": email, "reason": auth_res}, ip)
            if auth_res == "rate_limited":
                raise INS.InspectionError("too_many_attempts", "Too many login attempts. Please wait a few minutes.", 429)
            raise INS.InspectionError("invalid_credentials", "Invalid email or password.", 401)

        user_id = auth_res.get("id")
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                ctx = INS.get_gov_user_context(cur, user_id)
                if not ctx:
                    INS.log_audit(cur, None, None, "gov_login_failed", "government_users", None, {"email": email, "reason": "not_gov_user"}, ip)
                    raise INS.InspectionError("not_authorized", "This account is not registered for Government Field Inspection.", 403)
                if not ctx["is_active"]:
                    INS.log_audit(cur, ctx["user_id"], ctx["role_code"], "gov_login_blocked", "government_users", ctx["user_id"], {"reason": "inactive"}, ip)
                    raise INS.InspectionError("account_disabled", "Your government account is deactivated. Contact Super Admin.", 403)

                if ctx["role_code"] == "sachivalayam_staff":
                    if not ctx.get("sachivalayam_id"):
                        raise INS.InspectionError("no_assignment", "No Sachivalayam is assigned to your account. Contact Super Admin.", 403)
                    if not ctx.get("active_staff_id_masked"):
                        INS.log_audit(cur, ctx["user_id"], ctx["role_code"], "gov_login_blocked", "staff_verification_ids", ctx["user_id"], {"reason": "no_active_staff_id"}, ip)
                        raise INS.InspectionError("staff_id_revoked", "Your Staff ID is missing or revoked. Contact Super Admin.", 403)

                    session.pop("gov_user", None)
                    session["gov_pending"] = {
                        "user_id": ctx["user_id"],
                        "email": ctx["email"],
                        "full_name": ctx["full_name"],
                        "sachivalayam_id": ctx["sachivalayam_id"],
                        "sachivalayam_name": ctx["sachivalayam_name"],
                        "sachivalayam_code": ctx.get("sachivalayam_code"),
                        "mandal_name": ctx["mandal_name"],
                        "district_name": ctx["staff_district_name"],
                        "state_name": ctx["staff_state_name"],
                        "started_at": time.time(),
                    }
                    session.permanent = False
                    INS.log_audit(cur, ctx["user_id"], ctx["role_code"], "staff_step1_passed", "government_users", ctx["user_id"], {"email": email}, ip)
                    return jsonify(
                        ok=True,
                        requires_staff_id=True,
                        pending={
                            "email": ctx["email"],
                            "full_name": ctx["full_name"],
                            "sachivalayam_name": ctx["sachivalayam_name"],
                            "sachivalayam_code": ctx.get("sachivalayam_code"),
                        },
                    )

                if ctx["role_code"] == "district_admin" and not ctx.get("district_id"):
                    raise INS.InspectionError("no_assignment", "No district is assigned to your account. Contact Super Admin.", 403)

                session.pop("gov_pending", None)
                session["gov_user"] = {
                    "user_id": ctx["user_id"],
                    "role_code": ctx["role_code"],
                    "staff_id_verified": False,
                    "last_activity": time.time(),
                }
                session.permanent = False
                INS.log_audit(cur, ctx["user_id"], ctx["role_code"], "gov_login_success", "government_users", ctx["user_id"], {"email": email}, ip)
                return jsonify(ok=True, requires_staff_id=False, redirect=ROLE_HOME[ctx["role_code"]])
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/auth/verify-staff-id")
def api_verify_staff_id():
    pending = session.get("gov_pending")
    if not pending or time.time() - pending.get("started_at", 0) > 600:
        session.pop("gov_pending", None)
        return jsonify(ok=False, error="pending_expired", message="Login session expired. Please sign in again."), 401

    data = request.get_json(silent=True) or {}
    raw_staff_id = (data.get("staff_id") or "").strip()
    ip = _client_ip()
    try:
        if not raw_staff_id:
            raise INS.InspectionError("missing_staff_id", "Enter your unique Staff ID.")

        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if INS.is_rate_limited(cur, ["staff_id_failed"], ip, pending.get("email"), max_attempts=5, window_minutes=5):
                    raise INS.InspectionError("too_many_attempts", "Too many invalid Staff ID attempts. Try again in 5 minutes.", 429)

                ctx = INS.get_gov_user_context(cur, pending["user_id"])
                if not ctx or not ctx["is_active"] or ctx["role_code"] != "sachivalayam_staff":
                    session.pop("gov_pending", None)
                    raise INS.InspectionError("not_authorized", "Staff account is unavailable. Contact Super Admin.", 403)

                vid = INS.verify_staff_id_hash(cur, ctx["user_id"], ctx["sachivalayam_id"], raw_staff_id)
                if not vid:
                    INS.log_audit(
                        cur,
                        ctx["user_id"],
                        ctx["role_code"],
                        "staff_id_failed",
                        "staff_verification_ids",
                        ctx["user_id"],
                        {"email": ctx["email"]},
                        ip,
                    )
                    raise INS.InspectionError("invalid_staff_id", "Invalid or revoked Staff ID.", 401)

                session.pop("gov_pending", None)
                session["gov_user"] = {
                    "user_id": ctx["user_id"],
                    "role_code": ctx["role_code"],
                    "staff_id_verified": True,
                    "last_activity": time.time(),
                }
                session.permanent = False
                INS.log_audit(
                    cur,
                    ctx["user_id"],
                    ctx["role_code"],
                    "staff_login_verified",
                    "staff_verification_ids",
                    str(vid),
                    {"sachivalayam_id": ctx["sachivalayam_id"]},
                    ip,
                )
        return jsonify(ok=True, redirect=ROLE_HOME["sachivalayam_staff"])
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/auth/cancel-pending")
def api_cancel_pending():
    session.pop("gov_pending", None)
    return jsonify(ok=True)


@bp.post("/api/inspection/auth/logout")
def api_gov_logout():
    gov_sess = session.pop("gov_user", None)
    session.pop("gov_pending", None)
    if gov_sess and gov_sess.get("user_id"):
        try:
            with INS.get_db() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    INS.log_audit(cur, gov_sess["user_id"], gov_sess.get("role_code"), "gov_logout", "government_users", gov_sess["user_id"], {}, _client_ip())
        except Exception:
            pass
    return jsonify(ok=True, redirect="/inspection/login")


@bp.get("/api/inspection/auth/me")
@gov_required()
def api_gov_me(ctx):
    return jsonify(ok=True, user=ctx)


# ====================== LOCATION & ADMIN APIs ========================

@bp.get("/api/inspection/locations")
@gov_required(["super_admin"])
def api_list_locations(ctx):
    level = (request.args.get("level") or "state").strip()
    parent_raw = request.args.get("parent_id")
    parent_id = None
    if parent_raw not in (None, ""):
        try:
            parent_id = int(parent_raw)
        except ValueError:
            return jsonify(ok=False, error="invalid_parent", message="parent_id must be a number."), 400
    try:
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                rows = INS.list_locations(cur, level, parent_id)
        return jsonify(ok=True, items=rows)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/super-admin/locations/sachivalayam")
@gov_required(["super_admin"])
def api_create_sachivalayam_location(ctx):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.create_sachivalayam_location(ctx, payload, _client_ip())
        return jsonify(ok=True, **result), 201
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/super-admin/overview")
@gov_required(["super_admin"])
def api_super_admin_overview(ctx):
    try:
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                data = INS.get_super_admin_overview(cur)
        return jsonify(ok=True, **data)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/super-admin/accounts")
@gov_required(["super_admin"])
def api_create_gov_account(ctx):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.create_government_account(ctx, payload, _client_ip())
        return jsonify(ok=True, **result), 201
    except INS.InspectionError as e:
        return _err(e)


@bp.delete("/api/inspection/super-admin/accounts/<target_user_id>")
@gov_required(["super_admin"])
def api_delete_gov_account(ctx, target_user_id):
    purge_data = _read_purge_flag()
    try:
        result = INS.delete_government_account(ctx, target_user_id, purge_data=purge_data)
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/super-admin/staff/<target_user_id>/regenerate-id")
@gov_required(["super_admin"])
def api_regenerate_staff_id(ctx, target_user_id):
    try:
        result = INS.regenerate_staff_id(ctx, target_user_id, _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/super-admin/staff/<target_user_id>/revoke-id")
@gov_required(["super_admin"])
def api_revoke_staff_id(ctx, target_user_id):
    try:
        result = INS.revoke_staff_id(ctx, target_user_id, _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.patch("/api/inspection/super-admin/accounts/<target_user_id>/status")
@gov_required(["super_admin"])
def api_set_account_status(ctx, target_user_id):
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload.get("is_active"), bool):
        return jsonify(ok=False, error="invalid_field", message="is_active must be a boolean."), 400
    try:
        result = INS.set_account_status(ctx, target_user_id, payload["is_active"], _client_ip())
        return jsonify(ok=True, account=result)
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/district-admin/overview")
@gov_required(["district_admin"])
def api_district_admin_overview(ctx):
    try:
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                data = INS.get_district_admin_overview(cur, ctx)
        return jsonify(ok=True, **data)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/district-admin/staff")
@gov_required(["district_admin"])
def api_district_admin_create_staff(ctx):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    clean_payload = dict(payload)
    clean_payload["role_code"] = "sachivalayam_staff"  # locked server-side
    try:
        result = INS.create_government_account(ctx, clean_payload, _client_ip())
        return jsonify(ok=True, **result), 201
    except INS.InspectionError as e:
        return _err(e)


@bp.delete("/api/inspection/district-admin/staff/<target_user_id>")
@gov_required(["district_admin"])
def api_district_admin_delete_staff(ctx, target_user_id):
    purge_data = _read_purge_flag()
    try:
        result = INS.delete_government_account(ctx, target_user_id, purge_data=purge_data)
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/staff/overview")
@gov_required(["sachivalayam_staff"])
def api_staff_overview(ctx):
    try:
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                data = INS.get_staff_overview(cur, ctx)
        return jsonify(ok=True, **data)
    except INS.InspectionError as e:
        return _err(e)


# ================ STAGES 5-7: STAFF FARMER REGISTRATION APIs ================

@bp.get("/api/inspection/staff/farmers")
@gov_required(["sachivalayam_staff"])
def api_staff_list_farmers(ctx):
    try:
        data = INS.get_staff_farmers_data(ctx)
        return jsonify(ok=True, **data)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/staff/farmers")
@gov_required(["sachivalayam_staff"])
def api_staff_add_farmer(ctx):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.add_staff_farmer(ctx, payload, _client_ip())
        return jsonify(ok=True, **result), 201
    except INS.InspectionError as e:
        return _err(e)


@bp.put("/api/inspection/staff/farmers/<int:farmer_id>")
@gov_required(["sachivalayam_staff"])
def api_staff_update_farmer(ctx, farmer_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.update_staff_farmer(ctx, farmer_id, payload, _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.delete("/api/inspection/staff/farmers/<int:farmer_id>")
@gov_required(["sachivalayam_staff"])
def api_staff_delete_farmer(ctx, farmer_id):
    try:
        result = INS.delete_staff_farmer(ctx, farmer_id, _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/staff/save-draft")
@gov_required(["sachivalayam_staff"])
def api_staff_save_draft(ctx):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.save_staff_draft_batch(ctx, payload.get("rows"), _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


# ================ STAGE 8: SUBMIT, REVIEW, DEADLINES & EXPORT ================

@bp.post("/api/inspection/staff/submit")
@gov_required(["sachivalayam_staff"])
def api_staff_final_submit(ctx):
    try:
        result = INS.final_submit_staff_submission(ctx, _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/district-admin/submissions/<int:submission_id>")
@gov_required(["district_admin"])
def api_district_submission_detail(ctx, submission_id):
    try:
        data = INS.get_district_submission_detail(ctx, submission_id)
        return jsonify(ok=True, **data)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/district-admin/submissions/<int:submission_id>/review")
@gov_required(["district_admin"])
def api_district_review_submission(ctx, submission_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.review_district_submission(ctx, submission_id, payload, _client_ip())
        return jsonify(ok=True, **result)
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/super-admin/deadlines")
@gov_required(["super_admin"])
def api_super_admin_list_deadlines(ctx):
    try:
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                items = INS.list_deadlines(cur)
        return jsonify(ok=True, items=items)
    except INS.InspectionError as e:
        return _err(e)


@bp.post("/api/inspection/super-admin/deadlines")
@gov_required(["super_admin"])
def api_super_admin_save_deadline(ctx):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_payload", message="Send a valid JSON object."), 400
    try:
        result = INS.save_deadline(ctx, payload, _client_ip())
        status_code = 200 if payload.get("id") not in (None, "") else 201
        return jsonify(ok=True, **result), status_code
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/super-admin/submissions")
@gov_required(["super_admin"])
def api_super_admin_list_submissions(ctx):
    state_raw = (request.args.get("state_id") or "").strip()
    state_id = None
    if state_raw:
        try:
            state_id = int(state_raw)
        except ValueError:
            return jsonify(ok=False, error="invalid_state", message="state_id must be a number."), 400
        if state_id <= 0:
            return jsonify(ok=False, error="invalid_state", message="state_id must be a positive number."), 400
    status_filter = (request.args.get("status") or "").strip() or None
    try:
        with INS.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                items = INS.get_super_admin_submissions(cur, state_id=state_id, status_filter=status_filter)
        return jsonify(ok=True, items=items)
    except INS.InspectionError as e:
        return _err(e)


@bp.get("/api/inspection/export/csv")
@gov_required(["super_admin", "district_admin", "sachivalayam_staff"])
def api_export_inspection_csv(ctx):
    submission_id_raw = (request.args.get("submission_id") or "").strip() or None
    state_id_raw = (request.args.get("state_id") or "").strip() or None
    status_filter = (request.args.get("status") or "").strip() or None
    try:
        csv_data, filename = INS.export_farmers_csv(
            ctx,
            submission_id_raw=submission_id_raw,
            state_id_raw=state_id_raw,
            status_filter=status_filter,
            ip_address=_client_ip(),
        )
        return Response(
            csv_data,
            mimetype="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )
    except INS.InspectionError as e:
        return _err(e)