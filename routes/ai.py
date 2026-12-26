from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from extensions import db
from models import *
from utils import err, own, save_image, abs_media, user_dir
from services import knowledge as K, disease_service as DS, vision
from services.weather import get_forecast

bp = Blueprint("ai", __name__, url_prefix="/api")

@bp.get("/disease/status")
@login_required
def dstatus(): return jsonify(DS.status())

@bp.post("/disease/predict")
@login_required
def disease_predict():
    try: rel, img = save_image(request.files.get("image"), "disease")
    except ValueError as e: return err(str(e), "Please upload a valid photo (JPG/PNG).", "సరైన ఫోటో (JPG/PNG) అప్‌లోడ్ చేయండి.")
    crop = (request.form.get("crop") or "").strip() or None
    if crop and crop not in ("paddy", "cotton", "chilli", "groundnut", "maize", "tomato", "turmeric"):
        return err("unsupported_crop", "This crop is not supported yet.", "ఈ పంటకు ఇంకా మద్దతు లేదు.", 422)
    try: raw = DS.predict(img, crop)
    except Exception: return err("server_error", "Something went wrong while analysing the photo.", "ఫోటో విశ్లేషణలో సమస్య వచ్చింది.", 500)
    if raw is None: return err("model_not_trained", "The disease model has not been trained/installed on this server yet (see README: ml/train.py).", "ఈ సర్వర్‌లో తెగులు గుర్తింపు మోడల్ ఇంకా సిద్ధం కాలేదు (README చూడండి).", 503)
    res = DS.build_response(raw, crop); res["image"] = "/media/" + rel
    crid = request.form.get("crop_record_id", type=int)
    if crid: own(CropRecord, crid)
    rec = DiseaseRecord(user_id=current_user.id, crop_record_id=crid, image_path=rel, predicted_crop=res.get("crop"), predicted_disease=res.get("disease"), confidence=res.get("confidence"), status=res["status"], result=res)
    db.session.add(rec)
    if res["status"] == "likely" and res.get("disease") != "healthy":
        db.session.add(Notification(user_id=current_user.id, kind="disease", dedupe_key=f"disease-{rec.id or ''}-{rel}", title_en="Possible disease detected", title_te="తెగులు ఉండే అవకాశం",
                                    body_en=f"{res['disease_en']} ({res['crop']}) - please confirm with an expert.", body_te=f"{res['disease_te']} - నిపుణులతో నిర్ధారించుకోండి."))
    db.session.commit(); res["record_id"] = rec.id
    return jsonify(res)

@bp.get("/disease/history")
@login_required
def dhist():
    rows = DiseaseRecord.query.filter_by(user_id=current_user.id).order_by(DiseaseRecord.id.desc()).limit(50).all()
    return jsonify([dict(id=r.id, date=r.created_at.date().isoformat(), image="/media/" + r.image_path, status=r.status, crop=r.predicted_crop, disease=r.predicted_disease, confidence=r.confidence, result=r.result) for r in rows])

# ---------- soil ----------
@bp.post("/soil/analyze-image")
@login_required
def soil_image():
    try: rel, img = save_image(request.files.get("image"), "soil")
    except ValueError as e: return err(str(e), "Please upload a valid photo.", "సరైన ఫోటో అప్‌లోడ్ చేయండి.")
    fid = request.form.get("field_id", type=int)
    if fid: own(FarmField, fid)
    a = vision.analyze_soil_image(img); s = SoilImage(user_id=current_user.id, field_id=fid, image_path=rel, analysis=a)
    db.session.add(s); db.session.commit(); return jsonify(id=s.id, image="/media/" + rel, analysis=a)

@bp.post("/soil/report")
@login_required
def soil_report():
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")): return err("bad_file", "Upload a PDF, PNG or JPG soil report.", "PDF, PNG లేదా JPG భూసార నివేదిక అప్‌లోడ్ చేయండి.")
    import os, uuid
    ext = os.path.splitext(f.filename)[1].lower(); rel = f"{current_user.id}/soilreports/{uuid.uuid4().hex}{ext}"
    os.makedirs(user_dir("soilreports"), exist_ok=True); path = abs_media(rel); f.save(path)
    try: text = vision.ocr_file(path)
    except Exception: return err("ocr_unavailable", "Could not read the report (OCR engine missing or unreadable file). Install Tesseract (see README) or enter values manually.", "నివేదిక చదవలేకపోయాం (OCR లేదు లేదా ఫైల్ అస్పష్టం). README ప్రకారం Tesseract ఇన్‌స్టాల్ చేయండి.", 422)
    vals = vision.parse_report(text); en, te = vision.explain_report(vals)
    src = request.form.get("source") if request.form.get("source") in ("lab", "sensor") else "lab"
    r = SoilReport(user_id=current_user.id, file_path=rel, source=src, raw_text=text[:20000], extraction_note="OCR - verify against the original report", **vals)
    db.session.add(r); db.session.commit()
    return jsonify(id=r.id, source=src, values=vals, found=sorted(vals), not_found=[k for k in vision.PATS if k not in vals], explain_en=en, explain_te=te,
                   note_en="Values come from OCR of your report - verify them against the paper. Anything not listed was not found and is shown as unknown.", note_te="విలువలు OCR ద్వారా తీసుకున్నవి - కాగితంతో సరిచూసుకోండి. జాబితాలో లేనివి తెలియనివి.")

