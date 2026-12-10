"""Ephemeral loopback UI with an authenticated JSON API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading

from . import apps
from .providers import InputError, perform
from .voice import Recognizer

WEB = Path(__file__).with_name("web")
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript"), "/mic.js": ("mic.js", "text/javascript"),
          "/worklet.js": ("worklet.js", "text/javascript")}


class Handler(BaseHTTPRequestHandler):
    server_version = "Community"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def send(self, code, body, mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Permissions-Policy", "camera=(), microphone=(self)")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self'; connect-src 'self'; worker-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get("Host") == self.server.address

    def do_GET(self):
        if not self.local() or self.path not in ASSETS:
            return self.send(404, b"{}")
        name, mime = ASSETS[self.path]
        self.send(200, (WEB / name).read_bytes(), mime)

    def do_POST(self):
        if (not self.local() or self.headers.get("Origin") != "http://" + self.server.address
                or not secrets.compare_digest(self.headers.get("X-Session", "").encode(), self.server.token.encode())):
            return self.send(403, b'{"error":"Session expired. Restart the launcher."}')
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 800000 or self.headers.get_content_type() != "application/json":
                raise InputError("Invalid request size or format.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise InputError("Expected a JSON object.")
            result = self.dispatch(data)
        except InputError as exc:
            return self.send(400, json.dumps({"error": str(exc)}).encode())
        except (ValueError, RecursionError):
            return self.send(400, b'{"error":"Invalid request."}')
        except Exception:
            return self.send(500, b'{"error":"Could not finish the local request."}')
        self.send(200, json.dumps({"result": result}).encode())
        if self.path == "/api/quit":
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    def dispatch(self, data):
        if self.path == "/api/chat":
            if not isinstance(data.get("messages"), list):
                raise InputError("Enter a message.")
            return perform(data.get("config"), data["messages"])
        if self.path == "/api/check":
            return perform(data.get("config"))
        if self.path == "/api/apps":
            return list(apps.applications())
        if self.path == "/api/open":
            return apps.launch(data.get("name"))
        if self.path == "/api/voice":
            return self.server.voice.decode(data.get("audio"), data.get("language"))
        if self.path == "/api/quit":
            return "Session ended."
        raise InputError("Unknown action.")


def create_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.address = f"127.0.0.1:{server.server_port}"
    server.token = secrets.token_urlsafe(32)
    server.voice = Recognizer()
    return server
