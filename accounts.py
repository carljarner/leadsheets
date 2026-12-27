"""Accounts: who has one, their logins, and deleting them.

Nobody has a password. To log in, people type their email and get a link and a
6-digit code by mail (mail.py); routes/account.py has the pages. There are
accounts at all once DATA_KEY is set (vault.py), and SIGNUPS says who can make
one: "off", "invite" (through a link with INVITE_CODE in it) or "open".

    DATA_DIR/accounts/accounts.db                   accounts, logins, share links (SQLite)
    DATA_DIR/accounts/<account id>/<kind>/<id>.enc  their records (user_store.py)
    DATA_DIR/deleted-accounts.json                  ids deleted lately

SQLite and not a file per account like the rest, because two people mustn't
get the same name at the same moment, and an account has to disappear with
its logins in one step.

What a login needs to be recognised by is only stored as a hash, so nobody can
log in with what's in the database (or a backup of it).
"""

import hashlib
import hmac
import os
import re
import secrets
import shutil
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import data_store
import vault
from errors import NotFound, Refused

SIGNUPS = os.environ.get("SIGNUPS", "").strip().lower() or "off"

FOLDER = data_store.DATA_DIR / "accounts"
_DB = FOLDER / "accounts.db"
_KEY_CHECK = FOLDER / "key-check"
_DELETED = data_store.DATA_DIR / "deleted-accounts.json"

# A login lasts this long from the last visit, on each device.
SESSION_DAYS = 90
# The link and the code in a mail, and then picking a username.
MAIL_MINUTES = 15
_WELCOME_MINUTES = 60
_CODE_TRIES = 5
# Longer than any backup of a deleted account is kept (README).
_REMEMBER_DELETED_DAYS = 40

ID_RE = re.compile(r"[0-9a-f]{20}")
_EMAIL_RE = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")
_USERNAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,19}")
# Names that could be taken for the site itself.
_RESERVED = {
    "admin", "administrator", "root", "support", "help", "info", "kontakt", "contact", "mail", "email",
    "leadsheets", "leadsheet", "lead-sheets", "leadsheets-dk", "carl", "carljarner", "jamesband", "matrevy",
    "account", "accounts", "login", "logout", "privacy", "security", "system", "official", "moderator",
    "owner", "staff", "team", "me", "you", "anonymous", "deleted", "null", "undefined", "everyone",
}

# Only ever add to this: during a deploy the old version uses the same file.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_on TEXT NOT NULL,
    last_used_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    hash TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_account ON sessions(account_id);
