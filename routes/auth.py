"""The front door: where / goes, and the login that nothing links to."""

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

from limits import Limit
from web import address, env_list, matches, page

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
    return "User-agent: *\nDisallow: /login\nDisallow: /gig/\n"


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request):
    return page(request, "login.html")


@router.post("/login")
async def login(request: Request, password: str = Form("")):
    who = address(request)
    if _wrong_passwords.reached(who):
        error = "Too many wrong passwords. Try again in 15 minutes."
        return page(request, "login.html", status_code=429, error=error)
    if not matches(password, ADMIN_PASSWORDS):
        _wrong_passwords.count(who)
        return page(request, "login.html", status_code=401, error="Wrong password")
    _wrong_passwords.forget(who)
    request.session["role"] = "admin"
    return RedirectResponse("/sheets", status_code=303)


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/sheets", status_code=303)
