"""Run this BEFORE deploying, from the project folder with the venv active.
    python check_market.py            tests prices + tomorrow's forecast against the real government service
    python check_market.py states     checks which state spellings the government service accepts"""
import sys, time
from app import app
from services import market as M

with app.app_context():
    if len(sys.argv) > 1 and sys.argv[1] == "states":
        for s in M.STATES:
            t = time.time()
            try:
                n = len(M._api_get({"filters[state]": s}, connect=5, read=15, limit=1))
                print(f"{'OK ' if n else 'NO DATA'}  {s:<24} {time.time() - t:4.1f}s")
            except Exception as e:
                print(f"ERROR    {s:<24} {e}")
        sys.exit()
    com = M.COMMODITIES[0]
    for label, st, di in [("Andhra Pradesh / YSR Kadapa", "Andhra Pradesh", "YSR Kadapa"), ("Andhra Pradesh (whole state)", "Andhra Pradesh", None), ("ALL STATES", None, None)]:
        t = time.time()
        try:
            n = M.fetch_latest(com, st, di)
            rows = M.query(com, st, di)
            print(f"[{label}] new rows stored: {n}, markets/varieties shown: {len(rows)}, time {time.time() - t:.1f}s")
            for r in rows[:3]:
                print("    ", r["state"], "|", r["market"], "|", r["variety"] or "-", "|", r["price_date"], "| min", r["min_price"], "max", r["max_price"], "modal", r["modal_price"])
        except Exception as e:
            print(f"[{label}] FAILED after {time.time() - t:.1f}s: {e}")
    rows = M.query(com, "Andhra Pradesh", None)
    if rows:
        r = rows[0]
        t = time.time()
        out = M.predict(com, r["state"], r["market"], r["variety"])
        print(f"\nForecast for {r['market']} ({r['variety'] or 'no variety'}) took {time.time() - t:.1f}s (must be under 15s):")
        print("    ", out)
