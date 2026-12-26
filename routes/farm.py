from datetime import date, timedelta
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from extensions import db
from models import *
from utils import err, own, parse_date
from services import knowledge as K
from services.weather import get_forecast

bp = Blueprint("farm", __name__, url_prefix="/api")
STATES = {"Telangana": ["Adilabad","Bhadradri Kothagudem","Hanumakonda","Hyderabad","Jagtial","Jangaon","Jayashankar Bhupalpally","Jogulamba Gadwal","Kamareddy","Karimnagar","Khammam","Kumuram Bheem Asifabad","Mahabubabad","Mahabubnagar","Mancherial","Medak","Medchal-Malkajgiri","Mulugu","Nagarkurnool","Nalgonda","Narayanpet","Nirmal","Nizamabad","Peddapalli","Rajanna Sircilla","Ranga Reddy","Sangareddy","Siddipet","Suryapet","Vikarabad","Wanaparthy","Warangal","Yadadri Bhuvanagiri"],
 "Andhra Pradesh": ["Alluri Sitharama Raju","Anakapalli","Anantapur","Annamayya","Bapatla","Chittoor","East Godavari","Eluru","Guntur","Kakinada","Konaseema","Krishna","Kurnool","Nandyal","NTR","Palnadu","Parvathipuram Manyam","Prakasam","Sri Balaji (Tirupati)","Sri Sathya Sai","Srikakulam","Visakhapatnam","Vizianagaram","West Godavari","YSR Kadapa","Nellore"]}

@bp.get("/meta")
def meta():
    return jsonify(states=STATES, crops={k: dict(en=v["en"], te=v["te"], duration=v["duration"]) for k, v in K.CROPS.items()})

# ---------- profile ----------
@bp.get("/profile")
@login_required
def get_profile(): return jsonify(current_user.profile.to_dict())

@bp.put("/profile")
@login_required
def put_profile():
    d = request.get_json(silent=True) or {}; p = current_user.profile
    if not (d.get("name") or "").strip(): return err("name_required", "Please enter your name.", "మీ పేరు ఇవ్వండి.")
    if d.get("state") not in STATES or d.get("district") not in STATES[d["state"]]: return err("bad_location", "Choose a valid state and district.", "సరైన రాష్ట్రం, జిల్లా ఎంచుకోండి.")
    for k in ["name", "mandal", "village", "area_unit", "water_availability", "soil_type", "contact_email", "contact_phone"]:
        if k in d: setattr(p, k, (str(d[k]).strip()[:190] or None) if d[k] is not None else None)
    p.state, p.district = d["state"], d["district"]
    if d.get("language") in ("te", "en"): p.language = d["language"]
    try: p.farm_area = float(d["farm_area"]) if d.get("farm_area") not in (None, "") else None
    except ValueError: return err("bad_area", "Farm area must be a number.", "పొలం విస్తీర్ణం సంఖ్య అయి ఉండాలి.")
    try: p.experience_years = int(d["experience_years"]) if d.get("experience_years") not in (None, "") else None
    except ValueError: p.experience_years = None
    if isinstance(d.get("notif_prefs"), dict): p.notif_prefs = {k: bool(v) for k, v in d["notif_prefs"].items()}
    db.session.commit(); return jsonify(p.to_dict())

@bp.put("/profile/language")
@login_required
def put_lang():
    l = (request.get_json(silent=True) or {}).get("language")
    if l not in ("te", "en"): return err("bad_lang", "Unsupported language.", "ఈ భాష మద్దతు లేదు.")
    current_user.profile.language = l; db.session.commit(); return jsonify(language=l)

# ---------- fields ----------
@bp.get("/fields")
@login_required
def fields(): return jsonify([f.to_dict() for f in FarmField.query.filter_by(user_id=current_user.id).order_by(FarmField.id)])

def _field_apply(f, d):
    f.name = (d.get("name") or "").strip()[:80]
    try: f.area = float(d.get("area"))
    except (TypeError, ValueError): return False
    f.area_unit = d.get("area_unit") or "acre"; f.soil_type = d.get("soil_type") or None; f.irrigation_method = d.get("irrigation_method") or None; f.water_source = d.get("water_source") or None
    return bool(f.name) and f.area > 0

@bp.post("/fields")
@login_required
def add_field():
    f = FarmField(user_id=current_user.id)
    if not _field_apply(f, request.get_json(silent=True) or {}): return err("bad_field", "Enter field name and area.", "పొలం పేరు, విస్తీర్ణం ఇవ్వండి.")
    db.session.add(f); db.session.commit(); return jsonify(f.to_dict()), 201

