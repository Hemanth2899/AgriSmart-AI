from datetime import datetime
import math


def get_value(row, *names):
    normalized = {
        str(key).strip().lower().replace(" ", "_"): value
        for key, value in row.items()
    }

    for name in names:
        key = name.strip().lower().replace(" ", "_")
        value = normalized.get(key)

        if value is not None and str(value).strip().upper() not in (
            "", "NA", "N/A", "NONE", "NULL"
        ):
            return value

    return None


def parse_date(value):
    if not value:
        return None

    value = str(value).strip()

    formats = [
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%d/%m/%y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f"
    ]

    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).date()
    except ValueError:
        return None


def parse_price(value):
    if value is None:
        return None

    try:
        price = float(str(value).replace(",", "").strip())

        if not math.isfinite(price) or price < 0:
            return None

        return price

    except (ValueError, TypeError):
        return None


def parse_records(records, existing=None):
    if existing is None:
        existing = set()

    output = []

    for row in records:
        if not isinstance(row, dict):
            continue

        state = get_value(row, "state", "state_name")
        district = get_value(row, "district", "district_name")
        market = get_value(row, "market", "market_name")

        commodity = get_value(
            row,
            "commodity",
            "commodity_name"
        )

        variety = get_value(
            row,
            "variety",
            "variety_name"
        ) or ""

        grade = get_value(
            row,
            "grade",
            "grade_name"
        ) or ""

        arrival_date = get_value(
            row,
            "arrival_date",
            "price_date",
            "date"
        )

        price_date = parse_date(arrival_date)

        min_price = parse_price(
            get_value(row, "min_price", "minimum_price")
        )

        max_price = parse_price(
            get_value(row, "max_price", "maximum_price")
        )

        modal_price = parse_price(
            get_value(row, "modal_price")
        )

        if not all([
            state,
            market,
            commodity,
            price_date
        ]):
            continue

        if (
            min_price is None
            or max_price is None
            or modal_price is None
        ):
            continue

        if min_price > max_price:
            continue

        if not min_price <= modal_price <= max_price:
            continue

        state = str(state).strip()
        district = str(district or "").strip()
        market = str(market).strip()
        commodity = str(commodity).strip()
        variety = str(variety).strip()[:80]
        grade = str(grade).strip()[:30]

        identity = (
            market,
            variety,
            price_date
        )

        if identity in existing:
            continue

        existing.add(identity)

        output.append({
            "state": state,
            "district": district,
            "market": market,
            "commodity": commodity,
            "variety": variety,
            "grade": grade,
            "min_price": min_price,
            "max_price": max_price,
            "modal_price": modal_price,
            "price_date": price_date,
            "source": "AGMARKNET"
        })

    return output