@bp.post("/soil/manual")
@login_required
def soil_manual():
    d = request.get_json(silent=True) or {}; vals = {}
    for k in ["ph", "nitrogen", "phosphorus", "potassium", "organic_carbon"]:
        try:
            if d.get(k) not in (None, ""): vals[k] = float(d[k])
        except ValueError: return err("bad_value", f"{k} must be a number.", f"{k} సంఖ్య అయి ఉండాలి.")
    if "ph" in vals and not 3 <= vals["ph"] <= 11: return err("bad_ph", "pH must be between 3 and 11.", "pH 3 నుండి 11 మధ్య ఉండాలి.")
    if not vals: return err("empty", "Enter at least one value from your report.", "మీ నివేదికలోని కనీసం ఒక విలువ ఇవ్వండి.")
    r = SoilReport(user_id=current_user.id, source=d.get("source") if d.get("source") in ("lab", "sensor") else "lab", extraction_note="Entered by farmer", **vals)
    db.session.add(r); db.session.commit(); en, te = vision.explain_report(vals); return jsonify(id=r.id, values=vals, explain_en=en, explain_te=te)

@bp.get("/soil/history")
@login_required
def soil_hist():
    imgs = SoilImage.query.filter_by(user_id=current_user.id).order_by(SoilImage.id.desc()).limit(20).all()
    reps = SoilReport.query.filter_by(user_id=current_user.id).order_by(SoilReport.id.desc()).limit(20).all()
    return jsonify(images=[dict(id=i.id, date=i.created_at.date().isoformat(), image="/media/" + i.image_path, analysis=i.analysis, label="visual_observation") for i in imgs],
                   reports=[dict(id=r.id, date=r.created_at.date().isoformat(), source=r.source, ph=r.ph, nitrogen=r.nitrogen, phosphorus=r.phosphorus, potassium=r.potassium, organic_carbon=r.organic_carbon, note=r.extraction_note) for r in reps])

# ---------- crop recommendation ----------
@bp.post("/crops/recommend")
@login_required
def recommend():
    p = current_user.profile; season = request.form.get("season"); water = request.form.get("water")
    state = request.form.get("state") or p.state; district = request.form.get("district") or p.district
    if season not in ("kharif", "rabi", "summer") or water not in ("rainfed", "limited", "assured"): return err("bad_input", "Choose season and water availability.", "సీజన్, నీటి లభ్యత ఎంచుకోండి.")
    soil, soil_id, analysis = request.form.get("soil_type") or None, None, None
    if request.files.get("image"):
        try: rel, img = save_image(request.files["image"], "soil")
        except ValueError: return err("invalid_image", "Please upload a valid photo.", "సరైన ఫోటో అప్‌లోడ్ చేయండి.")
        analysis = vision.analyze_soil_image(img); s = SoilImage(user_id=current_user.id, image_path=rel, analysis=analysis); db.session.add(s); db.session.flush(); soil_id = s.id
        source = "farmer_selected" if soil else None
    if not soil and p.soil_type:
        soil, source = p.soil_type, "profile"
    if not soil and analysis:
        soil, source = analysis["soil_guess"], "photo_visual_guess"
    recs = K.recommend(season, water, soil, district, state); fc = get_forecast(district, state) if district else None
    out = dict(results=recs, soil_used=soil, soil_source=source or "unknown", visual_analysis=analysis,
               weather_note_en=(f"Next 5 days rain chance up to {max((d['rain_prob'] or 0) for d in fc['daily'])}% (forecast, not guaranteed)." if fc else None),
               weather_note_te=(f"రాబోయే 5 రోజుల్లో వర్షం అవకాశం గరిష్ఠంగా {max((d['rain_prob'] or 0) for d in fc['daily'])}% (అంచనా మాత్రమే)." if fc else None),
               uncertainty_en="These suggestions use season, water, region and a soil type that may be only a visual guess. They are NOT based on measured N, P, K or pH. Get a soil test (free at Rythu Bharosa Kendras / agriculture offices) before deciding.",
               uncertainty_te="ఈ సూచనలు సీజన్, నీటి లభ్యత, ప్రాంతం, మరియు కేవలం ఊహించిన నేల రకం ఆధారంగా ఉన్నాయి. కొలిచిన N, P, K, pH ఆధారంగా కావు. నిర్ణయించే ముందు భూసార పరీక్ష చేయించండి.",
               duration_note_en="Durations are typical and vary by variety.", duration_note_te="వ్యవధులు సాధారణమైనవి; రకాన్ని బట్టి మారతాయి.")
    db.session.add(CropRecommendation(user_id=current_user.id, soil_image_id=soil_id, season=season, water=water, location=f"{district}, {state}", results=out)); db.session.commit()
    return jsonify(out)

@bp.get("/crops/recommendations")
@login_required
def rec_hist():
    rows = CropRecommendation.query.filter_by(user_id=current_user.id).order_by(CropRecommendation.id.desc()).limit(20).all()
    return jsonify([dict(id=r.id, date=r.created_at.date().isoformat(), season=r.season, water=r.water, location=r.location, results=(r.results or {}).get("results", [])) for r in rows])
