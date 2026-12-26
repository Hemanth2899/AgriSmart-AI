import io
import requests
from datetime import date, timedelta
from flask import Blueprint, request, jsonify, send_file, current_app
from flask_login import login_required, current_user
from extensions import db
from models import *
from utils import err, own, save_image
from services import market as M, chatbot as C, knowledge as K
from services.weather import get_forecast

bp = Blueprint("data", __name__, url_prefix="/api")

@bp.get("/weather")
@login_required
def weather():
    p = current_user.profile; district = request.args.get("district") or p.district; state = request.args.get("state") or p.state
    if not district: return err("no_location", "Add your district in Profile first.", "ముందుగా ప్రొఫైల్‌లో జిల్లా నమోదు చేయండి.")
    w = get_forecast(district, state)
    if not w: return err("weather_unavailable", "Weather service is not reachable right now.", "వాతావరణ సేవ ఇప్పుడు అందుబాటులో లేదు.", 503)
    return jsonify(w)

# ---------- market ----------

@bp.get("/market/options")
@login_required
def market_options():
    return jsonify({
        "commodities": M.COMMODITIES,
        "states": M.STATES
    })


@bp.get("/market/commodities")
@login_required
def commodities():
    return jsonify(M.COMMODITIES)


@bp.get("/market/districts")
@login_required
def market_districts():

    commodity = request.args.get(
        "commodity",
        M.COMMODITIES[0]
    )

    state = request.args.get(
        "state",
        current_user.profile.state or ""
    ).strip()

    if commodity not in M.COMMODITIES:
        return jsonify({"error": "Invalid commodity"}), 400

    districts = {
        "Telangana": [
            "Adilabad",
            "Bhadradri Kothagudem",
            "Hanumakonda",
            "Hyderabad",
            "Jagtial",
            "Jangaon",
            "Jayashankar Bhupalpally",
            "Jogulamba Gadwal",
            "Kamareddy",
            "Karimnagar",
            "Khammam",
            "Kumuram Bheem",
            "Mahabubabad",
            "Mahabubnagar",
            "Mancherial",
            "Medak",
            "Medchal-Malkajgiri",
            "Mulugu",
            "Nagarkurnool",
            "Nalgonda",
            "Narayanpet",
            "Nirmal",
            "Nizamabad",
            "Peddapalli",
            "Rajanna Sircilla",
            "Rangareddy",
            "Sangareddy",
            "Siddipet",
            "Suryapet",
            "Vikarabad",
            "Wanaparthy",
            "Warangal",
            "Yadadri Bhuvanagiri"
        ],

        "Andhra Pradesh": [
            "Alluri Sitharama Raju",
            "Anakapalli",
            "Ananthapuramu",
            "Annamayya",
            "Bapatla",
            "Chittoor",
            "Dr. B.R. Ambedkar Konaseema",
            "East Godavari",
            "Eluru",
            "Guntur",
            "Kakinada",
            "Krishna",
            "Kurnool",
            "Markapuram",
            "Nandyal",
            "NTR",
            "Palnadu",
            "Parvathipuram Manyam",
            "Polavaram",
            "Prakasam",
            "Sri Potti Sriramulu Nellore",
            "Sri Sathya Sai",
            "Srikakulam",
            "Tirupati",
            "Visakhapatnam",
            "Vizianagaram",
            "West Godavari",
            "YSR Kadapa"
        ]
    }

    if state not in districts:
        return jsonify({
            "error": "Select Andhra Pradesh or Telangana"
        }), 400

    return jsonify(districts[state])


