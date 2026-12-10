"""Question understanding: plain English (+ conversation context) -> a structured query plan.

This is NOT a table of canned answers. The planner reads the question, resolves the entities it
mentions against the REAL region / state / fuel / sector / station names in the loaded data,
works out the metric(s), the grouping and the intent, and returns a plan. The plan is then run by
``executor.py`` with pandas. Follow-ups ("what about its capacity?", "and in the south?", "and the
lowest?") are resolved from the conversation context carried in ``ctx``.

When the planner cannot understand a question, it says so (``kind == "unknown"``) and the caller may
ask the language model for a plan, which is validated before use.
"""
from __future__ import annotations

import difflib
import re

# ----------------------------------------------------------------------------------------------
# Vocabulary: how people refer to the data's columns (this maps words -> schema, it holds no answers)
# ----------------------------------------------------------------------------------------------
METRIC_WORDS = {
    "act": {"generation", "generated", "generate", "generates", "generating", "generator", "produce", "produced",
            "produces", "producing", "production", "output", "actual", "electricity", "energy", "mu", "gwh",
            "supplied", "delivered"},
    "prog": {"planned", "plan", "programme", "program", "programmed", "target", "targets", "scheduled", "schedule",
             "budgeted"},
    "capacity_mw": {"capacity", "capacities", "installed", "mw", "megawatt", "megawatts", "monitored"},
    "out_mw": {"outage", "outages", "shutdown", "tripped", "forced"},
    "ach_pct": {"achievement", "achieved", "achieve", "performance", "performing", "performed", "perform"},
    "util_pct": {"utilisation", "utilization", "utilised", "utilized", "plf"},
    "coal_days": set(),  # handled by phrase ("coal stock")
    "var": {"shortfall", "shortfalls", "variance", "deficit", "surplus", "gap", "shortage"},
    "out_pct": set(),
}
WEAK_ACT = {"power"}  # "generated the most power" -> actual generation, only if nothing else names a metric

DIM_NOUNS = {
    "region": {"region", "regions", "regional"},
    "state": {"state", "states"},
    "station": {"station", "stations", "plant", "plants", "powerhouse", "powerhouses", "tps", "stps", "hps"},
    "unit": {"unit", "units"},
    "fuel": {"fuel", "fuels", "type", "types", "source", "sources", "technology", "technologies"},
    "sector": {"sector", "sectors", "ownership"},
}
DESC_WORDS = {"most", "highest", "top", "largest", "biggest", "maximum", "max", "best", "greatest", "leading",
              "higher", "more", "first", "topmost"}
ASC_WORDS = {"least", "lowest", "smallest", "minimum", "min", "worst", "fewest", "bottom", "lower", "less", "last"}
WHY_WORDS = {"why", "reason", "reasons", "cause", "causes", "explain", "explanation", "because"}
BELOW_WORDS = {"lower", "less", "below", "under", "short", "shortfall", "behind", "missed", "miss", "fell", "drop",
               "dropped", "lag", "lagged", "underperform", "underperformed", "higher", "above", "exceed", "exceeded",
               "over", "deficit", "gap", "variance", "difference"}
COMPARE_WORDS = {"compare", "comparison", "versus", "vs", "against", "between", "difference", "differ", "contrast"}
COUNT_WORDS = {"many", "count", "number"}
TOTAL_WORDS = {"total", "overall", "sum", "altogether", "nationwide", "national", "india", "country", "all"}
CONTRIB_WORDS = {"contribute", "contributed", "contributes", "contributing", "contribution", "contributors", "drove", "drive",
                 "driving", "within", "inside", "responsible", "behind", "make", "made"}
HIER = {"region": 0, "state": 1, "fuel": 2, "sector": 2, "station": 3, "unit": 4}
PRONOUNS = {"it", "its", "that", "this", "those", "these", "they", "them", "their", "there", "same", "one", "itself"}
ELLIPSIS_STARTS = ("and ", "what about", "how about", "also ", "same for", "now ", "then ", "what of", "and,")
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20}
ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "last": -1}

