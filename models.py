"""All 19 tables. Every user-owned table has user_id (directly or via crop_record) -> ownership is enforced in routes."""
from datetime import datetime, timezone
from flask_login import UserMixin
from extensions import db

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class TS:
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

def uid_fk():
    return db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

class User(UserMixin, TS, db.Model):                       # 1
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(190), unique=True, index=True)
    phone = db.Column(db.String(15), unique=True, index=True)
    google_sub = db.Column(db.String(64), unique=True)
    is_verified = db.Column(db.Boolean, default=False, nullable=False)
    is_active_flag = db.Column(db.Boolean, default=True, nullable=False)
    last_login = db.Column(db.DateTime)
    profile = db.relationship("FarmerProfile", uselist=False, backref="user", cascade="all, delete-orphan")
    @property
    def is_active(self): return self.is_active_flag

class FarmerProfile(TS, db.Model):                         # 2
    __tablename__ = "farmer_profiles"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    name = db.Column(db.String(120)); state = db.Column(db.String(40)); district = db.Column(db.String(60))
    mandal = db.Column(db.String(80)); village = db.Column(db.String(80))
    language = db.Column(db.String(2), default="en", nullable=False)
    farm_area = db.Column(db.Float); area_unit = db.Column(db.String(10), default="acre")
    water_availability = db.Column(db.String(20)); soil_type = db.Column(db.String(30))
    experience_years = db.Column(db.Integer)
    notif_prefs = db.Column(db.JSON, default=dict)
    contact_phone = db.Column(db.String(15)); contact_email = db.Column(db.String(190))
    def to_dict(self):
        return {c: getattr(self, c) for c in ["name","state","district","mandal","village","language","farm_area","area_unit","water_availability","soil_type","experience_years","notif_prefs","contact_phone","contact_email"]} | {"complete": bool(self.name and self.state and self.district)}

class FarmField(TS, db.Model):                             # 3
    __tablename__ = "farm_fields"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    name = db.Column(db.String(80), nullable=False); area = db.Column(db.Float, nullable=False)
    area_unit = db.Column(db.String(10), default="acre"); soil_type = db.Column(db.String(30))
    irrigation_method = db.Column(db.String(30)); water_source = db.Column(db.String(30))
    def to_dict(self): return {c: getattr(self, c) for c in ["id","name","area","area_unit","soil_type","irrigation_method","water_source"]}

class SoilImage(TS, db.Model):                             # 4
    __tablename__ = "soil_images"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    field_id = db.Column(db.Integer, db.ForeignKey("farm_fields.id", ondelete="SET NULL"))
    image_path = db.Column(db.String(255), nullable=False)
    analysis = db.Column(db.JSON)

class SoilReport(TS, db.Model):                            # 5
    __tablename__ = "soil_reports"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    field_id = db.Column(db.Integer, db.ForeignKey("farm_fields.id", ondelete="SET NULL"))
    file_path = db.Column(db.String(255)); source = db.Column(db.String(20), default="lab")  # lab | sensor
    ph = db.Column(db.Float); nitrogen = db.Column(db.Float); phosphorus = db.Column(db.Float); potassium = db.Column(db.Float)
    organic_carbon = db.Column(db.Float); raw_text = db.Column(db.Text); extraction_note = db.Column(db.String(255))

class CropRecommendation(TS, db.Model):                    # 6
    __tablename__ = "crop_recommendations"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    soil_image_id = db.Column(db.Integer, db.ForeignKey("soil_images.id", ondelete="SET NULL"))
    season = db.Column(db.String(10)); water = db.Column(db.String(10)); location = db.Column(db.String(160))
    results = db.Column(db.JSON)

class CropRecord(TS, db.Model):                            # 7
    __tablename__ = "crop_records"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    field_id = db.Column(db.Integer, db.ForeignKey("farm_fields.id", ondelete="SET NULL"), index=True)
    crop_key = db.Column(db.String(30), nullable=False); variety = db.Column(db.String(80))
    planting_date = db.Column(db.Date, nullable=False); duration_days = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(12), default="active", index=True)  # active | harvested
    stages = db.relationship("CropGrowthStage", backref="crop", cascade="all, delete-orphan")
    tasks = db.relationship("CropTask", backref="crop", cascade="all, delete-orphan")
    schedules = db.relationship("FertilizerSchedule", backref="crop", cascade="all, delete-orphan")

