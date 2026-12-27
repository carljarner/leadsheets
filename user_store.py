"""A user's own sheets, setlists, repertoire songs and lyrics, one file each.
`user` is whose they are (web.owner says whose a request is about):

- ADMIN: DATA_DIR/users/admin/<kind>/<id>.json. Their sheets are only the
  versions made with Customize (own_sheets.py).
- An account's id (accounts.py): DATA_DIR/accounts/<id>/<kind>/<id>.enc, sealed
  (vault.py), so what members write can't be read on the disk.

Visitors keep theirs in their browser; static/user-store.js has the same
methods over either.

Sheets and setlists are the editor's and the setlist page's own documents,
stored as they come apart from their id and timestamps, which are set here.
Songs and lyrics are checked first (CLEANERS).
"""

import json
import logging
from pathlib import Path

import accounts
import data_store
import lyrics
import repertoire
import vault
from errors import NotFound, Refused
from sheets import ID_RE

# The user whose folder is the admin's.
ADMIN = "admin"
KINDS = ("sheets", "setlists", "repertoire", "lyrics")
CLEANERS = {"repertoire": repertoire.clean, "lyrics": lyrics.clean}

# How much a member can store. A library of 350 songs with everything is about 3 MB.
MAX_RECORDS = 2000  # of each kind
MAX_BYTES = 50_000_000


def _dir(user: str, kind: str) -> Path:
    if kind not in KINDS:
        raise NotFound(kind)
    if user == ADMIN:
        return data_store.DATA_DIR / "users" / ADMIN / kind
    return accounts.folder(user) / kind


def _path(user: str, kind: str, doc_id: str) -> Path:
    # Ids are slugs; anything else can't name a document (or escape the folder).
    if not ID_RE.fullmatch(doc_id or ""):
        raise NotFound(doc_id)
    return _dir(user, kind) / f"{doc_id}.{'json' if user == ADMIN else 'enc'}"


# Members' files are read here and not with data_store's load functions,
# which keep what they've read in memory.

def _load(user: str, path: Path) -> dict | None:
    if user == ADMIN:
        return data_store.load_json(path)
    try:
        sealed = path.read_bytes()
    except FileNotFoundError:
        return None
    return json.loads(vault.unseal(user, f"{path.parent.name}/{path.stem}", sealed))


def _load_folder(user: str, folder: Path) -> list[dict]:
    if user == ADMIN:
        return data_store.load_folder(folder)
    docs = []
    for path in folder.glob("*.enc"):
        try:
            doc = _load(user, path)
        except vault.Damaged:
            # The rest of the library still opens without it.
            logging.error("A record can't be opened: %s", path)
            continue
        if doc is not None:
            docs.append(doc)
    return docs


def _store(user: str, path: Path, doc: dict) -> None:
    try:
        data = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
    except UnicodeEncodeError:
        raise Refused("There's a character in this that can't be saved.") from None  # half an emoji
    if user == ADMIN:
        data_store.save_json(path, doc)
        return
    if not accounts.exists(user):
        raise NotFound(user)  # deleted while this was on its way
    if not path.exists() and sum(1 for _ in path.parent.glob("*.enc")) >= MAX_RECORDS:
        raise Refused(f"There's only room for {MAX_RECORDS} of these in an account.")
    if space_used(user) + len(data) > MAX_BYTES:
        raise Refused("Your account is full. Delete something you don't need any more.")
    data_store.write_bytes(path, vault.seal(user, f"{path.parent.name}/{path.stem}", data))


def space_used(user: str) -> int:
    """How many bytes a member's records take."""
    return sum(path.stat().st_size for path in accounts.folder(user).glob("*/*.enc"))


def damaged(user: str) -> int:
    """How many of a member's records can't be opened (manage.py)."""
    count = 0
    for path in accounts.folder(user).glob("*/*.enc"):
        try:
            _load(user, path)
        except vault.Damaged:
            count += 1
    return count


def list_docs(user: str, kind: str) -> list[dict]:
    """Every document of a kind, newest first."""
    docs = _load_folder(user, _dir(user, kind))
    return sorted(docs, key=lambda d: d.get("updated_at", ""), reverse=True)


# What lists leave out: a sheet's drawing and the text of lyrics, most of
# what there is to send.
_LONG_FIELDS = ("elements", "blocks")


def summaries(user: str, kind: str) -> list[dict]:
    """list_docs without the documents' long fields."""
    return [{k: v for k, v in doc.items() if k not in _LONG_FIELDS} for doc in list_docs(user, kind)]


def get_doc(user: str, kind: str, doc_id: str) -> dict:
    doc = _load(user, _path(user, kind, doc_id))
    if doc is None:
        raise NotFound(doc_id)
    return doc


def save_doc(user: str, kind: str, doc_id: str, doc: dict, keep_times: bool = False) -> dict:
    """Stores `doc`, stamping updated_at (and created_at the first time).
    With keep_times the document's own timestamps are kept: for copying
    records across (e.g. from the browser) rather than editing them."""
    path = _path(user, kind, doc_id)
    now = data_store.now()
    try:
        existing = _load(user, path) or {}
    except vault.Damaged:
        existing = {}  # what's saved now takes its place
    clean = CLEANERS.get(kind)
    stored = dict(clean(doc) if clean else doc, id=doc_id)
    if keep_times:
        stored["updated_at"] = doc.get("updated_at") or now
        stored["created_at"] = doc.get("created_at") or existing.get("created_at") or now
    else:
        stored["updated_at"] = now
        stored["created_at"] = existing.get("created_at") or doc.get("created_at") or now
    _store(user, path, stored)
    return stored


def delete_doc(user: str, kind: str, doc_id: str) -> None:
    data_store.delete(_path(user, kind, doc_id))
