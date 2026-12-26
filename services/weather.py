"""Open-Meteo (free, no key) with automatic wttr.in fallback if Render's shared IP is rate-limited.
Cached 30 min in weather_records. IMD official warnings: https://mausam.imd.gov.in"""
from datetime import timedelta
import requests
from extensions import db
from models import WeatherRecord, utcnow

WMO = {
    0: ("Clear sky", "నిర్మలమైన ఆకాశం"),
    1: ("Mostly clear", "చాలావరకు నిర్మలం"),
    2: ("Partly cloudy", "పాక్షికంగా మేఘావృతం"),
    3: ("Overcast", "మేఘావృతం"),
    45: ("Fog", "పొగమంచు"),
    51: ("Light drizzle", "తేలికపాటి జల్లులు"),
    61: ("Light rain", "తేలికపాటి వర్షం"),
    63: ("Moderate rain", "మోస్తరు వర్షం"),
    65: ("Heavy rain", "భారీ వర్షం"),
    80: ("Rain showers", "జల్లులు"),
    81: ("Heavy showers", "భారీ జల్లులు"),
    95: ("Thunderstorm", "ఉరుములతో వర్షం"),
    96: ("Thunderstorm with hail", "వడగళ్లతో ఉరుములు"),
}

ALIASES = {
    "YSR Kadapa": "Kadapa",
    "Sri Balaji (Tirupati)": "Tirupati",
    "NTR": "Vijayawada",
    "Sri Sathya Sai": "Puttaparthi",
    "Annamayya": "Rayachoti",
    "Konaseema": "Amalapuram",
    "Alluri Sitharama Raju": "Paderu",
    "Palnadu": "Narasaraopet",
    "Parvathipuram Manyam": "Parvathipuram",
    "Anakapalli": "Anakapalle",
    "Medchal-Malkajgiri": "Medchal",
    "Hanumakonda": "Hanamkonda",
    "Jayashankar Bhupalpally": "Bhupalpally",
    "Kumuram Bheem Asifabad": "Asifabad",
    "Rajanna Sircilla": "Sircilla",
    "Bhadradri Kothagudem": "Kothagudem",
    "Jogulamba Gadwal": "Gadwal",
    "Yadadri Bhuvanagiri": "Bhongir",
    "Ranga Reddy": "Shamshabad",
    "Mahabubnagar": "Mahbubnagar",
    "Nellore": "Nellore",
}


def wmo(code):
    for c in sorted(WMO, reverse=True):
        if code is not None and code >= c:
            return WMO[c]
    return ("Unknown", "తెలియదు")


def _geocode(district, state):
    d = (district or "").strip()
    s = (state or "").strip()
    names = [n for n in dict.fromkeys([ALIASES.get(d, d), d, s, "Hyderabad"]) if n]
    for name in names:
        try:
            r = requests.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": name, "count": 10, "country_code": "IN"},
                headers={"User-Agent": "AgriSmart-AI/1.0"},
                timeout=15,
            ).json()
            res = r.get("results") or []
            if not res:
                continue
            pick = next(
                (x for x in res if s and s.lower()[:5] in (x.get("admin1") or "").lower()),
                res[0],
            )
            return (pick["latitude"], pick["longitude"], pick["name"])
        except Exception:
            continue
    return (17.3850, 78.4867, d or s or "Hyderabad")


def alerts(cur, daily):
    out = []
    for d in daily:
        day = d["date"]
        rain_mm = d["rain_mm"] or 0
        rain_prob = d["rain_prob"] or 0
        tmax = d["tmax"] or 0
        wind = d["wind"] or 0

        if rain_mm >= 64.5:
            out.append(dict(
                type="heavy_rain",
                date=day,
                en=f"Very heavy rain possible on {day} (model estimate >=64.5 mm). Protect harvested produce; drain excess water.",
                te=f"{day} నాడు అతి భారీ వర్షం పడే అవకాశం (అంచనా >=64.5 మి.మీ). కోసిన పంటను కాపాడండి; నిలిచిన నీటిని తొలగించండి.",
            ))
        elif rain_prob >= 60 or rain_mm >= 15:
            out.append(dict(
                type="rain",
                date=day,
                en=f"Rain likely on {day} ({rain_prob}% chance). Postpone spraying/fertilizer and irrigation.",
                te=f"{day} నాడు వర్షం పడే అవకాశం ({rain_prob}%). మందులు, ఎరువులు, నీటి తడి వాయిదా వేయండి.",
            ))
        if tmax >= 40:
            deg = chr(176)
            out.append(dict(
                type="heat",
                date=day,
                en="High temperature (~{}{}C) on {}. Irrigate in morning/evening; avoid midday field work.".format(tmax, deg, day),
                te="{} నాడు అధిక ఉష్ణోగ్రత (~{}{}C). ఉదయం/సాయంత్రం నీరు పెట్టండి; మధ్యాహ్నం పని మానండి.".format(day, tmax, deg),
            ))
        if wind >= 40:
            out.append(dict(
                type="wind",
                date=day,
                en=f"Strong wind (~{wind} km/h) on {day}. Avoid spraying; support tall crops.",
                te=f"{day} నాడు బలమైన గాలులు (~{wind} కి.మీ/గం). పిచికారీ చేయవద్దు; ఎత్తైన పంటలకు ఆసరా ఇవ్వండి.",
            ))
    if daily:
        t = daily[0]
        if (t["rain_prob"] or 0) < 20 and (t["wind"] or 0) < 15:
            out.append(dict(
                type="good_spray",
                date=t["date"],
                en="Today looks suitable for spraying/fertilizer application (low rain chance, light wind).",
                te="ఈరోజు మందులు/ఎరువులు వేయడానికి అనుకూలం (వర్షం అవకాశం తక్కువ, గాలి తక్కువ).",
            ))
    return out


