from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import hmac
import re
import secrets
import uuid
import csv
import io

from flask import current_app
import psycopg2
from psycopg2.extras import Json, RealDictCursor
import requests

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[6-9][0-9]{9}$")
SACHIVALAYAM_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9/_-]{1,39}$")
LCB_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9/_-]{0,39}$")
ID_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ID_SYMS_1 = "@#$%"
ID_SYMS_2 = "#&*@"


class InspectionError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@contextmanager
def get_db():
    db_url = current_app.config.get("SUPABASE_DB_URL")
    if not db_url:
        raise InspectionError("db_not_configured", "SUPABASE_DB_URL is not configured.", 503)
    conn = psycopg2.connect(db_url, connect_timeout=10)
    conn.autocommit = False
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _sb_headers(api_key: str) -> dict:
    headers = {"apikey": api_key, "Content-Type": "application/json"}
    # Legacy JWT keys (anon/service_role) expect Bearer auth; sb_publishable_/sb_secret_ keys use apikey
    if api_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def supabase_password_login(email: str, password: str) -> tuple[bool, dict | str]:
    sb_url = (current_app.config.get("SUPABASE_URL") or "").rstrip("/")
    anon_key = current_app.config.get("SUPABASE_ANON_KEY") or ""
    if not (sb_url and anon_key):
        raise InspectionError("supabase_not_configured", "Supabase Auth is not configured.", 503)
    try:
        resp = requests.post(
            f"{sb_url}/auth/v1/token",
            params={"grant_type": "password"},
            headers=_sb_headers(anon_key),
            json={"email": email, "password": password},
            timeout=12,
        )
    except requests.RequestException:
        raise InspectionError("auth_unreachable", "Authentication service is temporarily unreachable.", 503)
    if resp.status_code == 200:
        data = resp.json()
        return True, data.get("user") or {}
    if resp.status_code == 429:
        return False, "rate_limited"
    return False, "invalid_credentials"


def supabase_admin_create_user(email: str, password: str, full_name: str, role_code: str) -> tuple[bool, str]:
    sb_url = (current_app.config.get("SUPABASE_URL") or "").rstrip("/")
    secret_key = current_app.config.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not (sb_url and secret_key):
        raise InspectionError(
            "service_key_missing",
            "SUPABASE_SERVICE_ROLE_KEY is required on the server to create government accounts.",
            503,
        )
    try:
        resp = requests.post(
            f"{sb_url}/auth/v1/admin/users",
            headers=_sb_headers(secret_key),
            json={
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name, "gov_role": role_code},
            },
            timeout=15,
        )
    except requests.RequestException:
        raise InspectionError("auth_unreachable", "Supabase Admin API is temporarily unreachable.", 503)
    if resp.status_code in (200, 201):
        body = resp.json()
        uid = body.get("id") or (body.get("user") or {}).get("id")
        if uid:
            return True, uid
    try:
        err_body = resp.json()
        msg = err_body.get("msg") or err_body.get("message") or err_body.get("error_description") or "Could not create user."
    except ValueError:
        msg = "Could not create user."
    if resp.status_code == 422 or "already" in msg.lower():
        return False, "An account with this email already exists in Supabase Auth."
    return False, msg


def supabase_admin_delete_user(user_id: str) -> None:
    sb_url = (current_app.config.get("SUPABASE_URL") or "").rstrip("/")
    secret_key = current_app.config.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not (sb_url and secret_key):
        return
    try:
        requests.delete(
            f"{sb_url}/auth/v1/admin/users/{user_id}",
            headers=_sb_headers(secret_key),
            timeout=10,
        )
    except requests.RequestException:
        pass


def supabase_admin_delete_user_checked(user_id: str) -> tuple[bool, str]:
    sb_url = (current_app.config.get("SUPABASE_URL") or "").rstrip("/")
    secret_key = current_app.config.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not (sb_url and secret_key):
        raise InspectionError(
            "service_key_missing",
            "SUPABASE_SERVICE_ROLE_KEY is required on the server to delete government accounts.",
            503,
        )
    try:
        resp = requests.delete(
            f"{sb_url}/auth/v1/admin/users/{user_id}",
            headers=_sb_headers(secret_key),
            timeout=20,
        )
    except requests.RequestException as exc:
        raise InspectionError(
            "auth_unreachable",
            f"Supabase Admin API could not be reached ({type(exc).__name__}).",
            503,
        )
    # 404 means the Auth user is already gone, so cleaning DB records is safe
    if resp.status_code in (200, 204, 404):
        return True, "deleted"
    try:
        err_body = resp.json()
        msg = err_body.get("msg") or err_body.get("message") or "Could not delete user from Supabase Auth."
    except ValueError:
        msg = "Could not delete user from Supabase Auth."
    return False, msg


def _collapse_spaces(raw) -> str:
    if raw is None:
        return ""
    return " ".join(str(raw).strip().split())


def _capitalize_person_name(raw) -> str:
    s = _collapse_spaces(raw)
    if not s:
        return ""
    # Uppercase the first ASCII letter of each word/initial while leaving Telugu script & inner capitals intact
    return re.sub(r"(^|[\s.\-'])([a-z])", lambda m: m.group(1) + m.group(2).upper(), s)


def _get_table_columns(cur, table_name: str) -> set[str]:
    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
        """,
        (table_name,),
    )
    return {r["column_name"] for r in cur.fetchall()}


def _get_column_nullability(cur, table_names: list[str]) -> dict[tuple[str, str], bool]:
    cur.execute(
        """
        SELECT table_name, column_name, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = ANY(%s)
        """,
        (table_names,),
    )
    return {(r["table_name"], r["column_name"]): (r["is_nullable"] == "YES") for r in cur.fetchall()}


def _loc_meta_sql(
    cur,
    sc_alias: str = "sc",
    sa_alias: str | None = "sa",
    sa_user_expr: str | None = None,
) -> tuple[str, str, str]:
    loc_cols = _get_table_columns(cur, "administrative_locations")
    sa_cols = _get_table_columns(cur, "staff_assignments")

    panchayat_expr = f"{sc_alias}.panchayat_name" if "panchayat_name" in loc_cols else "NULL::text"
    lcb_expr = f"{sc_alias}.lcb_code" if "lcb_code" in loc_cols else "NULL::text"

    if "sachivalayam_code" in sa_cols:
        if sa_alias:
            code_expr = f"COALESCE(NULLIF({sa_alias}.sachivalayam_code, ''), {sc_alias}.code)"
        elif sa_user_expr:
            code_expr = (
                f"COALESCE((SELECT NULLIF(sa_c.sachivalayam_code, '') "
                f"FROM public.staff_assignments sa_c WHERE sa_c.user_id = {sa_user_expr} LIMIT 1), {sc_alias}.code)"
            )
        else:
            code_expr = f"{sc_alias}.code"
    else:
        code_expr = f"{sc_alias}.code"

    return code_expr, panchayat_expr, lcb_expr


def normalize_email(raw: str | None) -> str:
    email = (raw or "").strip().lower()
    if not email or len(email) > 255 or not EMAIL_RE.match(email):
        raise InspectionError("invalid_email", "Enter a valid official email address.")
    return email


def validate_uuid(raw: str | None, field: str = "id") -> str:
    try:
        return str(uuid.UUID((raw or "").strip()))
    except (ValueError, TypeError):
        raise InspectionError("invalid_id", f"Invalid {field}.")


def hash_staff_id(raw_staff_id: str) -> str:
    pepper = (current_app.config.get("GOV_STAFF_ID_PEPPER") or current_app.config.get("SECRET_KEY") or "").encode("utf-8")
    return hmac.new(pepper, raw_staff_id.strip().encode("utf-8"), hashlib.sha256).hexdigest()


def mask_staff_id(raw_staff_id: str) -> str:
    s = raw_staff_id.strip()
    if len(s) <= 8:
        return "****"
    return f"{s[:7]}****{s[-4:]}"


def generate_staff_id(state_code: str) -> str:
    prefix = re.sub(r"[^A-Z0-9]", "", (state_code or "IN").upper())[:4] or "IN"
    part1 = "".join(secrets.choice(ID_CHARS) for _ in range(4))
    part2 = "".join(secrets.choice(ID_CHARS) for _ in range(4))
    sym1 = secrets.choice(ID_SYMS_1)
    sym2 = secrets.choice(ID_SYMS_2)
    return f"{prefix}-SCH{sym1}{part1}{sym2}{part2}"


def log_audit(
    cur,
    actor_user_id: str | None,
    actor_role: str | None,
    action: str,
    target_table: str | None = None,
    target_id: str | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> None:
    cur.execute(
        """
        INSERT INTO public.inspection_audit_logs
            (actor_user_id, actor_role, action, target_table, target_id, details, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            actor_user_id,
            actor_role,
            action[:64],
            target_table[:64] if target_table else None,
            str(target_id)[:64] if target_id is not None else None,
            Json(details or {}),
            (ip_address or "")[:64],
        ),
    )


