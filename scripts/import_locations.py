from __future__ import annotations

import argparse
import csv
import os
import re

from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

load_dotenv()


def clean_spaces(val: str | None) -> str:
    return " ".join((val or "").strip().split())


def slug_part(val: str, max_len: int) -> str:
    s = re.sub(r"[^A-Z0-9]+", "", val.upper())
    return s[:max_len] or "X"


def make_unique_code(base: str, used_codes: set[str], max_len: int) -> str:
    candidate = re.sub(r"[^A-Z0-9_-]", "", base.upper())[:max_len]
    if not candidate:
        candidate = "LOC"
    if candidate not in used_codes:
        used_codes.add(candidate)
        return candidate
    idx = 1
    while True:
        suffix = f"-{idx}"
        trimmed = candidate[: max(1, max_len - len(suffix))] + suffix
        if trimmed not in used_codes:
            used_codes.add(trimmed)
            return trimmed
        idx += 1


def load_csv_rows(csv_path: str) -> list[dict]:
    required = {"state_name", "district_name", "mandal_name", "unit_name"}
    rows = []
    seen = set()
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise SystemExit("ERROR: CSV file is empty or missing headers.")
        norm_map = {h.strip().lower(): h for h in reader.fieldnames}
        missing = required - set(norm_map.keys())
        if missing:
            raise SystemExit(
                f"ERROR: Missing required CSV columns: {', '.join(sorted(missing))}"
            )

        for line_no, raw in enumerate(reader, start=2):
            state_name = clean_spaces(raw.get(norm_map["state_name"]))
            state_code = (
                clean_spaces(raw.get(norm_map["state_code"]))
                if "state_code" in norm_map
                else ""
            )
            district_name = clean_spaces(raw.get(norm_map["district_name"]))
            mandal_name = clean_spaces(raw.get(norm_map["mandal_name"]))
            unit_name = clean_spaces(raw.get(norm_map["unit_name"]))
            unit_code = (
                clean_spaces(raw.get(norm_map["unit_code"]))
                if "unit_code" in norm_map
                else ""
            )

            if not (state_name and district_name and mandal_name and unit_name):
                print(f"SKIP line {line_no}: empty required value.")
                continue

            if not state_code:
                state_code = (
                    "AP"
                    if "andhra" in state_name.lower()
                    else (
                        "TS"
                        if "telangana" in state_name.lower()
                        else slug_part(state_name, 4)
                    )
                )

            dedup_key = (
                state_name.lower(),
                district_name.lower(),
                mandal_name.lower(),
                unit_name.lower(),
            )
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            rows.append(
                {
                    "state_name": state_name,
                    "state_code": state_code.upper(),
                    "district_name": district_name,
                    "mandal_name": mandal_name,
                    "unit_name": unit_name,
                    "unit_code": unit_code,
                }
            )
    return rows


