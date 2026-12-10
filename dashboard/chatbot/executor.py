"""Runs a query plan against the real datasets and returns VERIFIED results.

Every number in an answer is produced here with pandas (through ``DataLayer.query`` or directly on its
frames). The language model never calculates anything: it only phrases what this module returns.

Aggregation-level rules enforced here
- Station questions use the station-level dataset ("stations"). Unit questions use "units". The two are
  never added together.
- Outage causes come from UNIT rows of the outage register only (STATION rows would double count).
- Variance is act - prog (MU); utilisation uses capacity_mw x 0.024; rates are ratios of sums, never
  averages of row percentages.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data_layer import _apply_filter

# key: (label, unit, how to aggregate over a group)
METRICS = {
    "act": ("actual generation", "MU", ("sum",)),
    "prog": ("planned generation", "MU", ("sum",)),
    "var": ("generation variance (actual - planned)", "MU", ("sum",)),
    "capacity_mw": ("capacity", "MW", ("sum",)),
    "out_mw": ("capacity under outage", "MW", ("sum",)),
    "fy_act": ("financial-year-to-date actual generation", "MU", ("sum",)),
    "fy_prog": ("financial-year-to-date planned generation", "MU", ("sum",)),
    "ach_pct": ("achievement against plan", "%", ("ratio", "act", "prog")),
    "util_pct": ("utilisation", "%", ("ratio", "act", "cap_mu_day")),
    "out_pct": ("outage share of capacity", "%", ("ratio", "out_mw", "capacity_mw")),
    "fy_ach_pct": ("financial-year achievement", "%", ("ratio", "fy_act", "fy_prog")),
    "coal_days": ("coal stock", "days", ("mean",)),
}
DIM_LABEL = {"region": "region", "state": "state", "fuel": "fuel type", "sector": "sector", "station": "station", "unit": "unit"}
DIM_PLURAL = {"region": "regions", "state": "states", "fuel": "fuel types", "sector": "sectors", "station": "stations", "unit": "units"}
MAXN = 50


# ----------------------------------------------------------------------------------------------- formatting
def fmt(v, key):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "not reported"
    unit = METRICS[key][1] if key in METRICS else ""
    if unit == "%":
        return f"{v:,.2f}%"
    if unit == "days":
        return f"{v:,.2f} days"
    return f"{v:,.2f} {unit}".strip()


def fmt_signed(v, key):
    s = fmt(abs(v), key)
    return ("−" if v < 0 else "+" if v > 0 else "") + s


def label_of(key):
    return METRICS[key][0]


def display_name(dim, name):
    if dim == "region":
        return f"{name} region"
    return str(name)


def scope_text(subjects, skip=None):
    parts = []
    for d in ("station", "region", "state", "fuel", "sector"):
        if d == skip:
            continue
        vals = subjects.get(d) or []
        if vals:
            parts.append(" and ".join(display_name(d, v) for v in vals) + (" sector" if d == "sector" and not str(vals[-1]).endswith("Sector") else ""))
    return ", ".join(parts)


def _in_scope(txt):
    return f" in {txt}" if txt else ""


# ----------------------------------------------------------------------------------------------- data helpers
def _frame(data, dataset, filters):
    df = data.frames[dataset]
    for f in filters:
        df, note = _apply_filter(df, f["column"], f.get("op", "eq"), f.get("value"))
        if note:
            raise ValueError(note)
    return df


def _agg_series(df, key):
    how = METRICS[key][2]
    if how[0] == "sum":
        return float(pd.to_numeric(df[key], errors="coerce").sum())
    if how[0] == "mean":
        n = pd.to_numeric(df[key], errors="coerce").dropna()
        return float(n.mean()) if len(n) else float("nan")
    num = pd.to_numeric(df[how[1]], errors="coerce").sum()
    den = pd.to_numeric(df[how[2]], errors="coerce").sum()
    return float(num / den * 100) if den else float("nan")


def _aggs(metrics):
    out = []
    for m in metrics:
        how = METRICS[m][2]
        if how[0] == "ratio":
            out.append({"column": how[1], "func": "ratio", "denominator": how[2], "as": m})
        else:
            out.append({"column": m, "func": how[0], "as": m})
    return out


def _clean(v):
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else float(v)
    return v


def _step(trace, dataset, filters, group_by, metrics, rows):
    trace.append({"tool": "query_data", "args": {"dataset": dataset, "filters": filters, "group_by": group_by,
                                                 "aggregations": metrics}, "rows": rows, "error": None})


def _query_groups(data, plan, dim, metrics, filters, trace, sort_metric, desc, limit=MAXN):
    res = data.query(plan["dataset"], filters=filters, group_by=[dim], aggregations=_aggs(metrics), sort_by=sort_metric,
                     descending=desc, limit=limit)
    if res.get("error"):
        raise ValueError(res["error"])
    _step(trace, plan["dataset"], filters, [dim], metrics, res["rows_matching_before_limit"])
    return res["rows"]


def _query_rows(data, plan, dim, metrics, filters, trace, sort_metric, desc, limit=MAXN):
    cols = ["name", "state", "region", "fuel"] + [m for m in metrics if m != "name"]
    res = data.query(plan["dataset"], filters=filters, columns=cols, sort_by=sort_metric, descending=desc, limit=limit)
    if res.get("error"):
        raise ValueError(res["error"])
    _step(trace, plan["dataset"], filters, ["name"], metrics, res["rows_matching_before_limit"])
    return res["rows"]


def _table(rows, columns, headers):
    if not rows:
        return None
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")) if r.get(c) is not None else "—" for c in columns) + " |")
    return "\n".join(lines)


def _focus_from(subjects):
    return {d: list(v) for d, v in subjects.items() if v}


def _last_of(plan):
    return {k: plan.get(k) for k in ("kind", "metrics", "dim", "limit", "desc", "subjects", "dataset")}


# ----------------------------------------------------------------------------------------------- main entry
def execute(plan, data):
    """Return dict(ok, core, table, note, must_include, rows, trace, focus, last, facts)."""
    data.refresh()
    kind = plan.get("kind")
    trace = []
    base = {"ok": False, "core": "", "table": None, "note": None, "must_include": [], "rows": [], "trace": trace,
            "focus": None, "last": None, "kind": kind}
    try:
        if kind == "clarify":
            base.update(ok=True, core=plan.get("message") or "Could you rephrase that?", clarify=True)
            return base
        if kind == "unsupported":
            base.update(core=plan.get("message"), unavailable=True)
            return base
        if kind == "unknown":
            base.update(core="I could not work out which figures to calculate from that. Name a measure (generation, capacity, "
                             "outage, variance) and, if you like, a region, state, fuel or station.", unknown=True)
            return base
        if plan.get("unmatched"):
            base.update(core=f"I could not find “{' '.join(plan['unmatched'])}” among the stations, states or regions in this report.",
                        unavailable=True)
            return base
        if plan["dataset"] == "units" and (plan["subjects"].get("fuel") or []) and any(f not in ("Thermal", "Nuclear") for f in plan["subjects"]["fuel"]):
            base.update(core="Unit-level data covers thermal and nuclear units only, so hydro, gas and diesel are not available at unit level. "
                             "Station-level figures are available for them.", unavailable=True)
            return base
        fn = {"rank": _rank, "breakdown": _breakdown, "lookup": _lookup, "aggregate": _lookup, "compare": _compare,
              "count": _count, "variance": _variance, "variance_value": _variance, "outage_causes": _outage_causes}.get(kind)
        if fn is None:
            base.update(core="I could not work out which figures to calculate from that.", unknown=True)
            return base
        out = fn(plan, data, trace)
        base.update(out)
        base["ok"] = True
        base["last"] = _last_of(plan)
        base["facts"] = {"report_date": data.meta.get("report_date"), "dataset": plan["dataset"]}
        return base
    except ValueError as exc:
        base.update(core=f"I could not run that calculation: {exc}", error=True)
        return base


def _rank(plan, data, trace):
    dim, m, desc, limit = plan["dim"], plan["metrics"][0], plan["desc"], min(plan.get("limit") or 1, MAXN)
    filters = list(plan["filters"])
    # a ranked dimension that was also named (e.g. "Northern vs Southern - which is bigger") is a candidate list
    if dim == "state":
        filters.append({"column": "state", "op": "ne", "value": "Not reported"})
    if plan.get("negative"):
        filters.append({"column": "var", "op": "lt", "value": 0})
    if dim in ("station", "unit"):
        rows = _query_rows(data, plan, dim, [m], filters, trace, m, desc)
        name_key = "name"
    else:
        rows = _query_groups(data, plan, dim, [m], filters, trace, m, desc)
        name_key = dim
    rows = [r for r in rows if r.get(m) is not None]
    if not rows:
        return {"core": "No records match that selection.", "unavailable": True}
    top = rows[0]
    ties = [r for r in rows if abs(r[m] - top[m]) < 1e-9]
    scope = scope_text(plan["subjects"], skip=dim)
    word = "largest shortfall against plan" if plan.get("negative") else (("highest " if desc else "lowest ") + label_of(m))
    nm = display_name(dim if dim not in ("station", "unit") else "station", top[name_key])
    if limit == 1 or len(rows) == 1:
        if plan.get("negative"):
            core = f"{nm}{_in_scope(scope)} has the {word}, at {fmt_signed(top[m], m)}."
        else:
            core = f"{nm}{_in_scope(scope)} recorded the {word} at {fmt(top[m], m)}."
        if len(ties) > 1:
            core += f" {len(ties)}{'+' if len(ties) >= MAXN else ''} {DIM_PLURAL[dim]} share that value."
        table = None
        focus = {dim if dim != "unit" else "station": [top[name_key]]} if dim != "unit" else None
        shown = rows[:1]
    else:
        shown = rows[:limit]
        head = "most negative generation variance" if plan.get("negative") else f"{'highest' if desc else 'lowest'} {label_of(m)}"
        core = f"{'Top' if (desc or plan.get('negative')) else 'Bottom'} {len(shown)} {DIM_PLURAL[dim]} by {head}{_in_scope(scope)}: {display_name(dim, shown[0][name_key])} leads with {fmt_signed(shown[0][m], m) if plan.get('negative') else fmt(shown[0][m], m)}."
        if len(ties) > 1:
            core += f" {len(ties)}{'+' if len(ties) >= MAXN else ''} {DIM_PLURAL[dim]} share that value, so the order among them is arbitrary."
        cols = [name_key] + (["state"] if dim in ("station", "unit") else []) + [m]
        heads = [DIM_LABEL[dim].title()] + (["State"] if dim in ("station", "unit") else []) + [f"{label_of(m).capitalize()} ({METRICS[m][1]})"]
        trows = [{**r, m: f"{r[m]:,.2f}".replace("-", "−")} for r in shown]
        table = _table(trows, cols, heads)
        # a ranked list inside a scope keeps that scope as the thing "its" refers to
        focus = _focus_from(plan["subjects"]) or ({dim: [top[name_key]]} if dim != "unit" else None)
    note = "Excludes stations whose state is not stated in the report." if dim == "state" else None
    if dim == "unit":
        note = "Unit-level data (thermal and nuclear units only)."
    return {"core": core, "table": table, "note": note, "rows": shown,
            "must_include": [str(top[name_key]), f"{abs(top[m]):,.2f}"], "focus": focus}


def _breakdown(plan, data, trace):
    dim, metrics = plan["dim"], plan["metrics"]
    m = metrics[0]
    filters = list(plan["filters"])
    if dim == "state":
        filters.append({"column": "state", "op": "ne", "value": "Not reported"})
    if dim in ("station", "unit"):
        plan = {**plan, "limit": 10, "negative": False}
        return _rank(plan, data, trace)
    rows = _query_groups(data, plan, dim, metrics, filters, trace, m, True)
    if not rows:
        return {"core": "No records match that selection."}
    scope = scope_text(plan["subjects"], skip=dim)
    core = f"{label_of(m).capitalize()} by {DIM_LABEL[dim]}{_in_scope(scope)}: {display_name(dim, rows[0][dim])} is highest at {fmt(rows[0][m], m)}."
    cols = [dim] + metrics
    heads = [DIM_LABEL[dim].title()] + [f"{label_of(x).capitalize()} ({METRICS[x][1]})" for x in metrics]
    trows = [{**r, **{x: f"{r[x]:,.2f}" for x in metrics if r.get(x) is not None}} for r in rows]
    return {"core": core, "table": _table(trows, cols, heads), "rows": rows, "must_include": [str(rows[0][dim]), f"{rows[0][m]:,.2f}"],
            "focus": _focus_from(plan["subjects"]) or {dim: [rows[0][dim]]},
            "note": "Excludes stations whose state is not stated in the report." if dim == "state" else None}


def _lookup(plan, data, trace):
    metrics = plan["metrics"] or ["capacity_mw", "act", "prog"]
    df = _frame(data, plan["dataset"], plan["filters"])
    _step(trace, plan["dataset"], plan["filters"], [], metrics, len(df))
    scope = scope_text(plan["subjects"])
    if df.empty:
        return {"core": f"No records match {scope or 'that selection'} in the {plan['dataset'][:-1]}-level data.", "unavailable": True}
    vals = {m: _agg_series(df, m) for m in metrics}
    n = len(df)
    unit_word = "units" if plan["dataset"] == "units" else "stations"
    if plan["kind"] == "aggregate" and not plan["filters"]:
        scope_disp = f"all {n} monitored {unit_word}"
    else:
        scope_disp = scope or f"all {n} monitored {unit_word}"
    parts = []
    for m in metrics:
        v = vals[m]
        if m == "coal_days" and (isinstance(v, float) and np.isnan(v)):
            parts.append("coal stock is not reported (coal stock is given for some thermal stations only)")
        elif len(metrics) == 1:
            parts.append(fmt(v, m))
        else:
            parts.append(f"{label_of(m)} {fmt(v, m)}")
    if len(metrics) == 1:
        m0 = metrics[0]
        word = "Total " if METRICS[m0][2][0] == "sum" and plan["kind"] == "aggregate" and not plan["filters"] else ""
        core = f"{word}{label_of(m0)} for {scope_disp}: {parts[0]}." if word else f"{scope_disp[:1].upper() + scope_disp[1:]} — {label_of(m0)}: {parts[0]}."
    else:
        core = f"{scope_disp[:1].upper() + scope_disp[1:]} — " + "; ".join(parts) + "."
    if plan["dataset"] == "units":
        core += " (Unit-level data, thermal and nuclear units only.)"
    first = vals[metrics[0]]
    must = [] if (isinstance(first, float) and np.isnan(first)) else [f"{abs(first):,.2f}"]
    return {"core": core, "rows": [{m: _clean(v) for m, v in vals.items()}], "must_include": must,
            "focus": _focus_from(plan["subjects"]) or None}


def _compare(plan, data, trace):
    subj = plan["subjects"]
    dim = next((d for d in ("region", "state", "fuel", "sector", "station") if len(subj.get(d, [])) >= 2), None)
    if dim is None:
        dim = next((d for d in ("region", "state", "fuel", "sector", "station") if subj.get(d)), None)
    if dim is None or len(subj.get(dim, [])) < 2:
        return {"core": "Which two things should I compare (for example two regions, states or fuel types)?", "clarify": True}
    metrics = plan["metrics"]
    vals = subj[dim]
    filters = [f for f in plan["filters"] if f["column"] != dim] + [{"column": dim, "op": "in", "value": vals}]
    if dim == "station":
        rows = _query_rows(data, plan, dim, metrics, filters, trace, metrics[0], True)
        key = "name"
    else:
        rows = _query_groups(data, plan, dim, metrics, filters, trace, metrics[0], True)
        key = dim
    if len(rows) < 2:
        have = ", ".join(str(r[key]) for r in rows) or "none"
        return {"core": f"Only {len(rows)} of those has records in the data ({have}).", "unavailable": True, "rows": rows}
    m = metrics[0]
    a, b = rows[0], rows[1]
    diff = a[m] - b[m]
    core = (f"{display_name(dim, a[key])} is higher on {label_of(m)} at {fmt(a[m], m)} versus {fmt(b[m], m)} for "
            f"{display_name(dim, b[key])}, a difference of {fmt(abs(diff), m)}.") if len(rows) == 2 else \
        f"{display_name(dim, a[key])} is highest on {label_of(m)} at {fmt(a[m], m)}."
    if abs(diff) < 1e-9 and len(rows) == 2:
        core = f"{display_name(dim, a[key])} and {display_name(dim, b[key])} are equal on {label_of(m)} at {fmt(a[m], m)}."
    cols = [key] + metrics
    heads = [DIM_LABEL[dim].title()] + [f"{label_of(x).capitalize()} ({METRICS[x][1]})" for x in metrics]
    trows = [{**r, **{x: (f"{r[x]:,.2f}" if r.get(x) is not None else None) for x in metrics}} for r in rows]
    # compare in the order the user named them
    order = {v.lower(): i for i, v in enumerate(vals)}
    trows.sort(key=lambda r: order.get(str(r[key]).lower(), 99))
    return {"core": core, "table": _table(trows, cols, heads) if len(metrics) > 1 or True else None, "rows": rows,
            "must_include": [f"{a[m]:,.2f}", f"{b[m]:,.2f}"], "focus": {dim: list(vals)}}


def _count(plan, data, trace):
    filters = list(plan["filters"])
    df = _frame(data, plan["dataset"], filters)
    _step(trace, plan["dataset"], filters, [], ["rows"], len(df))
    scope = scope_text(plan["subjects"])
    word = "units" if plan["dataset"] == "units" else "stations"
    only_fuel = list(plan["subjects"].keys()) == ["fuel"] or [d for d, v in plan["subjects"].items() if v] == ["fuel"]
    core = (f"There are {len(df):,} {' and '.join(plan['subjects']['fuel'])} {word} in the report." if only_fuel
            else f"There are {len(df):,} {word}{_in_scope(scope)} in the report.")
    return {"core": core, "rows": [{"count": len(df)}],
            "must_include": [f"{len(df):,}"], "focus": _focus_from(plan["subjects"]) or None}


def _variance(plan, data, trace):
    filters = list(plan["filters"])
    df = _frame(data, plan["dataset"], filters)
    _step(trace, plan["dataset"], filters, [], ["prog", "act", "var"], len(df))
    scope = scope_text(plan["subjects"])
    if df.empty:
        return {"core": f"No records match {scope or 'that selection'}.", "unavailable": True}
    prog, act = float(df["prog"].sum()), float(df["act"].sum())
    var = act - prog
    ach = act / prog * 100 if prog else float("nan")
    direction = "below" if var < 0 else "above" if var > 0 else "equal to"
    core = (f"Actual generation{_in_scope(scope)} was {fmt(act, 'act')} against a plan of {fmt(prog, 'prog')}: "
            f"{fmt(abs(var), 'var')} {direction} plan ({ach:,.2f}% of plan).")
    short = df[df["var"] < 0]
    over = df[df["var"] > 0]
    n = len(df)
    word = "units" if plan["dataset"] == "units" else "stations"
    lines = [f"{len(short):,} of {n:,} {word} fell short (combined {fmt(abs(float(short['var'].sum())), 'var')}); "
             f"{len(over):,} exceeded plan (combined {fmt(float(over['var'].sum()), 'var')})."]
    rows = [{"actual": act, "planned": prog, "variance": var, "achievement_pct": ach}]
    table = None
    # where the shortfall sits: by region (or by fuel inside a single region), from the same filtered data
    split = "region" if len(plan["subjects"].get("region", [])) != 1 else "fuel"
    if split == "fuel" and len(plan["subjects"].get("fuel", [])) == 1:
        split = "state"
    if split == "state":
        df = df[df["state"] != "Not reported"]
    g = df.groupby(split).agg(prog=("prog", "sum"), act=("act", "sum"), var=("var", "sum")).reset_index().sort_values("var")
    if len(g) > 1:
        g["ach"] = g["act"] / g["prog"].where(g["prog"] > 0) * 100
        trows = [{split: r[split], "prog": f"{r['prog']:,.2f}", "act": f"{r['act']:,.2f}", "var": f"{r['var']:+,.2f}".replace("-", "−"),
                  "ach": ("—" if pd.isna(r["ach"]) else f"{r['ach']:,.2f}")} for _, r in g.iterrows()]
        table = _table(trows, [split, "prog", "act", "var", "ach"],
                       [DIM_LABEL[split].title(), "Planned (MU)", "Actual (MU)", "Variance (MU)", "Achievement (%)"])
    worst = df.nsmallest(3, "var")
    if len(worst) and float(worst.iloc[0]["var"]) < 0:
        lines.append("Largest station shortfalls: " + "; ".join(
            f"{r['name']} {fmt_signed(float(r['var']), 'var')}" for _, r in worst.iterrows() if r["var"] < 0) + ".")
    zero = df[(df["prog"] > 0) & (df["act"] == 0)]
    if len(zero):
        lines.append(f"{len(zero):,} {word} reported zero generation against a positive plan (planned {fmt(float(zero['prog'].sum()), 'prog')}).")
    out_total = float(df["out_mw"].sum())
    lines.append(f"The report lists {fmt(out_total, 'out_mw')} of capacity under outage, but it gives no operational reason for the generation gap itself, "
                 "so no cause is claimed.")
    return {"core": core, "detail": " ".join(lines), "table": table, "rows": rows,
            "must_include": [f"{abs(var):,.2f}"], "focus": _focus_from(plan["subjects"]) or None}


def _outage_causes(plan, data, trace):
    filters = [f for f in plan["filters"]] + [{"column": "level", "op": "eq", "value": "UNIT"}, {"column": "out_mw", "op": "gt", "value": 0}]
    df = _frame(data, "outages", filters)
    _step(trace, "outages", filters, [], ["out_mw"], len(df))
    scope = scope_text(plan["subjects"])
    if df.empty:
        return {"core": f"No unit-level outages are listed{_in_scope(scope)}.", "unavailable": True}
    total = float(df["out_mw"].sum())
    cnt = df["cause"].fillna("No remark reported").value_counts()
    cause_txt = ", ".join(f"{k} ({v})" for k, v in cnt.items())
    core = f"{len(df)} units{_in_scope(scope)} have capacity under outage, {fmt(total, 'out_mw')} in total. Causes in the report remarks: {cause_txt}."
    top = df.sort_values("out_mw", ascending=False).head(8)
    trows = [{"name": r["name"], "out": f"{r['out_mw']:,.2f}", "cause": r["cause"] or "No remark", "remarks": r["remarks"] or "—"} for _, r in top.iterrows()]
    return {"core": core, "table": _table(trows, ["name", "out", "cause", "remarks"], ["Unit", "Outage (MW)", "Cause category", "Remark in report"]),
            "rows": trows, "must_include": [f"{total:,.2f}"], "focus": _focus_from(plan["subjects"]) or None,
            "note": "Cause categories are derived from the report's free-text remarks; unit-level outage rows only (thermal and nuclear)."}
