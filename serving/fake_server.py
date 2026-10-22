"""A fake OpenAI-compatible server for testing the overnight orchestrator without a GPU.

It answers /v1/chat/completions with plausible tool calls built from the
request's tool schemas, plays a user who stops after a few turns, and can
inject faults so the retry, restart and resume paths can be tested:

  FAKE_FAIL_RATE      fraction of requests answered with HTTP 500
  FAKE_MALFORMED_RATE fraction of tool calls with invalid JSON arguments
  FAKE_DIE_AFTER      exit the process after this many chat requests (crash test); with
                      FAKE_DIE_MARKER set, only the first time (the marker file records it)
  FAKE_DELAY          seconds to sleep per request
  FAKE_HANG_AFTER     after this many chat requests, hang one request forever (once, with
                      FAKE_HANG_MARKER), to test the orchestrator's hang watchdog
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE = {"n": 0}
LOCK = threading.Lock()


def _value(schema: dict, name: str):
    t = schema.get("type")
    if "enum" in schema:
        return schema["enum"][0]
    if t == "integer":
        return 1
    if t == "number":
        return 1.0
    if t == "boolean":
        return True
    if t == "array":
        return []
    if t == "object":
        return {}
    return {"user_id": "raj_sanchez_7340", "reservation_id": "Q69X3R", "path": "pkg/util.py"}.get(name, "x")


def chat(body: dict) -> dict:
    rng = random.Random(hashlib.sha256(json.dumps(body["messages"], sort_keys=True).encode()).hexdigest())
    tools = body.get("tools") or []
    msgs = body["messages"]
    prompt_tokens = sum(len(str(m.get("content") or "")) // 4 + 4 for m in msgs)
    message: dict = {"role": "assistant", "content": ""}
    if tools:
        n_tool_msgs = sum(1 for m in msgs if m["role"] == "tool")
        if n_tool_msgs >= 3 and rng.random() < 0.5:
            message["content"] = "All done. Anything else?"
        else:
            fn = rng.choice(tools)["function"]
            props = fn["parameters"].get("properties", {})
            args = {k: _value(v, k) for k, v in props.items() if k in fn["parameters"].get("required", [])
                    or k == "relied_on"}
            obs = [m["content"].split("]")[0][1:] for m in msgs if m["role"] == "tool" and m["content"].startswith("[")]
            args["relied_on"] = obs[-2:]
            raw = json.dumps(args)
            if rng.random() < float(os.environ.get("FAKE_MALFORMED_RATE", "0")):
                raw = raw[:-1]
            message["tool_calls"] = [{"id": f"call_{rng.randrange(10**9)}", "type": "function",
                                      "function": {"name": fn["name"], "arguments": raw}}]
    else:
        user_turns = sum(1 for m in msgs if m["role"] == "assistant")
        message["content"] = "###STOP###" if user_turns >= 2 else "I need help with my reservation Q69X3R."
    out = {"id": "fake", "object": "chat.completion", "model": body.get("model", "agent"),
           "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
           "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": 20,
                     "prompt_tokens_details": {"cached_tokens": prompt_tokens // 2}}}
    if body.get("logprobs"):
        toks = [f"t{rng.randrange(50)}" for _ in range(min(16, body.get("max_tokens", 16)))]
        message["content"] = "".join(toks)
        out["choices"][0]["logprobs"] = {"content": [{"token": t, "logprob": -0.1} for t in toks]}
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code: int, obj: dict) -> None:
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/v1/models", "/health"):
            return self._send(200, {"data": [{"id": "agent"}]})
        self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path in ("/flush_cache", "/reset_prefix_cache"):
            return self._send(200, {})
        if self.path != "/v1/chat/completions":
            return self._send(404, {})
        with LOCK:
            STATE["n"] += 1
            n = STATE["n"]
        die, marker = int(os.environ.get("FAKE_DIE_AFTER", "0")), os.environ.get("FAKE_DIE_MARKER")
        if die and n > die and not (marker and os.path.exists(marker)):
            if marker:
                open(marker, "w").close()
            os._exit(3)
        hang, hmark = int(os.environ.get("FAKE_HANG_AFTER", "0")), os.environ.get("FAKE_HANG_MARKER")
        if hang and n > hang and hmark and not os.path.exists(hmark):
            open(hmark, "w").close()
            time.sleep(10**6)
        time.sleep(float(os.environ.get("FAKE_DELAY", "0")))
        if random.random() < float(os.environ.get("FAKE_FAIL_RATE", "0")):
            return self._send(500, {"error": "injected failure"})
        self._send(200, chat(body))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=30000)
    ap.add_argument("--model-path", default="fake")
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"fake server on {args.port}", file=sys.stderr, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
