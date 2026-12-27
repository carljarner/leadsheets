"""Share links: one of the admin's setlists for anyone with the link.
/gig/<token> (shares.py) shows the setlist's page read-only, and opens the
lead sheets, Arrangements files and lyrics of its songs and nothing else:
anything outside the setlist is a 404, as is an unknown token."""

import re

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from starlette.concurrency import run_in_threadpool

import arrangements
import lyrics
import lyrics_pdf
import repertoire
import shares
import sheets
import user_store
from errors import NotFound
from routes.arrangements import file_response
from user_store import ADMIN
from web import page, pdf_download

router = APIRouter(prefix="/gig/{token}")


def _songs(setlist: dict) -> list[dict]:
    """The setlist's rows that are songs."""
    rows = [r for r in setlist.get("rows") or [] if isinstance(r, dict)]
    return [r for r in rows if r.get("type") == "song" and isinstance(r.get("id"), str)]


def _source(row: dict) -> str:
    return "local" if row.get("source") == "local" else "archive"


def _gig(token: str) -> dict:
    """The shared setlist, its songs' whole sheets by id (the archive's and
    the admin's versions apart), and the link itself (`base`)."""
    setlist = user_store.get_doc(ADMIN, "setlists", shares.resolve(token))
    found: dict[str, dict] = {"archive": {}, "local": {}}
    for row in _songs(setlist):
        source = _source(row)
        try:
            if source == "local":
                sheet = user_store.get_doc(ADMIN, "sheets", row["id"])
                sheet["title"] = sheet.get("title") or "Untitled"
            else:
                sheet = sheets.get_leadsheet(row["id"])
        except NotFound:
            continue  # deleted since: the page drops it, as the editor does
        found[source][row["id"]] = sheet
    return {"base": f"/gig/{token}", "setlist": setlist, **found}


def _arrangement_owners(gig: dict) -> set[str]:
    """Whose arrangements the gig may show: its sheets', and a version has
    its original's."""
    originals = [sheet.get("based_on") for sheet in gig["local"].values()]
    return {*gig["archive"], *gig["local"], *(b["id"] for b in originals if b)}


def _lyrics_of(gig: dict) -> dict[str, dict]:
    """The lyrics of the gig's songs that have any, by the sheet as the
    setlist's rows name it: "archive:<id>" or "local:<id>". A version's say
    its name."""
    songs = user_store.list_docs(ADMIN, "repertoire")
    all_lyrics = user_store.list_docs(ADMIN, "lyrics")
    own = user_store.list_docs(ADMIN, "sheets")
    found = {}
    for source in ("archive", "local"):
        for sheet_id, sheet in gig[source].items():
            doc = repertoire.lyrics_of_sheet(songs, all_lyrics, own, sheet, source)
            if doc:
                found[f"{source}:{sheet_id}"] = dict(doc, version_name=sheet.get("version_name") or "")
    return found


@router.get("", response_class=HTMLResponse)
async def gig_page(request: Request, token: str):
    gig = _gig(token)
    owners = _arrangement_owners(gig)
    folders = {k: v for k, v in arrangements.list_all().items() if k in owners}
    return page(request, "setlist_view.html", library={"archive": []}, folders=folders, shared=gig)


@router.get("/live", response_class=HTMLResponse)
async def live_page(request: Request, token: str):
    gig = _gig(token)
    gig["lyrics"] = _lyrics_of(gig)
    return page(request, "setlist_live.html", library={"archive": []}, shared=gig)


@router.get("/lyrics")
async def lyrics_download(token: str):
    """The gig's lyrics as one PDF: its songs in order, each in the key it's
    played in, after a page listing those without lyrics."""
    gig = _gig(token)
    lyrics_of = _lyrics_of(gig)
    songs, missing = [], []
    for row in _songs(gig["setlist"]):
        source = _source(row)
        sheet = gig[source].get(row["id"])
        if not sheet:
            continue  # deleted since
        doc = lyrics_of.get(f"{source}:{row['id']}")
        if doc:
            songs.append(lyrics.as_played(doc, sheet.get("key"), row.get("key")))
        else:
            version = str(sheet.get("version_name") or "").strip()
            missing.append(f"{sheet['title']} ({version})" if version else sheet["title"])
    if not songs and not missing:
        raise NotFound
    pdf = await run_in_threadpool(lyrics_pdf.build, songs, missing)
    # Named like the page's lead sheet PDFs (static/setlist-pdf.js).
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "", _name(gig)).strip() or "Setlist"
    return pdf_download(pdf, f"{name}, lyrics.pdf")


def _name(gig: dict) -> str:
    return str(gig["setlist"].get("name") or "").strip()


@router.get("/sheets/{sheet_id}", response_class=HTMLResponse)
async def sheet_page(request: Request, token: str, sheet_id: str):
    # A chart from the gig: Practice mode only, without Customize.
    gig = _gig(token)
    sheet = gig["archive"].get(sheet_id) or gig["local"].get(sheet_id)
    if not sheet:
        raise NotFound(sheet_id)
    config = {"canEdit": False, "canCopy": False, "storage": "server", "afterDeleteUrl": gig["base"]}
    back = {"href": gig["base"], "label": _name(gig) or "Setlist"}
    return page(request, "sheet.html", sheet=sheet, config=config, back=back, shared=gig)


@router.get("/arrangements/{sheet_id}/files/{file_id}")
async def arrangement_file(request: Request, token: str, sheet_id: str, file_id: str):
    if sheet_id not in _arrangement_owners(_gig(token)):
        raise NotFound(sheet_id)
    return file_response(request, sheet_id, file_id)