def is_rate_limited(
    cur,
    actions: list[str],
    ip_address: str,
    email: str | None = None,
    max_attempts: int = 8,
    window_minutes: int = 5,
) -> bool:
    cur.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM public.inspection_audit_logs
        WHERE action = ANY(%s)
          AND created_at >= NOW() - (%s * INTERVAL '1 minute')
          AND (
              ip_address = %s
              OR (%s::text IS NOT NULL AND details->>'email' = %s::text)
          )
        """,
        (actions, window_minutes, ip_address[:64], email, email),
    )
    row = cur.fetchone()
    return (row["cnt"] if isinstance(row, dict) else row[0]) >= max_attempts

def get_gov_user_context(cur, user_id: str) -> dict | None:
    valid_uid = validate_uuid(user_id, "user_id")
    code_expr, panchayat_expr, lcb_expr = _loc_meta_sql(cur, sc_alias="sc", sa_alias="sa")
    cur.execute(
        f"""
        SELECT
            u.id::text AS user_id,
            u.email,
            u.full_name,
            u.phone,
            u.is_active,
            r.code AS role_code,
            r.name AS role_name,
            da.district_id,
            dd.name AS district_name,
            dst.id AS district_state_id,
            dst.name AS district_state_name,
            sa.sachivalayam_id,
            sc.name AS sachivalayam_name,
            {code_expr} AS sachivalayam_code,
            sc.code AS location_code,
            {panchayat_expr} AS panchayat_name,
            {lcb_expr} AS lcb_code,
            sm.name AS mandal_name,
            sd.id AS staff_district_id,
            sd.name AS staff_district_name,
            sst.id AS staff_state_id,
            sst.name AS staff_state_name,
            sst.code AS staff_state_code,
            (
                SELECT v.staff_id_masked
                FROM public.staff_verification_ids v
                WHERE v.user_id = u.id
                  AND v.sachivalayam_id = sa.sachivalayam_id
                  AND v.is_revoked = FALSE
                ORDER BY v.created_at DESC
                LIMIT 1
            ) AS active_staff_id_masked
        FROM public.government_users u
        JOIN public.government_roles r ON r.id = u.role_id
        LEFT JOIN public.district_assignments da ON da.user_id = u.id
        LEFT JOIN public.administrative_locations dd ON dd.id = da.district_id
        LEFT JOIN public.administrative_locations dst ON dst.id = dd.parent_id
        LEFT JOIN public.staff_assignments sa ON sa.user_id = u.id
        LEFT JOIN public.administrative_locations sc ON sc.id = sa.sachivalayam_id
        LEFT JOIN public.administrative_locations sm ON sm.id = sc.parent_id
        LEFT JOIN public.administrative_locations sd ON sd.id = sm.parent_id
        LEFT JOIN public.administrative_locations sst ON sst.id = sd.parent_id
        WHERE u.id = %s::uuid
        LIMIT 1
        """,
        (valid_uid,),
    )
    return cur.fetchone()


def verify_staff_id_hash(cur, user_id: str, sachivalayam_id: int, raw_staff_id: str) -> int | None:
    if not raw_staff_id or not raw_staff_id.strip():
        return None
    candidate_hash = hash_staff_id(raw_staff_id)
    cur.execute(
        """
        SELECT id, staff_id_hash
        FROM public.staff_verification_ids
        WHERE user_id = %s::uuid
          AND sachivalayam_id = %s
          AND is_revoked = FALSE
        """,
        (user_id, sachivalayam_id),
    )
    matched_id = None
    for row in cur.fetchall():
        if hmac.compare_digest(row["staff_id_hash"], candidate_hash):
            matched_id = row["id"]
    return matched_id


def list_locations(cur, level: str, parent_id: int | None = None) -> list[dict]:
    if level not in ("state", "district", "mandal", "sachivalayam"):
        raise InspectionError("invalid_level", "Invalid location level.")
    loc_cols = _get_table_columns(cur, "administrative_locations")
    panchayat_expr = "panchayat_name" if "panchayat_name" in loc_cols else "NULL::text AS panchayat_name"
    lcb_expr = "lcb_code" if "lcb_code" in loc_cols else "NULL::text AS lcb_code"

    if level == "state":
        cur.execute(
            f"""
            SELECT id, level, name, code, parent_id, {panchayat_expr}, {lcb_expr}
            FROM public.administrative_locations
            WHERE level = 'state'
            ORDER BY name ASC
            """
        )
    else:
        if parent_id is None:
            raise InspectionError("missing_parent", "parent_id is required for this level.")
        cur.execute(
            f"""
            SELECT id, level, name, code, parent_id, {panchayat_expr}, {lcb_expr}
            FROM public.administrative_locations
            WHERE level = %s AND parent_id = %s
            ORDER BY name ASC
            """,
            (level, int(parent_id)),
        )
    return [dict(r) for r in cur.fetchall()]


def create_sachivalayam_location(actor_ctx: dict, payload: dict, ip_address: str) -> dict:
    if actor_ctx.get("role_code") != "super_admin":
        raise InspectionError("forbidden", "Only Super Admin can add new Sachivalayams.", 403)

    mandal_id = _parse_positive_int(payload.get("mandal_id"), "mandal_id")
    sachivalayam_name = _capitalize_person_name(payload.get("name") or payload.get("sachivalayam_name"))
    if not 2 <= len(sachivalayam_name) <= 120:
        raise InspectionError("invalid_name", "Sachivalayam name must be 2 to 120 characters.")

    panchayat_name = _capitalize_person_name(payload.get("panchayat_name") or payload.get("panchayat"))
    if not 2 <= len(panchayat_name) <= 120:
        raise InspectionError("invalid_panchayat", "Panchayat name must be 2 to 120 characters.")

    lcb_code = _collapse_spaces(payload.get("lcb_code") or payload.get("lcb")).upper()
    if not lcb_code or not LCB_CODE_RE.match(lcb_code):
        raise InspectionError(
            "invalid_lcb",
            "Enter a valid LCB code (letters, numbers, hyphen, underscore, or slash; no spaces).",
        )

    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            loc_cols = _get_table_columns(cur, "administrative_locations")
            if "panchayat_name" not in loc_cols or "lcb_code" not in loc_cols:
                raise InspectionError(
                    "schema_update_required",
                    "Run the ALTER TABLE SQL in Supabase to add panchayat_name and lcb_code to public.administrative_locations first.",
                    500,
                )

            cur.execute(
                """
                SELECT m.id, m.name AS mandal_name, d.name AS district_name, st.code AS state_code
                FROM public.administrative_locations m
                JOIN public.administrative_locations d ON d.id = m.parent_id
                JOIN public.administrative_locations st ON st.id = d.parent_id
                WHERE m.id = %s AND m.level = 'mandal'
                """,
                (mandal_id,),
            )
            mandal = cur.fetchone()
            if not mandal:
                raise InspectionError("invalid_mandal", "Selected mandal does not exist.")

            cur.execute(
                """
                SELECT id FROM public.administrative_locations
                WHERE level = 'sachivalayam'
                  AND parent_id = %s
                  AND lower(trim(name)) = lower(trim(%s))
                LIMIT 1
                """,
                (mandal_id, sachivalayam_name),
            )
            if cur.fetchone():
                raise InspectionError(
                    "duplicate_location",
                    f"'{sachivalayam_name}' already exists in {mandal['mandal_name']} mandal.",
                    409,
                )

            st_prefix = re.sub(r"[^A-Z0-9]", "", (mandal["state_code"] or "IN").upper())[:4] or "IN"
            lcb_slug = re.sub(r"[^A-Z0-9-]", "", lcb_code)[:24] or "UNIT"
            loc_code = f"{st_prefix}-LCB-{lcb_slug}"
            cur.execute("SELECT 1 FROM public.administrative_locations WHERE code = %s LIMIT 1", (loc_code,))
            if cur.fetchone():
                loc_code = f"{st_prefix}-LCB-{lcb_slug}-{secrets.token_hex(2).upper()}"

            cur.execute(
                """
                INSERT INTO public.administrative_locations
                    (level, name, code, parent_id, panchayat_name, lcb_code)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, level, name, code, parent_id, panchayat_name, lcb_code
                """,
                ("sachivalayam", sachivalayam_name, loc_code, mandal_id, panchayat_name, lcb_code),
            )
            created = dict(cur.fetchone())

            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "sachivalayam_created",
                "administrative_locations",
                str(created["id"]),
                {
                    "name": sachivalayam_name,
                    "panchayat_name": panchayat_name,
                    "lcb_code": lcb_code,
                    "mandal_id": mandal_id,
                    "mandal_name": mandal["mandal_name"],
                    "district_name": mandal["district_name"],
                },
                ip_address,
            )

    return {"location": created}


def _deadline_dict(row: dict | None) -> dict | None:
    if not row:
        return None
    now = datetime.now(timezone.utc)
    deadline_at = row["deadline_at"]
    seconds_left = (deadline_at - now).total_seconds()
    days_remaining = max(0, int((seconds_left + 86399) // 86400)) if seconds_left > 0 else 0
    return {
        "id": row["id"],
        "period_name": row["period_name"],
        "state_id": row["state_id"],
        "deadline_at": deadline_at.isoformat(),
        "is_open": bool(row["is_open"]),
        "is_expired": (not row["is_open"]) or seconds_left <= 0,
        "days_remaining": days_remaining,
    }


def _get_active_deadline(cur, state_id: int | None = None) -> dict | None:
    if state_id is not None:
        cur.execute(
            """
            SELECT id, period_name, state_id, deadline_at, is_open
            FROM public.inspection_deadlines
            WHERE state_id = %s OR state_id IS NULL
            ORDER BY (state_id IS NOT NULL) DESC, deadline_at DESC
            LIMIT 1
            """,
            (state_id,),
        )
    else:
        cur.execute(
            """
            SELECT id, period_name, state_id, deadline_at, is_open
            FROM public.inspection_deadlines
            ORDER BY deadline_at DESC
            LIMIT 1
            """
        )
    return _deadline_dict(cur.fetchone())


def get_super_admin_overview(cur) -> dict:
    code_expr, panchayat_expr, lcb_expr = _loc_meta_sql(cur, sc_alias="sc", sa_alias="sa")

    cur.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM public.inspection_farmers) AS total_farmers,
            (SELECT COALESCE(SUM(cultivated_acres), 0) FROM public.inspection_farmers) AS total_acres,
            (SELECT COUNT(*) FROM public.administrative_locations WHERE level = 'state') AS states_count,
            (SELECT COUNT(*) FROM public.administrative_locations WHERE level = 'district') AS districts_count,
            (SELECT COUNT(*) FROM public.administrative_locations WHERE level = 'mandal') AS mandals_count,
            (SELECT COUNT(*) FROM public.administrative_locations WHERE level = 'sachivalayam') AS sachivalayams_count,
            (SELECT COUNT(*) FROM public.government_users u JOIN public.government_roles r ON r.id = u.role_id WHERE r.code = 'district_admin') AS district_admins_count,
            (SELECT COUNT(*) FROM public.government_users u JOIN public.government_roles r ON r.id = u.role_id WHERE r.code = 'sachivalayam_staff') AS staff_count
        """
    )
    stats = dict(cur.fetchone())
    stats["total_acres"] = float(stats["total_acres"] or 0)

    cur.execute(
        """
        SELECT status, COUNT(*) AS cnt
        FROM public.inspection_submissions
        GROUP BY status
        """
    )
    submission_counts = {r["status"]: r["cnt"] for r in cur.fetchall()}

    cur.execute(
        """
        SELECT crop_name, SUM(farmer_count) AS farmer_count, SUM(total_acres) AS total_acres,
               SUM(damaged_farmers) AS damaged_farmers
        FROM public.v_crop_wise_summary
        GROUP BY crop_name
        ORDER BY total_acres DESC
        """
    )
    crop_summary = [
        {
            "crop_name": r["crop_name"],
            "farmer_count": int(r["farmer_count"]),
            "total_acres": float(r["total_acres"]),
            "damaged_farmers": int(r["damaged_farmers"]),
        }
        for r in cur.fetchall()
    ]

    cur.execute(
        """
        SELECT crop_damage, COUNT(*) AS farmer_count, COALESCE(SUM(cultivated_acres), 0) AS total_acres
        FROM public.inspection_farmers
        GROUP BY crop_damage
        """
    )
    dmg_map = {r["crop_damage"]: r for r in cur.fetchall()}
    damage_summary = [
        {
            "crop_damage": label,
            "farmer_count": int(dmg_map[label]["farmer_count"]) if label in dmg_map else 0,
            "total_acres": float(dmg_map[label]["total_acres"]) if label in dmg_map else 0.0,
        }
        for label in CROP_DAMAGE_OPTIONS
    ]

    cur.execute(
        f"""
        SELECT
            u.id::text AS user_id,
            u.full_name,
            u.email,
            u.phone,
            u.is_active,
            r.code AS role_code,
            r.name AS role_name,
            COALESCE(dd.name, sd.name) AS district_name,
            COALESCE(dst.name, sst.name) AS state_name,
            sm.name AS mandal_name,
            sc.name AS sachivalayam_name,
            {code_expr} AS sachivalayam_code,
            {panchayat_expr} AS panchayat_name,
            {lcb_expr} AS lcb_code,
            u.created_at,
            (
                SELECT v.staff_id_masked
                FROM public.staff_verification_ids v
                WHERE v.user_id = u.id AND v.is_revoked = FALSE
                ORDER BY v.created_at DESC
                LIMIT 1
            ) AS active_staff_id_masked
        FROM public.government_users u
        JOIN public.government_roles r ON r.id = u.role_id
        LEFT JOIN public.district_assignments da ON da.user_id = u.id
        LEFT JOIN public.administrative_locations dd ON dd.id = da.district_id
        LEFT JOIN public.administrative_locations dst ON dst.id = dd.parent_id
        LEFT JOIN public.staff_assignments sa ON sa.user_id = u.id
        LEFT JOIN public.administrative_locations sc ON sc.id = sa.sachivalayam_id
        LEFT JOIN public.administrative_locations sm ON sm.id = sc.parent_id
        LEFT JOIN public.administrative_locations sd ON sd.id = sm.parent_id
        LEFT JOIN public.administrative_locations sst ON sst.id = sd.parent_id
        ORDER BY u.created_at DESC
        """
    )
    accounts = []
    for r in cur.fetchall():
        item = dict(r)
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        accounts.append(item)

    cur.execute(
        """
        SELECT l.id, l.action, l.actor_role, l.target_table, l.details, l.ip_address, l.created_at,
               u.email AS actor_email
        FROM public.inspection_audit_logs l
        LEFT JOIN public.government_users u ON u.id = l.actor_user_id
        ORDER BY l.created_at DESC
        LIMIT 25
        """
    )
    audit_logs = []
    for r in cur.fetchall():
        item = dict(r)
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        audit_logs.append(item)

    return {
        "stats": stats,
        "submission_counts": submission_counts,
        "crop_summary": crop_summary,
        "damage_summary": damage_summary,
        "deadline": _get_active_deadline(cur),
        "accounts": accounts,
        "audit_logs": audit_logs,
    }