STOP = set("""a an the of in on at to for from by with and or but is are was were be been being do does did has have had
which what who whom whose how when where than then as me my us our you your i show tell give list please can could would
should will may might about into over under also just only really very any each every per across among today
currently now latest report reported data dataset figure figures value values number rank ranked ranking ranks
get find let know need want see look like thanks thank hello hi hey so if not no yes get got having""".split())

STATION_GENERIC = {"tps", "stps", "hps", "tpp", "ccpp", "ccgt", "gt", "gtps", "power", "limited", "ltd", "pvt", "plant",
                   "project", "station", "phase", "stage", "st", "i", "ii", "iii", "iv", "v", "vi", "extn", "exp", "expn",
                   "unit", "hep", "ph", "energy", "thermal", "hydro", "ps", "pss", "of", "and", "the", "a", "new",
                   "super", "stn", "dg", "gas", "diesel", "co", "company", "corp", "corporation", "private", "india"}

STATE_ALIASES = {"orissa": "odisha", "j and k": "jammu and kashmir", "jammu kashmir": "jammu and kashmir",
                 "tamilnadu": "tamil nadu", "bengal": "west bengal", "uttarakhand": "uttarakhand",
                 "pondicherry": "puducherry", "mp": None, "up": None}

FUEL_PATTERNS = [
    ("Thermal", r"\b(thermal|coal(?! stock)(?! days)|lignite)\b"),
    ("Hydro", r"\b(hydro|hydroelectric|hydel|hydropower)\b"),
    ("Nuclear", r"\b(nuclear|atomic)\b"),
    ("Gas (GT)", r"\b(gas|gt|gas turbine|ccgt|ccpp)\b"),
    ("Diesel (DG)", r"\b(diesel|dg)\b"),
]
REGION_PATTERNS = [
    ("North Eastern", r"\b(north eastern|north east|northeastern|northeast|ne region)\b"),
    ("Northern", r"\b(northern|north)\b"),
    ("Southern", r"\b(southern|south)\b"),
    ("Eastern", r"\b(eastern|east)\b"),
    ("Western", r"\b(western|west)\b"),
]
SECTOR_PATTERNS = [
    ("State Sector", r"\b(state sector|state owned|state run|state government)\b"),
    ("Central Sector", r"\b(central sector|central|centre|centrally)\b"),
    ("Private Sector", r"\b(private|pvt|privately)\b"),
]

UNAVAILABLE_TOPICS = {
    "price": "prices or tariffs", "prices": "prices or tariffs", "tariff": "prices or tariffs", "tariffs": "prices or tariffs",
    "cost": "costs or tariffs", "revenue": "revenue", "demand": "demand data", "forecast": "forecasts",
    "solar": "solar or wind plant data", "wind": "solar or wind plant data", "renewable": "solar or wind plant data",
    "renewables": "solar or wind plant data", "weather": "weather data", "emissions": "emissions data",
    "trend": "historical time series (only one report day is loaded)", "history": "historical time series (only one report day is loaded)",
    "historical": "historical time series (only one report day is loaded)", "yesterday": "other days (only one report day is loaded)",
    "tomorrow": "forecasts",
}
DEFAULT_COMPARE_METRICS = ["act", "prog", "ach_pct", "capacity_mw", "out_mw"]


def tokens(text):
    t = str(text).lower().replace("&", " and ").replace("-", " ").replace("_", " ")
    return re.findall(r"[a-z0-9]+(?:\.[0-9]+)?|%", t)


def norm(text):
    return " ".join(tokens(text))


def _remove(t, span):
    return t[:span[0]] + " " + t[span[1]:]


