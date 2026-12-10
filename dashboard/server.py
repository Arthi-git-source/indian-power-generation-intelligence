"""Power Generation Analytics Dashboard - local web server.

Reads the project's existing processed datasets (data/processed/*.csv) and serves
them, lightly normalised, to a single-page dashboard. No external services or CDNs
are used, so it runs fully offline.
"""
from pathlib import Path
import json
import re
import webbrowser
import threading

import pandas as pd
from flask import Flask, jsonify, send_from_directory

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
STATIC = Path(__file__).resolve().parent / "static"

app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")

FUEL_MAP = {
    "THERMAL": "Thermal",
    "THER (GT)": "Gas (GT)",
    "THER (DG)": "Diesel (DG)",
    "HYDRO": "Hydro",
    "NUCLEAR": "Nuclear",
}

# Ordered keyword rules: first match wins. Derived from the free-text remarks in the report.
CAUSE_RULES = [
    ("Planned maintenance", ["OVERHAUL", "ANNUAL MAINT", "CAPITAL MAINT", "PLANNED MAINT", "REACTOR MAINT", "PG TEST"]),
    ("Reserve / low demand", ["RSD", "LOW SCHEDULE", "RESERVE"]),
    ("Fuel supply", ["FUEL SUPPLY"]),
    ("Turbine", ["TURBINE", "BYPASS", "MAIN STEAM"]),
    ("Electrical & generator", ["GENERATOR", "GEN.", "EXCITATION", "ELECTRICAL", "STATOR", "RELAY", "SUPPLY PROBLEM", "HYDROGEN", "BUSHING"]),
    ("Boiler & auxiliaries", ["BOILER", "FURNACE", "TUBE", "PREHEATER", "FAN", "ECONOMISER", "REHEATER", "SUPERHEATER", "ESP", "E.S.P", "DRAFT"]),
]
CAUSE_TYPE = {
    "Planned maintenance": "Planned",
    "Reserve / low demand": "Reserve",
    "Fuel supply": "Fuel",
}


def cause_of(text):
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.upper()
    for name, keys in CAUSE_RULES:
        if any(k in t for k in keys):
            return name
    return "Other plant issues"


def clean(df):
    df = df.astype(object).where(df.notna(), None)
    return json.loads(df.to_json(orient="records"))


def title(s):
    if not isinstance(s, str):
        return s
    return re.sub(r"\b([A-Za-z])([A-Za-z']*)", lambda m: m.group(1).upper() + m.group(2).lower(), s)


def prep(df, report_ts):
    df = df.copy()
    df["fuel"] = df["plant_type"].map(FUEL_MAP).fillna("Unclassified")
    df["sector"] = df["sector"].fillna("Not stated").map(title).replace({"Pvt Sector": "Private Sector", "Not Stated": "Not stated"})
    df["state"] = df["state"].fillna("Not reported").map(title).replace({"Not Reported": "Not reported"})
    df["region"] = df["region"].map(title)
    df["od"] = pd.to_datetime(df["outage_date"], errors="coerce")
    df["es"] = pd.to_datetime(df["expected_sync_date"], errors="coerce", dayfirst=True)
    df["days_out"] = ((report_ts - df["od"]).dt.total_seconds() / 86400).round(1)
    df["days_to_sync"] = ((df["es"] - report_ts).dt.total_seconds() / 86400).round(1)
    df["outage_date_iso"] = df["od"].dt.strftime("%Y-%m-%d")
    df["exp_sync_iso"] = df["es"].dt.strftime("%Y-%m-%d %H:%M")
    df["cause"] = df["remarks"].map(cause_of)
    df["cause_type"] = df["cause"].map(lambda c: None if c is None else CAUSE_TYPE.get(c, "Forced"))
    df["remarks"] = df["remarks"].map(lambda s: s.strip().capitalize() if isinstance(s, str) else s)
    df["capacity_mw"] = df["monitored_capacity_mw"]
    df["out_mw"] = df["capacity_under_outage_mw"].fillna(0)
    df["unit"] = df["unit"].map(lambda v: None if pd.isna(v) else int(v))
    keep = ["region", "state", "sector", "fuel", "station", "unit", "record_level", "capacity_mw",
            "today_program_mu", "today_actual_mu", "fy_program_mu", "fy_actual_mu", "coal_stock_days",
            "out_mw", "outage_date_iso", "exp_sync_iso", "days_out", "days_to_sync", "remarks",
            "cause", "cause_type"]
    return df[keep].rename(columns={"today_program_mu": "prog", "today_actual_mu": "act",
                                    "fy_program_mu": "fy_prog", "fy_actual_mu": "fy_act",
                                    "coal_stock_days": "coal_days", "record_level": "level"})


def _chat_meta(report_date):
    meta = {"report_date": report_date, "source": "CEA / National Power Portal - Daily Generation Report"}
    latest = ROOT / "data" / "latest_update.json"
    if latest.exists():
        try:
            meta["checked_at_utc"] = json.loads(latest.read_text(encoding="utf-8")).get("checked_at_utc")
        except Exception:
            pass
    return meta


# AI Assistant add-on (adds /api/chat routes only; existing routes are unchanged).
try:
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    from chatbot import register_chatbot
    register_chatbot(app, ROOT, PROC, prep, _chat_meta)
except Exception as _exc:  # the dashboard must keep working even if the add-on cannot load
    print(f"  [AI Assistant disabled: {_exc}]")


@app.after_request
def _no_cache(resp):
    # always serve the current dashboard files (a stale cached page is what hides new features)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.route("/api/data")
def data():
    stations = pd.read_csv(PROC / "station_level.csv")
    units = pd.read_csv(PROC / "unit_level.csv")
    outages = pd.read_csv(PROC / "outage_events.csv")
    annual = pd.read_csv(PROC / "generation_clean.csv")
    report_date = str(stations["report_date"].iloc[0])
    ts = pd.Timestamp(report_date) + pd.Timedelta(hours=23, minutes=59)
    meta = {"report_date": report_date, "source": "CEA / National Power Portal - Daily Generation Report"}
    latest = ROOT / "data" / "latest_update.json"
    if latest.exists():
        try:
            meta["checked_at_utc"] = json.loads(latest.read_text(encoding="utf-8")).get("checked_at_utc")
        except Exception:
            pass
    return jsonify({
        "meta": meta,
        "stations": clean(prep(stations, ts)),
        "units": clean(prep(units, ts)),
        "outages": clean(prep(outages, ts)),
        "annual": clean(annual[["financial_year", "category", "program_mu", "actual_mu", "achievement_pct",
                                "generation_share_pct", "growth_pct"]]),
    })


def main(port=8050, open_browser=True):
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    print(f"\n  Power Generation Analytics Dashboard -> http://127.0.0.1:{port}\n  Press Ctrl+C to stop.\n")
    try:
        app.run(host="127.0.0.1", port=port, debug=False)
    except OSError:
        print(f"\n  Port {port} is already in use. Close the other window or run:  set PORT=8060  and start again.\n")
        raise SystemExit(1)


if __name__ == "__main__":
    import os
    import sys
    main(port=int(os.environ.get("PORT", 8050)), open_browser="--no-browser" not in sys.argv)