CREATE TABLE IF NOT EXISTS asks (
    purpose TEXT NOT NULL,
    asker TEXT NOT NULL,
    email TEXT NOT NULL,
    link TEXT UNIQUE,
    code TEXT,
    tries INTEGER NOT NULL DEFAULT 0,
    may_sign_up INTEGER NOT NULL DEFAULT 0,
    new_email TEXT,
    proven INTEGER NOT NULL DEFAULT 0,
    expires INTEGER NOT NULL,
    PRIMARY KEY (purpose, asker)
);
CREATE TABLE IF NOT EXISTS shares (
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    setlist_id TEXT NOT NULL,
    hash TEXT NOT NULL UNIQUE,
    token BLOB NOT NULL,
    PRIMARY KEY (account_id, setlist_id)
);
"""


def on() -> bool:
    """Whether the site has accounts."""
    return vault.has_key()


def start() -> None:
    """Makes the database the first time, and finishes what was cut short.
    Called when the app starts, which it doesn't when something here is wrong:
    then the version before it goes on answering."""
    if SIGNUPS not in ("off", "invite", "open"):
        raise RuntimeError('SIGNUPS must be "off", "invite" or "open".')
    if not on():
        if _KEY_CHECK.exists():
            raise RuntimeError("There are accounts, but DATA_KEY isn't set. Put it back.")
        if SIGNUPS != "off":
            raise RuntimeError("SIGNUPS needs DATA_KEY to be set too.")
        return
    FOLDER.mkdir(parents=True, exist_ok=True)
    FOLDER.chmod(0o700)
    vault.check_key(_KEY_CHECK)
    with _open() as db:
        db.executescript(_SCHEMA)
    _delete_again()


# ── The database ──────────────────────────────────────────────────────

@contextmanager
def _open():
    # isolation_level=None: transactions only where they're asked for (_change).
    db = sqlite3.connect(_DB, timeout=5, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        # What's deleted is written over, not just forgotten.
        db.execute("PRAGMA secure_delete = ON")
        yield db
    finally:
        db.close()


@contextmanager
def _change():
    """Everything in the block happens, or none of it. Nobody else can change
    anything meanwhile, so what is looked up in it still holds."""
    with _open() as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
        except BaseException:
            db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")


def _now() -> int:
    return int(time.time())


def _today() -> str:
    return datetime.fromtimestamp(_now(), timezone.utc).date().isoformat()


def _hash(secret: str) -> str:
    # They're long and random, so there's nothing to guess from a plain hash.
    return hashlib.sha256(secret.encode()).hexdigest()


def _code_hash(asker: str, code: str) -> str:
    # A code is only one of a million, so its hash needs a key, or whoever has
    # the database could just try them all.
    return hmac.new(vault.derive("login codes"), f"{asker} {code}".encode(), hashlib.sha256).hexdigest()


# ── Email addresses and usernames ─────────────────────────────────────

def clean_email(value: str) -> str:
    email = str(value or "").strip().lower()
    if len(email) > 254 or not _EMAIL_RE.fullmatch(email):
        raise Refused("That doesn't look like an email address.")
    return email


def _clean_username(db, value: str, account_id: str | None = None) -> str:
    username = str(value or "").strip()
    if not _USERNAME_RE.fullmatch(username):
        raise Refused("A username has 3 to 20 letters, numbers, - or _, and starts with a letter or a number.")
    taken = db.execute("SELECT id FROM accounts WHERE username = ?", (username,)).fetchone()
    if username.lower() in _RESERVED or (taken and taken["id"] != account_id):
        raise Refused("That username is taken.")
    return username


def _by_email(db, email: str) -> dict | None:
    row = db.execute("SELECT * FROM accounts WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def by_email(email: str) -> dict | None:
    with _open() as db:
        return _by_email(db, email)


def exists(account_id: str) -> bool:
    with _open() as db:
        return db.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone() is not None


# ── Proving an email address ──────────────────────────────────────────
# An ask is one mail with a code (and for a login, a link), waiting to be
# used. `purpose` is "login", "delete", or for another address first "leave"
# (the one there is) and then "email" (the new one). `asker` is who may type
# the code: for a login a secret only the browser that asked has
# (a cookie), otherwise the account. The link works in any browser.

def ask(purpose: str, asker: str, email: str, may_sign_up: bool = False,
        new_email: str | None = None) -> tuple[str, str]:
    """Returns the link's secret and the code to send to `email`. The ask
    before it by the same asker stops working."""
    link = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1_000_000):06d}"
    asker = _hash(asker)
    with _change() as db:
        _drop_old(db)
        db.execute(
            "INSERT OR REPLACE INTO asks (purpose, asker, email, link, code, may_sign_up, new_email, expires)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (purpose, asker, email, _hash(link), _code_hash(asker, code), int(may_sign_up), new_email,
             _now() + MAIL_MINUTES * 60),
        )
    return link, code


def _drop_old(db) -> None:
    db.execute("DELETE FROM asks WHERE expires <= ?", (_now(),))
    db.execute("DELETE FROM sessions WHERE expires <= ?", (_now(),))


def _find_ask(db, purpose: str, asker: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM asks WHERE purpose = ? AND asker = ? AND expires > ?", (purpose, _hash(asker), _now())
    ).fetchone()


def asked_for(purpose: str, asker: str) -> str | None:
    """The address a mail is on its way to."""
    with _open() as db:
        found = _find_ask(db, purpose, asker)
    return found["email"] if found and not found["proven"] else None


class WrongCode(Refused):
    pass


def _use_code(purpose: str, asker: str, code: str) -> sqlite3.Row:
    """The ask the code belongs to. It can be used once. Every try counts,
    also when the right one follows."""
    with _change() as db:
        found = _find_ask(db, purpose, asker)
        if not found or found["proven"] or found["tries"] >= _CODE_TRIES:
            right = False
        else:
            typed = re.sub(r"[\s-]", "", str(code or ""))
            right = hmac.compare_digest(found["code"], _code_hash(found["asker"], typed))
            db.execute("UPDATE asks SET tries = tries + 1 WHERE purpose = ? AND asker = ?", (purpose, found["asker"]))
            if right and purpose != "login":
                db.execute("DELETE FROM asks WHERE purpose = ? AND asker = ?", (purpose, found["asker"]))
    if right:
        return found
    if not found or found["proven"]:
        raise Refused("That code is too old. Ask for a new email.")
    if found["tries"] + 1 >= _CODE_TRIES:
        raise WrongCode("That was the wrong code too many times. Ask for a new email.")
    raise WrongCode("That isn't the code. Try again.")


# ── Logging in ────────────────────────────────────────────────────────

def log_in_with_code(asker: str, code: str) -> str | None:
    """See _log_in."""
    return _log_in(_use_code("login", asker, code)["asker"])


def link_email(link: str) -> str | None:
    """The address a login link was sent to; None when it has been used or is
    too old. Looking doesn't use it up: some mail programs open links by
    themselves to check them."""
    with _open() as db:
        found = db.execute(
            "SELECT email FROM asks WHERE purpose = 'login' AND link = ? AND proven = 0 AND expires > ?",
            (_hash(link), _now()),
        ).fetchone()
    return found["email"] if found else None


def log_in_with_link(link: str, asker: str) -> str | None:
    """See _log_in. `asker` is this browser's secret, which takes the ask over:
    the link may be opened in another browser than the one that asked, and
    that one mustn't be logged in by it (a stranger can type anyone's address
    and wait)."""
    with _change() as db:
        found = db.execute(
            "SELECT * FROM asks WHERE purpose = 'login' AND link = ? AND proven = 0 AND expires > ?",
            (_hash(link), _now()),
        ).fetchone()
        if not found:
            raise Refused("This link has been used, or it's too old.")
        db.execute("DELETE FROM asks WHERE purpose = 'login' AND asker = ? AND link != ?", (_hash(asker), found["link"]))
        db.execute("UPDATE asks SET asker = ? WHERE purpose = 'login' AND link = ?", (_hash(asker), found["link"]))
    return _log_in(_hash(asker))


def _log_in(asker_hash: str) -> str | None:
    """The address is proven. Returns the new session's secret, or None when
    there's no account yet: then sign_up makes it, within the hour."""
    with _change() as db:
        found = db.execute("SELECT * FROM asks WHERE purpose = 'login' AND asker = ?", (asker_hash,)).fetchone()
        if not found:
            raise Refused("That code is too old. Ask for a new email.")
        account = _by_email(db, found["email"])
        if account:
            db.execute("DELETE FROM asks WHERE purpose = 'login' AND email = ?", (found["email"],))
            return _new_session(db, account["id"])
        if not found["may_sign_up"]:
            raise Refused("There's no account with that address.")
        db.execute(
            "UPDATE asks SET proven = 1, link = NULL, code = NULL, expires = ? WHERE purpose = 'login' AND asker = ?",
            (_now() + _WELCOME_MINUTES * 60, asker_hash),
        )
    return None


