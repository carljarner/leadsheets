"""The mails the site sends: logging in, a new address, deleting an account.
Scaleway sends them (Transactional Email). Without MAIL_API_KEY they're printed
instead, for trying things out locally.

Nothing about who gets one is ever logged.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from html import escape

from errors import Refused

# Where people can write to. Scaleway only sends, so answers to the mails go here.
CONTACT = "kontakt@leadsheets.dk"

_API_URL = os.environ.get("MAIL_API_URL") or (
    "https://api.scaleway.com/transactional-email/v1alpha1/regions/fr-par/emails"
)
_API_KEY = os.environ.get("MAIL_API_KEY", "").strip()
_PROJECT = os.environ.get("MAIL_PROJECT_ID", "").strip()
_FROM = os.environ.get("MAIL_FROM", "").strip() or "login@mail.leadsheets.dk"


def check_settings() -> None:
    """Printed login links are for local use only: the server's log is no
    place for them."""
    if os.environ.get("SECURE_COOKIES") == "1" and not (_API_KEY and _PROJECT):
        raise RuntimeError("Accounts need MAIL_API_KEY and MAIL_PROJECT_ID to be set too.")


class NotSent(Refused):
    pass


def _send(to: str, subject: str, paragraphs: list[str], link: tuple[str, str] | None = None,
          code: str | None = None) -> None:
    """`link` is (label, address). A subject has at least 10 characters
    (Scaleway refuses shorter ones) and never a code or a name: they keep
    subjects and addresses."""
    text = [paragraphs[0]]
    html = [f"<p>{escape(paragraphs[0])}</p>"]
    if link:
        label, address = link
        text.append(address)
        html.append(
            f'<p><a href="{escape(address)}" style="display:inline-block;padding:10px 22px;border-radius:6px;'
            f'background:#0b0c0f;color:#ffffff;text-decoration:none">{escape(label)}</a></p>'
        )
    if code:
        text.append(f"Or type this code on the page you came from: {code}" if link else f"Your code is {code}")
        html.append(
            f"<p>{'Or type this code on the page you came from:' if link else 'Your code is:'}</p>"
            f'<p style="font-size:26px;letter-spacing:4px;font-weight:bold">{code}</p>'
        )
    text += paragraphs[1:]
    html += [f'<p style="color:#666666;font-size:14px">{escape(p)}</p>' for p in paragraphs[1:]]
    body = "\n\n".join(text) + "\n"
    if not _API_KEY:
        print(f"\n-- Mail to {to} --\n{subject}\n\n{body}--\n", flush=True)
        return
    message = {
        "from": {"name": "leadsheets.dk", "email": _FROM},
        "to": [{"email": to}],
        "subject": subject,
        "project_id": _PROJECT,
        "text": body,
        "html": '<html><body style="font-family:sans-serif;font-size:16px;color:#111111">' + "".join(html) + "</body></html>",
        "additional_headers": [{"key": "Reply-To", "value": CONTACT}],
    }
    request = urllib.request.Request(
        _API_URL, data=json.dumps(message).encode(), method="POST",
        headers={"X-Auth-Token": _API_KEY, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except (OSError, urllib.error.URLError) as exc:
        # Not what Scaleway answered, which can have the address in it.
        print(f"A mail couldn't be sent: {getattr(exc, 'code', None) or type(exc).__name__}", file=sys.stderr, flush=True)
        raise NotSent("The email couldn't be sent. Try again in a few minutes.") from None


def send_login(to: str, address: str, code: str, minutes: int, new: bool) -> None:
    _send(
        to, "Sign up for leadsheets.dk" if new else "Log in to leadsheets.dk",
        [
            "Click to make your account at leadsheets.dk." if new else "Click to log in to leadsheets.dk.",
            f"The link and the code work once, for {minutes} minutes.",
            "If you didn't ask for this, you can ignore it. Nobody gets in without the link or the code, "
            "so don't give them to anyone.",
        ],
        link=("Sign up" if new else "Log in", address), code=code,
    )


def send_no_account(to: str) -> None:
    _send(to, "No account at leadsheets.dk", [
        "Someone, hopefully you, wanted to log in to leadsheets.dk with this address, but it has no account.",
        "New accounts are by invitation for now. If you were invited, open the link you got, and type your address there.",
        "If it wasn't you, you can ignore this.",
    ])


def send_leave_address(to: str, code: str, minutes: int) -> None:
    _send(to, "Change your address at leadsheets.dk", [
        "Type this code on the page you came from to give your account another email address.",
        f"It works once, for {minutes} minutes.",
        f"If you didn't ask for this, someone may be using your login. Don't give the code to anyone, "
        f"choose Log out everywhere on your account page, and write to {CONTACT} if you need help.",
    ], code=code)


def send_new_address(to: str, code: str, minutes: int) -> None:
    _send(to, "Your new address at leadsheets.dk", [
        "Type this code on the page you came from to log in with this address from now on.",
        f"It works once, for {minutes} minutes. If you didn't ask for this, you can ignore it.",
    ], code=code)


def send_address_changed(to: str) -> None:
    _send(to, "Your address at leadsheets.dk was changed", [
        "Your account at leadsheets.dk now has another email address, and this one can't log in to it any more.",
        f"If it wasn't you who changed it, write to {CONTACT} right away.",
    ])


def send_delete(to: str, code: str, minutes: int) -> None:
    _send(to, "Delete your account at leadsheets.dk", [
        "Type this code on the page you came from to delete your account and everything in it.",
        f"It works once, for {minutes} minutes.",
        f"If you didn't ask for this, someone may be using your login. Don't give the code to anyone, "
        f"choose Log out everywhere on your account page, and write to {CONTACT} if you need help.",
    ], code=code)


def send_deleted(to: str) -> None:
    _send(to, "Your account at leadsheets.dk is deleted", [
        "Your account and everything in it has been deleted. Backups that still have it are gone within 40 days.",
        "Thanks for using leadsheets.dk.",
    ])
