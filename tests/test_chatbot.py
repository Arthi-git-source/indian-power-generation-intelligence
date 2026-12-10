"""Tests for the AI Assistant: planner, Python calculations, AI Horde client and API behaviour.

No internet and no API key are needed: AI Horde is simulated by tests/fake_horde.py.
Works with pytest (`pytest -q`) or without it (`python tests/run_tests.py`).
"""
import contextlib
import os
import sys
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
sys.path.insert(0, str(Path(__file__).parent))
import fake_horde  # noqa: E402
import server  # noqa: E402
from chatbot import llm, planner  # noqa: E402
from chatbot.data_layer import DataLayer  # noqa: E402
from chatbot.routes import Analyst, answer_question  # noqa: E402

PROC = server.PROC
ST = pd.read_csv(PROC / "station_level.csv")
UN = pd.read_csv(PROC / "unit_level.csv")
OU = pd.read_csv(PROC / "outage_events.csv")
_ANALYST = Analyst(DataLayer(PROC, server.prep, server._chat_meta))


@contextlib.contextmanager
def horde(mode="ok", **env):
    """Point the assistant at the fake AI Horde server (or any env override) for the duration of a test."""
    srv, url = fake_horde.start()
    fake_horde.MODE.update(mode=mode, calls=[])
    base = {"AI_HORDE_URL": url, "AI_HORDE_COOLDOWN": "0", "AI_HORDE_RETRY_WAIT": "0", "AI_HORDE_TIMEOUT": "20"}
    base.update(env)
    with mock.patch.dict(os.environ, base):
        os.environ.pop("OPENAI_API_KEY", None)
        llm.reset_state()
        try:
            yield url
        finally:
            srv.shutdown()
            llm.reset_state()


@contextlib.contextmanager
def no_network():
    with mock.patch.dict(os.environ, {"AI_HORDE_URL": "http://127.0.0.1:9/v1/chat/completions", "AI_HORDE_COOLDOWN": "0",
                                      "AI_HORDE_RETRY_WAIT": "0"}):
        llm.reset_state()
        yield
        llm.reset_state()


def chat(*questions):
    """Ask questions in sequence (history preserved like the dashboard does). Returns list of responses."""
    hist, out = [], []
    for q in questions:
        hist.append({"role": "user", "content": q})
        r = answer_question(_ANALYST, hist)
        out.append(r)
        hist.append({"role": "assistant", "content": r["answer"]})
    return out


def fm(v):
    return f"{v:,.2f}"


# ------------------------------------------------------------------ project data
def test_dataset_counts_and_totals_match_the_brief():
    assert (len(ST), len(UN), len(OU)) == (532, 679, 333)
    assert round(ST.monitored_capacity_mw.sum(), 2) == 311964.53
    assert round(ST.today_actual_mu.sum(), 2) == 4235.14
    assert round(ST.today_program_mu.sum(), 2) == 4384.46


def test_helper_columns_have_the_intended_meaning():
    st = _ANALYST.data.frames["stations"]
    assert abs((st["var"] - (st["act"] - st["prog"])).abs().max()) < 1e-9
    assert abs((st["cap_mu_day"] - st["capacity_mw"] * 0.024).abs().max()) < 1e-9
    assert abs(ST.generation_variance_mu.sum() - st["var"].sum()) < 0.01  # agrees with the CEA-derived column


# ------------------------------------------------------------------ answers calculated from the data
def test_region_with_most_generation_is_calculated_not_hardcoded():
    truth = ST.groupby("region").today_actual_mu.sum()
    for q in ["Which region generated the most power?", "which region produces the highest electricity output",
              "Region with maximum actual generation?", "what's the top region by generation in MU",
              "tell me the region that generated the biggest amount of power"]:
        with no_network():
            r = chat(q)[0]
        assert r["kind"] == "rank", (q, r["answer"])
        assert truth.idxmax().title() in r["answer"] and fm(truth.max()) in r["answer"], (q, r["answer"])
        assert "MU" in r["answer"]
    with no_network():
        assert chat("Which region has the lowest generation?")[0]["answer"].startswith("North Eastern region")
        assert fm(truth.min()) in chat("Which region has the lowest generation?")[0]["answer"]


def test_station_ranking_uses_station_level_data():
    top = ST.loc[ST.today_actual_mu.idxmax()]
    with no_network():
        r = chat("Which station generated the most?")[0]
    assert top.station in r["answer"] and fm(top.today_actual_mu) in r["answer"]
    with no_network():
        r = chat("top 3 stations by generation")[0]
    for _, row in ST.nlargest(3, "today_actual_mu").iterrows():
        assert row.station in r["answer"]


def test_total_capacity_is_station_level_only_no_double_count():
    with no_network():
        a = chat("What is the total installed capacity?")[0]["answer"]
    assert fm(ST.monitored_capacity_mw.sum()) in a and "MW" in a
    assert fm(ST.monitored_capacity_mw.sum() + UN.monitored_capacity_mw.sum()) not in a


