"""What the Python tests share: counting, the app on a port of its own, a
stand-in for Scaleway, and a small browser that keeps cookies."""

import atexit
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(os.environ["REPO"])
TMP = Path(os.environ["TMP"])
KEY = "5a" * 32

_counts = {"ok": 0, "failed": 0}


def ok(true, what) -> None:
    _counts["ok" if true else "failed"] += 1
    if not true:
        print(f"FAIL {what}", flush=True)


def refuses(call, *kinds, saying="") -> bool:
    """Whether it raises one of the kinds (with that in its message)."""
    try:
        call()
    except kinds as exc:
        return saying in str(exc)
    return False


def finish() -> None:
    print(f"{_counts['ok']} ok, {_counts['failed']} failed")
    sys.exit(1 if _counts["failed"] else 0)


def on_disk(folder: Path, *texts: str) -> list[str]:
    """Which of the texts are found in any file under the folder."""
    files = [(path, path.read_bytes()) for path in folder.rglob("*") if path.is_file()]
    return [f"{text} in {path.name}" for text in texts for path, data in files if text.encode() in data]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Scaleway:
    """Takes mails as Scaleway does and keeps them. `down` makes it fail."""

    def __init__(self):
        self.mails, self.requests, self.down = [], [], False
        scaleway = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                scaleway.requests.append((self.path, dict(self.headers), body))
                if scaleway.down:
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(b'{"message": "no"}')
                    return
                scaleway.mails.append(body)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"emails": []}')

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/emails"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def last(self, to: str) -> dict:
        return next(m for m in reversed(self.mails) if m["to"][0]["email"] == to)

    def code(self, to: str) -> str:
        return re.search(r"\b(\d{6})\b", self.last(to)["text"])[1]

    def link(self, to: str) -> str:
        return re.search(r"https?://\S+(/login/link/\S+)", self.last(to)["text"])[1]


class App:
    """The app itself, started with these settings."""

    def __init__(self, data: Path, **settings):
        self.port = free_port()
        self.log = TMP / f"app-{self.port}.log"
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "PYTHONDONTWRITEBYTECODE")}
        env |= {"ADMIN_PASSWORD": "a", "SESSION_SECRET": "s", "API_TOKEN": "t", "DATA_DIR": str(data)} | settings
        self.process = subprocess.Popen(
            [REPO / ".venv/bin/uvicorn", "app:app", "--port", str(self.port), "--no-access-log",
             "--proxy-headers", "--forwarded-allow-ips", "*"],
            cwd=REPO, env=env, stdout=self.log.open("w"), stderr=subprocess.STDOUT,
        )
        atexit.register(self.process.terminate)  # also when a test stops halfway
        for _ in range(100):
            try:
                HTTPConnection("127.0.0.1", self.port, timeout=1).connect()
                return
            except OSError:
                time.sleep(0.1)
        raise SystemExit(f"The app didn't start:\n{self.log.read_text()}")

    def stop(self) -> str:
        """Returns what it logged."""
        self.process.terminate()
        self.process.wait()
        return self.log.read_text()


class Answer:
    def __init__(self, response):
        self.status = response.status
        self.headers = response.headers
        self.cookies = response.headers.get_all("Set-Cookie") or []
        self.to = response.headers.get("Location", "")
        self.text = response.read().decode("utf-8", "replace")

    def json(self):
        return json.loads(self.text)


class Browser:
    """Keeps cookies, and comes from an IP address of its own."""

    _last_ip = 0

    def __init__(self, app: App, ip: str | None = None):
        Browser._last_ip += 1
        self.app, self.cookies = app, {}
        self.ip = ip or f"10.0.{Browser._last_ip // 250}.{Browser._last_ip % 250 + 1}"
        self.user = None  # whose pages these are, as static/user-store.js sends it

    def ask(self, method: str, path: str, body=None, headers=None, form=None) -> Answer:
        headers = {"Accept": "text/html", "X-Forwarded-For": self.ip} | (headers or {})
        if self.user and path.startswith("/me/"):
            headers.setdefault("X-Leadsheets-User", self.user)
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if form is not None:
            body = urllib.parse.urlencode(form)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif isinstance(body, (dict, list)):
            body = json.dumps(body)
        connection = HTTPConnection("127.0.0.1", self.app.port, timeout=15)
        connection.request(method, path, body, headers)
        answer = Answer(connection.getresponse())
        connection.close()
        for line in answer.cookies:
            for name, morsel in SimpleCookie(line).items():
                if morsel["max-age"] == "0" or not morsel.value:
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = morsel.value
        return answer

    def get(self, path, **kw):
        return self.ask("GET", path, **kw)

    def post(self, path, **form):
        return self.ask("POST", path, form=form)

    def put(self, path, doc, **kw):
        return self.ask("PUT", path, body=doc, **kw)

    def delete(self, path, **kw):
        return self.ask("DELETE", path, **kw)

    def whose(self) -> str | None:
        """Whose page the site makes for this browser."""
        found = re.search(r'LEADSHEETS_OWNER = "([^"]*)"', self.get("/sheets").text)
        return found[1] if found else None

    def sign_up(self, mails: Scaleway, email: str, username: str, invite: str = "") -> "Browser":
        self.post("/login", email=email, invite=invite)
        self.post("/login/code", code=mails.code(email))
        answer = self.post("/welcome", username=username)
        if answer.to != "/account/move":
            raise SystemExit(f"Couldn't sign {username} up: {answer.status} {answer.text[:2000]}")
        self.user = self.whose()
        return self

    def log_in(self, mails: Scaleway, email: str) -> "Browser":
        self.post("/login", email=email)
        self.post("/login/code", code=mails.code(email))
        self.user = self.whose()
        return self

    def admin(self) -> "Browser":
        self.post("/login/admin", password="a")
        self.user = "admin"
        return self