@bp.put("/fields/<int:i>")
@login_required
def edit_field(i):
    f = own(FarmField, i)
    if not _field_apply(f, request.get_json(silent=True) or {}): return err("bad_field", "Enter field name and area.", "పొలం పేరు, విస్తీర్ణం ఇవ్వండి.")
    db.session.commit(); return jsonify(f.to_dict())

@bp.delete("/fields/<int:i>")
@login_required
def del_field(i):
    db.session.delete(own(FarmField, i)); db.session.commit(); return jsonify(ok=True)

# ---------- crops ----------
def crop_dict(c):
    meta = K.CROPS[c.crop_key]; f = db.session.get(FarmField, c.field_id) if c.field_id else None
    return dict(id=c.id, crop_key=c.crop_key, crop_en=meta["en"], crop_te=meta["te"], variety=c.variety, field_id=c.field_id, field_name=f.name if f else None, planting_date=c.planting_date.isoformat(),
                duration_days=c.duration_days, status=c.status, **K.progress(c.crop_key, c.planting_date, c.duration_days))

@bp.get("/crops")
@login_required
def crops():
    q = CropRecord.query.filter_by(user_id=current_user.id)
    if request.args.get("status"): q = q.filter_by(status=request.args["status"])
    return jsonify([crop_dict(c) for c in q.order_by(CropRecord.planting_date.desc())])

@bp.post("/crops")
@login_required
def add_crop():
    d = request.get_json(silent=True) or {}; key = d.get("crop_key"); pd_ = parse_date(d.get("planting_date") or "")
    if key not in K.CROPS or not pd_: return err("bad_crop", "Choose a crop and planting date.", "పంట, నాటిన తేదీ ఎంచుకోండి.")
    if pd_ > date.today() + timedelta(days=60): return err("bad_date", "Planting date is too far in the future.", "నాటిన తేదీ చాలా ముందుకు ఉంది.")
    if d.get("field_id"): own(FarmField, int(d["field_id"]))
    try: dur = int(d.get("duration_days") or K.CROPS[key]["duration"])
    except ValueError: dur = K.CROPS[key]["duration"]
    if not 30 <= dur <= 400: return err("bad_duration", "Duration must be 30-400 days.", "వ్యవధి 30-400 రోజుల మధ్య ఉండాలి.")
    c = CropRecord(user_id=current_user.id, field_id=d.get("field_id") or None, crop_key=key, variety=(d.get("variety") or "")[:80] or None, planting_date=pd_, duration_days=dur)
    st, tk, fz = K.build_plan(key, pd_, dur)
    c.stages = [CropGrowthStage(**s) for s in st]; c.tasks = [CropTask(user_id=current_user.id, **t) for t in tk]; c.schedules = [FertilizerSchedule(**f) for f in fz]
    db.session.add(c); db.session.commit(); return jsonify(crop_dict(c)), 201

@bp.put("/crops/<int:i>/status")
@login_required
def crop_status(i):
    c = own(CropRecord, i); s = (request.get_json(silent=True) or {}).get("status")
    if s not in ("active", "harvested"): return err("bad_status", "Invalid status.", "చెల్లని స్థితి.")
    c.status = s; db.session.commit(); return jsonify(crop_dict(c))

@bp.delete("/crops/<int:i>")
@login_required
def del_crop(i):
    db.session.delete(own(CropRecord, i)); db.session.commit(); return jsonify(ok=True)

@bp.get("/crops/<int:i>/stages")
@login_required
def stages(i):
    c = own(CropRecord, i); p = K.progress(c.crop_key, c.planting_date, c.duration_days)
    return jsonify([dict(stage_key=s.stage_key, name_en=s.name_en, name_te=s.name_te, start_day=s.start_day, end_day=s.end_day, current=s.stage_key == p["stage"]["stage_key"],
                         start_date=(c.planting_date + timedelta(days=s.start_day)).isoformat(), end_date=(c.planting_date + timedelta(days=s.end_day)).isoformat()) for s in c.stages])

# ---------- tasks ----------
def task_dict(t):
    return dict(id=t.id, crop_record_id=t.crop_record_id, task_type=t.task_type, title_en=t.title_en, title_te=t.title_te, due_date=t.due_date.isoformat(), completed=t.completed, overdue=(not t.completed and t.due_date < date.today()),
                crop_en=K.CROPS[t.crop.crop_key]["en"], crop_te=K.CROPS[t.crop.crop_key]["te"])

