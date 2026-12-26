"""The Repertoire tab: the user's songs, which everything else hangs on."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

import arrangements
import library
from web import can_view, page

router = APIRouter()


@router.get("/repertoire", response_class=HTMLResponse)
async def repertoire_page(request: Request):
    # Which songs have arrangements, by their lead sheet's id or their own
    # (see arrangements.py). None for a visitor, who has no Arrangements.
    files = None
    if can_view(request):
        files = {
            sheet_id: sum(len(f["files"]) for f in folders)
            for sheet_id, folders in arrangements.list_all().items()
        }
    return page(
        request,
        "repertoire.html",
        library=library.for_page(request),
        mine=library.mine(request, "repertoire", "sheets", "lyrics"),
        files=files,
    )
