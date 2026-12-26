"""A user's own sheets (versions made with Customize; own_sheets.py), setlists,
repertoire songs and lyrics, one JSON file each:
DATA_DIR/users/<user>/<kind>/<id>.json.

For now the only user with a folder is the admin; viewers keep theirs in
their browser. static/user-store.js has the same methods over either, so
logins for everyone would only mean more folders here.

Sheets and setlists are the editor's and the setlist page's own documents,
stored as they come apart from their id and timestamps, which are set here.
Songs and lyrics are checked first (CLEANERS).
"""

from pathlib import Path

import data_store
import lyrics
import repertoire
from errors import NotFound
from sheets import ID_RE

# The user whose folder is the admin's.
ADMIN = "admin"
KINDS = ("sheets", "setlists", "repertoire", "lyrics")
CLEANERS = {"repertoire": repertoire.clean, "lyrics": lyrics.clean}


def _dir(user: str, kind: str) -> Path:
    if kind not in KINDS:
        raise NotFound(kind)
    return data_store.DATA_DIR / "users" / user / kind


def _path(user: str, kind: str, doc_id: str) -> Path:
    # Ids are slugs; anything else can't name a document (or escape the folder).
    if not ID_RE.fullmatch(doc_id or ""):
        raise NotFound(doc_id)
    return _dir(user, kind) / f"{doc_id}.json"


def list_docs(user: str, kind: str) -> list[dict]:
    """Every document of a kind, newest first."""
    docs = data_store.load_folder(_dir(user, kind))
    return sorted(docs, key=lambda d: d.get("updated_at", ""), reverse=True)


# What lists leave out: a sheet's drawing and the text of lyrics, most of
# what there is to send.
_LONG_FIELDS = ("elements", "blocks")


def summaries(user: str, kind: str) -> list[dict]:
    """list_docs without the documents' long fields."""
    return [{k: v for k, v in doc.items() if k not in _LONG_FIELDS} for doc in list_docs(user, kind)]


def get_doc(user: str, kind: str, doc_id: str) -> dict:
    doc = data_store.load_json(_path(user, kind, doc_id))
    if doc is None:
        raise NotFound(doc_id)
    return doc


def save_doc(user: str, kind: str, doc_id: str, doc: dict, keep_times: bool = False) -> dict:
    """Stores `doc`, stamping updated_at (and created_at the first time).
    With keep_times the document's own timestamps are kept: for copying
    records across (e.g. from the browser) rather than editing them."""
    path = _path(user, kind, doc_id)
    now = data_store.now()
    existing = data_store.load_json(path, {})
    clean = CLEANERS.get(kind)
    stored = dict(clean(doc) if clean else doc, id=doc_id)
    if keep_times:
        stored["updated_at"] = doc.get("updated_at") or now
        stored["created_at"] = doc.get("created_at") or existing.get("created_at") or now
    else:
        stored["updated_at"] = now
        stored["created_at"] = existing.get("created_at") or doc.get("created_at") or now
    data_store.save_json(path, stored)
    return stored


def delete_doc(user: str, kind: str, doc_id: str) -> None:
    data_store.delete(_path(user, kind, doc_id))
