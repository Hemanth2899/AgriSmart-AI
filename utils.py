import os, uuid, io
from datetime import date, datetime
from flask import jsonify, abort, current_app
from flask_login import current_user
from PIL import Image, ImageOps
from extensions import db

def err(code, en, te, status=400):
    return jsonify(error=code, message_en=en, message_te=te), status

def own(model, obj_id):
    """Fetch a row only if it belongs to the logged-in farmer (404 otherwise - never reveals other users' data)."""
    obj = db.session.get(model, obj_id)
    if obj is None or getattr(obj, "user_id", None) != current_user.id:
        abort(404)
    return obj

def parse_date(s):
    try: return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception: return None

def user_dir(sub):
    p = os.path.join(current_app.config["UPLOAD_DIR"], str(current_user.id), sub)
    os.makedirs(p, exist_ok=True); return p

def save_image(fs, sub):
    """Validate + re-encode (strips EXIF/GPS) + cap size. Returns (relative_path, PIL.Image)."""
    if fs is None or not fs.filename: raise ValueError("no_file")
    try:
        img = Image.open(fs.stream); img.verify(); fs.stream.seek(0)
        img = ImageOps.exif_transpose(Image.open(fs.stream)).convert("RGB")
    except Exception:
        raise ValueError("invalid_image")
    img.thumbnail((1600, 1600))
    name = uuid.uuid4().hex + ".jpg"
    img.save(os.path.join(user_dir(sub), name), "JPEG", quality=88)
    return f"{current_user.id}/{sub}/{name}", img

def abs_media(rel): return os.path.join(current_app.config["UPLOAD_DIR"], rel)