def main():
    parser = argparse.ArgumentParser(
        description="Bulk-import AP/TG administrative locations into Supabase PostgreSQL."
    )
    parser.add_argument(
        "csv_path", help="Path to cleaned UTF-8 CSV (e.g. data/ap_locations_import.csv)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview insert counts without modifying the database.",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.csv_path):
        raise SystemExit(
            f"ERROR: CSV file not found at '{args.csv_path}'. "
            "Move ap_locations_import.csv into H:\\smart\\AgriSmart-AI\\data\\ first."
        )

    db_url = os.getenv("SUPABASE_DB_URL")
    if not db_url:
        raise SystemExit("ERROR: SUPABASE_DB_URL is missing in .env")

    rows = load_csv_rows(args.csv_path)
    print(f"Loaded {len(rows)} unique village/sachivalayam rows from {args.csv_path}")
    if not rows:
        return

    conn = psycopg2.connect(db_url, connect_timeout=15)
    conn.autocommit = False
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT column_name, character_maximum_length
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'administrative_locations'
                  AND column_name IN ('name', 'code')
                """
            )
            col_lens = {
                r["column_name"]: (r["character_maximum_length"] or 64)
                for r in cur.fetchall()
            }
            code_max = min(col_lens.get("code", 32), 64)
            name_max = col_lens.get("name", 120)

            cur.execute(
                "SELECT id, level, parent_id, name, code FROM public.administrative_locations"
            )
            existing = cur.fetchall()
            by_key = {
                (r["level"], r["parent_id"], r["name"].strip().lower()): r["id"]
                for r in existing
            }
            used_codes = {
                (r["code"] or "").strip().upper() for r in existing if r["code"]
            }

            def insert_level(
                level: str, candidates: list[tuple[int | None, str, str]]
            ) -> int:
                to_insert = []
                batch_keys = set()
                for parent_id, name, raw_code in candidates:
                    safe_name = name[:name_max]
                    key = (level, parent_id, safe_name.lower())
                    if key in by_key or key in batch_keys:
                        continue
                    batch_keys.add(key)
                    unique_code = make_unique_code(raw_code, used_codes, code_max)
                    to_insert.append((level, safe_name, unique_code, parent_id))

                if not to_insert:
                    return 0

                if args.dry_run:
                    for idx, (lvl, nm, _, pid) in enumerate(to_insert, start=1):
                        by_key[(lvl, pid, nm.lower())] = -1000000 - len(by_key) - idx
                    return len(to_insert)

                inserted = execute_values(
                    cur,
                    """
                    INSERT INTO public.administrative_locations (level, name, code, parent_id)
                    VALUES %s
                    RETURNING id, level, parent_id, name
                    """,
                    to_insert,
                    page_size=1000,
                    fetch=True,
                )
                for rec in inserted:
                    by_key[
                        (rec["level"], rec["parent_id"], rec["name"].strip().lower())
                    ] = rec["id"]
                return len(inserted)

            # 1) States
            state_items = {}
            for r in rows:
                state_items.setdefault(
                    r["state_name"].lower(), (None, r["state_name"], r["state_code"])
                )
            n_states = insert_level("state", list(state_items.values()))

            # 2) Districts
            dist_items = {}
            for r in rows:
                st_id = by_key[("state", None, r["state_name"][:name_max].lower())]
                k = (st_id, r["district_name"].lower())
                raw_code = f"{r['state_code']}-{slug_part(r['district_name'], 6)}"
                dist_items.setdefault(k, (st_id, r["district_name"], raw_code))
            n_districts = insert_level("district", list(dist_items.values()))

            # 3) Mandals
            mandal_items = {}
            for r in rows:
                st_id = by_key[("state", None, r["state_name"][:name_max].lower())]
                d_id = by_key[
                    ("district", st_id, r["district_name"][:name_max].lower())
                ]
                k = (d_id, r["mandal_name"].lower())
                raw_code = f"{r['state_code']}-{slug_part(r['district_name'], 4)}-{slug_part(r['mandal_name'], 6)}"
                mandal_items.setdefault(k, (d_id, r["mandal_name"], raw_code))
            n_mandals = insert_level("mandal", list(mandal_items.values()))

            # 4) Sachivalayams / Gram Panchayats
            unit_items = {}
            for r in rows:
                st_id = by_key[("state", None, r["state_name"][:name_max].lower())]
                d_id = by_key[
                    ("district", st_id, r["district_name"][:name_max].lower())
                ]
                m_id = by_key[("mandal", d_id, r["mandal_name"][:name_max].lower())]
                k = (m_id, r["unit_name"].lower())
                fallback_code = f"{r['state_code']}-{slug_part(r['district_name'], 3)}-{slug_part(r['mandal_name'], 3)}-{slug_part(r['unit_name'], 8)}"
                unit_items.setdefault(
                    k, (m_id, r["unit_name"], r["unit_code"] or fallback_code)
                )
            n_units = insert_level("sachivalayam", list(unit_items.values()))

            action_word = "WOULD INSERT (dry-run)" if args.dry_run else "INSERTED"
            print(
                f"{action_word}: states={n_states}, districts={n_districts}, mandals={n_mandals}, sachivalayams/GPs={n_units}"
            )

            if args.dry_run:
                conn.rollback()
            else:
                conn.commit()
                print("Committed cleanly to Supabase!")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()