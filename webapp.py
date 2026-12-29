"""Loopback-only text simulation. Each restart creates a separate fictional schedule."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
from service import Simulator
from scenarios import CASES

ADDRESS = ("127.0.0.1", 18278)
PAGE = Path(__file__).parent.joinpath("web/index.html")


def serve(db, mode):
    class Handler(BaseHTTPRequestHandler):
        sim = Simulator(db, mode=mode)

        def send(self, body, status=200, mime="application/json"):
            content = body if isinstance(body, bytes) else json.dumps(body).encode("utf8")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

        def view(self, result=None):
            self.send({"data": self.sim.data, "sid": self.sim.sid, "mode": mode,
                       "database": bool(db), "result": result, "cases": CASES,
                       "history": list(self.sim.history.values())[-15:]})

        def do_GET(self):
            if self.path == "/":
                return self.send(PAGE.read_bytes(), mime="text/html")
            if self.path == "/state":
                return self.view()
            return self.send({"error": "Not found"}, 404)

        def do_POST(self):
            if self.path not in ("/call", "/reset", "/case"):
                return self.send({"error": "Unknown route"}, 404)
            if (self.headers.get("Host") != "127.0.0.1:18278" or
                    self.headers.get("Origin", "http://127.0.0.1:18278") != "http://127.0.0.1:18278" or
                    self.headers.get_content_type() != "application/json"):
                return self.send({"error": "Use the local simulator"}, 403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 9000:
                    raise ValueError("Bad input length")
                body = json.loads(self.rfile.read(length))
                if self.path in ("/reset", "/case"):
                    Handler.sim = Simulator(db, mode=mode)
                    if self.path == "/reset":
                        return self.view()
                    _, vid, key, text, _ = CASES[int(body["index"])]
                else:
                    vid, key, text = (str(body[k]) for k in ("vid", "key", "text"))
                self.view(self.sim.call(vid, key, text, event_id=body.get("event_id")))
            except (TypeError, IndexError, KeyError, ValueError):
                self.send({"error": "Check the visit, keypad choice and reply."}, 400)
            except Exception as error:
                self.send({"error": f"{type(error).__name__}. Check local services and retry the event."}, 503)

    print("Open http://127.0.0.1:18278/ in a browser. Press Ctrl+C to stop.")
    with HTTPServer(ADDRESS, Handler) as server:
        server.serve_forever()
