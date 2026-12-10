"""AI Horde client (anonymous, free) used to PHRASE verified results and, as a fallback, to draft a query plan.

No OpenAI account or API key is needed. Defaults:
    endpoint  https://oai.aihorde.net/v1/chat/completions
    model     koboldcpp/Qwen3-0.6B
    auth      Authorization: Bearer 0000000000   (AI Horde's public anonymous key)

AI Horde runs on shared community workers, so it can return 503, time out, or answer with nothing. Every
such failure is reported as an ``LLMError`` and the caller still returns the Python-calculated answer, so
the dashboard never breaks because the model is unavailable.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

import requests

DEFAULT_URL = "https://oai.aihorde.net/v1/chat/completions"
DEFAULT_MODEL = "koboldcpp/Qwen3-0.6B"
DEFAULT_KEY = "0000000000"  # AI Horde's public anonymous key - not a secret

_lock = threading.Lock()
_state = {"fail_until": 0.0, "last_error": None, "last_ok": None}


class LLMError(Exception):
    """An error whose message is safe and useful to show to the dashboard user."""


def configured():
    """Always true: the anonymous AI Horde key needs no set-up."""
    return True


def endpoint():
    return os.getenv("AI_HORDE_URL", "").strip() or DEFAULT_URL


def model_name():
    return os.getenv("AI_HORDE_MODEL", "").strip() or DEFAULT_MODEL


def _api_key():
    return os.getenv("AI_HORDE_API_KEY", "").strip() or DEFAULT_KEY


def _timeout():
    try:
        return (8, float(os.getenv("AI_HORDE_TIMEOUT", "45")))
    except ValueError:
        return (8, 45.0)


def _cooldown():
    try:
        return float(os.getenv("AI_HORDE_COOLDOWN", "30"))
    except ValueError:
        return 30.0


def status():
    return {"provider": "AI Horde", "model": model_name(), "endpoint": endpoint(), "last_error": _state["last_error"],
            "last_ok": _state["last_ok"]}


def reset_state():
    with _lock:
        _state.update(fail_until=0.0, last_error=None, last_ok=None)


def friendly_error(exc):
    if isinstance(exc, LLMError):
        return str(exc)
    if isinstance(exc, requests.exceptions.Timeout):
        return "AI Horde took too long to respond (its community workers may be busy)."
    if isinstance(exc, requests.exceptions.SSLError):
        return "A secure (SSL) connection to AI Horde failed; a company network or VPN may be intercepting HTTPS."
    if isinstance(exc, requests.exceptions.ProxyError):
        return "A proxy blocked the connection to AI Horde. Check your proxy / network settings."
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "Could not reach AI Horde. Check your internet connection."
    return f"Unexpected AI Horde error: {type(exc).__name__}: {str(exc)[:200]}"


def _http_error(status_code, body):
    detail = ""
    if isinstance(body, dict):
        err = body.get("error") if isinstance(body.get("error"), dict) else body
        detail = str(err.get("message") or err.get("detail") or "")[:200]
    elif isinstance(body, str):
        detail = body[:200]
    if status_code == 503:
        return "AI Horde has no free worker for this model right now (HTTP 503)."
    if status_code == 429:
        return "AI Horde is rate-limiting anonymous requests (HTTP 429)."
    if status_code in (401, 403):
        return f"AI Horde rejected the key (HTTP {status_code}). {detail}".strip()
    if status_code == 404:
        return f"AI Horde does not currently offer the model '{model_name()}' (HTTP 404). {detail}".strip()
    if status_code == 400:
        return f"AI Horde rejected the request (HTTP 400). {detail}".strip()
    if status_code >= 500:
        return f"AI Horde had a server problem (HTTP {status_code})."
    return f"AI Horde returned HTTP {status_code}. {detail}".strip()


def _strip(text):
    """Remove Qwen3 <think> blocks and stray control tokens."""
    if not isinstance(text, str):
        return ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    text = re.sub(r"</?think>", "", text, flags=re.I)
    text = re.sub(r"<\|[^>]*\|>", "", text)
    return text.strip()


def chat(messages, max_tokens=220, temperature=0.2, attempts=2):
    """POST to AI Horde and return the assistant text (choices[0].message.content). Raises LLMError."""
    with _lock:
        if time.time() < _state["fail_until"]:
            raise LLMError(_state["last_error"] or "AI Horde is temporarily unavailable.")
    payload = {"model": model_name(), "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    headers = {"Authorization": "Bearer " + _api_key(), "Content-Type": "application/json"}
    last_msg = "AI Horde did not answer."
    for attempt in range(max(1, attempts)):
        retry = False
        try:
            r = requests.post(endpoint(), headers=headers, json=payload, timeout=_timeout())
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            last_msg, retry = friendly_error(exc), True
        except requests.exceptions.RequestException as exc:
            last_msg = friendly_error(exc)
        else:
            try:
                body = r.json()
            except ValueError:
                body = r.text[:300]
            if r.status_code == 200:
                text = ""
                try:
                    content = body["choices"][0]["message"]["content"]
                    text = _strip("".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
                                  if isinstance(content, list) else content)
                except (KeyError, IndexError, TypeError):
                    text = ""
                if text:
                    with _lock:
                        _state.update(last_ok=time.time(), last_error=None, fail_until=0.0)
                    return text
                last_msg, retry = "AI Horde returned an empty answer.", True
            else:
                last_msg = _http_error(r.status_code, body)
                retry = r.status_code in (429, 500, 502, 503, 504)
        if retry and attempt + 1 < attempts:
            time.sleep(min(float(os.getenv("AI_HORDE_RETRY_WAIT", "2")) * (attempt + 1), 4.0))
            continue
        break
    with _lock:
        _state.update(last_error=last_msg, fail_until=time.time() + _cooldown())
    raise LLMError(last_msg)


# ------------------------------------------------------------------------------------------ explanation
EXPLAIN_SYSTEM = (
    "You write the final answer for an Indian power-generation dashboard. A Python program has already calculated "
    "the result. Rewrite the VERIFIED RESULT as a direct answer to the QUESTION in at most two short, plain sentences. "
    "Use only the names and numbers in the VERIFIED RESULT, copied exactly with their units (MU = million units of "
    "generation, MW = capacity). Never add, round, convert or calculate any number. Do not add reasons, advice, "
    "greetings or the question itself. /no_think"
)

_NUM = re.compile(r"[−-]?\d[\d,]*(?:\.\d+)?")


def _numbers(text):
    out = []
    for m in _NUM.finditer(text or ""):
        digits = m.group(0).replace("−", "").replace("-", "").replace(",", "")
        try:
            out.append((float(digits), len(digits.split(".")[1]) if "." in digits else 0))
        except ValueError:
            pass
    return out


def validate_explanation(text, verified_text, must_include):
    """True only if the model's text is faithful: every figure comes from the verified result and the key
    names/values are present. This keeps a small model from ever introducing a wrong number."""
    if not text or len(text) > 700:
        return False
    allowed = {round(v, 4) for v, _ in _numbers(verified_text)}
    for v, dec in _numbers(text):
        if round(v, 4) in allowed:
            continue
        if dec == 0 and v <= 10:  # small structural counts such as "top 5"
            continue
        return False
    low = text.lower().replace("−", "-")
    return all(str(s).lower().replace("−", "-") in low for s in (must_include or []))


def explain(question, core, detail, rows_text, must_include):
    """Ask AI Horde to phrase the verified result. Returns text; raises LLMError (service) or ValueError (unfaithful)."""
    verified = core + (" " + detail if detail else "")
    user = f"QUESTION: {question}\n\nVERIFIED RESULT:\n{verified}\n{rows_text or ''}\n\nFinal answer:"
    text = chat([{"role": "system", "content": EXPLAIN_SYSTEM}, {"role": "user", "content": user}], max_tokens=160)
    if not validate_explanation(text, verified + " " + (rows_text or ""), must_include):
        raise ValueError("model text did not match the verified figures")
    return text


# ------------------------------------------------------------------------------------------ plan fallback
PLAN_SYSTEM = """You convert a question about India's daily power-generation report into ONE JSON query. Reply with JSON only.
Datasets: stations (one row per station), units (one row per thermal/nuclear unit). Do not mix them.
Columns: region (Northern, Southern, Western, Eastern, North Eastern), state, sector, fuel (Thermal, Hydro, Nuclear, Gas (GT), Diesel (DG)),
station, name, capacity_mw (MW), prog (planned MU), act (actual MU), var (act-prog MU), out_mw (MW), ach_pct, util_pct, coal_days.
JSON: {"dataset": "stations", "filters": [{"column": "region", "op": "eq", "value": "Western"}], "group_by": ["region"],
"aggregations": [{"column": "act", "func": "sum", "as": "act"}], "sort_by": "act", "descending": true, "limit": 5}
Functions: sum, mean, min, max, count, ratio (needs "denominator"). Ops: eq, ne, in, contains, gt, lt, gte, lte. /no_think"""


def plan_with_llm(question, history_text):
    """Ask the model for a query spec. The spec is validated by DataLayer.query before anything runs."""
    text = chat([{"role": "system", "content": PLAN_SYSTEM},
                 {"role": "user", "content": f"Conversation so far:\n{history_text}\n\nQuestion: {question}\nJSON:"}],
                max_tokens=300, temperature=0.0, attempts=1)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError("no JSON in model reply")
    spec = json.loads(m.group(0))
    if not isinstance(spec, dict) or spec.get("dataset") not in ("stations", "units"):
        raise ValueError("unsupported dataset in model plan")
    return {k: spec[k] for k in ("dataset", "filters", "group_by", "aggregations", "sort_by", "descending", "limit", "columns") if k in spec}


def dispatch(data, name, args):
    """Run a validated data tool. Never raises: a bad call returns {'error': ...}."""
    try:
        if name == "describe_data":
            return data.describe()
        if name == "find_entities":
            return data.find(args.get("text", ""))
        if name == "query_data":
            allowed = {"dataset", "filters", "group_by", "aggregations", "sort_by", "descending", "limit", "columns"}
            return data.query(**{k: v for k, v in args.items() if k in allowed})
        return {"error": f"unknown tool {name}"}
    except Exception as exc:  # a bad tool call must never crash the chat
        return {"error": f"tool failed: {type(exc).__name__}: {exc}"}