def get_district_admin_overview(cur, ctx: dict) -> dict:
    district_id = ctx.get("district_id")
    if not district_id:
        raise InspectionError("no_assignment", "No district is assigned to your account.", 403)

    code_expr, panchayat_expr, lcb_expr = _loc_meta_sql(cur, sc_alias="sc", sa_alias="sa")
    deadline = _get_active_deadline(cur, ctx.get("district_state_id"))
    active_deadline_id = deadline["id"] if deadline else None

    cur.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM public.administrative_locations WHERE level = 'mandal' AND parent_id = %s) AS mandals_count,
            (SELECT COUNT(*) FROM public.administrative_locations sc
             JOIN public.administrative_locations m ON m.id = sc.parent_id
             WHERE sc.level = 'sachivalayam' AND m.parent_id = %s) AS sachivalayams_count,
            (SELECT COUNT(*) FROM public.inspection_farmers f
             JOIN public.administrative_locations sc ON sc.id = f.sachivalayam_id
             JOIN public.administrative_locations m ON m.id = sc.parent_id
             WHERE m.parent_id = %s) AS total_farmers,
            (SELECT COALESCE(SUM(f.cultivated_acres), 0) FROM public.inspection_farmers f
             JOIN public.administrative_locations sc ON sc.id = f.sachivalayam_id
             JOIN public.administrative_locations m ON m.id = sc.parent_id
             WHERE m.parent_id = %s) AS total_acres
        """,
        (district_id, district_id, district_id, district_id),
    )
    stats = dict(cur.fetchone())
    stats["total_acres"] = float(stats["total_acres"] or 0)

    cur.execute(
        """
        SELECT crop_name, SUM(farmer_count) AS farmer_count, SUM(total_acres) AS total_acres,
               SUM(damaged_farmers) AS damaged_farmers
        FROM public.v_crop_wise_summary
        WHERE district_id = %s
        GROUP BY crop_name
        ORDER BY total_acres DESC
        """,
        (district_id,),
    )
    crop_summary = [
        {
            "crop_name": r["crop_name"],
            "farmer_count": int(r["farmer_count"]),
            "total_acres": float(r["total_acres"]),
            "damaged_farmers": int(r["damaged_farmers"]),
        }
        for r in cur.fetchall()
    ]

    cur.execute(
        """
        SELECT f.crop_damage, COUNT(*) AS farmer_count, COALESCE(SUM(f.cultivated_acres), 0) AS total_acres
        FROM public.inspection_farmers f
        JOIN public.administrative_locations sc ON sc.id = f.sachivalayam_id
        JOIN public.administrative_locations m ON m.id = sc.parent_id
        WHERE m.parent_id = %s
        GROUP BY f.crop_damage
        """,
        (district_id,),
    )
    dmg_map = {r["crop_damage"]: r for r in cur.fetchall()}
    damage_summary = [
        {
            "crop_damage": label,
            "farmer_count": int(dmg_map[label]["farmer_count"]) if label in dmg_map else 0,
            "total_acres": float(dmg_map[label]["total_acres"]) if label in dmg_map else 0.0,
        }
        for label in CROP_DAMAGE_OPTIONS
    ]

    cur.execute(
        f"""
        SELECT
            sc.id AS sachivalayam_id,
            sc.name AS sachivalayam_name,
            {code_expr} AS sachivalayam_code,
            sc.code AS location_code,
            {panchayat_expr} AS panchayat_name,
            {lcb_expr} AS lcb_code,
            m.name AS mandal_name,
            sa.user_id::text AS staff_user_id,
            gu.full_name AS staff_name,
            sub.id AS submission_id,
            sub.reference_number,
            COALESCE(sub.status, 'Not Started') AS status,
            sub.submitted_at,
            (SELECT COUNT(*) FROM public.inspection_farmers f WHERE f.submission_id = sub.id) AS farmer_count,
            (SELECT COALESCE(SUM(f.cultivated_acres), 0) FROM public.inspection_farmers f WHERE f.submission_id = sub.id) AS total_acres
        FROM public.administrative_locations sc
        JOIN public.administrative_locations m ON m.id = sc.parent_id
        LEFT JOIN public.staff_assignments sa ON sa.sachivalayam_id = sc.id
        LEFT JOIN public.government_users gu ON gu.id = sa.user_id
        LEFT JOIN public.inspection_submissions sub
            ON sub.sachivalayam_id = sc.id AND sub.deadline_id = %s
        WHERE sc.level = 'sachivalayam' AND m.parent_id = %s
        ORDER BY m.name ASC, sc.name ASC
        """,
        (active_deadline_id, district_id),
    )
    sachivalayams = []
    for r in cur.fetchall():
        item = dict(r)
        item["total_acres"] = float(item["total_acres"] or 0)
        item["submitted_at"] = item["submitted_at"].isoformat() if item["submitted_at"] else None
        sachivalayams.append(item)

    cur.execute(
        f"""
        SELECT
            u.id::text AS user_id,
            u.full_name,
            u.email,
            u.phone,
            u.is_active,
            sc.id AS sachivalayam_id,
            sc.name AS sachivalayam_name,
            {code_expr} AS sachivalayam_code,
            {panchayat_expr} AS panchayat_name,
            {lcb_expr} AS lcb_code,
            m.name AS mandal_name,
            u.created_at,
            (
                SELECT v.staff_id_masked
                FROM public.staff_verification_ids v
                WHERE v.user_id = u.id
                  AND v.sachivalayam_id = sa.sachivalayam_id
                  AND v.is_revoked = FALSE
                ORDER BY v.created_at DESC
                LIMIT 1
            ) AS active_staff_id_masked
        FROM public.staff_assignments sa
        JOIN public.government_users u ON u.id = sa.user_id
        JOIN public.government_roles r ON r.id = u.role_id AND r.code = 'sachivalayam_staff'
        JOIN public.administrative_locations sc ON sc.id = sa.sachivalayam_id
        JOIN public.administrative_locations m ON m.id = sc.parent_id
        WHERE m.parent_id = %s
        ORDER BY m.name ASC, sc.name ASC, u.created_at DESC
        """,
        (district_id,),
    )
    staff_accounts = []
    for r in cur.fetchall():
        item = dict(r)
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        staff_accounts.append(item)

    return {
        "assignment": {
            "state_name": ctx.get("district_state_name"),
            "district_id": district_id,
            "district_name": ctx.get("district_name"),
        },
        "stats": stats,
        "crop_summary": crop_summary,
        "damage_summary": damage_summary,
        "deadline": deadline,
        "sachivalayams": sachivalayams,
        "staff_accounts": staff_accounts,
    }


def get_staff_overview(cur, ctx: dict) -> dict:
    sachivalayam_id = ctx.get("sachivalayam_id")
    if not sachivalayam_id:
        raise InspectionError("no_assignment", "No Sachivalayam is assigned to your account.", 403)

    deadline = _get_active_deadline(cur, ctx.get("staff_state_id"))
    submission = None
    if deadline:
        cur.execute(
            """
            SELECT id, reference_number, status, submitted_at, review_remarks, updated_at
            FROM public.inspection_submissions
            WHERE sachivalayam_id = %s AND deadline_id = %s
            LIMIT 1
            """,
            (sachivalayam_id, deadline["id"]),
        )
        row = cur.fetchone()
        if row:
            submission = dict(row)
            submission["submitted_at"] = submission["submitted_at"].isoformat() if submission["submitted_at"] else None
            submission["updated_at"] = submission["updated_at"].isoformat() if submission["updated_at"] else None

    total_farmers = 0
    total_acres = 0.0
    crop_summary = []
    if submission:
        cur.execute(
            """
            SELECT COUNT(*) AS cnt, COALESCE(SUM(cultivated_acres), 0) AS acres
            FROM public.inspection_farmers
            WHERE submission_id = %s
            """,
            (submission["id"],),
        )
        srow = cur.fetchone()
        total_farmers = int(srow["cnt"])
        total_acres = float(srow["acres"])
        cur.execute(
            """
            SELECT crop_name, farmer_count, total_acres, damaged_farmers
            FROM public.v_crop_wise_summary
            WHERE submission_id = %s
            ORDER BY total_acres DESC
            """,
            (submission["id"],),
        )
        crop_summary = [
            {
                "crop_name": r["crop_name"],
                "farmer_count": int(r["farmer_count"]),
                "total_acres": float(r["total_acres"]),
                "damaged_farmers": int(r["damaged_farmers"]),
            }
            for r in cur.fetchall()
        ]

    return {
        "assignment": {
            "state_name": ctx.get("staff_state_name"),
            "district_name": ctx.get("staff_district_name"),
            "mandal_name": ctx.get("mandal_name"),
            "sachivalayam_name": ctx.get("sachivalayam_name"),
            "sachivalayam_code": ctx.get("sachivalayam_code"),
            "panchayat_name": ctx.get("panchayat_name"),
            "lcb_code": ctx.get("lcb_code"),
            "masked_staff_id": ctx.get("active_staff_id_masked"),
        },
        "deadline": deadline,
        "submission": submission or {"status": "Not Started", "reference_number": None},
        "stats": {
            "total_farmers": total_farmers,
            "remaining_slots": max(0, 500 - total_farmers),
            "max_limit": 500,
            "total_acres": total_acres,
        },
        "crop_summary": crop_summary,
    }


def create_government_account(actor_ctx: dict, payload: dict, ip_address: str) -> dict:
    actor_role = actor_ctx.get("role_code")
    if actor_role not in ("super_admin", "district_admin"):
        raise InspectionError("forbidden", "You are not authorized to create government accounts.", 403)

    role_code = (payload.get("role_code") or "").strip()
    if actor_role == "district_admin":
        if not actor_ctx.get("district_id"):
            raise InspectionError("no_assignment", "No district is assigned to your account.", 403)
        if role_code != "sachivalayam_staff":
            raise InspectionError("forbidden", "District Admins can only create Sachivalayam Staff accounts.", 403)
    elif role_code not in ("district_admin", "sachivalayam_staff"):
        raise InspectionError("invalid_role", "Role must be district_admin or sachivalayam_staff.")

    full_name = _capitalize_person_name(payload.get("full_name"))
    if not 2 <= len(full_name) <= 120:
        raise InspectionError("invalid_name", "Full name must be 2 to 120 characters.")

    email = normalize_email(payload.get("email"))
    password = payload.get("password") or ""
    if not 8 <= len(password) <= 72:
        raise InspectionError("weak_password", "Password must be 8 to 72 characters.")

    phone = (payload.get("phone") or "").strip() or None
    if phone and not PHONE_RE.match(phone):
        raise InspectionError("invalid_phone", "Enter a valid 10-digit Indian mobile number.")

    location_id = payload.get("location_id")
    try:
        location_id = int(location_id)
    except (ValueError, TypeError):
        raise InspectionError("invalid_location", "Select a valid assigned location.")

    sachivalayam_code = None
    if role_code == "sachivalayam_staff":
        sachivalayam_code = _collapse_spaces(payload.get("sachivalayam_code")).upper()
        if not sachivalayam_code:
            raise InspectionError(
                "missing_sachivalayam_code",
                "Sachivalayam Code is required when creating a Sachivalayam Staff account.",
            )
        if not SACHIVALAYAM_CODE_RE.match(sachivalayam_code):
            raise InspectionError(
                "invalid_sachivalayam_code",
                "Sachivalayam Code must be 2 to 40 characters using letters, numbers, '-', '_', or '/' (no spaces).",
            )

    # Validate location type, district scope, schema & state code BEFORE creating the Supabase Auth user
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id FROM public.government_roles WHERE code = %s", (role_code,))
            role_row = cur.fetchone()
            if not role_row:
                raise InspectionError("role_missing", "Role record not found in database.", 500)

            cur.execute("SELECT id FROM public.government_users WHERE lower(email) = lower(%s)", (email,))
            if cur.fetchone():
                raise InspectionError("email_exists", "This email is already registered as a government user.", 409)

            state_code = "IN"
            if role_code == "district_admin":
                cur.execute(
                    "SELECT id, name FROM public.administrative_locations WHERE id = %s AND level = 'district'",
                    (location_id,),
                )
                loc_row = cur.fetchone()
                if not loc_row:
                    raise InspectionError("invalid_location", "Selected district does not exist.")
            else:
                sa_cols = _get_table_columns(cur, "staff_assignments")
                if "sachivalayam_code" not in sa_cols:
                    raise InspectionError(
                        "schema_update_required",
                        "Run the ALTER TABLE SQL in Supabase to add sachivalayam_code to public.staff_assignments first.",
                        500,
                    )
                if actor_role == "district_admin":
                    cur.execute(
                        """
                        SELECT sc.id, sc.name, st.code AS state_code
                        FROM public.administrative_locations sc
                        JOIN public.administrative_locations m ON m.id = sc.parent_id
                        JOIN public.administrative_locations d ON d.id = m.parent_id
                        JOIN public.administrative_locations st ON st.id = d.parent_id
                        WHERE sc.id = %s AND sc.level = 'sachivalayam' AND d.id = %s
                        """,
                        (location_id, actor_ctx["district_id"]),
                    )
                    loc_row = cur.fetchone()
                    if not loc_row:
                        raise InspectionError(
                            "forbidden_location",
                            "Selected Sachivalayam / GP is not inside your assigned district.",
                            403,
                        )
                else:
                    cur.execute(
                        """
                        SELECT sc.id, sc.name, st.code AS state_code
                        FROM public.administrative_locations sc
                        JOIN public.administrative_locations m ON m.id = sc.parent_id
                        JOIN public.administrative_locations d ON d.id = m.parent_id
                        JOIN public.administrative_locations st ON st.id = d.parent_id
                        WHERE sc.id = %s AND sc.level = 'sachivalayam'
                        """,
                        (location_id,),
                    )
                    loc_row = cur.fetchone()
                    if not loc_row:
                        raise InspectionError("invalid_location", "Selected Sachivalayam does not exist.")
                state_code = loc_row["state_code"]

    ok, auth_result = supabase_admin_create_user(email, password, full_name, role_code)
    if not ok:
        raise InspectionError("auth_create_failed", auth_result, 409)

    new_uid = auth_result
    issued_staff_id = None
    masked_staff_id = None
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO public.government_users (id, role_id, full_name, email, phone, is_active, created_by)
                    VALUES (%s::uuid, %s, %s, %s, %s, TRUE, %s::uuid)
                    """,
                    (new_uid, role_row["id"], full_name, email, phone, actor_ctx["user_id"]),
                )
                if role_code == "district_admin":
                    cur.execute(
                        """
                        INSERT INTO public.district_assignments (user_id, district_id, assigned_by)
                        VALUES (%s::uuid, %s, %s::uuid)
                        """,
                        (new_uid, location_id, actor_ctx["user_id"]),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO public.staff_assignments (user_id, sachivalayam_id, assigned_by, sachivalayam_code)
                        VALUES (%s::uuid, %s, %s::uuid, %s)
                        """,
                        (new_uid, location_id, actor_ctx["user_id"], sachivalayam_code),
                    )
                    issued_staff_id = generate_staff_id(state_code)
                    masked_staff_id = mask_staff_id(issued_staff_id)
                    cur.execute(
                        """
                        INSERT INTO public.staff_verification_ids
                            (user_id, sachivalayam_id, staff_id_hash, staff_id_masked, is_revoked, created_by)
                        VALUES (%s::uuid, %s, %s, %s, FALSE, %s::uuid)
                        """,
                        (new_uid, location_id, hash_staff_id(issued_staff_id), masked_staff_id, actor_ctx["user_id"]),
                    )

                log_audit(
                    cur,
                    actor_ctx["user_id"],
                    actor_ctx["role_code"],
                    "account_created",
                    "government_users",
                    new_uid,
                    {
                        "created_role": role_code,
                        "email": email,
                        "location_id": location_id,
                        "sachivalayam_code": sachivalayam_code,
                        "masked_staff_id": masked_staff_id,
                    },
                    ip_address,
                )
    except psycopg2.Error as err:
        supabase_admin_delete_user(new_uid)
        if getattr(err, "pgcode", None) == "23505":
            raise InspectionError(
                "assignment_exists",
                "This location already has an officer assigned or the email is already in use.",
                409,
            )
        raise
    except Exception:
        supabase_admin_delete_user(new_uid)
        raise

    return {
        "user_id": new_uid,
        "full_name": full_name,
        "email": email,
        "role_code": role_code,
        "sachivalayam_code": sachivalayam_code,
        "issued_staff_id": issued_staff_id,  # Shown once; never stored in plaintext
        "masked_staff_id": masked_staff_id,
    }


def delete_government_account(actor_ctx: dict, target_user_id: str, purge_data: bool = False) -> dict:
    actor_role = actor_ctx.get("role_code")
    if actor_role not in ("super_admin", "district_admin"):
        raise InspectionError("forbidden", "You are not authorized to delete government accounts.", 403)

    uid = validate_uuid(target_user_id, "user_id")
    if uid == actor_ctx.get("user_id"):
        raise InspectionError("cannot_self_delete", "You cannot delete your own account.", 400)

    purge_flag = bool(purge_data)
    sub_ids = []
    farmer_ids = []
    audit_ids = []

    # Phase 1: Validate permissions & collect linked IDs, then close DB transaction (no locks held)
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    u.id::text AS user_id,
                    u.email,
                    u.full_name,
                    r.code AS role_code,
                    da.district_id AS admin_district_id,
                    sd.id AS staff_district_id
                FROM public.government_users u
                JOIN public.government_roles r ON r.id = u.role_id
                LEFT JOIN public.district_assignments da ON da.user_id = u.id
                LEFT JOIN public.staff_assignments sa ON sa.user_id = u.id
                LEFT JOIN public.administrative_locations sc ON sc.id = sa.sachivalayam_id
                LEFT JOIN public.administrative_locations sm ON sm.id = sc.parent_id
                LEFT JOIN public.administrative_locations sd ON sd.id = sm.parent_id
                WHERE u.id = %s::uuid
                LIMIT 1
                """,
                (uid,),
            )
            target = cur.fetchone()
            if not target:
                raise InspectionError("user_not_found", "Government account not found.", 404)

            target_role = target["role_code"]
            target_email = target["email"] or ""

            if target_role == "super_admin":
                raise InspectionError("cannot_delete_super_admin", "Super Admin accounts cannot be deleted.", 403)

            if actor_role == "district_admin":
                if not actor_ctx.get("district_id"):
                    raise InspectionError("no_assignment", "No district is assigned to your account.", 403)
                if target_role != "sachivalayam_staff":
                    raise InspectionError("forbidden", "District Admins can only delete Sachivalayam Staff accounts.", 403)
                if target["staff_district_id"] != actor_ctx["district_id"]:
                    raise InspectionError("forbidden", "You can only delete staff accounts inside your assigned district.", 403)

            allow_purge = purge_flag and target_role == "sachivalayam_staff"

            if allow_purge:
                cur.execute(
                    "SELECT id FROM public.inspection_submissions WHERE staff_user_id = %s::uuid",
                    (uid,),
                )
                sub_ids = [r["id"] for r in cur.fetchall()]
                cur.execute(
                    "SELECT id FROM public.inspection_farmers WHERE created_by = %s::uuid",
                    (uid,),
                )
                farmer_ids = [r["id"] for r in cur.fetchall()]

            if target_email:
                cur.execute(
                    """
                    SELECT id FROM public.inspection_audit_logs
                    WHERE actor_user_id = %s::uuid
                       OR target_id = %s
                       OR lower(COALESCE(details->>'email', '')) = lower(%s)
                    """,
                    (uid, uid, target_email),
                )
            else:
                cur.execute(
                    "SELECT id FROM public.inspection_audit_logs WHERE actor_user_id = %s::uuid OR target_id = %s",
                    (uid, uid),
                )
            audit_ids = [r["id"] for r in cur.fetchall()]

    # Phase 2: Delete from Supabase Auth with zero DB locks held (avoids cascade deadlock)
    ok, msg = supabase_admin_delete_user_checked(uid)
    if not ok:
        raise InspectionError("auth_delete_failed", msg, 502)

    # Phase 3: Clean up any remaining DB rows (safe even if Auth deletion already cascaded)
    purged_submissions = 0
    purged_farmers = 0
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if allow_purge:
                if sub_ids:
                    cur.execute("DELETE FROM public.inspection_farmers WHERE submission_id = ANY(%s)", (sub_ids,))
                    purged_farmers += cur.rowcount
                if farmer_ids:
                    cur.execute("DELETE FROM public.inspection_farmers WHERE id = ANY(%s)", (farmer_ids,))
                    purged_farmers += cur.rowcount
                if sub_ids:
                    cur.execute("DELETE FROM public.inspection_submissions WHERE id = ANY(%s)", (sub_ids,))
                    purged_submissions += cur.rowcount

            unlink_targets = [
                ("inspection_submissions", "reviewed_by"),
                ("inspection_submissions", "staff_user_id"),
                ("inspection_farmers", "created_by"),
                ("inspection_farmers", "updated_by"),
                ("inspection_deadlines", "updated_by"),
                ("district_assignments", "assigned_by"),
                ("staff_assignments", "assigned_by"),
                ("staff_verification_ids", "created_by"),
                ("government_users", "created_by"),
            ]
            for tbl, col in unlink_targets:
                cur.execute(f"UPDATE public.{tbl} SET {col} = NULL WHERE {col} = %s::uuid", (uid,))

            cur.execute("DELETE FROM public.staff_verification_ids WHERE user_id = %s::uuid", (uid,))
            cur.execute("DELETE FROM public.staff_assignments WHERE user_id = %s::uuid", (uid,))
            cur.execute("DELETE FROM public.district_assignments WHERE user_id = %s::uuid", (uid,))

            if audit_ids:
                cur.execute("DELETE FROM public.inspection_audit_logs WHERE id = ANY(%s)", (audit_ids,))
            if target_email:
                cur.execute(
                    """
                    DELETE FROM public.inspection_audit_logs
                    WHERE actor_user_id = %s::uuid
                       OR target_id = %s
                       OR lower(COALESCE(details->>'email', '')) = lower(%s)
                    """,
                    (uid, uid, target_email),
                )
            else:
                cur.execute(
                    "DELETE FROM public.inspection_audit_logs WHERE actor_user_id = %s::uuid OR target_id = %s",
                    (uid, uid),
                )

            cur.execute("DELETE FROM public.government_users WHERE id = %s::uuid", (uid,))

    return {
        "deleted_user_id": uid,
        "deleted_email": target_email,
        "deleted_role": target_role,
        "purged_submissions": purged_submissions,
        "purged_farmers": purged_farmers,
    }