def _new_session(db, account_id: str) -> str:
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO sessions (hash, account_id, expires) VALUES (?, ?, ?)",
        (_hash(token), account_id, _now() + SESSION_DAYS * 86400),
    )
    db.execute("UPDATE accounts SET last_used_on = ? WHERE id = ?", (_today(), account_id))
    return token


def by_session(token: str) -> tuple[dict | None, bool]:
    """Whose login it is, and whether it was made longer, which happens on the
    first visit each day (then the cookie has to be too)."""
    with _open() as db:
        row = db.execute(
            "SELECT accounts.*, sessions.expires FROM sessions JOIN accounts ON accounts.id = sessions.account_id"
            " WHERE sessions.hash = ? AND sessions.expires > ?", (_hash(token), _now()),
        ).fetchone()
        if not row:
            return None, False
        account = dict(row)
        expires = _now() + SESSION_DAYS * 86400
        renew = expires - account.pop("expires") >= 86400
        if renew:
            db.execute("UPDATE sessions SET expires = ? WHERE hash = ?", (expires, _hash(token)))
            db.execute("UPDATE accounts SET last_used_on = ? WHERE id = ?", (_today(), account["id"]))
    return account, renew


def log_out(token: str) -> None:
    with _open() as db:
        db.execute("DELETE FROM sessions WHERE hash = ?", (_hash(token),))