@bp.get("/market/prices")
@login_required
def prices():
    profile = current_user.profile

    commodity = request.args.get(
        "commodity",
        M.COMMODITIES[0]
    )

    if commodity not in M.COMMODITIES:
        return jsonify({
            "rows": [],
            "districts": [],
            "history": [],
            "banner_en": "Invalid commodity selected.",
            "banner_te": "తప్పు పంట ఎంపిక చేయబడింది."
        }), 400

    state = request.args.get(
        "state",
        profile.state or ""
    ).strip()

    district = request.args.get(
        "district",
        ""
    ).strip() or None

    if state and state not in M.STATES:
        return jsonify({
            "rows": [],
            "districts": [],
            "history": [],
            "banner_en": "Select Andhra Pradesh or Telangana.",
            "banner_te": "ఆంధ్రప్రదేశ్ లేదా తెలంగాణ ఎంచుకోండి."
        }), 400

    api_key = current_app.config.get(
        "DATA_GOV_API_KEY"
    )

    source = "AGMARKNET - Government of India"

    try:
        if api_key:
            M.ensure_fresh(
                commodity,
                state or None,
                district
            )

        rows = M.query(
            commodity,
            state or None,
            district
        )

        district_list = (
            M.districts(commodity, state)
            if state else []
        )

        if rows:
            latest_date = max(
                row["price_date"]
                for row in rows
                if row["price_date"]
            )

            return jsonify({
                "sample": False,
                "source": source,
                "rows": rows,
                "districts": district_list,
                "history": M.history(commodity, rows),
                "latest_date": latest_date
            })

        if not api_key:
            return jsonify({
                "sample": False,
                "source": source,
                "rows": [],
                "districts": district_list,
                "history": [],
                "banner_en": "Government API key is not configured.",
                "banner_te": "ప్రభుత్వ API కీ ఇంకా జోడించలేదు."
            })

        return jsonify({
            "sample": False,
            "source": source,
            "rows": [],
            "districts": district_list,
            "history": [],
            "banner_en": "No government price records are available for this selection.",
            "banner_te": "ఈ ఎంపికకు ప్రభుత్వ ధరల రికార్డులు అందుబాటులో లేవు."
        })

    except requests.RequestException:
        return jsonify({
            "sample": False,
            "source": source,
            "rows": [],
            "districts": [],
            "history": [],
            "banner_en": "Government price service is temporarily unavailable. Please try again.",
            "banner_te": "ప్రభుత్వ ధరల సేవ తాత్కాలికంగా అందుబాటులో లేదు. మళ్లీ ప్రయత్నించండి."
        }), 503

    except Exception as error:
        db.session.rollback()
        current_app.logger.exception(
            "Market prices error: %s",
            error
        )

        return jsonify({
            "sample": False,
            "source": source,
            "rows": [],
            "districts": [],
            "history": [],
            "banner_en": "Unable to load market prices.",
            "banner_te": "మార్కెట్ ధరలను పొందలేకపోయాము."
        }), 500


@bp.get("/market/predict")
@login_required
def mpredict():
    profile = current_user.profile

    commodity = request.args.get("commodity", "")
    state = request.args.get("state", profile.state or "")
    market = request.args.get("market", "")
    variety = request.args.get("variety", "")

    if not commodity or not market:
        return jsonify({
            "available": False,
            "reason_en": "Commodity and market are required.",
            "reason_te": "పంట మరియు మార్కెట్ అవసరం."
        }), 400

    result = M.predict(commodity, state, market, variety)

    if not isinstance(result, dict) or not result.get("success"):
        msg = (result or {}).get("message", "Insufficient historical government prices for prediction.")
        return jsonify({
            "available": False,
            "reason_en": msg,
            "reason_te": "చారిత్రక ధరల సమాచారం అందుబాటులో లేదు."
        })

    return jsonify({
        "available": True,
        "low": result.get("pred_low"),
        "mid": result.get("pred_mid"),
        "high": result.get("pred_high"),
        "direction": result.get("direction", "flat"),
        "n_points": result.get("n_points", 0),
        "for_date": result.get("for_date"),
        "note_en": "Historical modal-price forecast",
        "note_te": "చారిత్రక మోడల్ ధర ఆధారంగా అంచనా"
    })
