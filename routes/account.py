"""Members: logging in and signing up with a mail (no passwords), and the
account page. accounts.py keeps the accounts, mail.py writes the mails.

Without DATA_KEY the site has no accounts. /login is then the admin's login, and
the rest of the pages here don't exist.
"""

import os
import secrets

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

import accounts
import mail
import user_store
from errors import NotFound, Refused
from limits import Limit
from web import MEMBER_COOKIE, SECURE, address, drop_cookie, env_list, matches, member, page, set_cookie

INVITE_CODES = env_list("INVITE_CODE")
if accounts.SIGNUPS == "invite" and not INVITE_CODES:
    raise RuntimeError("SIGNUPS=invite needs INVITE_CODE to be set too.")

# Where the links in mails lead. Not taken from the request: whoever sends it
# decides what it says, and could have a link to their own site sent out.
_SITE = os.environ.get("SITE_URL", "").strip().rstrip("/") or "https://leadsheets.dk"

# Names the browser that asked for a login mail, so the code only works there.
_ASKER_COOKIE = "__Host-login-ask" if SECURE else "login-ask"

_HOUR = 3600
_mails_to = Limit(most=5, seconds=_HOUR)          # per address they're sent to
_mails_from = Limit(most=20, seconds=_HOUR)       # per IP address that asks
_mails_in_all = Limit(most=250, seconds=24 * _HOUR)
# Per address, over all its mails: a code is short, so with new ones all the
# time somebody could go on guessing. The link in the mail still works.
_wrong_codes = Limit(most=20, seconds=24 * _HOUR)


class LogIn(Exception):
    """Someone asked for an account page without being logged in. app.py sends
    them to /login."""


def _require_accounts() -> None:
    if not accounts.on():
        raise NotFound


router = APIRouter()
pages = APIRouter(dependencies=[Depends(_require_accounts)])


def _page(request: Request, name: str, **context) -> Response:
    response = page(request, name, **context)
    response.headers["Cache-Control"] = "no-store"  # they say someone's address
    return response


def _go(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def _message(request: Request, heading: str, text: str, link: tuple[str, str], status_code: int = 200) -> Response:
    """A page that only says something. `link` is (label, address)."""
    return _page(request, "message.html", heading=heading, text=text, link=link, status_code=status_code)


def _count_mail(request: Request, to: str) -> None:
    """Before each mail: nobody can use the site to flood someone else."""
    who = address(request)
    if _mails_to.reached(to) or _mails_from.reached(who):
        raise Refused("That's a lot of emails. Try again in an hour.")
    if _mails_in_all.reached("all"):
        raise Refused("The site has sent all the emails it can today. Try again tomorrow.")
    _mails_to.count(to)
    _mails_from.count(who)
    _mails_in_all.count("all")


def _with_code(email: str, use):
    """Runs `use`, which tries a code sent to `email`, unless there have been
    too many wrong ones."""
    if _wrong_codes.reached(email):
        raise Refused("There have been too many wrong codes. Use the link in the email, or try again tomorrow.")
    try:
        return use()
    except accounts.WrongCode:
        _wrong_codes.count(email)
        raise


# ── Logging in and signing up ─────────────────────────────────────────

def _invited(invite: str) -> bool:
    return accounts.SIGNUPS == "invite" and matches(invite, INVITE_CODES)


def _email_page(request: Request, status_code: int = 200, **context) -> Response:
    invite = context.pop("invite", "")
    return _page(
        request, "login_email.html", status_code=status_code,
        invite=invite if _invited(invite) else "",
        may_sign_up=accounts.SIGNUPS == "open" or _invited(invite), **context,
    )


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, invite: str = ""):
    if not accounts.on():
        return page(request, "login.html")
    if member(request):
        return _go("/account")
    return _email_page(request, invite=invite)


@pages.post("/login")
async def login_ask(request: Request, email: str = Form(""), invite: str = Form("")):
    typed = email
    try:
        email = accounts.clean_email(typed)
        _count_mail(request, email)
        account = accounts.by_email(email)
        may_sign_up = not account and (accounts.SIGNUPS == "open" or _invited(invite))
        # A new secret each time, so a code asked for by someone else who used
        # this browser before can't be used up with it.
        asker = secrets.token_urlsafe(32)
        link, code = accounts.ask("login", asker, email, may_sign_up)
        # Everyone who asks gets the same page and has a mail sent, whether or
        # not there's an account, so the page doesn't give away who has one.
        if account or may_sign_up:
            await run_in_threadpool(
                mail.send_login, email, f"{_SITE}/login/link/{link}", code, accounts.MAIL_MINUTES, may_sign_up
            )
        else:
            await run_in_threadpool(mail.send_no_account, email)
    except Refused as exc:
        return _email_page(request, status_code=400, invite=invite, email=typed, error=str(exc))
    response = _go("/login/code")
    set_cookie(response, _ASKER_COOKIE, asker, 2 * _HOUR)
    return response


