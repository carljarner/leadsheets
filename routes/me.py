"""The admin's own versions of sheets, setlists, songs and lyrics, as
static/user-store.js reads and writes them (user_store.py), and the share
links to their setlists. Everyone else keeps theirs in the browser."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

import arrangements
import library
import own_sheets
import shares
import user_store
from user_store import ADMIN
from web import fresh_json, read_json, require_admin

router = APIRouter(prefix="/me", dependencies=[Depends(require_admin)])


@router.get("/{kind}")
async def docs_list(kind: str, whole: bool = False):
    # Without their long fields, unless ?whole=1 (user_store.summaries).
    return fresh_json(user_store.list_docs(ADMIN, kind) if whole else user_store.summaries(ADMIN, kind))


@router.get("/{kind}/{doc_id}")
async def doc_get(kind: str, doc_id: str):
    return fresh_json(user_store.get_doc(ADMIN, kind, doc_id))


@router.put("/{kind}/{doc_id}")
async def doc_save(kind: str, doc_id: str, request: Request, keep_times: bool = False):
    stored = user_store.save_doc(ADMIN, kind, doc_id, await read_json(request), keep_times)
    # A song that got a lead sheet hands its own arrangements over to it.
    # Only once the sheet is there: files under an id nobody ever saves would
    # be lost.
    sheet = stored.get("sheet") if kind == "repertoire" else None
    if sheet and arrangements.has_any(doc_id) and library.sheet_of(sheet):
        arrangements.move(doc_id, sheet["id"])
    return stored


@router.delete("/{kind}/{doc_id}")
async def doc_delete(kind: str, doc_id: str):
    user_store.delete_doc(ADMIN, kind, doc_id)
    if kind in ("sheets", "repertoire"):
        arrangements.delete_sheet(doc_id)
    if kind == "sheets":
        own_sheets.delete_lyrics(ADMIN, doc_id)
    if kind == "setlists":
        shares.revoke(doc_id)
    return Response(status_code=204)


@router.post("/sheets/{doc_id}/replace-original")
async def version_replace_original(doc_id: str):
    return {"id": own_sheets.replace_original(ADMIN, doc_id)}


# ── A setlist's share link: /gig/<token> (routes/gig.py) ──────────────

def _share_link(token: str | None) -> dict:
    # The path; the page adds its own origin (the proxy's, not the app's).
    return {"path": f"/gig/{token}" if token else None}


@router.get("/setlists/{setlist_id}/share")
async def share_get(setlist_id: str):
    user_store.get_doc(ADMIN, "setlists", setlist_id)
    return fresh_json(_share_link(shares.token_for(setlist_id)))


@router.post("/setlists/{setlist_id}/share")
async def share_create(setlist_id: str):
    # A new link, replacing the old one (which stops working).
    user_store.get_doc(ADMIN, "setlists", setlist_id)
    return _share_link(shares.create(setlist_id))


@router.delete("/setlists/{setlist_id}/share")
async def share_delete(setlist_id: str):
    shares.revoke(setlist_id)
    return Response(status_code=204)