def regenerate_staff_id(actor_ctx: dict, target_user_id: str, ip_address: str) -> dict:
    uid = validate_uuid(target_user_id, "user_id")
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT u.id::text AS user_id, r.code AS role_code, sa.sachivalayam_id, st.code AS state_code
                FROM public.government_users u
                JOIN public.government_roles r ON r.id = u.role_id
                JOIN public.staff_assignments sa ON sa.user_id = u.id
                JOIN public.administrative_locations sc ON sc.id = sa.sachivalayam_id
                JOIN public.administrative_locations m ON m.id = sc.parent_id
                JOIN public.administrative_locations d ON d.id = m.parent_id
                JOIN public.administrative_locations st ON st.id = d.parent_id
                WHERE u.id = %s::uuid AND r.code = 'sachivalayam_staff'
                """,
                (uid,),
            )
            target = cur.fetchone()
            if not target:
                raise InspectionError("staff_not_found", "Sachivalayam Staff account not found.", 404)

            cur.execute(
                """
                UPDATE public.staff_verification_ids
                SET is_revoked = TRUE, revoked_at = NOW()
                WHERE user_id = %s::uuid AND is_revoked = FALSE
                """,
                (uid,),
            )
            new_raw = generate_staff_id(target["state_code"])
            masked = mask_staff_id(new_raw)
            cur.execute(
                """
                INSERT INTO public.staff_verification_ids
                    (user_id, sachivalayam_id, staff_id_hash, staff_id_masked, is_revoked, created_by)
                VALUES (%s::uuid, %s, %s, %s, FALSE, %s::uuid)
                """,
                (uid, target["sachivalayam_id"], hash_staff_id(new_raw), masked, actor_ctx["user_id"]),
            )
            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "staff_id_regenerated",
                "staff_verification_ids",
                uid,
                {"masked_staff_id": masked},
                ip_address,
            )
    return {"user_id": uid, "issued_staff_id": new_raw, "masked_staff_id": masked}


def revoke_staff_id(actor_ctx: dict, target_user_id: str, ip_address: str) -> dict:
    uid = validate_uuid(target_user_id, "user_id")
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE public.staff_verification_ids
                SET is_revoked = TRUE, revoked_at = NOW()
                WHERE user_id = %s::uuid AND is_revoked = FALSE
                """,
                (uid,),
            )
            revoked_count = cur.rowcount
            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "staff_id_revoked",
                "staff_verification_ids",
                uid,
                {"revoked_count": revoked_count},
                ip_address,
            )
    return {"user_id": uid, "revoked_count": revoked_count}


