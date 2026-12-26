"""Loads models/disease_model.keras if available; otherwise falls back to Gemini/Anthropic Vision API
using models/class_labels.json so Disease Detection works on Render's free tier without TensorFlow."""
import os
import json
import io
import base64
import re
import threading
import importlib
import numpy as np
import requests
from flask import current_app
from services.disease_kb import lookup

_lock = threading.Lock()
_state = {}


def _get_api_key(name):
    return (current_app.config.get(name) or os.environ.get(name) or "").strip()


def _load():
    with _lock:
        if _state:
            return _state
        d = current_app.config["MODEL_DIR"]
        lp = os.path.join(d, "class_labels.json")
        labels = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else []
        cfgp = os.path.join(d, "model_config.json")
        cfg = json.load(open(cfgp)) if os.path.exists(cfgp) else {}
        mp = os.path.join(d, "disease_model.keras")

        if os.path.exists(mp):
            try:
                keras = importlib.import_module("tensorflow.keras")
                _state.update(model=keras.models.load_model(mp), labels=labels, cfg=cfg, mode="local")
                return _state
            except Exception as e:
                print("Local TF model unavailable, checking Vision API:", e)

        if labels and (_get_api_key("GEMINI_API_KEY") or _get_api_key("ANTHROPIC_API_KEY")):
            _state.update(labels=labels, cfg=cfg, mode="vision_api")
            return _state

        _state["missing"] = True
        return _state


def status():
    s = _load()
    return dict(model_ready=not s.get("missing"), classes=s.get("labels", []))


def vegetation_ratio(img):
    import cv2
    hsv = cv2.cvtColor(np.array(img.resize((200, 200))), cv2.COLOR_RGB2HSV)
    green = ((hsv[..., 0] >= 25) & (hsv[..., 0] <= 95) & (hsv[..., 1] > 40) & (hsv[..., 2] > 40)).mean()
    brown = ((hsv[..., 0] >= 5) & (hsv[..., 0] < 25) & (hsv[..., 1] > 60) & (hsv[..., 2] > 40)).mean()
    return float(green + 0.5 * brown)


def _predict_vision_api(img, labels, crop_hint=None):
    buf = io.BytesIO()
    img.convert("RGB").resize((512, 512)).save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    prompt = (
        "You are an expert agricultural plant pathologist. Classify this plant leaf photo into EXACTLY ONE "
        f"label from this list: {json.dumps(labels)}.\n"
        + (f"Farmer crop hint: {crop_hint}.\n" if crop_hint else "")
        + 'Respond ONLY with valid JSON: {"label": "<exact label from list or unknown>", "confidence": 0.0-1.0, '
          '"alternatives": [{"label": "<exact label>", "confidence": 0.0-1.0}]}. '
          'If the image is not a clear plant leaf or does not match any class, set "label" to "unknown" and "confidence" to 0.0.'
    )

    text = ""
    gemini_key = _get_api_key("GEMINI_API_KEY")
    anthropic_key = _get_api_key("ANTHROPIC_API_KEY")

    if gemini_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
        payload = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]}]}
        r = requests.post(url, json=payload, timeout=30)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    elif anthropic_key:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": anthropic_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": "claude-3-5-haiku-latest", "max_tokens": 300, "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                {"type": "text", "text": prompt}
            ]}]},
            timeout=30,
        )
        r.raise_for_status()
        text = r.json()["content"][0]["text"]

    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return dict(status="unknown", reason="low_confidence", confidence=0.0, alternatives=[])
    data = json.loads(m.group(0))
    label = data.get("label", "unknown")
    conf = float(data.get("confidence", 0.0))

    if label not in labels or conf < 0.40:
        return dict(status="unknown", reason="low_confidence", confidence=round(conf, 3), alternatives=[])

    crop, disease = label.split("__", 1)
    alts = []
    for a in (data.get("alternatives") or [])[:3]:
        al = a.get("label", "")
        if al in labels and al != label and "__" in al:
            c2, d2 = al.split("__", 1)
            alts.append(dict(crop=c2, disease=d2, confidence=round(float(a.get("confidence", 0.0)), 3)))

    st = "likely" if conf >= 0.70 else "uncertain"
    warn = "crop_mismatch" if (crop_hint and crop_hint != crop) else None
    return dict(status=st, crop=crop, disease=disease, confidence=round(conf, 3), alternatives=alts, warning=warn)