class CropGrowthStage(db.Model):                           # 8
    __tablename__ = "crop_growth_stages"
    id = db.Column(db.Integer, primary_key=True)
    crop_record_id = db.Column(db.Integer, db.ForeignKey("crop_records.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_key = db.Column(db.String(40)); name_en = db.Column(db.String(80)); name_te = db.Column(db.String(120))
    start_day = db.Column(db.Integer); end_day = db.Column(db.Integer)

class CropTask(TS, db.Model):                              # 9
    __tablename__ = "crop_tasks"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    crop_record_id = db.Column(db.Integer, db.ForeignKey("crop_records.id", ondelete="CASCADE"), nullable=False, index=True)
    task_type = db.Column(db.String(20), index=True)  # fertilizer|irrigation|weed|inspection|harvest
    title_en = db.Column(db.String(255)); title_te = db.Column(db.String(400))
    due_date = db.Column(db.Date, index=True); completed = db.Column(db.Boolean, default=False); completed_at = db.Column(db.DateTime)

class DiseaseRecord(TS, db.Model):                         # 10
    __tablename__ = "disease_records"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    crop_record_id = db.Column(db.Integer, db.ForeignKey("crop_records.id", ondelete="SET NULL"))
    image_path = db.Column(db.String(255)); predicted_crop = db.Column(db.String(40)); predicted_disease = db.Column(db.String(60))
    confidence = db.Column(db.Float); status = db.Column(db.String(12))  # likely | uncertain | unknown
    result = db.Column(db.JSON)

class FertilizerProduct(db.Model):                         # 11
    __tablename__ = "fertilizer_products"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False); name_te = db.Column(db.String(120))
    composition = db.Column(db.String(160)); purpose_en = db.Column(db.String(255)); purpose_te = db.Column(db.String(400))
    safety_en = db.Column(db.String(400)); safety_te = db.Column(db.String(600)); source_note = db.Column(db.String(200))

class FertilizerSchedule(TS, db.Model):                    # 12
    __tablename__ = "fertilizer_schedules"
    id = db.Column(db.Integer, primary_key=True)
    crop_record_id = db.Column(db.Integer, db.ForeignKey("crop_records.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_key = db.Column(db.String(40)); due_date = db.Column(db.Date, index=True)
    products = db.Column(db.JSON); note_en = db.Column(db.String(400)); note_te = db.Column(db.String(600))
    done = db.Column(db.Boolean, default=False)

class IrrigationRecord(TS, db.Model):                      # 13
    __tablename__ = "irrigation_records"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    field_id = db.Column(db.Integer, db.ForeignKey("farm_fields.id", ondelete="SET NULL"))
    crop_record_id = db.Column(db.Integer, db.ForeignKey("crop_records.id", ondelete="SET NULL"))
    irrigated_on = db.Column(db.Date, nullable=False); method = db.Column(db.String(30))
    duration_min = db.Column(db.Integer); note = db.Column(db.String(255))   # farmer-entered log, not a measurement

class WeatherRecord(db.Model):                             # 14
    __tablename__ = "weather_records"
    id = db.Column(db.Integer, primary_key=True)
    location = db.Column(db.String(160), index=True); source = db.Column(db.String(60))
    fetched_at = db.Column(db.DateTime, default=utcnow, index=True); payload = db.Column(db.JSON)

class MarketPrice(db.Model):                               # 15
    __tablename__ = "market_prices"
    __table_args__ = (db.UniqueConstraint("commodity", "state", "market", "variety", "price_date", name="uq_price"),)
    id = db.Column(db.Integer, primary_key=True)
    commodity = db.Column(db.String(80), index=True); market = db.Column(db.String(100), index=True)
    variety = db.Column(db.String(80), default="", nullable=False); grade = db.Column(db.String(30), default="")
    district = db.Column(db.String(60), index=True); state = db.Column(db.String(40), default="", nullable=False)
    min_price = db.Column(db.Float); max_price = db.Column(db.Float); modal_price = db.Column(db.Float)
    price_date = db.Column(db.Date, index=True); source = db.Column(db.String(60), default="AGMARKNET (data.gov.in)")

class MarketPrediction(TS, db.Model):                      # 16
    __tablename__ = "market_predictions"
    id = db.Column(db.Integer, primary_key=True)
    commodity = db.Column(db.String(80), index=True); market = db.Column(db.String(100), index=True)
    variety = db.Column(db.String(80), default=""); state = db.Column(db.String(40), default="")
    for_date = db.Column(db.Date); pred_low = db.Column(db.Float); pred_mid = db.Column(db.Float); pred_high = db.Column(db.Float)
    direction = db.Column(db.String(10)); n_points = db.Column(db.Integer); model_note = db.Column(db.String(200))

class ChatMessage(TS, db.Model):                           # 17
    __tablename__ = "chat_history"
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    role = db.Column(db.String(10)); content = db.Column(db.Text); lang = db.Column(db.String(2)); image_path = db.Column(db.String(255))

class Notification(TS, db.Model):                          # 18
    __tablename__ = "notifications"
    __table_args__ = (db.UniqueConstraint("user_id", "dedupe_key", name="uq_notif"),)
    id = db.Column(db.Integer, primary_key=True); user_id = uid_fk()
    kind = db.Column(db.String(20), index=True); title_en = db.Column(db.String(200)); title_te = db.Column(db.String(300))
    body_en = db.Column(db.String(500)); body_te = db.Column(db.String(800))
    is_read = db.Column(db.Boolean, default=False, index=True); dedupe_key = db.Column(db.String(120))

class AuthToken(TS, db.Model):                             # 19
    __tablename__ = "authentication_tokens"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), index=True)
    channel = db.Column(db.String(8), nullable=False); target = db.Column(db.String(190), nullable=False, index=True)
    code_hash = db.Column(db.String(64), nullable=False); purpose = db.Column(db.String(20), default="login")
    expires_at = db.Column(db.DateTime, nullable=False); attempts = db.Column(db.Integer, default=0)
    consumed = db.Column(db.Boolean, default=False); dev_mode = db.Column(db.Boolean, default=False)