def set_account_status(actor_ctx: dict, target_user_id: str, is_active: bool, ip_address: str) -> dict:
    uid = validate_uuid(target_user_id, "user_id")
    if uid == actor_ctx["user_id"] and not is_active:
        raise InspectionError("cannot_self_disable", "You cannot deactivate your own Super Admin account.", 400)
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE public.government_users
                SET is_active = %s, updated_at = NOW()
                WHERE id = %s::uuid
                RETURNING id::text, email, is_active
                """,
                (bool(is_active), uid),
            )
            row = cur.fetchone()
            if not row:
                raise InspectionError("user_not_found", "Government account not found.", 404)
            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "account_status_changed",
                "government_users",
                uid,
                {"is_active": bool(is_active), "email": row["email"]},
                ip_address,
            )
    return dict(row)


# ==================== STAGES 5-7: STAFF FARMER REGISTRATION ====================

MAX_FARMERS_PER_SACHIVALAYAM = 500
EDITABLE_SUBMISSION_STATUSES = ("Draft", "Returned for Correction")
CROP_DAMAGE_OPTIONS = (
    "No Damage",
    "Low Damage",
    "Moderate Damage",
    "Severe Damage",
    "Complete Crop Loss",
)
COMMON_CROPS = (
    "Paddy (Rice)",
    "Cotton",
    "Maize",
    "Chilli",
    "Groundnut",
    "Turmeric",
    "Sugarcane",
    "Red Gram (Tur)",
    "Bengal Gram",
    "Green Gram",
    "Black Gram",
    "Soybean",
    "Sunflower",
    "Sesame",
    "Tobacco",
    "Mango",
    "Banana",
    "Tomato",
    "Onion",
)


def _raise_pg_error(err: psycopg2.Error) -> None:
    pgcode = getattr(err, "pgcode", None)
    if pgcode == "23505":
        raise InspectionError(
            "duplicate_farmer",
            "Duplicate entry: this mobile number is already registered for the same crop in this submission.",
            409,
        )
    if pgcode == "23514":
        cname = getattr(getattr(err, "diag", None), "constraint_name", "") or ""
        if "mobile_number" in cname:
            raise InspectionError("invalid_mobile", "Enter a valid 10-digit Indian mobile number starting with 6–9.")
        if "cultivated_acres" in cname:
            raise InspectionError("invalid_acres", "Cultivated acres must be greater than 0 and at most 500.")
        if "crop_damage" in cname:
            raise InspectionError("invalid_damage", "Select a valid crop damage category.")
        if "damage_percentage" in cname:
            raise InspectionError("invalid_damage_pct", "Damage percentage must be between 0 and 100.")
        raise InspectionError("validation_failed", "Submitted data failed database validation checks.")
    if pgcode == "P0001" or ("maximum" in str(err).lower() and "500" in str(err)):
        raise InspectionError(
            "max_limit_reached",
            f"Maximum limit of {MAX_FARMERS_PER_SACHIVALAYAM} farmers per Sachivalayam has been reached.",
            400,
        )
    raise err


def _parse_positive_int(raw, field_name: str = "id") -> int:
    if isinstance(raw, bool):
        raise InspectionError("invalid_id", f"Invalid {field_name}.")
    try:
        val = int(raw)
    except (ValueError, TypeError):
        raise InspectionError("invalid_id", f"Invalid {field_name}.")
    if val <= 0:
        raise InspectionError("invalid_id", f"Invalid {field_name}.")
    return val


def validate_farmer_payload(raw: dict, row_label: str = "") -> dict:
    prefix = f"{row_label}: " if row_label else ""
    if not isinstance(raw, dict):
        raise InspectionError("invalid_payload", f"{prefix}Invalid farmer record.")

    farmer_name = _capitalize_person_name(raw.get("farmer_name"))
    if not 2 <= len(farmer_name) <= 120:
        raise InspectionError("invalid_name", f"{prefix}Farmer name must be 2 to 120 characters.")

    mobile_number = re.sub(r"[\s\-]", "", str(raw.get("mobile_number") or ""))
    if not PHONE_RE.match(mobile_number):
        raise InspectionError("invalid_mobile", f"{prefix}Mobile number must be 10 digits starting with 6, 7, 8, or 9.")

    village_name = _capitalize_person_name(raw.get("village_name"))
    if not 2 <= len(village_name) <= 120:
        raise InspectionError("invalid_village", f"{prefix}Village name must be 2 to 120 characters.")

    crop_name = _collapse_spaces(raw.get("crop_name"))
    if not 2 <= len(crop_name) <= 80:
        raise InspectionError("invalid_crop", f"{prefix}Crop name must be 2 to 80 characters.")

    acres_raw = raw.get("cultivated_acres")
    if isinstance(acres_raw, bool) or acres_raw in (None, ""):
        raise InspectionError("invalid_acres", f"{prefix}Enter cultivated acres.")
    try:
        acres = Decimal(str(acres_raw).strip())
    except (InvalidOperation, ValueError):
        raise InspectionError("invalid_acres", f"{prefix}Cultivated acres must be a valid number.")
    if not acres.is_finite() or acres <= 0 or acres > Decimal("500"):
        raise InspectionError("invalid_acres", f"{prefix}Cultivated acres must be greater than 0 and at most 500.")
    if acres != acres.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP):
        raise InspectionError("invalid_acres", f"{prefix}Cultivated acres can have at most 2 decimal places.")
    acres = acres.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    raw_damage = _collapse_spaces(raw.get("crop_damage"))
    crop_damage = raw_damage or "No Damage"
    if crop_damage not in CROP_DAMAGE_OPTIONS:
        raise InspectionError("invalid_damage", f"{prefix}Select a valid crop damage level.")

    pct_raw = raw.get("damage_percentage")
    if isinstance(pct_raw, bool):
        raise InspectionError("invalid_damage_pct", f"{prefix}Damage percentage must be a valid number.")
    if pct_raw in (None, ""):
        if not raw_damage:
            damage_pct = None
        elif crop_damage == "No Damage":
            damage_pct = Decimal("0.00")
        elif crop_damage == "Complete Crop Loss":
            damage_pct = Decimal("100.00")
        else:
            damage_pct = None
    else:
        try:
            damage_pct = Decimal(str(pct_raw).strip())
        except (InvalidOperation, ValueError):
            raise InspectionError("invalid_damage_pct", f"{prefix}Damage percentage must be a valid number.")
        if not damage_pct.is_finite() or damage_pct < 0 or damage_pct > Decimal("100"):
            raise InspectionError("invalid_damage_pct", f"{prefix}Damage percentage must be between 0 and 100.")
        if damage_pct != damage_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP):
            raise InspectionError("invalid_damage_pct", f"{prefix}Damage percentage can have at most 2 decimal places.")
        damage_pct = damage_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not raw_damage and damage_pct > 0:
            raise InspectionError(
                "invalid_damage_pct",
                f"{prefix}Select a Crop Damage level before entering a damage percentage above 0.",
            )
        if crop_damage == "No Damage" and damage_pct > 0:
            raise InspectionError(
                "invalid_damage_pct",
                f"{prefix}Damage percentage must be 0 when Crop Damage is 'No Damage'.",
            )

    remarks = _collapse_spaces(raw.get("remarks"))
    if len(remarks) > 300:
        raise InspectionError("invalid_remarks", f"{prefix}Remarks must be 300 characters or fewer.")

    return {
        "farmer_name": farmer_name,
        "mobile_number": mobile_number,
        "village_name": village_name,
        "crop_name": crop_name,
        "cultivated_acres": acres,
        "crop_damage": crop_damage,
        "damage_percentage": damage_pct,
        "remarks": remarks or None,
    }


def _fetch_deadline_with_start(cur, state_id: int | None) -> tuple[dict | None, bool]:
    cur.execute(
        """
        SELECT id, period_name, state_id, start_at, deadline_at, is_open
        FROM public.inspection_deadlines
        WHERE state_id = %s OR state_id IS NULL
        ORDER BY (state_id IS NOT NULL) DESC, deadline_at DESC
        LIMIT 1
        """,
        (state_id,),
    )
    row = cur.fetchone()
    if not row:
        return None, False
    dl = _deadline_dict(row)
    now = datetime.now(timezone.utc)
    has_started = row["start_at"] <= now
    dl["start_at"] = row["start_at"].isoformat()
    dl["has_started"] = has_started
    return dl, has_started


def _get_or_create_editable_submission(cur, ctx: dict, create_if_missing: bool = True) -> tuple[dict, dict]:
    sachivalayam_id = ctx.get("sachivalayam_id")
    if not sachivalayam_id:
        raise InspectionError("no_assignment", "No Sachivalayam is assigned to your account.", 403)

    deadline, has_started = _fetch_deadline_with_start(cur, ctx.get("staff_state_id"))
    if not deadline:
        raise InspectionError(
            "no_active_deadline",
            "No active inspection period is configured. Contact Super Admin.",
            403,
        )
    if not has_started:
        raise InspectionError(
            "period_not_started",
            f"The '{deadline['period_name']}' entry window has not opened yet.",
            403,
        )
    if deadline["is_expired"]:
        raise InspectionError(
            "deadline_closed",
            f"The '{deadline['period_name']}' submission window is closed.",
            403,
        )

    if create_if_missing:
        cur.execute(
            """
            INSERT INTO public.inspection_submissions (sachivalayam_id, deadline_id, staff_user_id, status)
            VALUES (%s, %s, %s::uuid, 'Draft')
            ON CONFLICT (sachivalayam_id, deadline_id) DO NOTHING
            """,
            (sachivalayam_id, deadline["id"], ctx["user_id"]),
        )

    cur.execute(
        """
        SELECT id, reference_number, status, submitted_at, review_remarks, updated_at
        FROM public.inspection_submissions
        WHERE sachivalayam_id = %s AND deadline_id = %s
        FOR UPDATE
        """,
        (sachivalayam_id, deadline["id"]),
    )
    submission = cur.fetchone()
    if not submission:
        raise InspectionError("submission_missing", "Could not initialize draft submission.", 500)
    if submission["status"] not in EDITABLE_SUBMISSION_STATUSES:
        raise InspectionError(
            "submission_locked",
            f"Submission status is '{submission['status']}'. Entries are locked and cannot be edited.",
            403,
        )
    return deadline, dict(submission)


def _serialize_farmer_row(row: dict) -> dict:
    return {
        "id": row["id"],
        "farmer_name": row["farmer_name"],
        "mobile_number": row["mobile_number"],
        "village_name": row["village_name"],
        "crop_name": row["crop_name"],
        "cultivated_acres": float(row["cultivated_acres"]),
        "crop_damage": row["crop_damage"],
        "damage_percentage": float(row["damage_percentage"]) if row["damage_percentage"] is not None else None,
        "remarks": row["remarks"] or "",
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _build_staff_farmers_data(cur, ctx: dict) -> dict:
    sachivalayam_id = ctx.get("sachivalayam_id")
    if not sachivalayam_id:
        raise InspectionError("no_assignment", "No Sachivalayam is assigned to your account.", 403)

    deadline, has_started = _fetch_deadline_with_start(cur, ctx.get("staff_state_id"))
    submission = None
    if deadline:
        cur.execute(
            """
            SELECT id, reference_number, status, submitted_at, review_remarks, updated_at
            FROM public.inspection_submissions
            WHERE sachivalayam_id = %s AND deadline_id = %s
            LIMIT 1
            """,
            (sachivalayam_id, deadline["id"]),
        )
        row = cur.fetchone()
        if row:
            submission = dict(row)
            submission["submitted_at"] = submission["submitted_at"].isoformat() if submission["submitted_at"] else None
            submission["updated_at"] = submission["updated_at"].isoformat() if submission["updated_at"] else None

    is_editable = True
    lock_reason = None
    if not deadline:
        is_editable = False
        lock_reason = "No active inspection period is configured."
    elif not has_started:
        is_editable = False
        lock_reason = f"'{deadline['period_name']}' entry window has not opened yet."
    elif deadline["is_expired"]:
        is_editable = False
        lock_reason = f"'{deadline['period_name']}' deadline is closed."
    elif submission and submission["status"] not in EDITABLE_SUBMISSION_STATUSES:
        is_editable = False
        lock_reason = f"Submission is '{submission['status']}' and locked for editing."

    farmers = []
    crop_summary = []
    damage_summary = []
    total_farmers = 0
    total_acres = 0.0
    damaged_farmers_total = 0

    if submission:
        cur.execute(
            """
            SELECT id, farmer_name, mobile_number, village_name, crop_name,
                   cultivated_acres, crop_damage, damage_percentage, remarks,
                   created_at, updated_at
            FROM public.inspection_farmers
            WHERE submission_id = %s AND sachivalayam_id = %s
            ORDER BY id ASC
            """,
            (submission["id"], sachivalayam_id),
        )
        farmers = [_serialize_farmer_row(r) for r in cur.fetchall()]
        total_farmers = len(farmers)
        total_acres = round(sum(f["cultivated_acres"] for f in farmers), 2)
        damaged_farmers_total = sum(1 for f in farmers if f["crop_damage"] != "No Damage")

        cur.execute(
            """
            SELECT crop_name, farmer_count, total_acres, damaged_farmers
            FROM public.v_crop_wise_summary
            WHERE submission_id = %s
            ORDER BY total_acres DESC, crop_name ASC
            """,
            (submission["id"],),
        )
        crop_summary = [
            {
                "crop_name": r["crop_name"],
                "farmer_count": int(r["farmer_count"]),
                "total_acres": float(r["total_acres"]),
                "damaged_farmers": int(r["damaged_farmers"]),
            }
            for r in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT crop_damage, COUNT(*) AS farmer_count, COALESCE(SUM(cultivated_acres), 0) AS total_acres
            FROM public.inspection_farmers
            WHERE submission_id = %s AND sachivalayam_id = %s
            GROUP BY crop_damage
            """,
            (submission["id"], sachivalayam_id),
        )
        dmg_map = {r["crop_damage"]: r for r in cur.fetchall()}
        damage_summary = [
            {
                "crop_damage": label,
                "farmer_count": int(dmg_map[label]["farmer_count"]) if label in dmg_map else 0,
                "total_acres": float(dmg_map[label]["total_acres"]) if label in dmg_map else 0.0,
            }
            for label in CROP_DAMAGE_OPTIONS
        ]

    return {
        "assignment": {
            "state_name": ctx.get("staff_state_name"),
            "district_name": ctx.get("staff_district_name"),
            "mandal_name": ctx.get("mandal_name"),
            "sachivalayam_name": ctx.get("sachivalayam_name"),
            "sachivalayam_code": ctx.get("sachivalayam_code"),
            "panchayat_name": ctx.get("panchayat_name"),
            "lcb_code": ctx.get("lcb_code"),
            "masked_staff_id": ctx.get("active_staff_id_masked"),
        },
        "deadline": deadline,
        "submission": submission or {"status": "Not Started", "reference_number": None, "updated_at": None},
        "is_editable": is_editable,
        "lock_reason": lock_reason,
        "stats": {
            "total_farmers": total_farmers,
            "remaining_slots": max(0, MAX_FARMERS_PER_SACHIVALAYAM - total_farmers),
            "max_limit": MAX_FARMERS_PER_SACHIVALAYAM,
            "total_acres": total_acres,
            "damaged_farmers": damaged_farmers_total,
            "crops_count": len(crop_summary),
        },
        "farmers": farmers,
        "crop_summary": crop_summary,
        "damage_summary": damage_summary,
        "damage_options": list(CROP_DAMAGE_OPTIONS),
        "common_crops": list(COMMON_CROPS),
    }