# ----------------------------------------------------------------------------------------------
# Entity resolution against the real data
# ----------------------------------------------------------------------------------------------
class Resolver:
    def __init__(self, catalog):
        self.cat = catalog
        self.states = {norm(s): s for s in catalog["states"]}
        for alias, target in STATE_ALIASES.items():
            if target and target in self.states:
                self.states[alias] = self.states[target]
        self.stations = []
        for r in catalog["stations"]:
            toks = tokens(r["station"])
            distinct = [w for w in toks if w not in STATION_GENERIC and not w.isdigit()] or toks
            self.stations.append({"name": r["station"], "tokens": toks, "distinct": set(distinct), "rec": r})
        self.vocab = (set().union(*METRIC_WORDS.values()) | set().union(*DIM_NOUNS.values()) | DESC_WORDS | ASC_WORDS |
                      WHY_WORDS | BELOW_WORDS | COMPARE_WORDS | COUNT_WORDS | TOTAL_WORDS | PRONOUNS | WEAK_ACT | STOP |
                      set(NUMBER_WORDS) | set(ORDINALS) |
                      {"coal", "stock", "days", "fy", "ytd", "year", "financial", "far", "mu", "mw", "percent", "pct",
                       "percentage", "ratio", "rate", "average", "mean", "avg", "region", "state", "wise", "bigger",
                       "smaller", "perform", "doing", "going", "compared", "out", "service", "down", "running", "idle",
                       "how", "much", "many", "relative", "share", "contribution", "compare", "list", "all", "overall",
                       "tell", "give", "show", "reason", "history", "trend", "price", "demand", "forecast", "solar",
                       "wind", "tariff", "cost", "revenue"} | CONTRIB_WORDS | {
                          "contributed", "plants", "producing", "figure", "figures", "performing", "doing", "biggest",
                          "figure", "stations", "show", "thanks", "data", "available", "details", "info", "information",
                          "regarding", "overview", "summary", "tell", "known", "output", "negative", "positive",
                          "reported", "recorded", "running", "monitored", "daily", "yesterday", "latest"})

    def extract(self, text):
        """Return (entities, remaining_text). entities: dict dim -> list of canonical values."""
        t = " " + norm(text) + " "
        ents = {"region": [], "state": [], "fuel": [], "sector": [], "station": []}
        spans = []
        # states (longest phrase first) - before regions, so "West Bengal" is not read as the Western region
        for phrase in sorted(self.states, key=len, reverse=True):
            m = re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", t)
            if m:
                val = self.states[phrase]
                if val not in ents["state"]:
                    ents["state"].append(val)
                t = _remove(t, m.span())
        # sector phrases before the word "state" is taken as a dimension noun
        for val, pat in SECTOR_PATTERNS:
            m = re.search(pat, t)
            if m and not (val == "Central Sector" and re.search(r"\bcentral\b", t) and False):
                if val not in ents["sector"] and val in self.cat["sectors"]:
                    ents["sector"].append(val)
                t = _remove(t, m.span()) if m else t
        for val, pat in REGION_PATTERNS:
            for m in list(re.finditer(pat, t)):
                if val not in ents["region"]:
                    ents["region"].append(val)
            t = re.sub(pat, " ", t)
        for val, pat in FUEL_PATTERNS:
            if re.search(pat, t):
                if val in self.cat["fuels"] and val not in ents["fuel"]:
                    ents["fuel"].append(val)
                # keep fuel words in the text so "hydro stations" still reads as a station noun phrase
        return ents, t

    def match_stations(self, text, limit_to=None):
        """Find station names mentioned in text. Returns (matches, candidates).

        matches: list of full-confidence station names. candidates: ambiguous partial matches (>1)."""
        q = [w for w in tokens(text) if w not in self.vocab and len(w) >= 3 and not w.isdigit()]
        q = [w for w in q if w not in {"thermal", "hydro", "nuclear", "gas", "diesel"}]
        if not q:
            return [], []
        pool = self.stations if not limit_to else [s for s in self.stations if s["name"] in limit_to]
        qset = set(q)
        scored = []
        all_d = set().union(*(s["distinct"] for s in pool)) if pool else set()
        fuzzy = {}
        for w in q:
            if w in all_d or len(w) < 5:
                continue
            close = difflib.get_close_matches(w, list(all_d), n=1, cutoff=0.86)
            if close:
                fuzzy[w] = close[0]
        qeff = {fuzzy.get(w, w) for w in qset}
        for s in pool:
            hit = s["distinct"] & qeff
            if not hit:
                continue
            coverage = len(hit) / len(s["distinct"])
            scored.append((coverage, len(hit), s))
        if not scored:
            return [], []
        # full coverage: every distinctive token of the station name was mentioned
        full = [x for x in scored if x[0] == 1.0]
        if full:
            best = max(x[1] for x in full)
            names = [x[2]["name"] for x in full if x[1] == best]
            return names, []
        best_hits = max(x[1] for x in scored)
        cands = [x for x in scored if x[1] == best_hits]
        best_cov = max(x[0] for x in cands)
        top = [x[2]["name"] for x in cands if x[0] == best_cov] if len(cands) > 1 else [cands[0][2]["name"]]
        if len(top) == 1:
            return top, []
        return [], sorted(x[2]["name"] for x in cands)[:8]