def log_out_everywhere(account_id: str) -> None:
    with _open() as db:
        db.execute("DELETE FROM sessions WHERE account_id = ?", (account_id,))


# ── Making, changing and deleting an account ──────────────────────────

def signing_up(asker: str) -> str | None:
    """The proven address of someone who only has to pick a username."""
    with _open() as db:
        found = _find_ask(db, "login", asker)
    return found["email"] if found and found["proven"] else None


def sign_up(asker: str, username: str) -> str:
    """Makes the account and logs in. Returns the session's secret."""
    with _change() as db:
        found = _find_ask(db, "login", asker)
        if not found or not found["proven"]:
            raise Refused("That took too long. Log in again.")
        if _by_email(db, found["email"]):
            # Made on another device in the meantime.
            raise Refused("There's an account with this address already. Log in again.")
        username = _clean_username(db, username)
        account_id = secrets.token_hex(10)
        db.execute(
            "INSERT INTO accounts (id, email, username, created_on, last_used_on) VALUES (?, ?, ?, ?, ?)",
            (account_id, found["email"], username, _today(), _today()),
        )
        db.execute("DELETE FROM asks WHERE purpose = 'login' AND email = ?", (found["email"],))
        return _new_session(db, account_id)


def rename(account_id: str, username: str) -> None:
    with _change() as db:
        username = _clean_username(db, username, account_id)
        db.execute("UPDATE accounts SET username = ? WHERE id = ?", (username, account_id))


def set_email(account_id: str, email: str) -> None:
    with _change() as db:
        other = _by_email(db, email)
        if other and other["id"] != account_id:
            raise Refused("There's already an account with that address.")
        db.execute("UPDATE accounts SET email = ? WHERE id = ?", (email, account_id))


def leave_email(account_id: str, code: str) -> str:
    """With the code sent to the address the account has now. Returns the new
    one, which has to be proven next (change_email).

    The address is all there is to log in with, so without this anybody at a
    computer that was left open could take the account over for good."""
    return _use_code("leave", f"account {account_id}", code)["new_email"]


def change_email(account_id: str, code: str) -> str:
    """With the code sent to the new address, which is returned."""
    email = _use_code("email", f"account {account_id}", code)["email"]
    set_email(account_id, email)
    return email


def delete_with_code(account_id: str, code: str) -> None:
    _use_code("delete", f"account {account_id}", code)
    delete(account_id)


def delete(account_id: str) -> None:
    """The account, its logins and all its records. First of all it's written
    down that it's deleted: if the server stops halfway, or a backup brings it
    back, the next start deletes the rest (_delete_again)."""
    if not ID_RE.fullmatch(account_id):
        raise ValueError(account_id)
    deleted = data_store.load_json(_DELETED, {})
    deleted[account_id] = _today()
    data_store.save_json(_DELETED, deleted)
    _remove(account_id)