@bp.get("/tasks")
@login_required
def tasks():
    q = CropTask.query.join(CropRecord).filter(CropTask.user_id == current_user.id, CropRecord.status == "active")
    if request.args.get("crop_id"): q = q.filter(CropTask.crop_record_id == int(request.args["crop_id"]))
    if request.args.get("upcoming"): q = q.filter(CropTask.completed == False, CropTask.due_date <= date.today() + timedelta(days=14))  # noqa: E712
    return jsonify([task_dict(t) for t in q.order_by(CropTask.due_date).limit(300)])

@bp.post("/tasks/<int:i>/toggle")
@login_required
def toggle(i):
    from models import utcnow
    t = own(CropTask, i); t.completed = not t.completed; t.completed_at = utcnow() if t.completed else None
    if t.task_type == "fertilizer":
        for s in t.crop.schedules:
            if s.due_date == t.due_date: s.done = t.completed
    db.session.commit(); return jsonify(task_dict(t))

# ---------- dashboard ----------
@bp.get("/dashboard")
@login_required
def dashboard():
    uid = current_user.id; p = current_user.profile
    fl = FarmField.query.filter_by(user_id=uid).all(); cr = CropRecord.query.filter_by(user_id=uid, status="active").all()
    health = {"attention": 0, "no_issues_reported": 0}
    for c in cr:
        last = DiseaseRecord.query.filter_by(user_id=uid, crop_record_id=c.id).order_by(DiseaseRecord.id.desc()).first()
        health["attention" if last and last.status in ("likely", "uncertain") and last.predicted_disease != "healthy" else "no_issues_reported"] += 1
    area = sum((f.area if f.area_unit == "acre" else f.area * 2.471 if f.area_unit == "hectare" else f.area / 4046.86 if f.area_unit == "sqm" else f.area) for f in fl)
    dis = DiseaseRecord.query.filter_by(user_id=uid).order_by(DiseaseRecord.id.desc()).limit(3).all()
    soil = SoilImage.query.filter_by(user_id=uid).order_by(SoilImage.id.desc()).limit(3).all()
    return jsonify(profile=p.to_dict(), fields_count=len(fl), area_acres=round(area, 2), active_crops=[crop_dict(c) for c in cr], health=health,
                   unread=Notification.query.filter_by(user_id=uid, is_read=False).count(),
                   disease_history=[dict(id=d.id, crop=d.predicted_crop, disease=d.predicted_disease, status=d.status, confidence=d.confidence, date=d.created_at.date().isoformat()) for d in dis],
                   soil_history=[dict(id=s.id, guess=(s.analysis or {}).get("soil_guess"), date=s.created_at.date().isoformat()) for s in soil])

# ---------- fertilizer ----------
@bp.get("/fertilizer/products")
@login_required
def products():
    return jsonify([dict(name=x.name, name_te=x.name_te, composition=x.composition, purpose_en=x.purpose_en, purpose_te=x.purpose_te, safety_en=x.safety_en, safety_te=x.safety_te) for x in FertilizerProduct.query.all()])

@bp.get("/fertilizer/plan/<int:cid>")
@login_required
def plan(cid):
    c = own(CropRecord, cid); prods = {x.name: x for x in FertilizerProduct.query.all()}
    rows = []
    for s in sorted(c.schedules, key=lambda s: s.due_date):
        rows.append(dict(id=s.id, due_date=s.due_date.isoformat(), stage_key=s.stage_key, done=s.done, days_to_go=(s.due_date - date.today()).days, note_en=s.note_en, note_te=s.note_te,
                         products=[dict(name=n, name_te=prods[n].name_te if n in prods else n, composition=prods[n].composition if n in prods else "", safety_en=prods[n].safety_en if n in prods else "", safety_te=prods[n].safety_te if n in prods else "") for n in (s.products or [])]))
    return jsonify(crop=crop_dict(c), schedule=rows, source_note="Timing/nutrient focus are general. Doses must come from soil test + PJTSAU/ANGRAU/ICAR recommendation.")

# ---------- irrigation ----------
@bp.get("/irrigation/advice/<int:cid>")
@login_required
def irr_advice(cid):
    c = own(CropRecord, cid); f = db.session.get(FarmField, c.field_id) if c.field_id else None; p = current_user.profile
    fc = get_forecast(p.district, p.state) if p.district else None
    sm = request.args.get("soil_moisture", type=float)
    a = K.irrigation_advice(c.crop_key, c.planting_date, c.duration_days, (f.soil_type if f and f.soil_type else p.soil_type), f.irrigation_method if f else None, fc, sm)
    a["forecast_available"] = bool(fc); a["source"] = fc["source"] if fc else None
    return jsonify(a)

