"""Soil photo -> broad VISUAL observation only (colour/brightness/texture). Never outputs N, P, K or pH.
Lab report OCR -> extracts only values literally present in the text."""
import re
import numpy as np

def analyze_soil_image(img):
    import cv2
    a = np.array(img.resize((256, 256))); h, w = a.shape[:2]; a = a[h // 6:-h // 6, w // 6:-w // 6]
    hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV); gray = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    H, S, V = float(hsv[..., 0].mean()), float(hsv[..., 1].mean()), float(hsv[..., 2].mean())
    lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    warn = []
    if V < 45: warn.append("too_dark")
    if V > 215: warn.append("too_bright")
    if lap < 15: warn.append("blurry_or_smooth")
    if V < 95: cat = "black"
    elif H < 14 and S > 95: cat = "red"
    elif V > 165 and S < 70: cat = "sandy"
    else: cat = "loamy"
    tex = "coarse_looking" if lap > 250 else "fine_looking"
    return dict(kind="visual_observation", soil_guess=cat, texture_guess=tex, confidence="low", warnings=warn, mean_hsv=[round(H), round(S), round(V)],
                note_en="This is a colour/appearance guess from a photo (affected by light, moisture and camera). Please confirm the soil type yourself. It says NOTHING about nitrogen, phosphorus, potassium or pH - those need a soil test.",
                note_te="ఇది ఫోటోలోని రంగు/రూపం ఆధారంగా చేసిన ఊహ మాత్రమే (వెలుతురు, తేమ, కెమెరా ప్రభావం ఉంటుంది). నేల రకాన్ని మీరే నిర్ధారించుకోండి. నత్రజని, భాస్వరం, పొటాషియం, pH గురించి ఇది ఏమీ చెప్పదు - దానికి భూసార పరీక్ష చేయించాలి.")

PATS = {"ph": r"\bp\s?h\b[^0-9\n]{0,20}(\d{1,2}(?:\.\d+)?)", "nitrogen": r"(?:available\s+)?nitrogen[^0-9\n]{0,25}(\d+(?:\.\d+)?)", "phosphorus": r"phosph\w+[^0-9\n]{0,25}(\d+(?:\.\d+)?)",
        "potassium": r"potas\w+[^0-9\n]{0,25}(\d+(?:\.\d+)?)", "organic_carbon": r"organic\s+carbon[^0-9\n]{0,20}(\d+(?:\.\d+)?)"}

def ocr_file(path):
    import pytesseract
    from PIL import Image
    if path.lower().endswith(".pdf"):
        from pdf2image import convert_from_path
        pages = convert_from_path(path, dpi=200, first_page=1, last_page=3)
    else: pages = [Image.open(path)]
    return "\n".join(pytesseract.image_to_string(p) for p in pages)

def parse_report(text):
    out = {}
    for k, pat in PATS.items():
        m = re.search(pat, text, re.I)
        if m:
            v = float(m.group(1))
            if k == "ph" and not 3 <= v <= 11: continue
            out[k] = v
    return out

def explain_report(v):
    en, te = [], []
    ph = v.get("ph")
    if ph is not None:
        if ph < 6.0: en.append(f"pH {ph}: acidic soil - ask your officer about liming."); te.append(f"pH {ph}: ఆమ్ల నేల - సున్నం వేయడం గురించి అధికారిని అడగండి.")
        elif ph > 8.5: en.append(f"pH {ph}: alkaline/sodic tendency - gypsum and organic matter may help; consult your officer."); te.append(f"pH {ph}: క్షార నేల - జిప్సం, సేంద్రియ ఎరువు సహాయపడవచ్చు; అధికారిని సంప్రదించండి.")
        else: en.append(f"pH {ph}: in a generally workable range for most crops."); te.append(f"pH {ph}: చాలా పంటలకు సాధారణంగా అనుకూలమైన పరిధి.")
    for k, n_en, n_te in [("nitrogen", "Nitrogen", "నత్రజని"), ("phosphorus", "Phosphorus", "భాస్వరం"), ("potassium", "Potassium", "పొటాషియం")]:
        if k in v: en.append(f"{n_en}: {v[k]} (as printed in your report - read the Low/Medium/High rating on the report itself)."); te.append(f"{n_te}: {v[k]} (మీ నివేదికలో ఉన్నట్లు - నివేదికలోని తక్కువ/మధ్యస్థ/ఎక్కువ రేటింగ్ చూడండి).")
    en.append("General: add farmyard manure/compost, rotate with pulses, avoid burning residues. Re-test every 2-3 years."); te.append("సాధారణంగా: పశువుల ఎరువు/కంపోస్టు వేయండి, పప్పుధాన్యాలతో పంట మార్పిడి చేయండి, అవశేషాలు కాల్చవద్దు. 2-3 ఏళ్లకోసారి మళ్లీ పరీక్ష చేయించండి.")
    return en, te