def _remove(account_id: str) -> None:
    with _change() as db:
        account = db.execute("SELECT email FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if account:
            db.execute("DELETE FROM asks WHERE email = ?", (account["email"],))
        for purpose in ("leave", "email", "delete"):
            db.execute("DELETE FROM asks WHERE purpose = ? AND asker = ?", (purpose, _hash(f"account {account_id}")))
        db.execute("DELETE FROM accounts WHERE id = ?", (account_id,))  # its sessions and share links go with it
    shutil.rmtree(folder(account_id), ignore_errors=True)


def _delete_again() -> None:
    # Only ids that are written down. A folder without an account may just as
    # well be from a database that was lost, and then it's all there is.
    deleted = data_store.load_json(_DELETED, {})
    for account_id in deleted:
        if ID_RE.fullmatch(account_id):
            _remove(account_id)
    oldest = (datetime.fromtimestamp(_now(), timezone.utc) - timedelta(days=_REMEMBER_DELETED_DAYS)).date().isoformat()
    recent = {account_id: day for account_id, day in deleted.items() if day >= oldest}
    if recent != deleted:
        data_store.save_json(_DELETED, recent)


# ── Their share links (shares.py) ─────────────────────────────────────
# Here and not in a file beside the admin's, so they disappear with the account
# and are backed up like the rest of it. A link is found by its token's hash.
# The token itself is kept too, since the setlist's page shows the link again,
# but sealed: nobody can open a setlist with what's in the database.

def share(account_id: str, setlist_id: str, token: str) -> None:
    """Makes `token` the setlist's only one."""
    sealed = vault.seal(account_id, f"share/{setlist_id}", token.encode())
    with _change() as db:
        if not db.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
            raise NotFound(account_id)  # deleted while this was on its way
        db.execute(
            "INSERT OR REPLACE INTO shares (account_id, setlist_id, hash, token) VALUES (?, ?, ?, ?)",
            (account_id, setlist_id, _hash(token), sealed),
        )


def unshare(account_id: str, setlist_id: str) -> None:
    with _open() as db:
        db.execute("DELETE FROM shares WHERE account_id = ? AND setlist_id = ?", (account_id, setlist_id))


def shared_with(token: str) -> tuple[str, str] | None:
    """Whose setlist the token opens, and its id."""
    with _open() as db:
        row = db.execute("SELECT account_id, setlist_id FROM shares WHERE hash = ?", (_hash(token),)).fetchone()
    return tuple(row) if row else None


def share_token(account_id: str, setlist_id: str) -> str | None:
    with _open() as db:
        row = db.execute(
            "SELECT token FROM shares WHERE account_id = ? AND setlist_id = ?", (account_id, setlist_id)
        ).fetchone()
    return vault.unseal(account_id, f"share/{setlist_id}", row["token"]).decode() if row else None


def shared_setlists(account_id: str) -> list[str]:
    with _open() as db:
        return [row["setlist_id"] for row in db.execute("SELECT setlist_id FROM shares WHERE account_id = ?", (account_id,))]


# ── Their folders ─────────────────────────────────────────────────────

def folder(account_id: str) -> Path:
    if not ID_RE.fullmatch(account_id):
        raise ValueError(account_id)
    return FOLDER / account_id


def everyone() -> list[dict]:
    """Every account, oldest first (manage.py)."""
    with _open() as db:
        return [dict(row) for row in db.execute("SELECT * FROM accounts ORDER BY created_on, id")]


def copy_database(target: Path) -> None:
    """A copy that is whole, also when someone saves meanwhile (the backup)."""
    with _open() as db:
        copy = sqlite3.connect(target)
        try:
            db.backup(copy)
        finally:
            copy.close()
