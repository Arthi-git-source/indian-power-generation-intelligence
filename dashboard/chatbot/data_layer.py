"""Read-only analytics layer the LLM calls as tools.

All numbers the assistant reports are computed here with pandas from the real
CSV files. The LLM never sees raw hand-typed figures and cannot execute code:
it can only call the small set of validated operations below.
"""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

MAX_ROWS = 50

# Columns the assistant may filter/group/aggregate on, per dataset.
DIMENSIONS = ["region", "state", "sector", "fuel", "station", "unit", "level", "cause", "cause_type", "status"]
MEASURES = ["capacity_mw", "prog", "act", "fy_prog", "fy_act", "out_mw", "coal_days",
            "days_out", "days_to_sync", "util_pct", "ach_pct", "fy_ach_pct", "out_pct", "var", "cap_mu_day"]

DATASET_HELP = {
    "stations": "Station-level daily report (one row per station, all fuels: thermal, gas, diesel, hydro, nuclear). "
                "USE THIS for capacity, generation, programme achievement and TOTAL capacity under outage "
                "(station rows are complete and not double counted).",
    "units": "Unit-level daily report (one row per generating unit). Thermal and nuclear ONLY - hydro/gas/diesel are "
             "not reported at unit level. Has a derived 'status' (Running / Out of service / Idle).",
    "outages": "Outage register: STATION rows (totals) and UNIT rows (carry remarks/cause/outage date/expected sync). "
               "Use level='UNIT' for causes, duration and return dates. Do NOT add STATION and UNIT rows together "
               "(double counting).",
    "annual": "National annual generation FY 2024-25 by category (Thermal, Nuclear, Hydro, Bhutan Import) from the CEA "
              "annual report. National only - no state/station detail.",
}


