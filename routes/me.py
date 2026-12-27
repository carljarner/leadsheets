"""The user's own versions of sheets, setlists, songs and lyrics, as
static/user-store.js reads and writes them (user_store.py). Everyone without
a folder on the server keeps theirs in the browser.

Everything here is about the asking user's own folder and nothing else.
Arrangements and the archive are the admin's, and are found by an id alone.
Another user's record may well have the same id, so they are only touched for
the admin.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

import arrangements
import library
import own_sheets
import shares
import user_store
from user_store import ADMIN
from web import fresh_json, read_json, require_admin, require_owner

router = APIRouter(prefix="/me")
_admin_only = [Depends(require_admin)]


@router.get("/{kind}")
async def docs_list(kind: str, whole: bool = False, user: str = Depends(require_owner)):
    # Without their long fields, unless ?whole=1 (user_store.summaries).
    return fresh_json(user_store.list_docs(user, kind) if whole else user_store.summaries(user, kind))


@router.get("/{kind}/{doc_id}")
async def doc_get(kind: str, doc_id: str, user: str = Depends(require_owner)):
    return fresh_json(user_store.get_doc(user, kind, doc_id))


@router.put("/{kind}/{doc_id}")
async def doc_save(
    kind: str, doc_id: str, request: Request, keep_times: bool = False, user: str = Depends(require_owner)
):
    stored = user_store.save_doc(user, kind, doc_id, await read_json(request), keep_times)
    if user == ADMIN and kind == "repertoire":
        _move_arrangements(stored)
    return stored


def _move_arrangements(song: dict) -> None:
    """A song that got a lead sheet hands its own arrangements over to it.
    Only once the sheet is there: files under an id nobody ever saves would
    be lost."""
    sheet = song.get("sheet")
    if sheet and arrangements.has_any(song["id"]) and library.sheet_of(sheet):
        arrangements.move(song["id"], sheet["id"])


@router.delete("/{kind}/{doc_id}")
async def doc_delete(kind: str, doc_id: str, user: str = Depends(require_owner)):
    user_store.delete_doc(user, kind, doc_id)
    if kind == "sheets":
        own_sheets.delete_lyrics(user, doc_id)
    if kind == "setlists":
        shares.revoke(user, doc_id)
    if user == ADMIN and kind in ("sheets", "repertoire"):
        arrangements.delete_sheet(doc_id)
    return Response(status_code=204)


@router.post("/sheets/{doc_id}/replace-original", dependencies=_admin_only)
async def version_replace_original(doc_id: str):
    return {"id": own_sheets.replace_original(ADMIN, doc_id)}


# ── A setlist's share link: /gig/<token> (routes/gig.py) ──────────────

def _share_link(token: str | None) -> dict:
    # The path; the page adds its own origin (the proxy's, not the app's).
    return {"path": f"/gig/{token}" if token else None}


@router.get("/setlists/{setlist_id}/share")
async def share_get(setlist_id: str, user: str = Depends(require_owner)):
    user_store.get_doc(user, "setlists", setlist_id)
    return fresh_json(_share_link(shares.token_for(user, setlist_id)))


@router.post("/setlists/{setlist_id}/share")
async def share_create(setlist_id: str, user: str = Depends(require_owner)):
    # A new link, replacing the old one (which stops working).
    user_store.get_doc(user, "setlists", setlist_id)
    return _share_link(shares.create(user, setlist_id))


@router.delete("/setlists/{setlist_id}/share")
async def share_delete(setlist_id: str, user: str = Depends(require_owner)):
    shares.revoke(user, setlist_id)
    return Response(status_code=204)
