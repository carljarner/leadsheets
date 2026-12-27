"""leadsheets.dk. The routes are in routes/, one file per part of the site;
what they share is in web.py and library.py."""

import os

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware

import accounts
import mail
from errors import NotFound, Refused
from routes import account, api, arrangements, auth, gig, help, lyrics, me, repertoire, setlists, sheets, www
from web import MAX_BODY, MEMBER_COOKIE, TOO_LARGE, is_admin, is_current, page, set_cookie


class VersionedStaticFiles(StaticFiles):
    """Files asked for by their own address (?v=..., web.static_url) are
    cached for good, since it changes with the file. So are the fonts, which
    the stylesheets ask for without a version: they never change. Anything
    else is checked every time. Also another version than this one: during a
    deploy, a page from the new container can ask the old one for its files,
    and mustn't keep what it gets."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        version = scope.get("query_string", b"").decode("latin-1")
        keep = is_current(path, version) or path.endswith((".woff2", ".otf"))
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if keep else "no-cache"
        )
        return response


accounts.start()
if accounts.on():
    mail.check_settings()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", VersionedStaticFiles(directory="static"), name="static")
for part in (auth, account, sheets, repertoire, lyrics, setlists, arrangements, help, me, gig, api, www):
    app.include_router(part.router)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    # Someone following a dead link gets a page; scripts and other sites get
    # the plain answer. It's the same page whether a thing is gone, private or
    # never existed, so it doesn't give away which.
    if exc.status_code == 404 and "text/html" in request.headers.get("accept", ""):
        # A share link's pages have no tabs, and neither does a dead one's.
        shared = {"base": "/"} if request.url.path.startswith("/gig/") else None
        return page(request, "not_found.html", status_code=404, shared=shared)
    return await http_exception_handler(request, exc)


@app.exception_handler(NotFound)
async def not_found(request: Request, exc: NotFound):
    return await http_error(request, HTTPException(status_code=404))


@app.exception_handler(account.LogIn)
async def log_in_first(request: Request, exc: account.LogIn):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(Refused)
async def refused(request: Request, exc: Refused):
    return PlainTextResponse(str(exc), status_code=400)


def _refusal(request: Request) -> Response | None:
    """What isn't let in at all, whoever asks."""
    if request.method in ("GET", "HEAD"):
        return None
    # Another site can make a browser send something here, but not hide that
    # it comes from there. (Nothing but a browser sends this header.)
    if request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
        return PlainTextResponse("This can only be done on leadsheets.dk itself.", status_code=403)
    # Before anything is read into memory. Only the admin uploads files.
    # Browsers always say how much they send, so whoever doesn't isn't one.
    size = request.headers.get("content-length", "0")
    if not is_admin(request) and ("transfer-encoding" in request.headers or int(size) > 2 * MAX_BODY):
        return PlainTextResponse(TOO_LARGE, status_code=400)
    return None


@app.middleware("http")
async def add_headers(request: Request, call_next):
    request.state.renewed_login = None  # may be set while answering (web.member)
    response = www.answer(request) or _refusal(request) or await call_next(request)
    path = request.url.path
    # Logging out, or in as someone else, has set the cookie by itself.
    if request.state.renewed_login and "set-cookie" not in response.headers:
        set_cookie(response, MEMBER_COOKIE, request.state.renewed_login, accounts.SESSION_DAYS * 86400)
    # A file is what the server says it is, and other sites can't show these
    # pages in a frame, where a click could be tricked out of someone.
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'self'")
    if request.url.scheme == "https":
        # The browser never asks for the site without https again.
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    # The site is public; only the login pages and share links stay out of
    # search, like the account pages. A share link's token is its password, and
    # so is a login link's, so they aren't passed on in the Referer of links
    # followed from there either.
    if path.startswith(("/login", "/account", "/gig/")):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    if path.startswith(("/gig/", "/login/link/")):
        response.headers["Referrer-Policy"] = "no-referrer"
    # A tab the browser fetched ahead on hover (base.html's speculation
    # rules) is from before this change, and would be shown without it.
    if request.method not in ("GET", "HEAD"):
        response.headers["Clear-Site-Data"] = '"prefetchCache"'
    return response


app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SESSION_SECRET"],
    https_only=os.environ.get("SECURE_COOKIES") == "1",
    max_age=60 * 60 * 24 * 90,
)
