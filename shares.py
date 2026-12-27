"""Share links: a secret token that opens one setlist of the admin's or a
member's. Anyone with the link (/gig/<token>, routes/gig.py) sees that setlist
read-only. A visitor's setlists are only in their browser, so they have none.

A setlist has at most one token; a new one replaces it, so the old link stops
working. Kept apart from the setlist itself, which the editor rewrites whole
on every save:

- The admin's in DATA_DIR/shares.json, {token: {"setlist_id", "created_at"}}.
- A member's with their account (accounts.py).

`user` is whose the setlist is, as in user_store.py. Two users can have a
setlist with the same id, so it's never enough by itself.
"""

import re
import secrets
import threading

import accounts
import data_store
from errors import NotFound
from user_store import ADMIN

TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{16,64}")

_lock = threading.Lock()


def _path():
    return data_store.DATA_DIR / "shares.json"


def _read() -> dict:
    return data_store.load_json(_path(), {})


def resolve(token: str) -> tuple[str, str]:
    """Whose setlist a token opens, and its id; NotFound if it opens none."""
    if not TOKEN_RE.fullmatch(token or ""):
        raise NotFound(token)
    entry = _read().get(token)
    if entry:
        return ADMIN, entry["setlist_id"]
    found = accounts.shared_with(token) if accounts.on() else None
    if not found:
        raise NotFound(token)
    return found


def token_for(user: str, setlist_id: str) -> str | None:
    if user != ADMIN:
        return accounts.share_token(user, setlist_id)
    return next((t for t, e in _read().items() if e["setlist_id"] == setlist_id), None)


def shared_ids(user: str) -> list[str]:
    if user != ADMIN:
        return accounts.shared_setlists(user)
    return [e["setlist_id"] for e in _read().values()]


def create(user: str, setlist_id: str) -> str:
    """A new token for the setlist, replacing its old one."""
    token = secrets.token_urlsafe(16)
    if user != ADMIN:
        accounts.share(user, setlist_id, token)
        return token
    with _lock:
        shares = {t: e for t, e in _read().items() if e["setlist_id"] != setlist_id}
        shares[token] = {"setlist_id": setlist_id, "created_at": data_store.now()}
        data_store.save_json(_path(), shares)
    return token


def revoke(user: str, setlist_id: str) -> None:
    if user != ADMIN:
        accounts.unshare(user, setlist_id)
        return
    with _lock:
        shares = _read()
        kept = {t: e for t, e in shares.items() if e["setlist_id"] != setlist_id}
        if len(kept) != len(shares):
            data_store.save_json(_path(), kept)