def get_staff_farmers_data(ctx: dict) -> dict:
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            return _build_staff_farmers_data(cur, ctx)


def add_staff_farmer(actor_ctx: dict, payload: dict, ip_address: str) -> dict:
    clean = validate_farmer_payload(payload)
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            _, sub = _get_or_create_editable_submission(cur, actor_ctx, create_if_missing=True)
            sachivalayam_id = actor_ctx["sachivalayam_id"]

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM public.inspection_farmers WHERE submission_id = %s",
                (sub["id"],),
            )
            if cur.fetchone()["cnt"] >= MAX_FARMERS_PER_SACHIVALAYAM:
                raise InspectionError(
                    "max_limit_reached",
                    f"Maximum limit of {MAX_FARMERS_PER_SACHIVALAYAM} farmers per Sachivalayam has been reached.",
                    400,
                )

            cur.execute(
                """
                SELECT id FROM public.inspection_farmers
                WHERE submission_id = %s
                  AND mobile_number = %s
                  AND lower(crop_name) = lower(%s)
                LIMIT 1
                """,
                (sub["id"], clean["mobile_number"], clean["crop_name"]),
            )
            if cur.fetchone():
                raise InspectionError(
                    "duplicate_farmer",
                    f"Mobile {clean['mobile_number']} is already registered for '{clean['crop_name']}'.",
                    409,
                )

            try:
                cur.execute(
                    """
                    INSERT INTO public.inspection_farmers
                        (submission_id, sachivalayam_id, farmer_name, mobile_number, village_name,
                         crop_name, cultivated_acres, crop_damage, damage_percentage, remarks,
                         created_by, updated_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::uuid, %s::uuid)
                    RETURNING id, farmer_name, mobile_number, village_name, crop_name,
                              cultivated_acres, crop_damage, damage_percentage, remarks,
                              created_at, updated_at
                    """,
                    (
                        sub["id"],
                        sachivalayam_id,
                        clean["farmer_name"],
                        clean["mobile_number"],
                        clean["village_name"],
                        clean["crop_name"],
                        clean["cultivated_acres"],
                        clean["crop_damage"],
                        clean["damage_percentage"],
                        clean["remarks"],
                        actor_ctx["user_id"],
                        actor_ctx["user_id"],
                    ),
                )
                created = _serialize_farmer_row(cur.fetchone())
            except psycopg2.Error as err:
                _raise_pg_error(err)

            cur.execute(
                "UPDATE public.inspection_submissions SET updated_at = NOW() WHERE id = %s",
                (sub["id"],),
            )
            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "farmer_added",
                "inspection_farmers",
                str(created["id"]),
                {"submission_id": sub["id"], "crop_name": created["crop_name"], "acres": created["cultivated_acres"]},
                ip_address,
            )
            data = _build_staff_farmers_data(cur, actor_ctx)
    return {"farmer": created, **data}


def update_staff_farmer(actor_ctx: dict, farmer_id_raw, payload: dict, ip_address: str) -> dict:
    farmer_id = _parse_positive_int(farmer_id_raw, "farmer_id")
    clean = validate_farmer_payload(payload)
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            _, sub = _get_or_create_editable_submission(cur, actor_ctx, create_if_missing=False)
            sachivalayam_id = actor_ctx["sachivalayam_id"]

            cur.execute(
                """
                SELECT id FROM public.inspection_farmers
                WHERE id = %s AND submission_id = %s AND sachivalayam_id = %s
                """,
                (farmer_id, sub["id"], sachivalayam_id),
            )
            if not cur.fetchone():
                raise InspectionError("farmer_not_found", "Farmer record not found in your Sachivalayam.", 404)

            cur.execute(
                """
                SELECT id FROM public.inspection_farmers
                WHERE submission_id = %s
                  AND mobile_number = %s
                  AND lower(crop_name) = lower(%s)
                  AND id <> %s
                LIMIT 1
                """,
                (sub["id"], clean["mobile_number"], clean["crop_name"], farmer_id),
            )
            if cur.fetchone():
                raise InspectionError(
                    "duplicate_farmer",
                    f"Another entry already uses mobile {clean['mobile_number']} for '{clean['crop_name']}'.",
                    409,
                )

            try:
                cur.execute(
                    """
                    UPDATE public.inspection_farmers
                    SET farmer_name = %s,
                        mobile_number = %s,
                        village_name = %s,
                        crop_name = %s,
                        cultivated_acres = %s,
                        crop_damage = %s,
                        damage_percentage = %s,
                        remarks = %s,
                        updated_by = %s::uuid,
                        updated_at = NOW()
                    WHERE id = %s AND submission_id = %s AND sachivalayam_id = %s
                    RETURNING id, farmer_name, mobile_number, village_name, crop_name,
                              cultivated_acres, crop_damage, damage_percentage, remarks,
                              created_at, updated_at
                    """,
                    (
                        clean["farmer_name"],
                        clean["mobile_number"],
                        clean["village_name"],
                        clean["crop_name"],
                        clean["cultivated_acres"],
                        clean["crop_damage"],
                        clean["damage_percentage"],
                        clean["remarks"],
                        actor_ctx["user_id"],
                        farmer_id,
                        sub["id"],
                        sachivalayam_id,
                    ),
                )
                updated = _serialize_farmer_row(cur.fetchone())
            except psycopg2.Error as err:
                _raise_pg_error(err)

            cur.execute(
                "UPDATE public.inspection_submissions SET updated_at = NOW() WHERE id = %s",
                (sub["id"],),
            )
            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "farmer_updated",
                "inspection_farmers",
                str(farmer_id),
                {"submission_id": sub["id"], "crop_name": updated["crop_name"], "acres": updated["cultivated_acres"]},
                ip_address,
            )
            data = _build_staff_farmers_data(cur, actor_ctx)
    return {"farmer": updated, **data}


def delete_staff_farmer(actor_ctx: dict, farmer_id_raw, ip_address: str) -> dict:
    farmer_id = _parse_positive_int(farmer_id_raw, "farmer_id")
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            _, sub = _get_or_create_editable_submission(cur, actor_ctx, create_if_missing=False)
            sachivalayam_id = actor_ctx["sachivalayam_id"]

            cur.execute(
                """
                DELETE FROM public.inspection_farmers
                WHERE id = %s AND submission_id = %s AND sachivalayam_id = %s
                RETURNING id, farmer_name, crop_name
                """,
                (farmer_id, sub["id"], sachivalayam_id),
            )
            deleted = cur.fetchone()
            if not deleted:
                raise InspectionError("farmer_not_found", "Farmer record not found in your Sachivalayam.", 404)

            cur.execute(
                "UPDATE public.inspection_submissions SET updated_at = NOW() WHERE id = %s",
                (sub["id"],),
            )
            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "farmer_deleted",
                "inspection_farmers",
                str(farmer_id),
                {"submission_id": sub["id"], "crop_name": deleted["crop_name"]},
                ip_address,
            )
            data = _build_staff_farmers_data(cur, actor_ctx)
    return {"deleted_id": farmer_id, **data}


def save_staff_draft_batch(actor_ctx: dict, raw_rows: list | None, ip_address: str) -> dict:
    rows = raw_rows if raw_rows is not None else []
    if not isinstance(rows, list):
        raise InspectionError("invalid_payload", "rows must be a list.")
    if len(rows) > MAX_FARMERS_PER_SACHIVALAYAM:
        raise InspectionError(
            "too_many_rows",
            f"Cannot save more than {MAX_FARMERS_PER_SACHIVALAYAM} rows in a single batch.",
        )

    validated = []
    for idx, item in enumerate(rows, start=1):
        row_id = None
        if isinstance(item, dict) and item.get("id") not in (None, ""):
            row_id = _parse_positive_int(item.get("id"), f"Row {idx} id")
        clean = validate_farmer_payload(item, row_label=f"Row {idx}")
        validated.append((idx, row_id, clean))

    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            _, sub = _get_or_create_editable_submission(cur, actor_ctx, create_if_missing=True)
            sachivalayam_id = actor_ctx["sachivalayam_id"]

            cur.execute(
                """
                SELECT id, mobile_number, lower(crop_name) AS crop_lc
                FROM public.inspection_farmers
                WHERE submission_id = %s AND sachivalayam_id = %s
                """,
                (sub["id"], sachivalayam_id),
            )
            existing_map = {r["id"]: (r["mobile_number"], r["crop_lc"]) for r in cur.fetchall()}

            updates = [x for x in validated if x[1] is not None]
            inserts = [x for x in validated if x[1] is None]

            seen_update_ids = set()
            for idx, row_id, _ in updates:
                if row_id in seen_update_ids:
                    raise InspectionError("duplicate_id", f"Row {idx}: Duplicate record ID in batch.")
                if row_id not in existing_map:
                    raise InspectionError("farmer_not_found", f"Row {idx}: Record #{row_id} not found in your Sachivalayam.", 404)
                seen_update_ids.add(row_id)

            if len(existing_map) + len(inserts) > MAX_FARMERS_PER_SACHIVALAYAM:
                remaining = max(0, MAX_FARMERS_PER_SACHIVALAYAM - len(existing_map))
                raise InspectionError(
                    "max_limit_reached",
                    f"Only {remaining} slot(s) remaining out of {MAX_FARMERS_PER_SACHIVALAYAM}. Remove extra new rows before saving.",
                    400,
                )

            final_keys = {}
            for row_id, key in existing_map.items():
                if row_id not in seen_update_ids:
                    final_keys[key] = f"Existing record #{row_id}"
            for idx, row_id, clean in updates:
                key = (clean["mobile_number"], clean["crop_name"].lower())
                if key in final_keys:
                    raise InspectionError(
                        "duplicate_farmer",
                        f"Row {idx}: Duplicate mobile ({clean['mobile_number']}) + crop ({clean['crop_name']}) conflicts with {final_keys[key]}.",
                        409,
                    )
                final_keys[key] = f"Row {idx}"
            for idx, _, clean in inserts:
                key = (clean["mobile_number"], clean["crop_name"].lower())
                if key in final_keys:
                    raise InspectionError(
                        "duplicate_farmer",
                        f"Row {idx}: Duplicate mobile ({clean['mobile_number']}) + crop ({clean['crop_name']}) conflicts with {final_keys[key]}.",
                        409,
                    )
                final_keys[key] = f"Row {idx}"

            inserted_count = 0
            updated_count = 0
            try:
                for _, row_id, clean in updates:
                    cur.execute(
                        """
                        UPDATE public.inspection_farmers
                        SET farmer_name = %s,
                            mobile_number = %s,
                            village_name = %s,
                            crop_name = %s,
                            cultivated_acres = %s,
                            crop_damage = %s,
                            damage_percentage = %s,
                            remarks = %s,
                            updated_by = %s::uuid,
                            updated_at = NOW()
                        WHERE id = %s AND submission_id = %s AND sachivalayam_id = %s
                        """,
                        (
                            clean["farmer_name"],
                            clean["mobile_number"],
                            clean["village_name"],
                            clean["crop_name"],
                            clean["cultivated_acres"],
                            clean["crop_damage"],
                            clean["damage_percentage"],
                            clean["remarks"],
                            actor_ctx["user_id"],
                            row_id,
                            sub["id"],
                            sachivalayam_id,
                        ),
                    )
                    updated_count += 1

                for _, _, clean in inserts:
                    cur.execute(
                        """
                        INSERT INTO public.inspection_farmers
                            (submission_id, sachivalayam_id, farmer_name, mobile_number, village_name,
                             crop_name, cultivated_acres, crop_damage, damage_percentage, remarks,
                             created_by, updated_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::uuid, %s::uuid)
                        """,
                        (
                            sub["id"],
                            sachivalayam_id,
                            clean["farmer_name"],
                            clean["mobile_number"],
                            clean["village_name"],
                            clean["crop_name"],
                            clean["cultivated_acres"],
                            clean["crop_damage"],
                            clean["damage_percentage"],
                            clean["remarks"],
                            actor_ctx["user_id"],
                            actor_ctx["user_id"],
                        ),
                    )
                    inserted_count += 1
            except psycopg2.Error as err:
                _raise_pg_error(err)

            cur.execute(
                """
                UPDATE public.inspection_submissions
                SET updated_at = NOW()
                WHERE id = %s
                RETURNING updated_at
                """,
                (sub["id"],),
            )
            saved_at = cur.fetchone()["updated_at"].isoformat()

            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "draft_saved",
                "inspection_submissions",
                str(sub["id"]),
                {"inserted": inserted_count, "updated": updated_count},
                ip_address,
            )
            data = _build_staff_farmers_data(cur, actor_ctx)

    return {
        "saved_at": saved_at,
        "inserted_count": inserted_count,
        "updated_count": updated_count,
        **data,
    }


