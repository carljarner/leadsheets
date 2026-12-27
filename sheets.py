"""The lead sheet archive: each song's chart is a single A4 page of
freely-positioned elements (title boxes, bar rows, text fields, repeat
marks, arrows, rhythm notation) rather than a scanned image.

Each sheet is its own file under DATA_DIR/leadsheets, named "<id>.json".
Ids are the same as in the James Band intern app the archive was copied
from, so the band can map its repertoire songs onto them.
"""

import re
from pathlib import Path

import data_store
from errors import NotFound, Refused

LEADSHEETS_DIR = "leadsheets"
MAX_TEXT = 200
ID_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# Kept free: /sheets/new is where a new sheet is made.
RESERVED_IDS = {"new"}
# The practice links shown in the sheet's Practice box.
LINK_FIELDS = ("lyrics_url", "youtube_url", "spotify_url")


def _dir() -> Path:
    return data_store.DATA_DIR / LEADSHEETS_DIR


def _path(leadsheet_id: str) -> Path:
    # Ids are slugs; anything else can't name a sheet (and can't escape the folder).
    if not ID_RE.fullmatch(leadsheet_id or ""):
        raise NotFound(leadsheet_id)
    return _dir() / f"{leadsheet_id}.json"


def list_leadsheets() -> list[dict]:
    return sorted(data_store.load_folder(_dir()), key=lambda sheet: sheet["title"].casefold())


def get_leadsheet(leadsheet_id: str) -> dict:
    sheet = data_store.load_json(_path(leadsheet_id))
    if sheet is None:
        raise NotFound(leadsheet_id)
    return sheet


def _new_id(title: str) -> str:
    """The title as a slug, with -2, -3, ... when that's taken."""
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "sheet"
    leadsheet_id, n = base, 2
    while leadsheet_id in RESERVED_IDS or _path(leadsheet_id).exists():
        leadsheet_id = f"{base}-{n}"
        n += 1
    return leadsheet_id


def clean_text(value) -> str:
    """A one-line field (title, artist, ...) as stored."""
    return str(value or "").strip()[:MAX_TEXT]


def _clean_url(value) -> str:
    """A link as stored: trimmed, with https:// added when it has no scheme.
    Only http(s) links are kept."""
    url = str(value or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    if not url.lower().startswith(("http://", "https://")):
        return ""
    return url


def _clean_doc(doc: dict) -> dict:
    """The sheet as stored, apart from its id: only the fields the editor owns."""
    title = clean_text(doc.get("title"))
    if not title:
        raise Refused("Sheet title can't be empty.")
    elements = doc.get("elements", [])
    if not isinstance(elements, list):
        raise Refused("Malformed lead sheet document.")
    cleaned = {
        "title": title,
        "artist": clean_text(doc.get("artist")),
        "key": clean_text(doc.get("key")),
        "updated_at": data_store.now(),
        "elements": elements,
    }
    return cleaned | _clean_links(doc)


def _clean_links(doc: dict) -> dict:
    return {field: url for field in LINK_FIELDS if (url := _clean_url(doc.get(field)))}


def as_shared(doc: dict) -> dict:
    """One of a user's own sheets as others get it from a share link. Users'
    own are stored as they come (user_store.py), and anyone can have an
    account, so only what the page draws is passed on, checked: a practice
    link that starts with javascript: would run in the browser of whoever
    presses it."""
    elements, based_on = doc.get("elements"), doc.get("based_on")
    shared = {
        "id": doc["id"],
        "title": clean_text(doc.get("title")) or "Untitled",
        "artist": clean_text(doc.get("artist")),
        "key": clean_text(doc.get("key")),
        "version_name": clean_text(doc.get("version_name")),
        "elements": [e for e in elements if isinstance(e, dict)] if isinstance(elements, list) else [],
    }
    if isinstance(based_on, dict):
        # Which lyrics (and Arrangements) a version has goes by its original.
        shared["based_on"] = {"id": clean_text(based_on.get("id")), "source": clean_text(based_on.get("source")) or "archive"}
    return shared | _clean_links(doc)


def _save(leadsheet_id: str, cleaned: dict) -> dict:
    sheet = {"id": leadsheet_id, **cleaned}
    data_store.save_json(_path(leadsheet_id), sheet)
    return sheet


def add_leadsheet(doc: dict) -> dict:
    """Store a new sheet (the editor's first save of it) under an id made
    from its title."""
    cleaned = _clean_doc(doc)
    return _save(_new_id(cleaned["title"]), cleaned)


def update_leadsheet(leadsheet_id: str, doc: dict) -> dict:
    if not _path(leadsheet_id).exists():
        raise NotFound(leadsheet_id)
    return _save(leadsheet_id, _clean_doc(doc))


def delete_leadsheet(leadsheet_id: str) -> None:
    data_store.delete(_path(leadsheet_id))