class DataLayer:
    def __init__(self, proc_dir, prep, load_meta):
        self.proc = proc_dir
        self.prep = prep
        self.load_meta = load_meta
        self._stamp = None
        self.frames: dict[str, pd.DataFrame] = {}
        self.meta: dict = {}
        self.refresh()

    # ---------- loading ----------
    def _mtime(self):
        return tuple((self.proc / f).stat().st_mtime for f in
                     ("station_level.csv", "unit_level.csv", "outage_events.csv", "generation_clean.csv"))

    def refresh(self):
        stamp = self._mtime()
        if stamp == self._stamp:
            return
        st = pd.read_csv(self.proc / "station_level.csv")
        un = pd.read_csv(self.proc / "unit_level.csv")
        ou = pd.read_csv(self.proc / "outage_events.csv")
        an = pd.read_csv(self.proc / "generation_clean.csv")
        report_date = str(st["report_date"].iloc[0])
        ts = pd.Timestamp(report_date) + pd.Timedelta(hours=23, minutes=59)
        self.meta = self.load_meta(report_date)
        frames = {"stations": self.prep(st, ts), "units": self.prep(un, ts), "outages": self.prep(ou, ts)}
        for k, df in frames.items():
            df["name"] = df["station"] + df["unit"].map(lambda u: "" if pd.isna(u) else f" Unit {int(u)}")
            df["util_pct"] = np.where(df["capacity_mw"] > 0, df["act"] / (df["capacity_mw"] * 0.024) * 100, np.nan)
            df["ach_pct"] = np.where(df["prog"] > 0, df["act"] / df["prog"] * 100, np.nan)
            df["fy_ach_pct"] = np.where(df["fy_prog"] > 0, df["fy_act"] / df["fy_prog"] * 100, np.nan)
            df["out_pct"] = np.where(df["capacity_mw"] > 0, df["out_mw"] / df["capacity_mw"] * 100, np.nan)
            # additive helper columns (so variance / utilisation can be summed or ratio'd correctly over groups)
            df["var"] = df["act"] - df["prog"]
            df["cap_mu_day"] = df["capacity_mw"] * 0.024
        u = frames["units"]
        u["status"] = np.where((u["capacity_mw"] > 0) & (u["out_mw"] >= u["capacity_mw"] * 0.999), "Out of service",
                               np.where(u["act"] > 0, "Running", "Idle"))
        an = an.rename(columns={"program_mu": "prog", "actual_mu": "act"})
        frames["annual"] = an
        self.frames = frames
        self._stamp = stamp

    # ---------- tool 1: describe ----------
    def describe(self):
        self.refresh()
        out = {"report_date": self.meta.get("report_date"), "source": self.meta.get("source"),
               "fetched_utc": self.meta.get("checked_at_utc"),
               "units_of_measure": {"capacity_mw / out_mw": "MW", "prog / act": "MU (million units = GWh) for the report day",
                                    "fy_prog / fy_act": "MU, financial-year-to-date", "coal_days": "days of coal stock (thermal only)",
                                    "util_pct": "act / (capacity x 24h) x 100", "ach_pct": "act / prog x 100 (daily)",
                                    "out_pct": "out_mw / capacity_mw x 100",
                                    "var": "act - prog (MU, negative = below programme)",
                                    "cap_mu_day": "capacity_mw x 0.024 (MU a plant could make in 24h)"},
               "datasets": {}}
        for k, df in self.frames.items():
            info = {"description": DATASET_HELP[k], "rows": len(df), "columns": list(df.columns)}
            if k != "annual":
                for c in ("region", "fuel", "sector"):
                    info[f"{c}_values"] = sorted(df[c].dropna().unique().tolist())
                info["state_values"] = sorted(df["state"].dropna().unique().tolist())
                info["levels"] = sorted(df["level"].unique().tolist())
            out["datasets"][k] = info
        out["not_in_data"] = ["hourly/real-time telemetry", "prices or tariffs", "historical daily time series (only one report day is loaded)",
                              "renewables (solar/wind) station data", "demand/peak demand", "causes for station-level hydro/gas outages (remarks are unit-level)"]
        return out

    # ---------- catalogue of real entity names (used by the question planner) ----------
    def catalog(self):
        self.refresh()
        st = self.frames["stations"]
        return {"regions": sorted(st["region"].dropna().unique().tolist()),
                "states": sorted(s for s in st["state"].dropna().unique().tolist() if s != "Not reported"),
                "fuels": sorted(st["fuel"].dropna().unique().tolist()),
                "sectors": sorted(st["sector"].dropna().unique().tolist()),
                "stations": st[["station", "state", "region", "fuel"]].drop_duplicates("station").to_dict("records")}

    # ---------- tool 2: find entities ----------
    def find(self, text, limit=15):
        self.refresh()
        q = re.sub(r"[^a-z0-9 ]", " ", str(text).lower()).split()
        if not q:
            return {"error": "empty search text"}
        res = []
        for k in ("stations", "units"):
            df = self.frames[k]
            hay = (df["station"] + " " + df["state"] + " " + df["region"]).str.lower().str.replace(r"[^a-z0-9 ]", " ", regex=True)
            mask = np.ones(len(df), bool)
            for w in q:
                mask &= hay.str.contains(w, regex=False).values
            for _, r in df[mask].head(limit).iterrows():
                res.append({"dataset": k, "name": r["name"], "state": r["state"], "region": r["region"], "fuel": r["fuel"],
                            "sector": r["sector"], "capacity_mw": _n(r["capacity_mw"])})
        states = [s for s in self.frames["stations"]["state"].dropna().unique() if any(w in s.lower() for w in q)]
        return {"matches": res[:limit * 2], "matching_states": states,
                "note": None if res or states else "No station/state matched. The data covers monitored stations (>=25 MW); say so if the user asked about something absent."}

    # ---------- tool 3: query ----------
    def query(self, dataset, filters=None, group_by=None, aggregations=None, sort_by=None, descending=True, limit=15,
              columns=None):
        self.refresh()
        if dataset not in self.frames:
            return {"error": f"unknown dataset '{dataset}'. Choose from {list(self.frames)}"}
        df = self.frames[dataset]
        filters = filters or []
        applied = []
        for f in filters:
            col, op, val = f.get("column"), f.get("op", "eq"), f.get("value")
            if col not in df.columns:
                return {"error": f"unknown column '{col}' in {dataset}", "columns": list(df.columns)}
            df, note = _apply_filter(df, col, op, val)
            if note:
                return {"error": note}
            applied.append(f"{col} {op} {val}")
        limit = max(1, min(int(limit or 15), MAX_ROWS))

        if group_by:
            gb = [group_by] if isinstance(group_by, str) else list(group_by)
            bad = [c for c in gb if c not in df.columns]
            if bad:
                return {"error": f"unknown group_by column(s) {bad}", "columns": list(df.columns)}
            aggs = aggregations or [{"column": "*", "func": "count", "as": "count"}]
            res, err = _aggregate(df, gb, aggs)
            if err:
                return {"error": err}
        elif aggregations:
            res, err = _aggregate(df, None, aggregations)
            if err:
                return {"error": err}
        else:
            default = list(df.columns) if dataset == "annual" else \
                ["name", "state", "region", "fuel", "sector", "capacity_mw", "act", "prog", "ach_pct", "out_mw", "out_pct"]
            keep = [c for c in (columns or default) if c in df.columns]
            if not keep:
                return {"error": f"none of the requested columns exist in {dataset}", "columns": list(df.columns)}
            res = df[keep].copy()

        total_rows = len(res)
        if sort_by:
            if sort_by not in res.columns:
                return {"error": f"sort_by '{sort_by}' not in result columns {list(res.columns)}"}
            res = res.sort_values(sort_by, ascending=not descending, na_position="last")
        res = res.head(limit)
        return {"dataset": dataset, "filters_applied": applied, "rows_matching_before_limit": int(total_rows),
                "returned": len(res), "report_date": self.meta.get("report_date"), "columns": list(res.columns),
                "rows": _records(res)}


