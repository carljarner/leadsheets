"""The front door: where / goes, and the admin's login, which nothing links
to. Members log in at /login (routes/account.py)."""

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

import accounts
from limits import Limit
from web import MEMBER_COOKIE, address, drop_cookie, env_list, matches, page

ADMIN_PASSWORDS = env_list("ADMIN_PASSWORD")
if not ADMIN_PASSWORDS:
    raise RuntimeError("ADMIN_PASSWORD must be set.")
# Per IP address. While it's reached, the right password is refused too.
_wrong_passwords = Limit(most=10, seconds=15 * 60)

router = APIRouter()


@router.get("/")
async def home():
    return RedirectResponse("/sheets")


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots():
    return "User-agent: *\nDisallow: /login\nDisallow: /gig/\nDisallow: /account\n"


@router.get("/login/admin", response_class=HTMLResponse)
async def admin_login_form(request: Request):
    return page(request, "login.html")


@router.post("/login/admin")
async def admin_login(request: Request, password: str = Form("")):
    who = address(request)
    if _wrong_passwords.reached(who):
        error = "Too many wrong passwords. Try again in 15 minutes."
        return page(request, "login.html", status_code=429, error=error)
    if not matches(password, ADMIN_PASSWORDS):
        _wrong_passwords.count(who)
        return page(request, "login.html", status_code=401, error="Wrong password")
    _wrong_passwords.forget(who)
    request.session["role"] = "admin"
    return _without_member(request)


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return _without_member(request)


def _without_member(request: Request) -> RedirectResponse:
    """To the first page, with no member logged in: a browser is either the
    admin's, a member's or a visitor's."""
    response = RedirectResponse("/sheets", status_code=303)
    token = request.cookies.get(MEMBER_COOKIE)
    if token:
        if accounts.on():
            accounts.log_out(token)
        drop_cookie(response, MEMBER_COOKIE)
    return response
