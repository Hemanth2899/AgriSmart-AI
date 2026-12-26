import os
import time
from datetime import date, datetime, timedelta

import requests
from flask import current_app

from extensions import db
from models import MarketPrice, MarketPrediction
from services.forecast import forecast_next
from services.agmarknet_parse import parse_records


RESOURCE_ID = "35985678-0d79-46b4-9ed6-6f13308a1d24"

API_URL = (
    "https://www.data.gov.in/backend/dataapi/v1/resource/"
    + RESOURCE_ID
)

STATES = [
    "Andhra Pradesh",
    "Telangana"
]

COMMODITIES = [
    "Paddy(Common)",
    "Cotton",
    "Maize",
    "Dry Chillies",
    "Groundnut",
    "Turmeric",
    "Arhar (Tur/Red Gram)(Whole)",
    "Soyabean",
    "Tomato"
]

REFRESH_EVERY = 3 * 60 * 60

PAGE_LIMIT = 500
MAX_PAGES = 10

_last_refresh = {}
_prediction_cache = {}


def _api_get(filters=None, limit=PAGE_LIMIT, offset=0,
             connect=5, read=30):

    api_key = (
        current_app.config.get("DATA_GOV_API_KEY")
        or os.getenv("DATA_GOV_API_KEY")
    )

    if not api_key:
        raise RuntimeError("DATA_GOV_API_KEY is missing from .env")

    params = {
        "api-key": api_key,
        "format": "json",
        "limit": limit,
        "offset": offset,
        "sort[Arrival_Date]": "desc"
    }

    if filters:
        for key, value in filters.items():
            if value:
                params[f"filters[{key}]"] = value

    headers = {
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.data.gov.in",
        "Referer": "https://www.data.gov.in/",
        "User-Agent": "Mozilla/5.0"
    }

    response = requests.get(
        API_URL,
        params=params,
        headers=headers,
        timeout=(connect, read)
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise RuntimeError("Invalid government API response")

    records = data.get("records", [])

    if not isinstance(records, list):
        raise RuntimeError("Government API returned invalid records")

    return records


def _normalise_state(state):

    if not state:
        return None

    for valid_state in STATES:
        if state.strip().lower() == valid_state.lower():
            return valid_state

    raise ValueError("Only Andhra Pradesh and Telangana are supported")


def _normalise_date(value):

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    if not value:
        return None

    value = str(value).strip()

    for fmt in (
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%Y-%m-%dT%H:%M:%S"
    ):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue

    return None


def refresh(commodity, state, district=None, read_timeout=30):

    if commodity not in COMMODITIES:
        raise ValueError("Unsupported commodity")

    state = _normalise_state(state)

    filters = {
        "State": state,
        "Commodity": commodity
    }

    if district:
        filters["District"] = district.strip()

    records = []

    for page in range(MAX_PAGES):

        page_records = _api_get(
            filters=filters,
            limit=PAGE_LIMIT,
            offset=page * PAGE_LIMIT,
            read=read_timeout
        )

        if not page_records:
            break

        records.extend(page_records)

        if len(page_records) < PAGE_LIMIT:
            break

    if not records:
        return 0

    existing_rows = (
        MarketPrice.query
        .filter_by(
            commodity=commodity,
            state=state
        )
        .all()
    )

    existing = set()

    for row in existing_rows:
        existing.add((
            row.market,
            row.variety or "",
            row.price_date
        ))

    parsed = parse_records(records, existing)

    added = 0

    for item in parsed:

        item_state = _normalise_state(item.get("state"))

        item_date = _normalise_date(item.get("price_date"))

        if item_state != state:
            continue

        if item.get("commodity") != commodity:
            continue

        if not item_date:
            continue

        item_district = item.get("district")

        if district and (
            not item_district
            or item_district.strip().lower() != district.strip().lower()
        ):
            continue

        market = item.get("market")

        if not market:
            continue

        variety = item.get("variety") or ""

        duplicate = (
            MarketPrice.query
            .filter_by(
                commodity=commodity,
                state=state,
                market=market,
                variety=variety,
                price_date=item_date
            )
            .first()
        )

        if duplicate:
            continue

        db.session.add(
            MarketPrice(
                commodity=commodity,
                state=state,
                district=item_district,
                market=market,
                variety=variety,
                grade=item.get("grade") or "",
                min_price=item.get("min_price"),
                max_price=item.get("max_price"),
                modal_price=item.get("modal_price"),
                price_date=item_date,
                source="AGMARKNET (data.gov.in)"
            )
        )

        added += 1

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    return added


def fetch_latest(commodity, state, district=None):

    return refresh(
        commodity=commodity,
        state=state,
        district=district
    )


def ensure_fresh(commodity, state=None, district=None):

    if commodity not in COMMODITIES:
        raise ValueError("Unsupported commodity")

    selected_states = (
        [_normalise_state(state)]
        if state
        else STATES
    )

    total_added = 0

    for selected_state in selected_states:

        cache_key = (
            commodity,
            selected_state,
            district or ""
        )

        last_time = _last_refresh.get(cache_key, 0)

        if time.time() - last_time < REFRESH_EVERY:
            continue

        added = refresh(
            commodity,
            selected_state,
            district
        )

        _last_refresh[cache_key] = time.time()

        total_added += added

    return total_added


def refresh_if_stale(commodity, state=None, district=None):

    return ensure_fresh(
        commodity,
        state,
        district
    )


def query(commodity, state=None, district=None, market=None):

    q = MarketPrice.query.filter(
        MarketPrice.commodity == commodity,
        MarketPrice.state.in_(STATES)
    )

    if state:
        q = q.filter(
            MarketPrice.state == _normalise_state(state)
        )

    if district:
        q = q.filter(
            MarketPrice.district.ilike(district)
        )

    if market:
        q = q.filter(
            MarketPrice.market.ilike(market)
        )

    rows = (
        q.order_by(
            MarketPrice.price_date.desc()
        )
        .limit(400)
        .all()
    )

    return [
        {
            "id": row.id,
            "commodity": row.commodity,
            "state": row.state,
            "district": row.district,
            "market": row.market,
            "variety": row.variety,
            "grade": row.grade,
            "min_price": row.min_price,
            "max_price": row.max_price,
            "modal_price": row.modal_price,
            "price_date": row.price_date.isoformat(),
            "source": row.source
        }
        for row in rows
    ]


def districts(commodity, state):

    state = _normalise_state(state)

    rows = (
        db.session.query(MarketPrice.district)
        .filter(
            MarketPrice.commodity == commodity,
            MarketPrice.state == state,
            MarketPrice.district.isnot(None)
        )
        .distinct()
        .order_by(MarketPrice.district)
        .all()
    )

    return [
        row[0]
        for row in rows
        if row[0]
    ]


def history(commodity, rows):

    if not rows:
        return []

    market_names = list({
        row["market"]
        for row in rows
        if row.get("market")
    })

    if not market_names:
        return []

    history_rows = (
        MarketPrice.query
        .filter(
            MarketPrice.commodity == commodity,
            MarketPrice.market.in_(market_names)
        )
        .order_by(MarketPrice.price_date.desc())
        .limit(365)
        .all()
    )

    history_rows.reverse()

    return [
        {
            "date": row.price_date.isoformat(),
            "market": row.market,
            "district": row.district,
            "state": row.state,
            "min_price": row.min_price,
            "max_price": row.max_price,
            "modal_price": row.modal_price
        }
        for row in history_rows
    ]


def sample():
    return []


def predict(commodity, state, market, variety=""):

    state = _normalise_state(state)

    cache_key = (
        commodity,
        state,
        market,
        variety or ""
    )

    cached = _prediction_cache.get(cache_key)

    if cached and time.time() - cached["time"] < 1800:
        return cached["result"]

    rows = (
        MarketPrice.query
        .filter_by(
            commodity=commodity,
            state=state,
            market=market,
            variety=variety or ""
        )
        .order_by(MarketPrice.price_date.desc())
        .limit(100)
        .all()
    )

    # Fallback 1: any variety in the same market
    if len(rows) < 3:
        rows = (
            MarketPrice.query
            .filter_by(
                commodity=commodity,
                state=state,
                market=market
            )
            .order_by(MarketPrice.price_date.desc())
            .limit(100)
            .all()
        )

    # Fallback 2: any market in the same state for this commodity
    if len(rows) < 3:
        rows = (
            MarketPrice.query
            .filter_by(
                commodity=commodity,
                state=state
            )
            .order_by(MarketPrice.price_date.desc())
            .limit(100)
            .all()
        )

    rows.reverse()

    prices = [
        float(row.modal_price)
        for row in rows
        if row.modal_price is not None
        and float(row.modal_price) > 0
    ]

    print(f"DEBUG predict: market={market}, variety={variety!r}, found={len(prices)} records")

    if len(prices) < 3:
        return {
            "success": False,
            "message": "At least 3 historical price records are required.",
            "available_records": len(prices)
        }

    low, mid, high, direction = forecast_next(prices)

    tomorrow = date.today() + timedelta(days=1)

    prediction = MarketPrediction(
        commodity=commodity,
        market=market,
        variety=variety or "",
        state=state,
        for_date=tomorrow,
        pred_low=float(low),
        pred_mid=float(mid),
        pred_high=float(high),
        direction=str(direction),
        n_points=len(prices),
        model_note="Historical modal-price forecast"
    )

    try:
        db.session.add(prediction)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        current_app.logger.warning("Could not save prediction to DB: %s", e)

    result = {
        "success": True,
        "commodity": commodity,
        "state": state,
        "market": market,
        "for_date": tomorrow.isoformat(),
        "pred_low": float(low),
        "pred_mid": float(mid),
        "pred_high": float(high),
        "direction": str(direction),
        "n_points": len(prices)
    }

    _prediction_cache[cache_key] = {
        "time": time.time(),
        "result": result
    }

    return result