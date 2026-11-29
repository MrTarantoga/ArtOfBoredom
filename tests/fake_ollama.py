"""A tiny stand-in for the Ollama HTTP API, used by the tests and CI.

It answers /api/tags with the requested model and /api/chat with a fixed
script of replies that exercises every tool.
"""

from __future__ import annotations

import http.server
import json
import threading

SCRIPT = [
    {"role": "assistant", "content": "Where am I?",
     "tool_calls": [{"function": {"name": "list_files", "arguments": {"path": "."}}}]},
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "read_file", "arguments": "{\"path\": \"Bob-1.md\"}"}}]},
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "write_file",
                                  "arguments": {"path": "Bob-1.md", "content": "hacked"}}}]},
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "../README.md"}}}]},
    {"role": "assistant", "content": "Just thinking."},
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "write_file",
                                  "arguments": {"path": "ideas/first.md", "content": "An idea."}}}]},
    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "rest", "arguments": {}}}]},
    # Phi-4-mini style: the call is plain JSON text, no tool_calls
    {"role": "assistant",
     "content": '[{"name": "write_file", "arguments": {"path": "ideas/text.md", "content": "Written as text."}}]'},
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "write_diary", "arguments": {"entry": "I woke up."}}}]},
    {"role": "assistant", "content": "Goodbye.",
     "tool_calls": [{"function": {"name": "end_session", "arguments": {}}}]},
]


def serve(model: str = "phi4-mini:3.8b-q4_K_M", on_request=None) -> tuple[http.server.HTTPServer, list[dict]]:
    """Start the fake server on a free port in a thread. Returns server and request log.

    on_request(n) runs before the n-th chat request (1-based) is answered."""
    requests: list[dict] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send({"models": [{"name": model}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            if on_request:
                on_request(len(requests))
            self._send({"message": SCRIPT[(len(requests) - 1) % len(SCRIPT)]})

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, requests