# ---------- notifications ----------
def generate_notifications(user, background=True):
    from services.notify_email import notify_user_email
    p = user.profile; prefs = p.notif_prefs or {}; on = lambda k: prefs.get(k, True)
    fresh = []
    def add(kind, key, ten, tte, ben, bte):
        if not on(kind): return
        if not Notification.query.filter_by(user_id=user.id, dedupe_key=key).first():
            db.session.add(Notification(user_id=user.id, kind=kind, dedupe_key=key, title_en=ten, title_te=tte, body_en=ben, body_te=bte))
            fresh.append((ten, tte, ben, bte))
    today = date.today()
    for t in CropTask.query.join(CropRecord).filter(CropTask.user_id == user.id, CropRecord.status == "active", CropTask.completed == False, CropTask.due_date <= today + timedelta(days=2)):  # noqa: E712
        kind = {"fertilizer": "fertilizer", "irrigation": "irrigation", "inspection": "inspection", "harvest": "harvest"}.get(t.task_type, "inspection")
        add(kind, f"task-{t.id}", "Task due", "పని గడువు వచ్చింది", f"{K.CROPS[t.crop.crop_key]['en']}: {t.title_en} ({t.due_date})", f"{K.CROPS[t.crop.crop_key]['te']}: {t.title_te} ({t.due_date})")
    if p.district:
        w = get_forecast(p.district, p.state)
        for a in (w or {}).get("alerts", []):
            if a["type"] in ("rain", "heavy_rain", "heat", "wind"): add("rain" if "rain" in a["type"] else "weather", f"wx-{a['type']}-{a['date']}", "Weather alert", "వాతావరణ హెచ్చరిక", a["en"], a["te"])
    db.session.commit()
    if fresh:
        notify_user_email(user, fresh, background=background)

@bp.get("/notifications")
@login_required
def notifs():
    try: generate_notifications(current_user)
    except Exception: db.session.rollback()
    rows = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.id.desc()).limit(80).all()
    return jsonify([dict(id=n.id, kind=n.kind, title_en=n.title_en, title_te=n.title_te, body_en=n.body_en, body_te=n.body_te, read=n.is_read, date=n.created_at.isoformat()) for n in rows])

@bp.post("/notifications/read")
@login_required
def mark_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True}); db.session.commit(); return jsonify(ok=True)

# ---------- chat ----------
@bp.post("/chat")
@login_required
def chat():
    msg = (request.form.get("message") or (request.get_json(silent=True) or {}).get("message") or "").strip()[:1500]
    if not msg: return err("empty", "Type or speak your question.", "మీ ప్రశ్న టైప్ చేయండి లేదా చెప్పండి.")
    rel = None
    if request.files.get("image"):
        try: rel, _ = save_image(request.files["image"], "chat")
        except ValueError: pass
    hist = ChatMessage.query.filter_by(user_id=current_user.id).order_by(ChatMessage.id.desc()).limit(8).all()[::-1]
    crops = CropRecord.query.filter_by(user_id=current_user.id, status="active").all()
    ans, lang, mode = C.reply(msg, current_user, current_user.profile, crops, hist)
    if rel: ans += "\n\n" + ("📷 ఫోటో అందింది. తెగులు గుర్తింపు కోసం 'తెగులు గుర్తింపు' పేజీ వాడండి." if lang == "te" else "📷 Photo received. For a disease check, please use the 'Disease Detection' page.")
    db.session.add_all([ChatMessage(user_id=current_user.id, role="user", content=msg, lang=lang, image_path=rel), ChatMessage(user_id=current_user.id, role="assistant", content=ans, lang=lang)]); db.session.commit()
    return jsonify(answer=ans, lang=lang, mode=mode)

@bp.get("/chat/history")
@login_required
def chat_hist():
    rows = ChatMessage.query.filter_by(user_id=current_user.id).order_by(ChatMessage.id.desc()).limit(40).all()[::-1]
    return jsonify([dict(role=r.role, content=r.content, lang=r.lang) for r in rows])

