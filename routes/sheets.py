"""The Lead Sheets tab and the pages a sheet opens on: the admin's sheets
(the archive) and everyone's own (/draft), also when opened from a setlist."""

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

import arrangements
import library
import sheets
import user_store
from errors import NotFound
from user_store import ADMIN
from web import fresh_json, is_admin, page, read_json, require_admin, require_view, role

router = APIRouter()

# Where a sheet page's back link goes: the Lead Sheets tab, or, for a chart
# opened from a setlist's page, that setlist (?from=<setlist id>).
_SHEETS_BACK = {"href": "/sheets", "label": "Lead Sheets"}


def _setlist_back(request: Request) -> dict:
    setlist_id = request.query_params.get("from", "")
    href = f"/setlist/view#{setlist_id}" if sheets.ID_RE.fullmatch(setlist_id) else "/setlist"
    return {"href": href, "label": "Setlist"}


@router.get("/sheets", response_class=HTMLResponse)
async def sheets_page(request: Request):
    return page(
        request,
        "sheets.html",
        library=library.for_page(request),
        mine=library.mine(request, "repertoire", "sheets", "lyrics"),
    )


@router.get("/new")
async def new_page():
    # Create New used to be a page of its own. Sheets are now made for the
    # songs of the repertoire.
    return RedirectResponse("/repertoire")


# ── The archive ───────────────────────────────────────────────────────

@router.post("/sheets")
async def sheets_create(request: Request):
    # A new sheet's first save. ?song=<id> connects it to the repertoire song
    # it was made for, unless that got one in the meantime.
    require_admin(request)
    sheet = sheets.add_leadsheet(await read_json(request))
    song = library.song(request.query_params.get("song"))
    if song and not song.get("sheet"):
        song["sheet"] = {"id": sheet["id"], "source": "archive"}
        user_store.save_doc(ADMIN, "repertoire", song["id"], song)
        # The files it had without a sheet.
        arrangements.move(song["id"], sheet["id"])
    return sheet


@router.get("/sheets/new", response_class=HTMLResponse)
async def sheet_new_page(request: Request):
    # A new sheet of the admin's, stored by its first save; ?song=<id> makes
    # it that repertoire song's. (Everyone else makes theirs at /draft#new.)
    if not is_admin(request):
        raise NotFound
    song = library.song(request.query_params.get("song"))
    sheet = {"id": "", "title": "Title", "artist": "Artist", "key": "", "elements": []}
    if song:
        sheet.update({field: song[field] for field in ("title", "artist", "key")})
    config = {
        "canEdit": True,
        "canCopy": True,
        "storage": "server",
        "createUrl": f"/sheets?song={quote(song['id'])}" if song else "/sheets",
        "afterDeleteUrl": "/sheets",
    }
    return page(request, "sheet.html", sheet=sheet, config=config, back=_SHEETS_BACK)


def _sheet_page(request: Request, leadsheet_id: str, back: dict) -> Response:
    require_view(request)
    sheet = sheets.get_leadsheet(leadsheet_id)
    admin = is_admin(request)
    # A viewer gets Practice mode only, without Customize.
    config = {
        "canEdit": admin,
        "canCopy": admin,
        "storage": "server",
        "saveUrl": f"/sheets/{sheet['id']}",
        "deleteUrl": f"/sheets/{sheet['id']}/delete",
        "afterDeleteUrl": "/sheets",
    }
    if admin:
        # Its Arrangements go with it, so the delete question mentions them.
        config["arrangementFiles"] = arrangements.file_count(sheet["id"])
    # With its versions, for the list beside it.
    return page(
        request, "sheet.html", sheet=sheet, config=config, back=back,
        mine=library.mine(request, "sheets"),
    )


@router.get("/sheets/{leadsheet_id}", response_class=HTMLResponse)
async def sheet_page(request: Request, leadsheet_id: str):
    return _sheet_page(request, leadsheet_id, _SHEETS_BACK)


@router.get("/setlist/sheets/{leadsheet_id}", response_class=HTMLResponse)
async def setlist_sheet_page(request: Request, leadsheet_id: str):
    # The same page, but in the Setlist tab.
    return _sheet_page(request, leadsheet_id, _setlist_back(request))


@router.get("/sheets/{leadsheet_id}/json")
async def sheet_json(request: Request, leadsheet_id: str):
    # The whole sheet, for the setlist pages to draw into a PDF or live mode.
    require_view(request)
    return fresh_json(sheets.get_leadsheet(leadsheet_id))


@router.post("/sheets/{leadsheet_id}")
async def sheet_save(leadsheet_id: str, request: Request):
    require_admin(request)
    sheets.update_leadsheet(leadsheet_id, await read_json(request))
    return Response(status_code=204)


@router.post("/sheets/{leadsheet_id}/delete")
async def sheet_delete(leadsheet_id: str, request: Request):
    require_admin(request)
    sheets.delete_leadsheet(leadsheet_id)
    arrangements.delete_sheet(leadsheet_id)
    return RedirectResponse("/sheets", status_code=303)


# ── The user's own ────────────────────────────────────────────────────

def _draft_page(request: Request, back: dict) -> Response:
    # The page loads the sheet itself (static/user-store.js) from the id in
    # the URL's #fragment. The admin's own are only versions: a version may
    # replace its original.
    config = {"canEdit": True, "canReplace": is_admin(request), "storage": "local", "afterDeleteUrl": "/sheets"}
    # Versions whose original isn't in the archive (any more) turn into sheets
    # of their own. For a visitor, who can't see the archive, that's all
    # versions of its sheets.
    found = {"archive": library.catalog(request), "readOnly": role(request) == "viewer"}
    return page(
        request, "draft.html", config=config, library=found, back=back,
        mine=library.mine(request, "sheets"),
    )


@router.get("/draft", response_class=HTMLResponse)
async def draft_page(request: Request):
    return _draft_page(request, _SHEETS_BACK)


@router.get("/setlist/draft", response_class=HTMLResponse)
async def setlist_draft_page(request: Request):
    return _draft_page(request, _setlist_back(request))


@router.get("/drafts/{draft_id}", response_class=HTMLResponse)
async def shared_draft_page(request: Request, draft_id: str):
    # One of the admin's versions, for a viewer: Practice mode only. (The
    # admin edits it at /draft#<id>.)
    require_view(request)
    sheet = user_store.get_doc(ADMIN, "sheets", draft_id)
    sheet["title"] = sheet.get("title") or "Untitled"
    config = {"canEdit": False, "canCopy": False, "storage": "server", "afterDeleteUrl": "/sheets"}
    return page(request, "sheet.html", sheet=sheet, config=config, back=_SHEETS_BACK)