def _fetch_open_meteo(lat, lon):
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "timezone": "Asia/Kolkata",
            "forecast_days": 5,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,wind_speed_10m,cloud_cover,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,weather_code",
        },
        headers={"User-Agent": "AgriSmart-AI/1.0"},
        timeout=15,
    )
    j = r.json()
    if "current" not in j or "daily" not in j:
        raise ValueError(j.get("reason") or f"HTTP {r.status_code}")
    c, d = j["current"], j["daily"]
    cur = dict(
        temp=c["temperature_2m"],
        feels=c["apparent_temperature"],
        humidity=c["relative_humidity_2m"],
        rain_mm=c["precipitation"],
        wind=c["wind_speed_10m"],
        cloud=c["cloud_cover"],
        desc_en=wmo(c["weather_code"])[0],
        desc_te=wmo(c["weather_code"])[1],
    )
    daily = [
        dict(
            date=d["time"][i],
            tmax=d["temperature_2m_max"][i],
            tmin=d["temperature_2m_min"][i],
            rain_mm=d["precipitation_sum"][i],
            rain_prob=d["precipitation_probability_max"][i],
            wind=d["wind_speed_10m_max"][i],
            desc_en=wmo(d["weather_code"][i])[0],
            desc_te=wmo(d["weather_code"][i])[1],
        )
        for i in range(len(d["time"]))
    ]
    return cur, daily, "Open-Meteo.com forecast model"


def _fetch_wttr(lat, lon, name):
    q = f"{lat},{lon}" if lat and lon else name
    j = requests.get(
        f"https://wttr.in/{q}",
        params={"format": "j1"},
        headers={"User-Agent": "AgriSmart-AI/1.0"},
        timeout=15,
    ).json()
    c = j["current_condition"][0]
    desc = (c.get("weatherDesc") or [{"value": "Clear"}])[0]["value"]
    cur = dict(
        temp=float(c["temp_C"]),
        feels=float(c["FeelsLikeC"]),
        humidity=float(c["humidity"]),
        rain_mm=float(c["precipMM"]),
        wind=float(c["windspeedKmph"]),
        cloud=float(c["cloudcover"]),
        desc_en=desc,
        desc_te=desc,
    )
    daily = []
    for day in j.get("weather", []):
        hourly = day.get("hourly") or []
        rain_mm = round(sum(float(h.get("precipMM", 0)) for h in hourly), 1)
        rain_prob = max((int(h.get("chanceofrain", 0)) for h in hourly), default=0)
        wind = max((float(h.get("windspeedKmph", 0)) for h in hourly), default=0.0)
        mid = hourly[len(hourly) // 2] if hourly else {}
        d_desc = (mid.get("weatherDesc") or [{"value": "Clear"}])[0]["value"]
        daily.append(dict(
            date=day["date"],
            tmax=float(day["maxtempC"]),
            tmin=float(day["mintempC"]),
            rain_mm=rain_mm,
            rain_prob=rain_prob,
            wind=wind,
            desc_en=d_desc,
            desc_te=d_desc,
        ))
    return cur, daily, "wttr.in forecast fallback"


def get_forecast(district, state):
    district = (district or "").strip() or "Hyderabad"
    state = (state or "").strip() or "Telangana"
    key = f"{district}, {state}"
    now = utcnow()
    rec = WeatherRecord.query.filter_by(location=key).order_by(WeatherRecord.id.desc()).first()
    if rec and now - rec.fetched_at < timedelta(minutes=30):
        return rec.payload
    try:
        lat, lon, name = _geocode(district, state)
        try:
            cur, daily, source = _fetch_open_meteo(lat, lon)
        except Exception as e1:
            print("OPEN-METEO FALLBACK:", e1)
            cur, daily, source = _fetch_wttr(lat, lon, name)

        payload = dict(
            location=name,
            lat=lat,
            lon=lon,
            current=cur,
            daily=daily,
            alerts=alerts(cur, daily),
            source=source,
            updated_at=now.isoformat() + "Z",
            note_en="Forecasts are probabilities, not guarantees. For official warnings see IMD (mausam.imd.gov.in).",
            note_te="ఇవి అంచనాలు మాత్రమే, హామీ కాదు. అధికారిక హెచ్చరికలకు IMD (mausam.imd.gov.in) చూడండి.",
        )
        db.session.add(WeatherRecord(location=key, source=payload["source"], payload=payload))
        db.session.commit()
        return payload
    except Exception as e:
        db.session.rollback()
        print("WEATHER ERROR:", e)
        return rec.payload if rec else None