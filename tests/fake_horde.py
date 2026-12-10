"""A tiny AI Horde-compatible /v1/chat/completions server for offline tests (no internet needed).

MODE["mode"]: ok | faithful_think | hallucinate | 503 | 404 | empty | badjson | slow
In "ok" it rewrites the VERIFIED RESULT it is given (like a good model would); in "hallucinate" it invents a figure.
"""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

MODE = {"mode": "ok", "calls": []}


def _verified(messages):
    user = messages[-1]["content"]
    m = re.search(r"VERIFIED RESULT:\n(.*?)\n(?:\|.*)?\n*Final answer:", user, flags=re.S)
    text = (m.group(1) if m else user).strip()
    return text.split("\n")[0].split(". ")[0].strip() + ("" if text.split("\n")[0].split(". ")[0].endswith(".") else ".")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        MODE["calls"].append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        mode = MODE["mode"]
        sysmsg = body["messages"][0]["content"]
        if "ONE JSON query" in sysmsg:   # planner fallback request
            return self._send(200, {"choices": [{"message": {"role": "assistant", "content": "no json here"}}]})
        if mode == "503":
            return self._send(503, {"error": {"message": "No worker available"}})
        if mode == "404":
            return self._send(404, {"error": {"message": "model not found"}})
        if mode == "badjson":
            raw = b"<html>gateway</html>"
            self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
            return
        if mode == "slow":
            time.sleep(3)
        if mode == "empty":
            return self._send(200, {"choices": [{"message": {"role": "assistant", "content": ""}}]})
        text = _verified(body["messages"])
        if mode == "hallucinate":
            text = "The answer is 9,999.99 MU."
        if mode == "faithful_think":
            text = "<think>let me think</think>" + text
        self._send(200, {"id": "x", "object": "chat.completion", "model": body["model"],
                         "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]})

    def _send(self, code, payload):
        raw = json.dumps(payload).encode()
        try:
            self.send_response(code); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass


def start():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/v1/chat/completions"
