"""The Setlist tab. The setlists are the user's own (static/user-store.js),
so these pages draw them themselves: the setlist's id is in the URL's
#fragment. A chart opened from a setlist is in routes/sheets.py, and a
setlist shared with a link in routes/gig.py."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

import library
import shares
import user_store
from user_store import ADMIN
from web import is_admin, page, role

router = APIRouter()


@router.get("/setlist", response_class=HTMLResponse)
async def setlists_page(request: Request):
    # The setlists as gig cards, upcoming and past.
    return page(
        request,
        "setlists.html",
        mine=library.mine(request, "setlists"),
        shared_ids=shares.shared_ids() if is_admin(request) else [],
    )


@router.get("/setlist/edit", response_class=HTMLResponse)
async def setlist_edit_page(request: Request):
    # Its songs, picked from the archive and the user's own sheets.
    return _setlist_page(request, "setlist_edit.html")


@router.get("/setlist/view", response_class=HTMLResponse)
async def setlist_view_page(request: Request):
    # The setlist's own page: its details, which save by themselves, and its
    # songs, each opening its lead sheet in the setlist's key.
    return _setlist_page(request, "setlist_view.html")


def _setlist_page(request: Request, name: str) -> Response:
    return page(
        request,
        name,
        library={"archive": library.catalog(request)},
        mine=library.mine(request, "sheets", "setlists"),
    )


@router.get("/setlist/live", response_class=HTMLResponse)
async def setlist_live_page(request: Request):
    # The setlist on stage: its charts (or lyrics) one song at a time. A
    # viewer's setlist plays the admin's sheets, so it gets their lyrics too.
    found = library.for_page(request)
    if role(request) == "viewer":
        found["lyrics"] = user_store.list_docs(ADMIN, "lyrics")
    return page(
        request,
        "setlist_live.html",
        library=found,
        mine=library.mine(request, "repertoire", "sheets", "lyrics", "setlists"),
    )