# ---------- reports ----------
def report_data(kind):
    uid = current_user.id
    if kind == "disease":
        return [dict(date=r.created_at.date().isoformat(), crop=r.predicted_crop or "-", result=(r.predicted_disease or "unknown"), confidence=r.confidence, status=r.status) for r in DiseaseRecord.query.filter_by(user_id=uid).order_by(DiseaseRecord.id.desc()).limit(100)]
    if kind == "soil":
        return [dict(date=r.created_at.date().isoformat(), source=r.source, ph=r.ph, N=r.nitrogen, P=r.phosphorus, K=r.potassium) for r in SoilReport.query.filter_by(user_id=uid).order_by(SoilReport.id.desc()).limit(100)]
    if kind == "recommendations":
        return [dict(date=r.created_at.date().isoformat(), season=r.season, water=r.water, location=r.location, top=", ".join(x["crop_en"] for x in (r.results or {}).get("results", [])[:3])) for r in CropRecommendation.query.filter_by(user_id=uid).order_by(CropRecommendation.id.desc()).limit(100)]
    if kind == "crops":
        return [dict(crop=K.CROPS[c.crop_key]["en"], variety=c.variety or "-", planted=c.planting_date.isoformat(), duration=c.duration_days, status=c.status) for c in CropRecord.query.filter_by(user_id=uid).order_by(CropRecord.id.desc())]
    if kind == "fertilizer":
        return [dict(crop=K.CROPS[s.crop.crop_key]["en"], due=s.due_date.isoformat(), products=", ".join(s.products or []), done=s.done) for s in FertilizerSchedule.query.join(CropRecord).filter(CropRecord.user_id == uid).order_by(FertilizerSchedule.due_date)]
    if kind == "irrigation":
        return [dict(date=r.irrigated_on.isoformat(), method=r.method or "-", minutes=r.duration_min, note=r.note or "") for r in IrrigationRecord.query.filter_by(user_id=uid).order_by(IrrigationRecord.irrigated_on.desc()).limit(200)]
    if kind == "weather":
        p = current_user.profile; return [dict(location=w.location, fetched=w.fetched_at.isoformat(), source=w.source) for w in WeatherRecord.query.filter_by(location=f"{p.district}, {p.state}").order_by(WeatherRecord.id.desc()).limit(50)]
    return None

@bp.get("/reports/<kind>")
@login_required
def report(kind):
    d = report_data(kind)
    return jsonify(d) if d is not None else err("not_found", "Unknown report.", "ఈ నివేదిక లేదు.", 404)

@bp.get("/reports/<kind>/pdf")
@login_required
def report_pdf(kind):
    rows = report_data(kind)
    if rows is None: return err("not_found", "Unknown report.", "ఈ నివేదిక లేదు.", 404)
    from reportlab.lib.pagesizes import A4; from reportlab.lib import colors; from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
    buf = io.BytesIO(); st = getSampleStyleSheet(); p = current_user.profile
    story = [Paragraph("AgriSmart AI - " + kind.title() + " report", st["Title"]), Paragraph(f"Farmer: {p.name or '-'} | {p.village or ''} {p.mandal or ''} {p.district or ''} {p.state or ''} | Generated {date.today()}", st["Normal"]), Spacer(1, 12)]
    if rows:
        keys = list(rows[0].keys()); t = Table([keys] + [[str(r[k]) if r[k] is not None else "-" for k in keys] for r in rows], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1b7f3b")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), .3, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)])); story.append(t)
    else: story.append(Paragraph("No records yet.", st["Normal"]))
    story += [Spacer(1, 12), Paragraph("English PDF. For a Telugu copy use 'Print / Save as PDF' on the Reports page (browser renders Telugu correctly). Disease results are AI suggestions, not confirmed diagnoses.", st["Italic"])]
    SimpleDocTemplate(buf, pagesize=A4).build(story); buf.seek(0)
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=f"agrismart_{kind}.pdf")