def _n(v, d=2):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    return round(float(v), d)


def _records(df):
    out = []
    for r in df.to_dict("records"):
        row = {}
        for k, v in r.items():
            if isinstance(v, (np.floating, float)):
                v = None if np.isnan(v) else round(float(v), 2)
                if v is not None and v.is_integer() and abs(v) < 1e12:
                    v = int(v)
            elif isinstance(v, (np.integer,)):
                v = int(v)
            elif v is pd.NaT or (not isinstance(v, str) and pd.isna(v)):
                v = None
            row[k] = v
        out.append(row)
    return out


def _apply_filter(df, col, op, val):
    s = df[col]
    try:
        if op in ("eq", "ne"):
            if isinstance(val, str) and s.dtype == object or pd.api.types.is_string_dtype(s):
                m = s.astype(str).str.lower() == str(val).lower()
            else:
                m = s == val
            return (df[m] if op == "eq" else df[~m]), None
        if op == "in":
            vals = [str(v).lower() for v in (val if isinstance(val, list) else [val])]
            return df[s.astype(str).str.lower().isin(vals)], None
        if op == "contains":
            return df[s.astype(str).str.lower().str.contains(str(val).lower(), regex=False, na=False)], None
        if op in ("gt", "gte", "lt", "lte"):
            v = float(val)
            n = pd.to_numeric(s, errors="coerce")
            return df[{"gt": n > v, "gte": n >= v, "lt": n < v, "lte": n <= v}[op]], None
        if op == "notnull":
            return df[s.notna()], None
        if op == "isnull":
            return df[s.isna()], None
    except (ValueError, TypeError) as e:
        return df, f"bad filter value for {col}: {e}"
    return df, f"unknown op '{op}'. Use eq, ne, in, contains, gt, gte, lt, lte, notnull, isnull"


FUNCS = {"sum", "mean", "min", "max", "count", "median", "nunique", "ratio"}


def _aggregate(df, group_cols, aggs):
    """aggs: [{column, func, as}] ; func 'ratio' = 100*sum(column)/sum(denominator)."""
    spec = []
    for a in aggs:
        func = a.get("func", "sum")
        col = a.get("column", "*")
        name = a.get("as") or f"{func}_{col}".replace("*", "rows")
        if func not in FUNCS:
            return None, f"unknown func '{func}'. Use {sorted(FUNCS)}"
        if col != "*" and col not in df.columns:
            return None, f"unknown column '{col}'"
        if func == "ratio" and a.get("denominator") not in df.columns:
            return None, "ratio needs a valid 'denominator' column (result = 100 * sum(column) / sum(denominator))"
        spec.append((name, func, col, a.get("denominator")))

    def calc(g):
        row = {}
        for name, func, col, den in spec:
            if func == "count":
                row[name] = len(g) if col == "*" else int(g[col].notna().sum())
            elif func == "nunique":
                row[name] = g[col].nunique()
            elif func == "ratio":
                d = pd.to_numeric(g[den], errors="coerce").sum()
                row[name] = float(pd.to_numeric(g[col], errors="coerce").sum() / d * 100) if d else np.nan
            else:
                n = pd.to_numeric(g[col], errors="coerce")
                row[name] = getattr(n, func)() if n.notna().any() else np.nan
        return pd.Series(row)

    if group_cols:
        gdf = df.copy()
        for c in group_cols:
            gdf[c] = gdf[c].fillna("(blank)")
        rows = []
        for key, g in gdf.groupby(group_cols, dropna=False, sort=False):
            key = key if isinstance(key, tuple) else (key,)
            row = dict(zip(group_cols, key))
            row.update(calc(g).to_dict())
            rows.append(row)
        return pd.DataFrame(rows), None
    return calc(df).to_frame().T, None