# ==================== STAGE 8: SUBMIT, REVIEW, DEADLINES & EXPORT ====================

SUBMISSION_STATUS_OPTIONS = (
    "Draft",
    "Submitted",
    "Under Review",
    "Returned for Correction",
    "Approved",
    "Locked",
)

ALLOWED_REVIEW_ACTIONS = {
    "under_review": (("Submitted",), "Under Review"),
    "return": (("Submitted", "Under Review"), "Returned for Correction"),
    "approve": (("Submitted", "Under Review"), "Approved"),
    "lock": (("Approved",), "Locked"),
}


def _csv_safe(value) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _parse_iso_datetime(raw, field_name: str) -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        raise InspectionError("invalid_datetime", f"Enter a valid date and time for {field_name}.")
    s = raw.strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        raise InspectionError("invalid_datetime", f"Invalid date/time format for {field_name}.")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _generate_reference_number(state_code: str | None, sachivalayam_code: str | None) -> str:
    st = re.sub(r"[^A-Z0-9]", "", (state_code or "IN").upper())[:2] or "IN"
    sc = re.sub(r"[^A-Z0-9]", "", (sachivalayam_code or "SC").upper())[:8] or "SC"
    yr = datetime.now(timezone.utc).strftime("%y")
    tok = secrets.token_hex(3).upper()
    return f"AS-{st}-{sc}-{yr}-{tok}"


def final_submit_staff_submission(actor_ctx: dict, ip_address: str) -> dict:
    sachivalayam_id = actor_ctx.get("sachivalayam_id")
    if not sachivalayam_id:
        raise InspectionError("no_assignment", "No Sachivalayam is assigned to your account.", 403)

    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            deadline, has_started = _fetch_deadline_with_start(cur, actor_ctx.get("staff_state_id"))
            if not deadline:
                raise InspectionError("no_active_deadline", "No active inspection period is configured. Contact Super Admin.", 403)
            if not has_started:
                raise InspectionError("period_not_started", f"The '{deadline['period_name']}' entry window has not opened yet.", 403)
            if deadline["is_expired"]:
                raise InspectionError("deadline_closed", f"The '{deadline['period_name']}' submission window is closed.", 403)

            cur.execute(
                """
                SELECT id, reference_number, status, review_remarks
                FROM public.inspection_submissions
                WHERE sachivalayam_id = %s AND deadline_id = %s
                FOR UPDATE
                """,
                (sachivalayam_id, deadline["id"]),
            )
            sub = cur.fetchone()
            if not sub:
                raise InspectionError("no_farmers", "Add and save at least 1 farmer record before final submission.", 400)
            if sub["status"] not in EDITABLE_SUBMISSION_STATUSES:
                raise InspectionError(
                    "submission_locked",
                    f"Submission is already '{sub['status']}' and cannot be submitted again.",
                    403,
                )

            cur.execute(
                """
                SELECT id, farmer_name, mobile_number, village_name, crop_name,
                       cultivated_acres, crop_damage, damage_percentage, remarks
                FROM public.inspection_farmers
                WHERE submission_id = %s AND sachivalayam_id = %s
                ORDER BY id ASC
                """,
                (sub["id"], sachivalayam_id),
            )
            rows = cur.fetchall()
            if not rows:
                raise InspectionError("no_farmers", "Add and save at least 1 farmer record before final submission.", 400)
            if len(rows) > MAX_FARMERS_PER_SACHIVALAYAM:
                raise InspectionError(
                    "max_limit_reached",
                    f"Maximum limit of {MAX_FARMERS_PER_SACHIVALAYAM} farmers per Sachivalayam exceeded.",
                    400,
                )

            seen_keys = set()
            total_acres = Decimal("0.00")
            for idx, r in enumerate(rows, start=1):
                clean = validate_farmer_payload(
                    {
                        "farmer_name": r["farmer_name"],
                        "mobile_number": r["mobile_number"],
                        "village_name": r["village_name"],
                        "crop_name": r["crop_name"],
                        "cultivated_acres": r["cultivated_acres"],
                        "crop_damage": "" if (r["crop_damage"] == "No Damage" and r["damage_percentage"] is None) else r["crop_damage"],
                        "damage_percentage": r["damage_percentage"],
                        "remarks": r["remarks"],
                    },
                    row_label=f"Saved Row {idx}",
                )
                key = (clean["mobile_number"], clean["crop_name"].lower())
                if key in seen_keys:
                    raise InspectionError(
                        "duplicate_farmer",
                        f"Saved Row {idx}: Duplicate mobile ({clean['mobile_number']}) + crop ({clean['crop_name']}) detected.",
                        409,
                    )
                seen_keys.add(key)
                total_acres += clean["cultivated_acres"]

            prev_status = sub["status"]
            prev_remarks = sub["review_remarks"]
            ref_no = sub["reference_number"]
            if ref_no:
                cur.execute(
                    """
                    UPDATE public.inspection_submissions
                    SET status = 'Submitted',
                        submitted_at = NOW(),
                        reviewed_by = NULL,
                        reviewed_at = NULL,
                        review_remarks = NULL,
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (sub["id"],),
                )
            else:
                for attempt in range(5):
                    candidate = _generate_reference_number(
                        actor_ctx.get("staff_state_code"),
                        actor_ctx.get("sachivalayam_code"),
                    )
                    cur.execute("SAVEPOINT sp_ref_update")
                    try:
                        cur.execute(
                            """
                            UPDATE public.inspection_submissions
                            SET status = 'Submitted',
                                reference_number = %s,
                                submitted_at = NOW(),
                                reviewed_by = NULL,
                                reviewed_at = NULL,
                                review_remarks = NULL,
                                updated_at = NOW()
                            WHERE id = %s
                            """,
                            (candidate, sub["id"]),
                        )
                        cur.execute("RELEASE SAVEPOINT sp_ref_update")
                        ref_no = candidate
                        break
                    except psycopg2.Error as err:
                        cur.execute("ROLLBACK TO SAVEPOINT sp_ref_update")
                        if getattr(err, "pgcode", None) == "23505" and attempt < 4:
                            continue
                        raise
                if not ref_no:
                    raise InspectionError("ref_gen_failed", "Could not generate a unique reference number. Try again.", 500)

            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "submission_finalized",
                "inspection_submissions",
                str(sub["id"]),
                {
                    "reference_number": ref_no,
                    "previous_status": prev_status,
                    "previous_review_remarks": prev_remarks,
                    "farmer_count": len(rows),
                    "total_acres": float(total_acres),
                },
                ip_address,
            )
            data = _build_staff_farmers_data(cur, actor_ctx)

    return {"reference_number": ref_no, **data}


def get_district_submission_detail(actor_ctx: dict, submission_id_raw) -> dict:
    district_id = actor_ctx.get("district_id")
    if not district_id:
        raise InspectionError("no_assignment", "No district is assigned to your account.", 403)
    submission_id = _parse_positive_int(submission_id_raw, "submission_id")

    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            code_expr, panchayat_expr, lcb_expr = _loc_meta_sql(
                cur, sc_alias="sc", sa_alias=None, sa_user_expr="sub.staff_user_id"
            )
            cur.execute(
                f"""
                SELECT
                    sub.id AS submission_id,
                    sub.reference_number,
                    sub.status,
                    sub.submitted_at,
                    sub.reviewed_at,
                    sub.review_remarks,
                    sub.updated_at,
                    d.period_name,
                    sc.name AS sachivalayam_name,
                    {code_expr} AS sachivalayam_code,
                    {panchayat_expr} AS panchayat_name,
                    {lcb_expr} AS lcb_code,
                    m.name AS mandal_name,
                    dist.name AS district_name,
                    st.name AS state_name,
                    gu.full_name AS staff_name,
                    gu.email AS staff_email,
                    rev.full_name AS reviewer_name
                FROM public.inspection_submissions sub
                JOIN public.inspection_deadlines d ON d.id = sub.deadline_id
                JOIN public.administrative_locations sc ON sc.id = sub.sachivalayam_id
                JOIN public.administrative_locations m ON m.id = sc.parent_id
                JOIN public.administrative_locations dist ON dist.id = m.parent_id
                JOIN public.administrative_locations st ON st.id = dist.parent_id
                LEFT JOIN public.government_users gu ON gu.id = sub.staff_user_id
                LEFT JOIN public.government_users rev ON rev.id = sub.reviewed_by
                WHERE sub.id = %s AND dist.id = %s
                LIMIT 1
                """,
                (submission_id, district_id),
            )
            sub_row = cur.fetchone()
            if not sub_row:
                raise InspectionError("submission_not_found", "Submission not found in your assigned district.", 404)

            submission = dict(sub_row)
            for dt_col in ("submitted_at", "reviewed_at", "updated_at"):
                submission[dt_col] = submission[dt_col].isoformat() if submission[dt_col] else None

            cur.execute(
                """
                SELECT id, farmer_name, mobile_number, village_name, crop_name,
                       cultivated_acres, crop_damage, damage_percentage, remarks,
                       created_at, updated_at
                FROM public.inspection_farmers
                WHERE submission_id = %s
                ORDER BY id ASC
                """,
                (submission_id,),
            )
            farmers = [_serialize_farmer_row(r) for r in cur.fetchall()]

            cur.execute(
                """
                SELECT crop_name, farmer_count, total_acres, damaged_farmers
                FROM public.v_crop_wise_summary
                WHERE submission_id = %s
                ORDER BY total_acres DESC, crop_name ASC
                """,
                (submission_id,),
            )
            crop_summary = [
                {
                    "crop_name": r["crop_name"],
                    "farmer_count": int(r["farmer_count"]),
                    "total_acres": float(r["total_acres"]),
                    "damaged_farmers": int(r["damaged_farmers"]),
                }
                for r in cur.fetchall()
            ]

    return {
        "submission": submission,
        "farmers": farmers,
        "crop_summary": crop_summary,
    }


def review_district_submission(actor_ctx: dict, submission_id_raw, payload: dict, ip_address: str) -> dict:
    district_id = actor_ctx.get("district_id")
    if not district_id:
        raise InspectionError("no_assignment", "No district is assigned to your account.", 403)
    submission_id = _parse_positive_int(submission_id_raw, "submission_id")

    action = _collapse_spaces(payload.get("action")).lower()
    if action not in ALLOWED_REVIEW_ACTIONS:
        raise InspectionError("invalid_action", "Action must be under_review, return, approve, or lock.")

    remarks = _collapse_spaces(payload.get("remarks"))
    if len(remarks) > 1000:
        raise InspectionError("invalid_remarks", "Review remarks must be 1000 characters or fewer.")
    if action == "return" and len(remarks) < 5:
        raise InspectionError("remarks_required", "Enter clear correction remarks (at least 5 characters) when returning a submission.")

    allowed_from, new_status = ALLOWED_REVIEW_ACTIONS[action]
    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT sub.id, sub.reference_number, sub.status
                FROM public.inspection_submissions sub
                JOIN public.administrative_locations sc ON sc.id = sub.sachivalayam_id
                JOIN public.administrative_locations m ON m.id = sc.parent_id
                JOIN public.administrative_locations dist ON dist.id = m.parent_id
                WHERE sub.id = %s AND dist.id = %s
                FOR UPDATE OF sub
                """,
                (submission_id, district_id),
            )
            sub = cur.fetchone()
            if not sub:
                raise InspectionError("submission_not_found", "Submission not found in your assigned district.", 404)
            if sub["status"] not in allowed_from:
                raise InspectionError(
                    "invalid_transition",
                    f"Cannot perform '{action}' when submission status is '{sub['status']}'.",
                    409,
                )

            cur.execute(
                """
                UPDATE public.inspection_submissions
                SET status = %s,
                    reviewed_by = %s::uuid,
                    reviewed_at = NOW(),
                    review_remarks = %s,
                    updated_at = NOW()
                WHERE id = %s
                RETURNING id AS submission_id, reference_number, status, reviewed_at, review_remarks
                """,
                (new_status, actor_ctx["user_id"], remarks or None, submission_id),
            )
            updated = dict(cur.fetchone())
            updated["reviewed_at"] = updated["reviewed_at"].isoformat() if updated["reviewed_at"] else None

            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                "submission_reviewed",
                "inspection_submissions",
                str(submission_id),
                {
                    "reference_number": sub["reference_number"],
                    "previous_status": sub["status"],
                    "new_status": new_status,
                    "remarks": remarks or None,
                },
                ip_address,
            )

    return {"submission": updated}


