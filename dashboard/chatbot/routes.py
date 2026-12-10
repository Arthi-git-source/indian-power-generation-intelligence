"""Flask routes for the AI Assistant (/api/chat, /api/chat/status).

Flow:  question + history -> planner (context-aware) -> executor (pandas) -> AI Horde phrases the VERIFIED
result -> short answer. If AI Horde is down or returns anything unfaithful, the calculated answer is returned as is.
"""
from __future__ import annotations

import json
from pathlib import Path

from flask import Blueprint, jsonify, request

from . import executor, llm, planner
from .data_layer import DataLayer

MAX_TURNS = 14
MAX_CHARS = 2000


def _load_env(root: Path):
    """Optional .env (AI_HORDE_* overrides only). No key is required."""
    try:
        from dotenv import load_dotenv
        load_dotenv(root / ".env", override=False)
    except ImportError:
        pass


class Analyst:
    """Question -> verified answer. Holds no per-user state: context is rebuilt from the chat history each call."""

    def __init__(self, data: DataLayer):
        self.data = data
        self._resolver = None
        self._stamp = None

    def resolver(self):
        self.data.refresh()
        if self._resolver is None or self._stamp != self.data._stamp:
            self._resolver = planner.Resolver(self.data.catalog())
            self._stamp = self.data._stamp
        return self._resolver

    def run(self, question, ctx):
        """Plan + execute one question (no language model). Returns (plan, result, new_ctx)."""
        plan = planner.parse(question, self.resolver(), ctx)
        result = executor.execute(plan, self.data)
        new = {"focus": ctx.get("focus") or {}, "last": ctx.get("last"), "pending": None}
        if result.get("clarify") and plan.get("candidates"):
            new["pending"] = {"candidates": plan["candidates"], "plan": {k: v for k, v in plan.items()}}
        elif result["ok"] and not result.get("unavailable") and not result.get("error"):
            if result.get("focus"):
                new["focus"] = result["focus"]
            if result.get("last"):
                new["last"] = result["last"]
        return plan, result, new

    def replay(self, prior_user_msgs):
        ctx = planner.new_ctx()
        for q in prior_user_msgs:
            try:
                _, _, ctx = self.run(q, ctx)
            except Exception:
                pass
        return ctx


def _rows_text(result):
    t = result.get("table")
    return ("\n" + t) if t else ""


def _generic_from_llm_plan(analyst, question, history_text, trace):
    spec = llm.plan_with_llm(question, history_text)
    res = llm.dispatch(analyst.data, "query_data", spec)
    trace.append({"tool": "query_data", "args": spec, "rows": res.get("rows_matching_before_limit"), "error": res.get("error")})
    if res.get("error") or not res.get("rows"):
        raise ValueError(res.get("error") or "no rows")
    cols = res["columns"]
    rows = res["rows"][:12]
    table = "| " + " | ".join(cols) + " |\n|" + "|".join("---" for _ in cols) + "|\n" + \
        "\n".join("| " + " | ".join("—" if r.get(c) is None else (f"{r[c]:,.2f}" if isinstance(r[c], float) else str(r[c])) for c in cols) + " |" for r in rows)
    return {"ok": True, "core": f"Calculated from the {res['dataset']} dataset ({res['rows_matching_before_limit']} matching rows):",
            "table": table, "must_include": [], "rows": rows, "trace": trace, "kind": "llm_plan"}


def answer_question(analyst, history):
    """history: [{role, content}] ending with the user's question. Returns the JSON-able response dict."""
    question = history[-1]["content"]
    ctx = analyst.replay([m["content"] for m in history[:-1] if m["role"] == "user"])
    plan, result, _ = analyst.run(question, ctx)
    trace = list(result.get("trace") or [])
    llm_info = {"used": False, "status": "not needed", "model": llm.model_name(), "planned_by_model": False}

    if result.get("unknown"):
        hist_text = "\n".join(f"{m['role']}: {m['content']}" for m in history[-5:-1])
        try:
            result = _generic_from_llm_plan(analyst, question, hist_text, [])
            trace = result["trace"]
            llm_info["planned_by_model"] = True
        except (llm.LLMError, ValueError, json.JSONDecodeError) as exc:
            llm_info["status"] = "model plan unavailable: " + (llm.friendly_error(exc) if isinstance(exc, llm.LLMError) else "no valid plan")

    core, detail = result.get("core", ""), result.get("detail")
    can_explain = result.get("ok") and result.get("must_include") and not any(
        result.get(k) for k in ("clarify", "unknown", "unavailable", "error"))
    text = core
    if can_explain:
        try:
            text = llm.explain(question, core, detail, _rows_text(result), result["must_include"])
            llm_info.update(used=True, status="ok")
        except llm.LLMError as exc:
            llm_info["status"] = llm.friendly_error(exc)
        except ValueError:
            llm_info["status"] = "model wording rejected (figures did not match); showing calculated answer"
        except Exception as exc:  # never let the language model break the chat
            llm_info["status"] = f"model error: {type(exc).__name__}"
    parts = [text]
    if detail:
        parts.append(detail)
    if result.get("table"):
        parts.append(result["table"])
    if result.get("note"):
        parts.append("_" + result["note"] + "_")
    return {"answer": "\n\n".join(p for p in parts if p), "trace": trace, "kind": result.get("kind") or plan.get("kind"),
            "report_date": analyst.data.meta.get("report_date"), "llm": llm_info,
            "calculated_answer": core}


def register_chatbot(app, root: Path, proc_dir: Path, prep, load_meta):
    _load_env(root)
    data = DataLayer(proc_dir, prep, load_meta)
    analyst = Analyst(data)
    bp = Blueprint("ai_chat", __name__)

    @bp.get("/api/chat/status")
    def status():
        _load_env(root)
        data.refresh()
        s = llm.status()
        return jsonify({"configured": True, "provider": s["provider"], "model": s["model"],
                        "last_error": s["last_error"], "report_date": data.meta.get("report_date")})

    @bp.post("/api/chat")
    def chat():
        _load_env(root)
        body = request.get_json(silent=True) or {}
        history = []
        for m in (body.get("messages") or [])[-MAX_TURNS:]:
            if not isinstance(m, dict):
                continue
            role, text = m.get("role"), str(m.get("content", ""))[:MAX_CHARS]
            if role in ("user", "assistant") and text.strip():
                history.append({"role": role, "content": text})
        if not history or history[-1]["role"] != "user":
            return jsonify({"error": "bad_request", "message": "Send a question as the last user message."}), 400
        try:
            data.refresh()
            return jsonify(answer_question(analyst, history))
        except Exception as exc:
            import traceback
            traceback.print_exc()  # details in the console window for troubleshooting
            return jsonify({"error": "server_error", "message": f"The AI Assistant hit an unexpected error ({type(exc).__name__}). "
                                                                "The rest of the dashboard is unaffected."}), 500

    app.register_blueprint(bp)
    return data