# ----------------------------------------------------------------------------------------------
# The planner
# ----------------------------------------------------------------------------------------------
def new_ctx():
    return {"focus": {}, "last": None, "pending": None}


def _has_any(toks, words):
    return any(w in words for w in toks)


def _number_limit(toks):
    for i, w in enumerate(toks):
        n = NUMBER_WORDS.get(w) or (int(w) if w.isdigit() and 0 < int(w) <= 50 else None)
        if n and i > 0 and toks[i - 1] in {"top", "bottom", "first", "lowest", "highest", "best", "worst"}:
            return n
        if n and i + 1 < len(toks) and toks[i + 1] in {"stations", "units", "states", "regions", "plants", "sectors",
                                                      "fuels", "types"}:
            return n
        if w == "top" and i + 1 < len(toks):
            nxt = toks[i + 1]
            n2 = NUMBER_WORDS.get(nxt) or (int(nxt) if nxt.isdigit() else None)
            if n2:
                return min(n2, 50)
    return None


def _metrics_from(text, toks):
    t = " " + " ".join(toks) + " "
    found = []

    def add(m):
        if m not in found:
            found.append(m)

    if re.search(r"\bcoal (stock|days|inventory)\b|\bdays of coal\b|\bcoal stock\b", t):
        add("coal_days")
    if re.search(r"\b(fy|ytd|year to date|financial year|so far this year|this fy)\b", t):
        add("fy_ach_pct" if _has_any(toks, METRIC_WORDS["ach_pct"]) else "fy_act")
    if re.search(r"\b(outage|outages) (percentage|percent|pct|%|share|ratio)\b|\b(percentage|percent|share) (of )?(capacity )?(under|on|in) outage\b", t):
        add("out_pct")
    if "out of service" in t or "under outage" in t or "on outage" in t:
        add("out_mw")
    for m, words in METRIC_WORDS.items():
        if any(w in words for w in toks):
            add(m)
    # a derived measure named explicitly ("generation variance", "generation achievement") is the measure asked for;
    # the generic word "generation" only qualifies it
    for specific in ("var", "ach_pct", "util_pct"):
        if specific in found:
            found = [specific] + [m for m in found if m not in (specific, "act", "prog")] if not (
                "prog" in found and "act" in found and specific == "ach_pct") else [specific, "act", "prog"]
            break
    return found