def list_deadlines(cur) -> list[dict]:
    cur.execute(
        """
        SELECT
            d.id, d.period_name, d.state_id,
            COALESCE(st.name, 'All States') AS state_name,
            d.start_at, d.deadline_at, d.is_open, d.updated_at
        FROM public.inspection_deadlines d
        LEFT JOIN public.administrative_locations st ON st.id = d.state_id
        ORDER BY d.deadline_at DESC, d.id DESC
        """
    )
    items = []
    now = datetime.now(timezone.utc)
    for r in cur.fetchall():
        seconds_left = (r["deadline_at"] - now).total_seconds()
        items.append(
            {
                "id": r["id"],
                "period_name": r["period_name"],
                "state_id": r["state_id"],
                "state_name": r["state_name"],
                "start_at": r["start_at"].isoformat(),
                "deadline_at": r["deadline_at"].isoformat(),
                "is_open": bool(r["is_open"]),
                "is_expired": (not r["is_open"]) or seconds_left <= 0,
                "days_remaining": max(0, int((seconds_left + 86399) // 86400)) if seconds_left > 0 else 0,
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            }
        )
    return items


def save_deadline(actor_ctx: dict, payload: dict, ip_address: str) -> dict:
    deadline_id = None
    if payload.get("id") not in (None, ""):
        deadline_id = _parse_positive_int(payload.get("id"), "deadline_id")

    period_name = _collapse_spaces(payload.get("period_name"))
    if not 3 <= len(period_name) <= 120:
        raise InspectionError("invalid_period_name", "Period name must be 3 to 120 characters.")

    state_id_raw = payload.get("state_id")
    state_id = None if state_id_raw in (None, "") else _parse_positive_int(state_id_raw, "state_id")

    start_at = _parse_iso_datetime(payload.get("start_at"), "start date/time")
    deadline_at = _parse_iso_datetime(payload.get("deadline_at"), "deadline date/time")
    if deadline_at <= start_at:
        raise InspectionError("invalid_range", "Deadline date/time must be later than start date/time.")

    is_open = payload.get("is_open")
    if not isinstance(is_open, bool):
        raise InspectionError("invalid_field", "is_open must be a boolean.")

    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if state_id is not None:
                cur.execute(
                    "SELECT id FROM public.administrative_locations WHERE id = %s AND level = 'state'",
                    (state_id,),
                )
                if not cur.fetchone():
                    raise InspectionError("invalid_state", "Selected state does not exist.")

            if deadline_id is None:
                cur.execute(
                    """
                    INSERT INTO public.inspection_deadlines
                        (period_name, state_id, start_at, deadline_at, is_open, updated_by, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s::uuid, NOW())
                    RETURNING id
                    """,
                    (period_name, state_id, start_at, deadline_at, is_open, actor_ctx["user_id"]),
                )
                saved_id = cur.fetchone()["id"]
                action = "deadline_created"
            else:
                cur.execute(
                    """
                    UPDATE public.inspection_deadlines
                    SET period_name = %s,
                        state_id = %s,
                        start_at = %s,
                        deadline_at = %s,
                        is_open = %s,
                        updated_by = %s::uuid,
                        updated_at = NOW()
                    WHERE id = %s
                    RETURNING id
                    """,
                    (period_name, state_id, start_at, deadline_at, is_open, actor_ctx["user_id"], deadline_id),
                )
                row = cur.fetchone()
                if not row:
                    raise InspectionError("deadline_not_found", "Deadline record not found.", 404)
                saved_id = row["id"]
                action = "deadline_updated"

            log_audit(
                cur,
                actor_ctx["user_id"],
                actor_ctx["role_code"],
                action,
                "inspection_deadlines",
                str(saved_id),
                {
                    "period_name": period_name,
                    "state_id": state_id,
                    "start_at": start_at.isoformat(),
                    "deadline_at": deadline_at.isoformat(),
                    "is_open": is_open,
                },
                ip_address,
            )
            deadlines = list_deadlines(cur)

    return {"saved_id": saved_id, "items": deadlines}


def get_super_admin_submissions(cur, state_id: int | None = None, status_filter: str | None = None) -> list[dict]:
    if status_filter and status_filter not in SUBMISSION_STATUS_OPTIONS:
        raise InspectionError("invalid_status", "Invalid submission status filter.")
    code_expr, panchayat_expr, lcb_expr = _loc_meta_sql(
        cur, sc_alias="sc", sa_alias=None, sa_user_expr="sub.staff_user_id"
    )
    cur.execute(
        f"""
        SELECT
            sub.id AS submission_id,
            sub.reference_number,
            sub.status,
            sub.submitted_at,
            sub.reviewed_at,
            sub.review_remarks,
            d.period_name,
            st.id AS state_id,
            st.name AS state_name,
            dist.name AS district_name,
            m.name AS mandal_name,
            sc.name AS sachivalayam_name,
            {code_expr} AS sachivalayam_code,
            {panchayat_expr} AS panchayat_name,
            {lcb_expr} AS lcb_code,
            gu.full_name AS staff_name,
            rev.full_name AS reviewer_name,
            (SELECT COUNT(*) FROM public.inspection_farmers f WHERE f.submission_id = sub.id) AS farmer_count,
            (SELECT COALESCE(SUM(f.cultivated_acres), 0) FROM public.inspection_farmers f WHERE f.submission_id = sub.id) AS total_acres,
            (SELECT COUNT(*) FROM public.inspection_farmers f WHERE f.submission_id = sub.id AND f.crop_damage <> 'No Damage') AS damaged_farmers
        FROM public.inspection_submissions sub
        JOIN public.inspection_deadlines d ON d.id = sub.deadline_id
        JOIN public.administrative_locations sc ON sc.id = sub.sachivalayam_id
        JOIN public.administrative_locations m ON m.id = sc.parent_id
        JOIN public.administrative_locations dist ON dist.id = m.parent_id
        JOIN public.administrative_locations st ON st.id = dist.parent_id
        LEFT JOIN public.government_users gu ON gu.id = sub.staff_user_id
        LEFT JOIN public.government_users rev ON rev.id = sub.reviewed_by
        WHERE (%s::integer IS NULL OR st.id = %s::integer)
          AND (%s::text IS NULL OR sub.status = %s::text)
        ORDER BY COALESCE(sub.submitted_at, sub.updated_at) DESC, sub.id DESC
        """,
        (state_id, state_id, status_filter, status_filter),
    )
    items = []
    for r in cur.fetchall():
        item = dict(r)
        item["total_acres"] = float(item["total_acres"] or 0)
        item["farmer_count"] = int(item["farmer_count"] or 0)
        item["damaged_farmers"] = int(item["damaged_farmers"] or 0)
        item["submitted_at"] = item["submitted_at"].isoformat() if item["submitted_at"] else None
        item["reviewed_at"] = item["reviewed_at"].isoformat() if item["reviewed_at"] else None
        items.append(item)
    return items


def export_farmers_csv(
    actor_ctx: dict,
    submission_id_raw=None,
    state_id_raw=None,
    status_filter: str | None = None,
    ip_address: str = "",
) -> tuple[str, str]:
    role = actor_ctx["role_code"]
    submission_id = None if submission_id_raw in (None, "") else _parse_positive_int(submission_id_raw, "submission_id")
    state_id = None if state_id_raw in (None, "") else _parse_positive_int(state_id_raw, "state_id")
    status_clean = _collapse_spaces(status_filter) or None
    if status_clean and status_clean not in SUBMISSION_STATUS_OPTIONS:
        raise InspectionError("invalid_status", "Invalid submission status filter.")

    where_clauses = []
    params = []

    if role == "sachivalayam_staff":
        if not actor_ctx.get("sachivalayam_id"):
            raise InspectionError("no_assignment", "No Sachivalayam is assigned to your account.", 403)
        where_clauses.append("f.sachivalayam_id = %s")
        params.append(actor_ctx["sachivalayam_id"])
        filename_scope = re.sub(r"[^A-Za-z0-9_-]", "_", actor_ctx.get("sachivalayam_code") or "sachivalayam")
    elif role == "district_admin":
        if not actor_ctx.get("district_id"):
            raise InspectionError("no_assignment", "No district is assigned to your account.", 403)
        where_clauses.append("dist.id = %s")
        params.append(actor_ctx["district_id"])
        filename_scope = re.sub(r"[^A-Za-z0-9_-]", "_", actor_ctx.get("district_name") or "district")
    elif role == "super_admin":
        filename_scope = "all_states"
        if state_id is not None:
            where_clauses.append("st.id = %s")
            params.append(state_id)
            filename_scope = f"state_{state_id}"
    else:
        raise InspectionError("forbidden", "Not authorized to export records.", 403)

    if submission_id is not None:
        where_clauses.append("sub.id = %s")
        params.append(submission_id)
        filename_scope = f"submission_{submission_id}"
    if status_clean:
        where_clauses.append("sub.status = %s")
        params.append(status_clean)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    with get_db() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            code_expr, panchayat_expr, lcb_expr = _loc_meta_sql(
                cur, sc_alias="sc", sa_alias=None, sa_user_expr="sub.staff_user_id"
            )
            cur.execute(
                f"""
                SELECT
                    d.period_name,
                    st.name AS state_name,
                    dist.name AS district_name,
                    m.name AS mandal_name,
                    sc.name AS sachivalayam_name,
                    {code_expr} AS sachivalayam_code,
                    {panchayat_expr} AS panchayat_name,
                    {lcb_expr} AS lcb_code,
                    sub.reference_number,
                    sub.status AS submission_status,
                    sub.submitted_at,
                    f.farmer_name,
                    f.mobile_number,
                    f.village_name,
                    f.crop_name,
                    f.cultivated_acres,
                    f.crop_damage,
                    f.damage_percentage,
                    f.remarks,
                    f.updated_at
                FROM public.inspection_farmers f
                JOIN public.inspection_submissions sub ON sub.id = f.submission_id
                JOIN public.inspection_deadlines d ON d.id = sub.deadline_id
                JOIN public.administrative_locations sc ON sc.id = f.sachivalayam_id
                JOIN public.administrative_locations m ON m.id = sc.parent_id
                JOIN public.administrative_locations dist ON dist.id = m.parent_id
                JOIN public.administrative_locations st ON st.id = dist.parent_id
                {where_sql}
                ORDER BY st.name ASC, dist.name ASC, m.name ASC, sc.name ASC, f.id ASC
                """,
                tuple(params),
            )
            rows = cur.fetchall()

            log_audit(
                cur,
                actor_ctx["user_id"],
                role,
                "csv_exported",
                "inspection_farmers",
                str(submission_id) if submission_id else None,
                {"row_count": len(rows), "state_id": state_id, "status": status_clean},
                ip_address,
            )

    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for proper Telugu/Unicode rendering in Excel
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "Period",
            "State",
            "District",
            "Mandal",
            "Sachivalayam",
            "Sachivalayam Code",
            "Panchayat",
            "LCB Code",
            "Reference Number",
            "Submission Status",
            "Submitted At (UTC)",
            "Farmer Name",
            "Mobile Number",
            "Village",
            "Crop Name",
            "Cultivated Acres",
            "Crop Damage",
            "Damage %",
            "Remarks",
            "Last Updated (UTC)",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                _csv_safe(r["period_name"]),
                _csv_safe(r["state_name"]),
                _csv_safe(r["district_name"]),
                _csv_safe(r["mandal_name"]),
                _csv_safe(r["sachivalayam_name"]),
                _csv_safe(r["sachivalayam_code"]),
                _csv_safe(r["panchayat_name"]),
                _csv_safe(r["lcb_code"]),
                _csv_safe(r["reference_number"]),
                _csv_safe(r["submission_status"]),
                r["submitted_at"].isoformat() if r["submitted_at"] else "",
                _csv_safe(r["farmer_name"]),
                _csv_safe(r["mobile_number"]),
                _csv_safe(r["village_name"]),
                _csv_safe(r["crop_name"]),
                f"{float(r['cultivated_acres']):.2f}",
                _csv_safe(r["crop_damage"]),
                "" if r["damage_percentage"] is None else f"{float(r['damage_percentage']):.2f}",
                _csv_safe(r["remarks"]),
                r["updated_at"].isoformat() if r["updated_at"] else "",
            ]
        )

    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    filename = f"agrismart_inspection_{filename_scope}_{date_tag}.csv"
    return buf.getvalue(), filename