def test_unit_questions_use_unit_dataset_and_say_so():
    with no_network():
        a = chat("How many units are there?")[0]["answer"]
    assert "679" in a and "units" in a
    with no_network():
        a = chat("total capacity of units")[0]["answer"]
    assert fm(UN.monitored_capacity_mw.sum()) in a
    with no_network():
        a = chat("hydro units capacity")[0]["answer"]
    assert "thermal and nuclear" in a


def test_outage_causes_use_unit_rows_only():
    unit_rows = OU[OU.record_level == "UNIT"]
    with no_network():
        a = chat("Which units are out of service and why?")[0]["answer"]
    assert f"{len(unit_rows[unit_rows.capacity_under_outage_mw > 0])} units" in a
    assert fm(unit_rows.capacity_under_outage_mw.sum()) in a


def test_comparison_of_two_regions():
    g = ST.groupby("region").agg(act=("today_actual_mu", "sum"), cap=("monitored_capacity_mw", "sum"))
    with no_network():
        a = chat("Compare Northern and Southern regions.")[0]["answer"]
    for reg in ("NORTHERN", "SOUTHERN"):
        assert fm(g.loc[reg, "act"]) in a and fm(g.loc[reg, "cap"]) in a
    with no_network():
        a = chat("Compare thermal vs hydro achievement against programme")[0]["answer"]
    t, h = ST[ST.plant_type.isin(["THERMAL"])], ST[ST.plant_type == "HYDRO"]
    assert fm(t.today_actual_mu.sum() / t.today_program_mu.sum() * 100) in a
    assert fm(h.today_actual_mu.sum() / h.today_program_mu.sum() * 100) in a


def test_variance_explanation_uses_data_and_invents_no_cause():
    var = ST.today_actual_mu.sum() - ST.today_program_mu.sum()
    with no_network():
        a = chat("Why was actual generation lower than planned?")[0]["answer"]
    assert fm(abs(var)) in a and "below plan" in a
    assert "no operational reason" in a and "caused by" not in a


def test_most_negative_variance_stations():
    d = ST.assign(v=ST.today_actual_mu - ST.today_program_mu).nsmallest(3, "v")
    with no_network():
        r = chat("Which stations have the highest negative generation variance?")[0]
    assert r["kind"] == "rank"
    for s in d.station:
        assert s in r["answer"]
    assert fm(abs(d.v.iloc[0])) in r["answer"]


# ------------------------------------------------------------------ conversation context
def test_followups_region_then_stations_then_its_capacity():
    with no_network():
        a1, a2, a3, a4 = chat("Which region generated the most power?", "Which stations contributed most?",
                              "What about its capacity?", "Show me the top five stations in that region")
    west = ST[ST.region == "WESTERN"]
    assert "Western" in a1["answer"] and fm(west.today_actual_mu.sum()) in a1["answer"]
    for s in west.nlargest(5, "today_actual_mu").station:        # stays inside Western, ranked by generation
        assert s in a2["answer"] and s in a4["answer"]
    assert ST.nlargest(1, "today_actual_mu").station.iloc[0] in a2["answer"]
    assert fm(west.monitored_capacity_mw.sum()) in a3["answer"] and "Western" in a3["answer"]   # "its" = Western region


def test_its_refers_to_the_station_after_a_station_answer():
    top = ST.loc[ST.today_actual_mu.idxmax()]
    with no_network():
        a1, a2 = chat("Which station generated the most?", "What about its capacity?")
    assert top.station in a2["answer"] and fm(top.monitored_capacity_mw) in a2["answer"]


def test_ellipsis_and_flipped_superlative():
    with no_network():
        a = chat("Which region generated the most power?", "and the lowest?")[1]["answer"]
    assert a.startswith("North Eastern")
    with no_network():
        a = chat("Which state generated the most?", "and in the south?")[1]["answer"]
    south = ST[ST.region == "SOUTHERN"].groupby("state").today_actual_mu.sum()
    assert south.idxmax().title() in a and fm(south.max()) in a


def test_new_standalone_question_is_not_polluted_by_earlier_context():
    with no_network():
        a = chat("Which region generated the most power?", "What is the total installed capacity?")[1]["answer"]
    assert fm(ST.monitored_capacity_mw.sum()) in a


def test_ambiguous_station_asks_once_then_resolves():
    with no_network():
        a1, a2 = chat("Tell me about Mundra", "the first one")
    assert "Which station" in a1["answer"] and a1["kind"] == "clarify"
    assert "ADANI POWER LIMITED MUNDRA TPP - I & II" in a2["answer"]


def test_missing_information_is_stated_clearly():
    with no_network():
        assert "does not include prices" in chat("what is the price of electricity")[0]["answer"]
        assert "could not find" in chat("Foobar station generation")[0]["answer"]
        assert "does not include" in chat("show me solar plants")[0]["answer"]