@bp.get("/irrigation/records")
@login_required
def irr_records():
    rows = IrrigationRecord.query.filter_by(user_id=current_user.id).order_by(IrrigationRecord.irrigated_on.desc()).limit(100).all()
    return jsonify([dict(id=r.id, date=r.irrigated_on.isoformat(), method=r.method, duration_min=r.duration_min, note=r.note, crop_id=r.crop_record_id) for r in rows])

@bp.post("/irrigation/records")
@login_required
def irr_add():
    d = request.get_json(silent=True) or {}; dt = parse_date(d.get("date") or "")
    if not dt: return err("bad_date", "Choose a date.", "తేదీ ఎంచుకోండి.")
    if d.get("crop_record_id"): own(CropRecord, int(d["crop_record_id"]))
    r = IrrigationRecord(user_id=current_user.id, crop_record_id=d.get("crop_record_id") or None, irrigated_on=dt, method=d.get("method"), duration_min=int(d["duration_min"]) if d.get("duration_min") else None, note=(d.get("note") or "")[:255])
    db.session.add(r); db.session.commit(); return jsonify(ok=True), 201


@bp.post("/irrigation/plan")
@login_required
def irr_plan():
    """Irrigation plan from crop + days since planting (or planting date). Works without a saved crop."""
    d = request.get_json(silent=True) or {}
    key = d.get("crop_key")
    if key not in K.CROPS:
        return err("bad_crop", "Choose a crop.", "పంటను ఎంచుకోండి.")
    try:
        dur = int(d.get("duration_days") or K.CROPS[key]["duration"])
    except (TypeError, ValueError):
        dur = K.CROPS[key]["duration"]
    if not 30 <= dur <= 400:
        return err("bad_duration", "Duration must be 30-400 days.", "వ్యవధి 30-400 రోజుల మధ్య ఉండాలి.")
    days = None
    if d.get("planting_date"):
        pdte = parse_date(d["planting_date"])
        if not pdte:
            return err("bad_date", "Choose a valid planting date.", "సరైన నాటిన తేదీ ఎంచుకోండి.")
        days = (date.today() - pdte).days
    elif d.get("days") not in (None, ""):
        try:
            days = int(d["days"])
        except (TypeError, ValueError):
            return err("bad_days", "Days must be a whole number.", "రోజులు పూర్తి సంఖ్య అయి ఉండాలి.")
    if days is None or days < 0 or days > dur + 60:
        return err("bad_days", f"Enter days since planting (0 to {dur + 60}) or choose the planting date.", f"నాటి ఎన్ని రోజులైందో (0 నుండి {dur + 60}) ఇవ్వండి లేదా నాటిన తేదీ ఎంచుకోండి.")
    try:
        sm = float(d["soil_moisture"]) if d.get("soil_moisture") not in (None, "") else None
    except (TypeError, ValueError):
        sm = None
    p = current_user.profile
    fc = get_forecast(p.district, p.state) if p.district else None
    plan = K.irrigation_plan(key, days, dur, d.get("soil_type") or p.soil_type, d.get("method") or None, fc, sm)
    plan["forecast_available"] = bool(fc)
    plan["source"] = fc["source"] if fc else None
    return jsonify(plan)
    

@bp.put("/profile/soil")
@login_required
def put_soil():
    """Farmer-confirmed soil type (saved to profile, optionally to one field)."""
    d = request.get_json(silent=True) or {}
    s = d.get("soil_type") or None
    if s not in (None, "black", "red", "sandy", "loamy", "clay"):
        return err("bad_soil", "Choose a valid soil type.", "సరైన నేల రకం ఎంచుకోండి.")
    current_user.profile.soil_type = s
    if d.get("field_id"):
        own(FarmField, int(d["field_id"])).soil_type = s
    db.session.commit()
    return jsonify(soil_type=s)

    

@bp.put("/profile/village")
@login_required
def put_village():
    v = ((request.get_json(silent=True) or {}).get("village") or "").strip()[:80]
    if not v:
        return err("bad_village", "Choose a village.", "గ్రామాన్ని ఎంచుకోండి.")
    current_user.profile.village = v
    db.session.commit()
    return jsonify(village=v)