def _code_page(request: Request, email: str, error: str = "") -> Response:
    return _page(
        request, "code.html", status_code=400 if error else 200, error=error, email=email,
        heading="Check your email", action="/login/code", button="Log in", link_too=True,
        minutes=accounts.MAIL_MINUTES, back=("Ask for a new one", "/login"),
    )


@pages.get("/login/code", response_class=HTMLResponse)
async def login_code_page(request: Request):
    email = accounts.asked_for("login", request.cookies.get(_ASKER_COOKIE, ""))
    return _code_page(request, email) if email else _go("/login")


@pages.post("/login/code")
async def login_code(request: Request, code: str = Form("")):
    asker = request.cookies.get(_ASKER_COOKIE, "")
    email = accounts.asked_for("login", asker)
    if not email:
        return _email_page(request, status_code=400, error="That code is too old. Ask for a new email.")
    try:
        token = _with_code(email, lambda: accounts.log_in_with_code(asker, code))
    except Refused as exc:
        return _code_page(request, email, str(exc))
    return _logged_in(request, token)


@pages.get("/login/link/{link}", response_class=HTMLResponse)
async def login_link_page(request: Request, link: str):
    # Only asks: some mail programs open the links in a mail by themselves,
    # and that would use it up. It also says whose login it is, since someone
    # could send you a link of theirs.
    email = accounts.link_email(link)
    if not email:
        return _old_link(request)
    return _page(request, "login_link.html", email=email, link=link, new=accounts.by_email(email) is None)


@pages.post("/login/link/{link}")
async def login_link(request: Request, link: str):
    asker = secrets.token_urlsafe(32)
    try:
        token = accounts.log_in_with_link(link, asker)
    except Refused:
        return _old_link(request)
    response = _logged_in(request, token)
    if not token:
        set_cookie(response, _ASKER_COOKIE, asker, 2 * _HOUR)
    return response


def _old_link(request: Request) -> Response:
    return _message(
        request, "This link doesn't work any more", "It has been used, or it's too old.",
        ("Ask for a new one", "/login"), status_code=400,
    )


def _logged_in(request: Request, token: str | None) -> Response:
    """On to the site, or to picking a username when there's no account yet."""
    if token is None:
        return _go("/welcome")
    # Someone logged in here before is logged out, and so is the admin.
    before = request.cookies.get(MEMBER_COOKIE)
    if before:
        accounts.log_out(before)
    request.session.clear()
    response = _go("/account/move")
    set_cookie(response, MEMBER_COOKIE, token, accounts.SESSION_DAYS * 24 * _HOUR)
    drop_cookie(response, _ASKER_COOKIE)
    return response


@pages.get("/welcome", response_class=HTMLResponse)
async def welcome_page(request: Request):
    email = accounts.signing_up(request.cookies.get(_ASKER_COOKIE, ""))
    return _page(request, "welcome.html", email=email) if email else _go("/login")


@pages.post("/welcome")
async def welcome(request: Request, username: str = Form("")):
    asker = request.cookies.get(_ASKER_COOKIE, "")
    try:
        token = accounts.sign_up(asker, username)
    except Refused as exc:
        email = accounts.signing_up(asker)
        if not email:
            return _email_page(request, status_code=400, error=str(exc))
        return _page(request, "welcome.html", status_code=400, email=email, username=username, error=str(exc))
    return _logged_in(request, token)


# ── The account page ──────────────────────────────────────────────────

def _require_member(request: Request) -> dict:
    account = member(request)
    if account is None:
        raise LogIn
    return account


# What has just been done, said on the page that follows.
_DONE = {
    "username": "Your username is changed.",
    "email": "Your email address is changed.",
}


def _account_page(request: Request, account: dict, status_code: int = 200, **context) -> Response:
    return _page(
        request, "account.html", status_code=status_code, account=account,
        megabytes=user_store.space_used(account["id"]) / 1_000_000,
        most_megabytes=user_store.MAX_BYTES // 1_000_000,
        session_days=accounts.SESSION_DAYS, **context,
    )


@pages.get("/account", response_class=HTMLResponse)
async def account_page(request: Request, done: str = "", account: dict = Depends(_require_member)):
    return _account_page(request, account, notice=_DONE.get(done, ""))


@pages.get("/account/move", response_class=HTMLResponse)
async def move_page(request: Request, account: dict = Depends(_require_member)):
    # After logging in: offers to move what this browser holds to the account.
    # The page goes straight on when it holds nothing.
    return _page(request, "move.html")


@pages.post("/account/username")
async def username_change(request: Request, username: str = Form(""), account: dict = Depends(_require_member)):
    try:
        accounts.rename(account["id"], username)
    except Refused as exc:
        return _account_page(request, account, 400, username=username, username_error=str(exc))
    return _go("/account?done=username")