# ------------------------------------------------------------------ AI Horde client
def test_horde_request_shape_and_faithful_wording_is_used():
    with horde("ok"):
        r = chat("Which region generated the most power?")[0]
        call = fake_horde.MODE["calls"][0]
    assert call["auth"] == "Bearer 0000000000" and call["body"]["model"] == "koboldcpp/Qwen3-0.6B"
    assert call["path"] == "/v1/chat/completions"
    assert r["llm"]["used"] is True and "1,599.37 MU" in r["answer"] and "Western" in r["answer"]


def test_think_tags_are_stripped():
    with horde("faithful_think"):
        r = chat("Which region generated the most power?")[0]
    assert r["llm"]["used"] and "<think>" not in r["answer"]


def test_unfaithful_model_numbers_are_rejected():
    with horde("hallucinate"):
        r = chat("Which region generated the most power?")[0]
    assert not r["llm"]["used"] and "9,999.99" not in r["answer"] and "1,599.37 MU" in r["answer"]


def test_api_failures_never_crash_and_still_return_calculated_answer():
    for mode, needle in [("503", "503"), ("404", "404"), ("empty", "empty"), ("badjson", "empty")]:
        with horde(mode):
            r = chat("Which region generated the most power?")[0]
        assert "1,599.37 MU" in r["answer"], mode
        assert r["llm"]["used"] is False and needle in r["llm"]["status"], (mode, r["llm"])
    with horde("slow", AI_HORDE_TIMEOUT="1"):
        r = chat("Which region generated the most power?")[0]
    assert "1,599.37 MU" in r["answer"] and "too long" in r["llm"]["status"]
    with no_network():
        r = chat("Which region generated the most power?")[0]
    assert "1,599.37 MU" in r["answer"] and "Could not reach" in r["llm"]["status"]


# ------------------------------------------------------------------ Flask API, no OpenAI key
def test_dashboard_and_chat_api_work_without_any_key():
    os.environ.pop("OPENAI_API_KEY", None)
    c = server.app.test_client()
    s = c.get("/api/chat/status").get_json()
    assert s["configured"] is True and s["model"] == "koboldcpp/Qwen3-0.6B" and s["provider"] == "AI Horde"
    with no_network():
        r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "Which region generated the most power?"}]})
    j = r.get_json()
    assert r.status_code == 200 and "Western" in j["answer"] and j["trace"]
    assert "OPENAI" not in json_text(j) and "API key" not in json_text(j)
    assert c.post("/api/chat", json={"messages": []}).status_code == 400
    assert c.post("/api/chat", data="not json").status_code == 400


def json_text(j):
    import json
    return json.dumps(j).upper()


def test_no_openai_key_wording_left_in_shipped_files():
    for rel in ["dashboard/static/chat.js", "dashboard/static/index.html", "Start_Dashboard.bat", "START_HERE.txt", ".env.example",
                "requirements.txt", "requirements-dashboard.txt", "dashboard/chatbot/routes.py", "dashboard/chatbot/llm.py"]:
        txt = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert "OPENAI_API_KEY" not in txt and "needs an API key" not in txt, rel
    assert "openai" not in (ROOT / "requirements.txt").read_text().lower().replace("no openai", "")


def test_existing_dashboard_endpoints_still_work():
    c = server.app.test_client()
    assert c.get("/").status_code == 200
    d = c.get("/api/data").get_json()
    assert (len(d["stations"]), len(d["units"]), len(d["outages"])) == (532, 679, 333)
    for f in ("styles.css", "app.js", "charts.js", "chat.js", "chat.css"):
        assert c.get("/static/" + f).status_code == 200


# ------------------------------------------------------------------ data-layer safety (kept from the original suite)
def layer():
    return DataLayer(server.PROC, server.prep, server._chat_meta)


def test_region_outage_matches_raw_csv():
    res = layer().query("stations", group_by=["region"], aggregations=[{"column": "out_mw", "func": "sum", "as": "mw"}])
    raw = ST.groupby("region").capacity_under_outage_mw.sum()
    got = {r["region"].upper(): r["mw"] for r in res["rows"]}
    for k, v in raw.items():
        assert abs(got[k] - v) < 0.1


def test_unknown_inputs_return_errors_not_exceptions():
    d = layer()
    assert "error" in d.query("stations", filters=[{"column": "bogus", "op": "eq", "value": 1}])
    assert "error" in d.query("nope")
    assert "error" in d.query("stations", group_by="region", aggregations=[{"column": "act", "func": "evil"}])
    assert d.find("zzzz-no-such-plant")["matches"] == []
    assert "error" in llm.dispatch(d, "drop_tables", {})
    assert "error" in llm.dispatch(d, "query_data", {"dataset": "stations", "limit": "abc"})
