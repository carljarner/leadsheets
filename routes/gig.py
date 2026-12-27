"""Share links: a setlist of the admin's or a member's, for anyone with the
link. /gig/<token> (shares.py) shows the setlist's page read-only, and opens the
lead sheets and lyrics of its songs, for the admin's their Arrangements files
too, and nothing else: anything outside the setlist is a 404, as is an unknown
token.

A member decides what their setlist says, and can save one with any ids in it.
So what it may open is looked up among their own things only (_sheet), never
in the archive or Arrangements, and is checked before others get it
(sheets.as_shared)."""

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


def _sheet(user: str, source: str, sheet_id: str) -> dict | None:
    """A song's whole sheet, or None when it's gone (or was never theirs)."""
    try:
        if source == "local":
            return sheets.as_shared(user_store.get_doc(user, "sheets", sheet_id))
        return sheets.get_leadsheet(sheet_id) if user == ADMIN else None
    except NotFound:
        return None


def _gig(token: str) -> tuple[str, dict]:
    """Whose the shared setlist is, and what its pages get: the setlist, its
    songs' whole sheets by id (the archive's and the user's own apart), and the
    link itself (`base`). Whose it is isn't for the pages."""
    user, setlist_id = shares.resolve(token)
    setlist = user_store.get_doc(user, "setlists", setlist_id)
    found: dict[str, dict] = {"archive": {}, "local": {}}
    rows = []
    for row in setlist["rows"] if isinstance(setlist.get("rows"), list) else []:
        if not isinstance(row, dict):
            continue
        if row.get("type") == "break":
            rows.append({"type": "break"})
        elif row.get("type") == "song" and isinstance(row.get("id"), str):
            source, sheet_id = _source(row), row["id"]
            sheet = found[source].get(sheet_id) or _sheet(user, source, sheet_id)
            if sheet:  # or it's deleted since: left out, as in the editor
                found[source][sheet_id] = sheet
                rows.append({"type": "song", "id": sheet_id, "key": str(row.get("key") or ""), "source": source})
    details = {field: str(setlist.get(field) or "") for field in ("name", "date", "notes")}
    return user, {"base": f"/gig/{token}", "setlist": {**details, "rows": rows}, **found}


def _source(row: dict) -> str:
    return "local" if row.get("source") == "local" else "archive"


def _arrangement_owners(user: str, gig: dict) -> set[str]:
    """Whose arrangements the gig may show: its sheets', and a version has
    its original's. Only the admin has any, and they're found by an id alone."""
    if user != ADMIN:
        return set()
    originals = [sheet.get("based_on") for sheet in gig["local"].values()]
    return {*gig["archive"], *gig["local"], *(b["id"] for b in originals if b)}


def _lyrics_of(user: str, gig: dict) -> dict[str, dict]:
    """The lyrics of the gig's songs that have any, by the sheet as the
    setlist's rows name it: "archive:<id>" or "local:<id>". A version's say
    its name."""
    songs = user_store.list_docs(user, "repertoire")
    all_lyrics = user_store.list_docs(user, "lyrics")
    own = user_store.list_docs(user, "sheets")
    found = {}
    for source in ("archive", "local"):
        for sheet_id, sheet in gig[source].items():
            doc = repertoire.lyrics_of_sheet(songs, all_lyrics, own, sheet, source)
            if doc:
                found[f"{source}:{sheet_id}"] = dict(doc, version_name=sheet.get("version_name") or "")
    return found


@router.get("", response_class=HTMLResponse)
async def gig_page(request: Request, token: str):
    user, gig = _gig(token)
    # None leaves the Arrangements out altogether: a member has none.
    folders = None
    if user == ADMIN:
        owners = _arrangement_owners(user, gig)
        folders = {k: v for k, v in arrangements.list_all().items() if k in owners}
    return page(request, "setlist_view.html", library={"archive": []}, folders=folders, shared=gig)


@router.get("/live", response_class=HTMLResponse)
async def live_page(request: Request, token: str):
    user, gig = _gig(token)
    gig["lyrics"] = _lyrics_of(user, gig)
    return page(request, "setlist_live.html", library={"archive": []}, shared=gig)


@router.get("/lyrics")
async def lyrics_download(token: str):
    """The gig's lyrics as one PDF: its songs in order, each in the key it's
    played in, after a page listing those without lyrics."""
    user, gig = _gig(token)
    lyrics_of = _lyrics_of(user, gig)
    songs, missing = [], []
    for row in gig["setlist"]["rows"]:
        if row["type"] != "song":
            continue
        sheet = gig[row["source"]][row["id"]]
        doc = lyrics_of.get(f"{row['source']}:{row['id']}")
        if doc:
            songs.append(lyrics.as_played(doc, sheet.get("key"), row["key"]))
        else:
            version = str(sheet.get("version_name") or "").strip()
            missing.append(f"{sheet['title']} ({version})" if version else sheet["title"])
    if not songs and not missing:
        raise NotFound
    lyrics.check_pdf_size(songs, missing)
    pdf = await run_in_threadpool(lyrics_pdf.build, songs, missing)
    # Named like the page's lead sheet PDFs (static/setlist-pdf.js).
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "", _name(gig)).strip() or "Setlist"
    return pdf_download(pdf, f"{name}, lyrics.pdf")


def _name(gig: dict) -> str:
    return gig["setlist"]["name"].strip()


@router.get("/sheets/{sheet_id}", response_class=HTMLResponse)
async def sheet_page(request: Request, token: str, sheet_id: str):
    # A chart from the gig: Practice mode only, without Customize.
    _, gig = _gig(token)
    sheet = gig["archive"].get(sheet_id) or gig["local"].get(sheet_id)
    if not sheet:
        raise NotFound(sheet_id)
    config = {"canEdit": False, "canCopy": False, "storage": "server", "afterDeleteUrl": gig["base"]}
    back = {"href": gig["base"], "label": _name(gig) or "Setlist"}
    return page(request, "sheet.html", sheet=sheet, config=config, back=back, shared=gig)


@router.get("/arrangements/{sheet_id}/files/{file_id}")
async def arrangement_file(request: Request, token: str, sheet_id: str, file_id: str):
    if sheet_id not in _arrangement_owners(*_gig(token)):
        raise NotFound(sheet_id)
    return file_response(request, sheet_id, file_id)