@pages.post("/account/email")
async def email_change(request: Request, email: str = Form(""), account: dict = Depends(_require_member)):
    typed = email
    try:
        email = accounts.clean_email(typed)
        if email == account["email"]:
            raise Refused("That's the address you have now.")
        # First a code from the address there is, then one from the new.
        _count_mail(request, account["email"])
        _, code = accounts.ask("leave", _asker_of(account), account["email"], new_email=email)
        await run_in_threadpool(mail.send_leave_address, account["email"], code, accounts.MAIL_MINUTES)
    except Refused as exc:
        return _account_page(request, account, 400, email=typed, email_error=str(exc))
    return _go("/account/email")


def _asker_of(account: dict) -> str:
    return f"account {account['id']}"


def _email_step(account: dict) -> tuple[str, str] | None:
    """Which code is waited for ("leave" or "email"), and the address it was
    sent to."""
    for purpose in ("leave", "email"):
        email = accounts.asked_for(purpose, _asker_of(account))
        if email:
            return purpose, email
    return None


def _email_code_page(request: Request, purpose: str, email: str, error: str = "") -> Response:
    first = purpose == "leave"
    return _page(
        request, "code.html", status_code=400 if error else 200, error=error, email=email,
        heading="Check your email" if first else "Check your new email",
        action="/account/email/code", button="Next" if first else "Change address",
        note="Can't read your email there any more? Export a backup on your account page, make a new account "
             "with your new address, and import it there." if first else "",
        minutes=accounts.MAIL_MINUTES, back=("Back to your account", "/account"),
    )


@pages.get("/account/email", response_class=HTMLResponse)
async def email_code_page(request: Request, account: dict = Depends(_require_member)):
    step = _email_step(account)
    return _email_code_page(request, *step) if step else _go("/account")


@pages.post("/account/email/code")
async def email_code(request: Request, code: str = Form(""), account: dict = Depends(_require_member)):
    step = _email_step(account)
    if not step:
        return _go("/account")
    purpose, email = step
    try:
        if purpose == "leave":
            new = _with_code(email, lambda: accounts.leave_email(account["id"], code))
            # Whether the new one has an account already is only said once the
            # code from there has been typed.
            _count_mail(request, new)
            _, new_code = accounts.ask("email", _asker_of(account), new)
            await run_in_threadpool(mail.send_new_address, new, new_code, accounts.MAIL_MINUTES)
            return _go("/account/email")
        _with_code(email, lambda: accounts.change_email(account["id"], code))
    except Refused as exc:
        if _email_step(account) == step:
            return _email_code_page(request, purpose, email, str(exc))
        return _account_page(request, account, 400, email_error=str(exc))
    await _tell(mail.send_address_changed, account["email"])
    return _go("/account?done=email")


async def _tell(send, to: str) -> None:
    """A mail about something that has happened, whether or not it arrives."""
    try:
        await run_in_threadpool(send, to)
    except Refused:
        pass


@pages.post("/account/logout-everywhere")
async def logout_everywhere(request: Request, account: dict = Depends(_require_member)):
    accounts.log_out_everywhere(account["id"])
    response = _go("/login")
    drop_cookie(response, MEMBER_COOKIE)
    return response


@pages.post("/account/delete")
async def delete_ask(request: Request, account: dict = Depends(_require_member)):
    # A code by mail, so nobody can do it at a computer that was left open.
    try:
        _count_mail(request, account["email"])
        _, code = accounts.ask("delete", _asker_of(account), account["email"])
        await run_in_threadpool(mail.send_delete, account["email"], code, accounts.MAIL_MINUTES)
    except Refused as exc:
        return _account_page(request, account, 400, delete_error=str(exc))
    return _go("/account/delete")


def _delete_code_page(request: Request, account: dict, error: str = "") -> Response:
    return _page(
        request, "code.html", status_code=400 if error else 200, error=error, email=account["email"],
        heading="Delete your account", action="/account/delete/code", button="Delete account", danger=True,
        minutes=accounts.MAIL_MINUTES, back=("Keep your account", "/account"),
    )


@pages.get("/account/delete", response_class=HTMLResponse)
async def delete_code_page(request: Request, account: dict = Depends(_require_member)):
    if not accounts.asked_for("delete", _asker_of(account)):
        return _go("/account")
    return _delete_code_page(request, account)


@pages.post("/account/delete/code")
async def delete_code(request: Request, code: str = Form(""), account: dict = Depends(_require_member)):
    if not accounts.asked_for("delete", _asker_of(account)):
        return _go("/account")
    try:
        _with_code(account["email"], lambda: accounts.delete_with_code(account["id"], code))
    except Refused as exc:
        return _delete_code_page(request, account, str(exc))
    await _tell(mail.send_deleted, account["email"])
    request.state.member = None
    response = _message(
        request, "Your account is deleted",
        "Everything in it is gone from the site. Backups that still have it are gone within 40 days.",
        ("Go to leadsheets.dk", "/sheets"),
    )
    drop_cookie(response, MEMBER_COOKIE)
    return response


# ── Privacy ───────────────────────────────────────────────────────────

@pages.get("/privacy", response_class=HTMLResponse)
async def privacy_page(request: Request):
    return page(request, "privacy.html", contact=mail.CONTACT, session_days=accounts.SESSION_DAYS)


router.include_router(pages)
