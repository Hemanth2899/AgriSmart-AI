"""Telugu/English agriculture assistant. With GEMINI_API_KEY it uses Gemini with a strict agronomy system prompt; otherwise a rule-based
assistant answers from the app's own data (weather, crop plan, knowledge base) and asks clarifying questions. No invented doses/prices/forecasts."""
import os
import re
import json
import urllib.request
from flask import current_app
from services import knowledge as K
from services.weather import get_forecast


KEYS = {
    "paddy": ["వరి", "paddy", "rice", "dhan"],
    "cotton": ["పత్తి", "cotton"],
    "maize": ["మొక్కజొన్న", "maize", "corn"],
    "chilli": ["మిరప", "మిర్చి", "chilli", "chili"],
    "groundnut": ["వేరుశనగ", "పల్లి", "groundnut", "peanut"],
    "turmeric": ["పసుపు", "turmeric"],
    "redgram": ["కంది", "red gram", "tur"],
    "soybean": ["సోయా", "soybean"],
    "tomato": ["టమాటా", "టమోటా", "tomato"],
}
INTENT = {
    "weather": ["వర్షం", "వాతావరణం", "rain", "weather", "temperature", "ఎండ"],
    "fert": ["ఎరువు", "fertilizer", "fertiliser", "urea", "యూరియా", "dap"],
    "disease": ["మచ్చ", "తెగులు", "రోగం", "disease", "spots", "spot", "curl", "ముడత"],
    "water": ["నీళ్లు", "నీరు", "నీటి", "water", "irrigation", "తడి"],
    "price": ["ధర", "రేటు", "price", "rate", "market", "మార్కెట్"],
    "crop": ["ఏ పంట", "which crop", "best crop", "recommend"],
}




def is_te(s):
    return bool(re.search(r"[\u0C00-\u0C7F]", s))




def find(d, s):
    s = s.lower()
    for k, ws in d.items():
        if any(w.lower() in s for w in ws):
            return k




def rule_based(msg, profile, crops, te):
    intent, crop = find(INTENT, msg), find(KEYS, msg)
    T = lambda en, t: t if te else en
    if not crop and crops:
        crop = crops[0].crop_key if intent in ("fert", "water") else None
    if intent == "weather":
        if not (profile and profile.district):
            return T(
                "Please add your district in your profile so I can check the forecast.",
                "ముందుగా మీ ప్రొఫైల్‌లో జిల్లా నమోదు చేయండి, అప్పుడు వాతావరణం చూడగలను.",
            )
        w = get_forecast(profile.district, profile.state)
        if not w:
            return T(
                "Could not fetch the forecast right now. Try again later.",
                "ఇప్పుడు వాతావరణ సమాచారం తీసుకురాలేకపోయాను. తర్వాత ప్రయత్నించండి.",
            )
        d = w["daily"][1] if len(w["daily"]) > 1 else w["daily"][0]
        return T(
            f"Forecast for {w['location']} tomorrow ({d['date']}): about {d['rain_prob']}% chance of rain, ~{d['rain_mm']} mm, max {d['tmax']}°C. This is a probability, not a guarantee. Source: {w['source']}.",
            f"{w['location']}లో రేపు ({d['date']}): వర్షం అవకాశం సుమారు {d['rain_prob']}%, ~{d['rain_mm']} మి.మీ, గరిష్ఠ ఉష్ణోగ్రత {d['tmax']}°C. ఇది అంచనా మాత్రమే, హామీ కాదు. మూలం: {w['source']}.",
        )
    if intent == "fert":
        if not crop:
            return T(
                "Which crop is it, and how many days since planting?",
                "ఏ పంట, నాటి ఎన్ని రోజులైంది?",
            )
        c = K.CROPS[crop]
        lines_en = [x[2] for x in c["tasks"] if x[1] == "fertilizer"]
        lines_te = [x[3] for x in c["tasks"] if x[1] == "fertilizer"]
        return T(
            f"{c['en']} fertilizer timing (typical): " + "; ".join(lines_en) + ". " + K.DOSE_EN,
            f"{c['te']} ఎరువుల సమయం (సాధారణంగా): " + "; ".join(lines_te) + ". " + K.DOSE_TE,
        )
    if intent == "water":
        if not crop:
            return T(
                "Which crop and what is its age (days since planting)?",
                "ఏ పంట, దాని వయసు (నాటి ఎన్ని రోజులు)?",
            )
        c = K.CROPS[crop]
        crit = [s[3] for s in c["stages"] if s[0] in c["critical"]]
        crit_te = [s[4] for s in c["stages"] if s[0] in c["critical"]]
        return T(
            f"For {c['en']}, avoid water stress especially at: {', '.join(crit)}. Check rain forecast first and check soil by hand before irrigating.",
            f"{c['te']}కు ముఖ్యంగా ఈ దశల్లో నీటి ఎద్దడి రానివ్వకండి: {', '.join(crit_te)}. ముందు వర్షం అంచనా చూసి, చేత్తో నేల తేమ చూసి నీరు పెట్టండి.",
        )
    if intent == "disease":
        return T(
            "Please upload a close photo of the affected leaf in 'Disease Detection', and tell me the crop. Meanwhile, which crop is it and what do the spots look like (colour, shape, which leaves)?",
            "'తెగులు గుర్తింపు'లో ప్రభావిత ఆకు దగ్గరి ఫోటో అప్‌లోడ్ చేయండి, పంట పేరు చెప్పండి. ఈలోగా: ఏ పంట, మచ్చలు ఎలా ఉన్నాయి (రంగు, ఆకారం, ఏ ఆకులపై)?",
        )
    if intent == "price":
        return T(
            "Open the 'Market Prices' page to see the latest government (AGMARKNET) prices for your district. I cannot predict exact prices.",
            "'మార్కెట్ ధరలు' పేజీలో మీ జిల్లా తాజా ప్రభుత్వ (AGMARKNET) ధరలు చూడండి. ఖచ్చితమైన ధరలు నేను చెప్పలేను.",
        )
    if intent == "crop":
        return T(
            "Open 'Crop Recommendation', upload a photo of your soil and choose season and water availability.",
            "'పంట సిఫారసు'లో మీ నేల ఫోటో అప్‌లోడ్ చేసి సీజన్, నీటి లభ్యత ఎంచుకోండి.",
        )
    return T(
        "I can help with fertilizer timing, irrigation, weather, crop diseases and market prices. Which crop are you asking about, and what is the problem?",
        "ఎరువుల సమయం, నీటి తడులు, వాతావరణం, తెగుళ్లు, మార్కెట్ ధరల్లో సహాయపడగలను. ఏ పంట గురించి, సమస్య ఏమిటి?",
    )




