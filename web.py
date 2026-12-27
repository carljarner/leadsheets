"""What the route files in routes/ share: the page templates, who's logged in
as what, and reading and answering requests."""

import hashlib
import ipaddress
import json
import mimetypes
import os
import secrets
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.templating import Jinja2Templates

from errors import NotFound, Refused
from user_store import ADMIN

# Python 3.12 doesn't know these by itself, and the Docker image has no list of
# its own to look in, so the fonts would be sent as application/octet-stream.
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/otf", ".otf")

MAX_BODY = 1_000_000


def env_list(name: str) -> list[str]:
    """A comma-separated env var as a list, e.g. ADMIN_PASSWORD="a,b" lets
    either password in."""
    return [p.strip() for p in os.environ.get(name, "").split(",") if p.strip()]


def matches(value: str, candidates: list[str]) -> bool:
    """Whether a password or token is one of the candidates."""
    return any(secrets.compare_digest(value.encode(), c.encode()) for c in candidates)


# ── Who's asking ──────────────────────────────────────────────────────
# Every check is made here on the server; the pages only hide what wouldn't
# work anyway.

def role(request: Request) -> str | None:
    """"admin" or, for a visitor, None."""
    # Until December 2026 there were viewers too, who could look at the
    # admin's library. A login lasts 90 days, so one of theirs may still turn
    # up: it counts as a visitor's.
    return "admin" if request.session.get("role") == "admin" else None


def is_admin(request: Request) -> bool:
    return role(request) == "admin"


def owner(request: Request) -> str | None:
    """Whose own things on the server (user_store.py) the request is about.
    None for a visitor, who has theirs in the browser. It isn't the same as
    being the admin, which is about the archive: ask this one for what
    everyone with a folder has, and is_admin for what only the admin has."""
    return ADMIN if is_admin(request) else None


def require_owner(request: Request) -> str:
    user = owner(request)
    if user is None:
        raise HTTPException(status_code=403, detail="Log in first.")
    return user


def require_view(request: Request) -> None:
    """For what only the admin may see: the archive and Arrangements."""
    # A 404, so nobody else can tell what exists.
    if not is_admin(request):
        raise NotFound


def require_admin(request: Request) -> None:
    if not is_admin(request):
        raise HTTPException(status_code=403, detail="Only the admin can change the archive.")


def address(request: Request) -> str:
    """Where the request comes from, for counting attempts (limits.py): the
    IP address the proxy passes on. It drops one the sender claims to have."""
    host = request.client.host if request.client else ""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    # One home has a whole /64 of IPv6 addresses to pick from.
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else host


# ── Pages ─────────────────────────────────────────────────────────────

_static_urls = {
    path.relative_to("static").as_posix():
        f"/{path.as_posix()}?v={hashlib.sha1(path.read_bytes()).hexdigest()[:10]}"
    for path in Path("static").rglob("*") if path.is_file()
}


def static_url(name: str) -> str:
    """The address of a file in static/, {{ static('style.css') }} in a
    template. It has a hash of the file in it, so browsers can keep the file
    for good and still get a new one when a deploy changes it."""
    return _static_urls[name]


def is_current(name: str, query: str) -> bool:
    """Whether a file in static/ asked for with this query string is the one
    static_url gives the address of."""
    return _static_urls.get(name) == f"/static/{name}?{query}"


templates = Jinja2Templates(
    directory="templates",
    # `on_server`: whether the user's own things are there, not in the browser.
    context_processors=[lambda request: {"role": role(request), "on_server": owner(request) is not None}],
)
templates.env.globals["static"] = static_url
# Pages get their data as {{ value|tojson }}, which is safe inside <script>.
# Objects keep their keys' order, and nothing is spent on spaces.
templates.env.policies["json.dumps_kwargs"] = {
    "sort_keys": False, "ensure_ascii": False, "separators": (",", ":"),
}


def page(request: Request, name: str, status_code: int = 200, **context) -> Response:
    response = templates.TemplateResponse(request, name, context, status_code=status_code)
    if owner(request):
        # These pages have the user's data in them. Back must not bring up a
        # kept copy from before a change, which could then be saved over it.
        response.headers["Cache-Control"] = "no-store"
    return response


# ── Requests and responses ────────────────────────────────────────────

async def read_json(request: Request) -> dict:
    """The JSON object sent along."""
    body = await request.body()
    if len(body) > MAX_BODY:
        raise Refused("That's too large to save.")
    try:
        doc = json.loads(body)
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        raise Refused("Malformed document.")
    return doc


def fresh_json(data) -> JSONResponse:
    """JSON the browser must ask for again every time."""
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


def disposition(filename: str, inline: bool = False) -> str:
    """The Content-Disposition of a file, shown (`inline`) or downloaded. The
    plain filename= is for old browsers and ASCII only; filename*= has the
    real one."""
    fallback = filename.encode("ascii", "replace").decode().replace('"', "'").replace("?", "_")
    how = "inline" if inline else "attachment"
    return f"{how}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


def pdf_download(pdf: bytes, filename: str | None = None) -> Response:
    headers = {"Cache-Control": "no-store"}
    if filename:
        headers["Content-Disposition"] = disposition(filename)
    return Response(content=pdf, media_type="application/pdf", headers=headers)
