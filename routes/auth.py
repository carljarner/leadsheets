"""The front door: where / goes, and the login that nothing links to."""

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

from web import env_list, matches, page

ADMIN_PASSWORDS = env_list("ADMIN_PASSWORD")
# Optional: sees what the admin sees, read-only.
VIEWER_PASSWORDS = env_list("VIEWER_PASSWORD")
if not ADMIN_PASSWORDS:
    raise RuntimeError("ADMIN_PASSWORD must be set.")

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
    if matches(password, ADMIN_PASSWORDS):
        request.session["role"] = "admin"
    elif matches(password, VIEWER_PASSWORDS):
        request.session["role"] = "viewer"
    else:
        return page(request, "login.html", status_code=401, error="Wrong password")
    return RedirectResponse("/sheets", status_code=303)


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/sheets", status_code=303)
