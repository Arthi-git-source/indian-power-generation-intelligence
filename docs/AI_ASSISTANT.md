# AI Assistant design

Flow: question + chat history -> `chatbot/planner.py` (schema-grounded: resolves region/state/fuel/sector/station names against the
loaded data, picks metric, grouping, ranking/compare/variance intent, and resolves follow-ups such as "its capacity") ->
`chatbot/executor.py` (pandas via `DataLayer`, the only place numbers are produced) -> `chatbot/llm.py` (AI Horde words the verified
result; wording with any figure not in the verified result is discarded) -> `chatbot/routes.py` (`/api/chat`).

Rules enforced in code: station questions use station-level data, unit questions use unit-level data, never summed together;
outage causes use UNIT outage rows only; variance = act - prog (MU); utilisation uses capacity_mw x 0.024; rates are ratios of sums.
Unsupported topics (prices, demand, solar/wind, history) and unknown station names are reported as unavailable.

Context: the server is stateless; context (last subject, metric, ranking) is rebuilt by replaying the user's earlier messages.

AI Horde: `https://oai.aihorde.net/v1/chat/completions`, model `koboldcpp/Qwen3-0.6B`, `Authorization: Bearer 0000000000`.
503 / 429 / timeout / empty / 404 are retried once where sensible, then the calculated answer is returned with a small note.
After a failure the model is skipped for 30 s (`AI_HORDE_COOLDOWN`) so chat stays fast.

Tests: `python tests/run_tests.py` (no dependencies) or `pytest -q`. AI Horde is simulated offline by `tests/fake_horde.py`.