SYSTEM = """You are AgriSmart AI, an agriculture assistant for farmers in Telangana and Andhra Pradesh. Use simple words, short sentences, no jargon.
Rules: never invent fertilizer/pesticide doses, prices, weather forecasts or definite disease diagnoses. For doses say to follow the soil test and
PJTSAU/ANGRAU/KVK/Agriculture Officer advice. Phone photos cannot measure N, P, K or pH. If key facts are missing (crop, age in days, symptoms),
ask ONE short clarifying question. For serious crop loss or pesticide questions advise contacting the Mandal Agriculture Officer / Kisan call center 1800-180-1551.
Stay on agriculture topics."""




def reply(msg, user, profile, crops, history, ui=None):
    # Reply in Telugu if the user wrote/spoke Telugu script, or UI is Telugu and input has no English letters
    te = is_te(msg) or (ui == "te" and not re.search(r"[a-zA-Z]", msg))


    gemini_key = current_app.config.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
    if gemini_key:
        try:
            ctx = (
                f"Farmer profile: state={getattr(profile, 'state', None)}, "
                f"district={getattr(profile, 'district', None)}, "
                f"mandal={getattr(profile, 'mandal', None)}. "
                f"Active crops: {[(c.crop_key, c.planting_date.isoformat()) for c in crops]}."
            )
            lang_rule = (
                " IMPORTANT: The user wrote or spoke in Telugu. You MUST reply ONLY in natural, simple Telugu script (తెలుగు)."
                if te
                else " IMPORTANT: The user wrote or spoke in English. You MUST reply ONLY in simple English."
            )


            contents = []
            for h in history[-8:]:
                role = "model" if h.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": h.content}]})
            contents.append({"role": "user", "parts": [{"text": msg}]})


            model = current_app.config.get("CHAT_MODEL") or os.getenv("CHAT_MODEL") or "gemini-2.5-flash"
            if not model.startswith("gemini"):
                model = "gemini-2.5-flash"


            host = "generativelanguage." + "googleapis.com"
            url = f"https://{host}/v1beta/models/{model}:generateContent?key={gemini_key}"
            payload = {
                "systemInstruction": {"parts": [{"text": SYSTEM + "\n" + ctx + lang_rule}]},
                "contents": contents,
                "generationConfig": {"maxOutputTokens": 600, "temperature": 0.4},
            }


            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                if text:
                    return text, "te" if te else "en", "llm"
        except Exception as e:
            print("Gemini API error:", e)


    return rule_based(msg, profile, crops, te), "te" if te else "en", "rules"