def parse(question, resolver, ctx=None):
    """Return a plan dict. Never raises on odd input."""
    ctx = ctx or new_ctx()
    q = str(question or "").strip()
    toks = tokens(q)
    plan = {"kind": "unknown", "dataset": "stations", "filters": [], "group_by": [], "metrics": [], "desc": True,
            "limit": None, "subjects": {}, "question": q, "message": None, "candidates": [], "inherited": [],
            "dim": None}
    if not toks:
        plan.update(kind="clarify", message="Please type a question about the power data.")
        return plan

    ents, remaining = resolver.extract(q)
    missing = sorted({UNAVAILABLE_TOPICS[w] for w in toks if w in UNAVAILABLE_TOPICS})
    if missing:
        plan.update(kind="unsupported", message="This report does not include " + " or ".join(missing) +
                    ". It covers daily generation, capacity, planned vs actual output and outages for monitored stations and units.")
        return plan

    # --- answer to a pending clarification ("which Mundra?") -----------------------------------------
    pend = ctx.get("pending")
    if pend and pend.get("candidates"):
        chosen = None
        m_ord = [ORDINALS[w] for w in toks if w in ORDINALS]
        names = pend["candidates"]
        hits, _ = resolver.match_stations(q, limit_to=set(names))
        if len(hits) == 1:
            chosen = hits[0]
        elif m_ord:
            idx = m_ord[0]
            chosen = names[idx - 1] if idx > 0 and idx <= len(names) else (names[-1] if idx == -1 else None)
        elif len(toks) <= 3:
            for n in names:  # "I-II", "iii" etc. - pick the candidate that contains all of the user's tokens
                if all(w in tokens(n) for w in toks):
                    chosen = n
                    break
        if chosen:
            old = dict(pend["plan"])
            old["subjects"] = {**old.get("subjects", {}), "station": [chosen]}
            old["candidates"] = []
            old["message"] = None
            old["kind"] = old.get("kind_after", "lookup")
            if not old.get("metrics"):
                old["metrics"] = ["capacity_mw", "act", "prog"]
            old["filters"] = _filters_from(old["subjects"])
            old["resolved_from_clarification"] = True
            return old

    # --- station mentions ---------------------------------------------------------------------------
    dim_nouns_present = {d for d, words in DIM_NOUNS.items() if any(w in words for w in toks)}
    remaining_text = " ".join(w for w in tokens(remaining))
    st_match, st_cands = resolver.match_stations(remaining_text)
    ents["station"] = st_match
    low_t = " " + " ".join(toks) + " "
    # "state" as a dimension noun only if it was not part of "state sector"
    if "state" in dim_nouns_present or "states" in dim_nouns_present:
        if re.search(r"\bstate (sector|owned|run|government)\b", low_t) and not re.search(r"\bstates\b|\bwhich state\b|\bby state\b|\beach state\b|\bper state\b", low_t):
            dim_nouns_present.discard("state")
    if "sector" in dim_nouns_present and re.search(r"\b(state|central|private) sector\b", low_t) and not re.search(r"\b(which|each|by|per|every) sector\b|\bsectors\b", low_t):
        dim_nouns_present.discard("sector")
    # a bare fuel word acts as a type noun only when the user is asking "which type/fuel"
    wants_fuel_dim = "fuel" in dim_nouns_present

    metrics = _metrics_from(q, toks)
    if not metrics and _has_any(toks, WEAK_ACT):
        metrics = ["act"]
    # "performance" + generation words -> keep both, achievement first
    if "ach_pct" in metrics and "act" in metrics and not re.search(r"\b(achievement|achieved)\b", low_t):
        metrics = [m for m in metrics if m != "act"] + ["act"] if False else metrics

    is_why = _has_any(toks, WHY_WORDS) or low_t.strip().startswith("how come")
    below = _has_any(toks, BELOW_WORDS)
    has_prog_ref = "prog" in metrics or bool(re.search(r"\b(plan|planned|programme|program|target|expected)\b", low_t))
    compare_cue = _has_any(toks, COMPARE_WORDS - {"against", "between"}) or bool(re.search(r"\b(vs|versus)\b", low_t)) or \
        bool(re.search(r"\bbetween\b.+\band\b", low_t)) or bool(re.search(r"\b(difference|differ)\b", low_t))
    desc = _has_any(toks, DESC_WORDS)
    asc = _has_any(toks, ASC_WORDS)
    # "lower/higher/less/more ... than" is a comparison phrase, not a superlative
    if re.search(r"\b(lower|higher|less|more|below|above)\b (than|then)\b", low_t) or "than planned" in low_t:
        desc = asc = False
    superlative = (desc or asc) and not (desc and asc and not _has_any(toks, {"top", "bottom"}))
    if desc and asc:
        asc = _has_any(toks, {"bottom", "lowest", "least", "smallest", "worst", "fewest"})
        desc = not asc
    limit = _number_limit(toks)
    is_count = ("how many" in low_t or _has_any(toks, {"count"}) or "number of" in low_t)

    explicit_scope = {d: v for d, v in ents.items() if v}
    has_explicit = bool(explicit_scope)
    pron = _has_any(toks, PRONOUNS) and not re.search(r"\bthat (generated|has|had|is|was|produced|recorded)\b", low_t) or \
        bool(re.search(r"\b(that|this) (station|region|state|plant|unit|one)\b|\bthe (same|former|latter)\b", low_t))
    ellipsis = low_t.strip().startswith(ELLIPSIS_STARTS) or bool(re.match(r"^\s*(and|also|what about|how about)\b", low_t))
    last = ctx.get("last")
    focus = ctx.get("focus") or {}

    # which dimension is the user asking about ("which region", "each state", "top 10 stations")?
    dim = None
    for d in ("unit", "station", "region", "state", "fuel", "sector"):
        if d in dim_nouns_present:
            dim = d
            break
    if dim == "unit" and "station" in dim_nouns_present and not re.search(r"\bunits?\b", low_t):
        dim = "station"

    # ---------------- kind ----------------
    kind = None
    # outage causes ("why are units out of service")
    outage_ctx = bool(re.search(r"\b(outage|outages|out of service|shut down|tripped|forced out|not running)\b", low_t))
    if (is_why or "remarks" in toks) and outage_ctx:
        kind = "outage_causes"
    elif is_why and (below or has_prog_ref or "act" in metrics or "ach_pct" in metrics):
        kind = "variance"
    elif is_why and not metrics:
        kind = "variance" if (below or has_prog_ref) else None
    elif "var" in metrics and not compare_cue and not (superlative or limit) and not dim:
        kind = "variance_value"
    n_ent_values = sum(len(v) for d, v in explicit_scope.items() if d != "station" or True)
    multi_dim = [d for d, v in explicit_scope.items() if len(v) >= 2]
    if kind is None and (len(multi_dim) >= 1 or (compare_cue and n_ent_values >= 2)):
        kind = "compare"
    if kind is None and is_count:
        kind = "count"
    # superlative / ranking
    if kind is None and (superlative or limit):
        kind = "rank"
    total_cue = _has_any(toks, {"total", "overall", "sum", "combined", "altogether"}) and not \
        _has_any(toks, {"each", "every", "per", "by", "wise", "which", "list", "breakdown"})
    if kind is None and dim and not total_cue and not (has_explicit and not _has_any(toks, {"which", "each", "every", "per", "by", "wise"})):
        if metrics or _has_any(toks, {"which", "each", "every", "per", "by", "wise", "all"}):
            kind = "breakdown"
    if kind is None and (has_explicit or pron) and (metrics or st_cands):
        kind = "lookup"
    if kind is None and has_explicit and not metrics and not is_why:
        kind = "lookup"
    if kind is None and metrics:
        kind = "aggregate"
    if kind is None and ("generation" in low_t or "overview" in low_t or "summary" in low_t or "summarise" in low_t or "summarize" in low_t):
        kind = "aggregate"

    # "Which stations are below plan in Gujarat?" -> stations with negative variance, most negative first
    force_negative = False
    if not is_why and dim in ("station", "unit") and re.search(
            r"\b(below|under|short of|missed|behind|underperform\w*|fell short|falling short)\b.{0,25}\b(plan|planned|programme|program|target)\b|\bshortfalls?\b", low_t):
        force_negative = True
        metrics = ["var"]
        kind = "rank"
        limit = limit or 10
    elif kind in ("lookup", "aggregate") and dim in ("station", "unit") and re.search(r"\b(list|show all|all the)\b", low_t):
        kind = "breakdown"
    # ---------------- follow-up resolution ----------------
    inherited = []
    subjects = {d: list(v) for d, v in explicit_scope.items()}
    national = _has_any(toks, TOTAL_WORDS - {"all"}) and not pron
    follow = bool(last) and not national and (pron or ellipsis or
                                              (not has_explicit and not dim and not metrics and (superlative or limit)))
    if follow and not metrics and last and last.get("kind") in ("rank", "breakdown", "compare", "variance", "count") and \
            kind in (None, "lookup", "aggregate") and (ellipsis or (has_explicit and not pron)):
        kind = last["kind"]
        metrics = list(last.get("metrics") or [])
        dim = dim or last.get("dim")
        limit = limit or last.get("limit")
        desc = last.get("desc", True)
        asc = not desc
        for d, v in (last.get("subjects") or {}).items():
            if d not in subjects and d != dim and not (kind == "compare" and d == "station"):
                subjects[d] = list(v)
                inherited.append(d)
    elif follow:
        if pron or (kind in (None, "lookup", "aggregate") and not has_explicit and not dim):
            for d, v in focus.items():
                if d not in subjects and v:
                    subjects[d] = list(v)
                    inherited.append(d)
        if kind is None or (kind in ("aggregate",) and (pron or ellipsis)):
            # ellipsis ("and in the south?", "what about hydro?", "and the lowest?") - re-run the last analysis
            if last and last.get("kind") in ("rank", "breakdown", "compare", "lookup", "aggregate", "count", "variance", "variance_value"):
                kind = last["kind"]
                if not metrics:
                    metrics = list(last.get("metrics") or [])
                if dim is None:
                    dim = last.get("dim")
                if limit is None:
                    limit = last.get("limit")
                if not superlative and kind == "rank":
                    desc = last.get("desc", True)
                for d, v in (last.get("subjects") or {}).items():
                    if d not in subjects and d not in ("station",) or (d == "station" and not has_explicit and not pron and last["kind"] != "rank"):
                        if d not in subjects:
                            subjects[d] = list(v)
                            inherited.append(d)
                if kind == "compare" and len(explicit_scope) and not multi_dim:
                    # "and in the south?" after a comparison -> keep the comparison, narrow it
                    pass
        elif kind in ("rank", "breakdown") and last:
            # "and in the south?" with a superlative: keep earlier filters/metric
            if not metrics:
                metrics = list(last.get("metrics") or [])
            if dim is None:
                dim = last.get("dim")
            for d, v in (last.get("subjects") or {}).items():
                if d not in subjects and d != dim:
                    subjects[d] = list(v)
                    inherited.append(d)
    if kind in ("rank", "breakdown") and last and last.get("kind") not in ("rank", "breakdown") and not _metrics_from(q, toks) \
            and not _has_any(toks, WEAK_ACT):
        metrics = []   # a new ranking defaults to actual generation rather than the metric of a one-off lookup
    # "Which stations contributed most?" right after a region answer -> stay inside that region
    if (last and not has_explicit and not follow and dim and focus and kind in ("rank", "breakdown") and
            (_has_any(toks, CONTRIB_WORDS) or re.search(r"\b(there|inside|within|in it|of it)\b", low_t))):
        fdims = [d for d in focus if focus[d]]
        if fdims and HIER.get(dim, 9) > min(HIER.get(d, 9) for d in fdims):
            for d in fdims:
                if d != dim:
                    subjects[d] = list(focus[d])
                    inherited.append(d)
    negative = force_negative or bool(re.search(r"\bnegative\b|\bshort ?falls?\b|\bbelow (plan|programme|target)\b|\bunder ?perform", low_t))
    # an entity of the dimension being ranked is a candidate list, not a filter: "which of Northern/Southern is largest"
    if kind == "rank" and dim and len(subjects.get(dim, [])) >= 2 and dim != "station":
        pass

    if kind in ("lookup", "aggregate") and any(len(v) >= 2 for v in subjects.values()) and \
            not _has_any(toks, {"total", "combined", "together", "sum", "altogether"}):
        kind = "compare"
    # entities named for a station but ambiguous -> ask
    if st_cands and not subjects.get("station") and not subjects.get("state"):
        plan.update(kind="clarify", candidates=st_cands, subjects=subjects, metrics=metrics, dim=dim,
                    message="Which station do you mean: " + "; ".join(st_cands[:6]) + "?")
        plan["kind_after"] = kind if kind in ("lookup", "rank", "aggregate") else "lookup"
        plan["kind_after"] = "lookup"
        return plan

    # metric defaults
    if not metrics:
        if kind in ("rank", "breakdown") and kind:
            metrics = ["act"]
        elif kind == "compare":
            metrics = list(DEFAULT_COMPARE_METRICS)
        elif kind == "lookup":
            metrics = ["capacity_mw", "act", "prog"] if (inherited == [] and has_explicit) else ["act"]
        elif kind == "aggregate":
            metrics = ["act"]
    # "largest station" (no generation word) means capacity
    if kind == "rank" and not any(m in metrics for m in ("act",)) and superlative and not metrics:
        metrics = ["capacity_mw"]
    if kind == "rank" and re.search(r"\b(largest|biggest|smallest)\b", low_t) and not (_has_any(toks, METRIC_WORDS["act"]) or _has_any(toks, WEAK_ACT)):
        if not _has_any(toks, METRIC_WORDS["out_mw"]) and "capacity_mw" not in metrics:
            metrics = ["capacity_mw"]
    # "worst" for outage-type metrics means the highest
    if superlative and "worst" in toks and metrics and metrics[0] in ("out_mw", "out_pct"):
        desc, asc = True, False
    if kind == "rank" and dim is None:
        dim = "station"
    if kind == "breakdown" and dim is None:
        dim = "region"
    if kind == "rank" and limit is None:
        plural = bool(re.search(r"\b(stations|units|regions|states|plants|sectors|fuels|types)\b", low_t)) and not \
            re.search(r"\b(which|what) (station|unit|region|state|plant|sector|fuel|type)\b", low_t)
        limit = 5 if (plural and not re.search(r"\b(top|bottom)\b", low_t)) else (10 if "top" in toks or "bottom" in toks else 1)
    if kind == "rank" and not (desc or asc) and not (ctx.get("last") and follow):
        desc = True

    dataset = "stations"
    if dim == "unit" or (re.search(r"\bunits?\b", low_t) and dim in (None, "unit")):
        dataset = "units"
    if kind == "outage_causes":
        dataset = "outages"

    plan.update(kind=kind or "unknown", dataset=dataset, metrics=metrics, desc=(not asc) if superlative or kind == "rank" else True,
                limit=limit, subjects=subjects, dim=dim, inherited=inherited, group_by=[dim] if dim else [])
    if kind == "rank":
        plan["desc"] = bool(desc) if (desc or asc) else True
        if asc and not desc:
            plan["desc"] = False
    plan["filters"] = _filters_from(subjects, dim if kind in ("rank", "breakdown") else None)
    plan["negative"] = False
    if kind == "rank" and negative and metrics and metrics[0] == "var":
        plan["negative"] = True          # "highest negative variance" = most negative first, only stations below plan
        plan["desc"] = False

    # a name we could not find in the data (e.g. "How much did Foobar generate?")
    leftovers = [w for w in tokens(remaining_text) if w not in resolver.vocab and len(w) >= 4 and not w.isdigit()]
    unknown_names = [w for w in leftovers if w not in {"thermal", "hydro", "nuclear", "diesel"}]
    if unknown_names and not has_explicit and not inherited and not st_match and not st_cands and \
            (kind in ("lookup", "aggregate") or (dim in ("station", "unit") and kind in ("rank", "breakdown") and not superlative and not limit)):
        plan["unmatched"] = unknown_names[:3]
    return plan


def _filters_from(subjects, skip_dim=None):
    filters = []
    for d in ("region", "state", "fuel", "sector", "station"):
        vals = subjects.get(d) or []
        if not vals or d == skip_dim and False:
            continue
        col = d
        filters.append({"column": col, "op": "eq" if len(vals) == 1 else "in", "value": vals[0] if len(vals) == 1 else vals})
    return filters
