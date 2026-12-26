"""Loads models/disease_model.keras (produced by ml/train.py). If the model file does not exist the API says so honestly
(HTTP 503) - it never fabricates a prediction. Unknown/OOD handling: vegetation pre-check + max-probability, margin, entropy."""
import os, json, threading
import numpy as np
from flask import current_app
from services.disease_kb import lookup

_lock = threading.Lock(); _state = {}

def _load():
    with _lock:
        if _state: return _state
        d = current_app.config["MODEL_DIR"]; mp = os.path.join(d, "disease_model.keras")
        if not os.path.exists(mp): _state["missing"] = True; return _state
        from tensorflow import keras
        _state["model"] = keras.models.load_model(mp)
        _state["labels"] = json.load(open(os.path.join(d, "class_labels.json"), encoding="utf-8"))
        cfgp = os.path.join(d, "model_config.json")
        _state["cfg"] = json.load(open(cfgp)) if os.path.exists(cfgp) else {}
        return _state

def status():
    s = _load(); return dict(model_ready=not s.get("missing"), classes=s.get("labels", []))

def vegetation_ratio(img):
    import cv2
    hsv = cv2.cvtColor(np.array(img.resize((200, 200))), cv2.COLOR_RGB2HSV)
    green = ((hsv[..., 0] >= 25) & (hsv[..., 0] <= 95) & (hsv[..., 1] > 40) & (hsv[..., 2] > 40)).mean()
    brown = ((hsv[..., 0] >= 5) & (hsv[..., 0] < 25) & (hsv[..., 1] > 60) & (hsv[..., 2] > 40)).mean()
    return float(green + 0.5 * brown)

def predict(img, crop_hint=None):
    s = _load()
    if s.get("missing"): return None
    cfg = s["cfg"]; size = cfg.get("img_size", 224); th = cfg.get("thresholds", {"likely": 0.70, "uncertain": 0.40, "min_margin": 0.15, "max_entropy_ratio": 0.6})
    veg = vegetation_ratio(img)
    if veg < 0.05: return dict(status="unknown", reason="not_plant")
    x = np.array(img.resize((size, size)), dtype="float32")[None]
    p = s["model"].predict(x, verbose=0)[0]; labels = s["labels"]
    order = np.argsort(p)[::-1]; top, second = float(p[order[0]]), float(p[order[1]])
    ent = float(-(p * np.log(p + 1e-9)).sum() / np.log(len(p)))
    crop, disease = labels[order[0]].split("__", 1)
    alts = [dict(crop=labels[i].split("__")[0], disease=labels[i].split("__", 1)[1], confidence=round(float(p[i]), 3)) for i in order[1:4]]
    if top < th["uncertain"] or ent > th["max_entropy_ratio"] or (top - second) < th["min_margin"] and top < th["likely"]:
        return dict(status="unknown", reason="low_confidence", confidence=round(top, 3), alternatives=alts)
    st = "likely" if top >= th["likely"] else "uncertain"
    warn = None
    if crop_hint and crop_hint != crop: warn = "crop_mismatch"
    return dict(status=st, crop=crop, disease=disease, confidence=round(top, 3), alternatives=alts, warning=warn)

def build_response(r, crop_hint=None):
    if r["status"] == "unknown":
        en = "This photo is not clear or not a supported crop/disease, so I will not guess a diagnosis. Take a close, well-lit photo of one affected leaf and try again, or show the plant to your agriculture officer."
        te = "ఈ ఫోటో స్పష్టంగా లేదు లేదా మద్దతు ఉన్న పంట/తెగులు కాదు, అందుకే ఊహించి చెప్పను. ప్రభావిత ఆకును దగ్గరగా, మంచి వెలుతురులో ఫోటో తీసి మళ్లీ ప్రయత్నించండి, లేదా వ్యవసాయ అధికారికి చూపించండి."
        return dict(status="unknown", message_en=en, message_te=te, confidence=r.get("confidence"), alternatives=r.get("alternatives", []))
    kb = lookup(r["crop"], r["disease"]); sure = r["status"] == "likely"
    return dict(status=r["status"], crop=r["crop"], disease=r["disease"], disease_en=kb["en"], disease_te=kb["te"], confidence=r["confidence"],
                severity=None, severity_note_en="Severity grading is not available (no validated severity dataset).", severity_note_te="తీవ్రత అంచనా అందుబాటులో లేదు (ధృవీకరించిన డేటా లేదు).",
                symptoms_en=kb["sym_en"], symptoms_te=kb["sym_te"], treatment_en=kb["tr_en"], treatment_te=kb["tr_te"], prevention_en=kb["pv_en"], prevention_te=kb["pv_te"],
                certainty_en="Likely match - still confirm with an expert." if sure else "Uncertain - this is only a possibility, not a diagnosis. Please get expert confirmation.",
                certainty_te="సరిపోయే అవకాశం ఎక్కువ - అయినా నిపుణుడితో నిర్ధారించుకోండి." if sure else "అనిశ్చితం - ఇది ఒక అవకాశం మాత్రమే, నిర్ధారణ కాదు. నిపుణుల నిర్ధారణ తీసుకోండి.",
                expert_advised=(not sure) or r["disease"] != "healthy" and r["confidence"] < 0.85, alternatives=r.get("alternatives", []), warning=r.get("warning"))