def predict(img, crop_hint=None):
    s = _load()
    if s.get("missing"):
        return None
    veg = vegetation_ratio(img)
    if veg < 0.05:
        return dict(status="unknown", reason="not_plant")

    if s.get("mode") == "vision_api":
        try:
            return _predict_vision_api(img, s["labels"], crop_hint=crop_hint)
        except Exception as e:
            print("VISION API ERROR:", e)
            return dict(status="unknown", reason="low_confidence", confidence=0.0, alternatives=[])

    cfg = s["cfg"]
    size = cfg.get("img_size", 224)
    th = cfg.get("thresholds", {"likely": 0.70, "uncertain": 0.40, "min_margin": 0.15, "max_entropy_ratio": 0.6})
    x = np.array(img.convert("RGB").resize((size, size)), dtype="float32")[None]
    p = s["model"].predict(x, verbose=0)[0]
    labels = s["labels"]
    order = np.argsort(p)[::-1]
    top, second = float(p[order[0]]), float(p[order[1]])
    ent = float(-(p * np.log(p + 1e-9)).sum() / np.log(len(p)))
    crop, disease = labels[order[0]].split("__", 1)
    alts = [dict(crop=labels[i].split("__")[0], disease=labels[i].split("__", 1)[1], confidence=round(float(p[i]), 3)) for i in order[1:4]]

    if top < th["uncertain"] or ent > th["max_entropy_ratio"] or ((top - second) < th["min_margin"] and top < th["likely"]):
        return dict(status="unknown", reason="low_confidence", confidence=round(top, 3), alternatives=alts)

    st = "likely" if top >= th["likely"] else "uncertain"
    warn = "crop_mismatch" if (crop_hint and crop_hint != crop) else None
    return dict(status=st, crop=crop, disease=disease, confidence=round(top, 3), alternatives=alts, warning=warn)


def build_response(r, crop_hint=None):
    if r["status"] == "unknown":
        en = "This photo is not clear or not a supported crop/disease, so I will not guess a diagnosis. Take a close, well-lit photo of one affected leaf and try again, or show the plant to your agriculture officer."
        te = "ఈ ఫోటో స్పష్టంగా లేదు లేదా మద్దతు ఉన్న పంట/తెగులు కాదు, అందుకే ఊహించి చెప్పను. ప్రభావిత ఆకును దగ్గరగా, మంచి వెలుతురులో ఫోటో తీసి మళ్లీ ప్రయత్నించండి, లేదా వ్యవసాయ అధికారికి చూపించండి."
        return dict(status="unknown", message_en=en, message_te=te, confidence=r.get("confidence"), alternatives=r.get("alternatives", []))

    kb = lookup(r["crop"], r["disease"])
    sure = r["status"] == "likely"
    return dict(
        status=r["status"],
        crop=r["crop"],
        disease=r["disease"],
        disease_en=kb["en"],
        disease_te=kb["te"],
        confidence=r["confidence"],
        severity=None,
        severity_note_en="Severity grading is not available (no validated severity dataset).",
        severity_note_te="తీవ్రత అంచనా అందుబాటులో లేదు (ధృవీకరించిన డేటా లేదు).",
        symptoms_en=kb["sym_en"],
        symptoms_te=kb["sym_te"],
        treatment_en=kb["tr_en"],
        treatment_te=kb["tr_te"],
        prevention_en=kb["pv_en"],
        prevention_te=kb["pv_te"],
        certainty_en="Likely match - still confirm with an expert." if sure else "Uncertain - this is only a possibility, not a diagnosis. Please get expert confirmation.",
        certainty_te="సరిపోయే అవకాశం ఎక్కువ - అయినా నిపుణుడితో నిర్ధారించుకోండి." if sure else "అనిశ్చితం - ఇది ఒక అవకాశం మాత్రమే, నిర్ధారణ కాదు. నిపుణుల నిర్ధారణ తీసుకోండి.",
        expert_advised=(not sure) or (r["disease"] != "healthy" and r["confidence"] < 0.85),
        alternatives=r.get("alternatives", []),
        warning=r.get("warning"),
    )