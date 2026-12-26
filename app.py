import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

import arrangements
import lyrics
import lyrics_pdf
import own_sheets
import repertoire
import shares
import sheets
import user_store


def _secrets(name: str) -> list[str]:
    """A comma-separated env var as a list, e.g. ADMIN_PASSWORD="a,b" lets
    either password in."""
    return [p.strip() for p in os.environ.get(name, "").split(",") if p.strip()]


ADMIN_PASSWORDS = _secrets("ADMIN_PASSWORD")
# Optional: sees what the admin sees (the archive, the admin's versions,
# repertoire, lyrics and Arrangements), read-only.
VIEWER_PASSWORDS = _secrets("VIEWER_PASSWORD")
# One token per site that reads the archive (e.g. the James Band intern app).
API_TOKENS = _secrets("API_TOKEN")
SESSION_SECRET = os.environ["SESSION_SECRET"]
SECURE_COOKIES = os.environ.get("SECURE_COOKIES") == "1"
if not ADMIN_PASSWORDS:
    raise RuntimeError("ADMIN_PASSWORD must be set.")

MAX_BODY = 1_000_000


def _static_version() -> str:
    """Short hash of everything under static/, so URLs like
    /static/style.css?v=<hash> change whenever a deploy changes a file."""
    digest = hashlib.sha1()
    for path in sorted(Path("static").rglob("*")):
        if path.is_file():
            digest.update(str(path).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


class VersionedStaticFiles(StaticFiles):
    """Versioned requests (?v=...) are cached for good; the URL changes on
    the next deploy. Unversioned ones keep the default revalidation."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if b"v=" in scope.get("query_string", b""):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", VersionedStaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
templates.env.globals["static_version"] = _static_version()


def _matches(value: str, candidates: list[str]) -> bool:
    return any(secrets.compare_digest(value.encode(), c.encode()) for c in candidates)


def role(request: Request) -> str | None:
    return request.session.get("role")


def is_admin(request: Request) -> bool:
    return role(request) == "admin"


def can_view(request: Request) -> bool:
    """The admin, or a viewer: may see the archive and the admin's versions,
    repertoire, lyrics and Arrangements. Only the admin may change them."""
    return role(request) in ("admin", "viewer")


def require_admin(request: Request) -> None:
    if not is_admin(request):
        raise HTTPException(status_code=403, detail="Only the admin can change the archive.")


def _archive(request: Request) -> list[dict]:
    """The archive's sheets, or none: only the admin and viewers may see the archive."""
    return sheets.list_leadsheets() if can_view(request) else []


def _archive_sheet(request: Request, leadsheet_id: str) -> dict:
    # A 404 for everyone else, so they can't tell which sheets exist.
    if not can_view(request):
        raise HTTPException(status_code=404)
    try:
        return sheets.get_leadsheet(leadsheet_id)
    except KeyError:
        raise HTTPException(status_code=404)


def _json(data) -> str:
    """JSON safe to put inside a <script> tag."""
    return json.dumps(data).replace("</", "<\\/")


@app.middleware("http")
async def hide_login(request: Request, call_next):
    # The site is public; only the admin's login page stays out of search.
    response = await call_next(request)
    if request.url.path == "/login":
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    elif request.url.path.startswith("/gig/"):
        # A share link's token is its password: out of search, and not
        # passed on in the Referer of links followed from it.
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.middleware("http")
async def drop_prefetched(request: Request, call_next):
    # A tab the browser fetched ahead on hover (base.html's speculation
    # rules) is from before this change, and would be shown without it.
    response = await call_next(request)
    if request.method not in ("GET", "HEAD"):
        response.headers["Clear-Site-Data"] = '"prefetchCache"'
    return response


app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    https_only=SECURE_COOKIES,
    max_age=60 * 60 * 24 * 90,
)


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots():
    return "User-agent: *\nDisallow: /login\nDisallow: /gig/\n"


@app.get("/login", response_class=HTMLResponse)
async def login_form(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/login")
async def login(request: Request, password: str = Form(...)):
    if _matches(password, ADMIN_PASSWORDS):
        request.session["role"] = "admin"
    elif _matches(password, VIEWER_PASSWORDS):
        request.session["role"] = "viewer"
    else:
        return templates.TemplateResponse(
            request, "login.html", {"error": "Wrong password"}, status_code=401
        )
    return RedirectResponse("/sheets", status_code=303)


@app.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/sheets", status_code=303)


@app.get("/")
async def home():
    return RedirectResponse("/sheets")


# ── The library: a user's repertoire, and the sheets, lyrics and
# arrangements of its songs ──────────────────────────────────────────────
# Everyone has one (static/user-store.js), so the pages draw it themselves
# (static/library.js). What the page gets from here is the archive, and, for
# a viewer, the admin's whole library to look at.

def _library(request: Request) -> dict:
    library: dict = {"archive": _catalog(request)}
    if role(request) == "viewer":
        library.update(
            readOnly=True,
            songs=user_store.list_docs(ADMIN_USER, "repertoire"),
            sheets=[
                {k: d[k] for k in ("id", "title", "artist", "key", "based_on", "version_name") if k in d}
                for d in _versions()
            ],
            lyrics=[
                {k: v for k, v in d.items() if k != "blocks"}
                for d in user_store.list_docs(ADMIN_USER, "lyrics")
            ],
        )
    return library


@app.get("/sheets", response_class=HTMLResponse)
async def sheets_page(request: Request):
    return templates.TemplateResponse(request, "sheets.html", {"library_json": _json(_library(request))})


@app.get("/repertoire", response_class=HTMLResponse)
async def repertoire_page(request: Request):
    # Which songs have arrangements, by their lead sheet's id or their own
    # (see arrangements.py). Nothing for a visitor, who has no Arrangements.
    files = None
    if can_view(request):
        files = {
            sheet_id: sum(len(f["files"]) for f in folders)
            for sheet_id, folders in arrangements.list_all().items()
        }
    return templates.TemplateResponse(
        request,
        "repertoire.html",
        {
            "library_json": _json(_library(request)),
            "files_json": _json(files),
            "has_arrangements": files is not None,
            "read_only": role(request) == "viewer",
        },
    )


@app.get("/lyrics", response_class=HTMLResponse)
async def lyrics_page(request: Request):
    return templates.TemplateResponse(
        request,
        "lyrics.html",
        {"library_json": _json(_library(request)), "read_only": role(request) == "viewer"},
    )


@app.get("/lyrics/edit", response_class=HTMLResponse)
async def lyrics_edit_page(request: Request):
    # The lyrics are the user's own: the page loads them from the id in the
    # URL's #fragment (#new for new ones, ?song=<id> naming their song).
    if role(request) == "viewer":
        return RedirectResponse("/lyrics")
    return templates.TemplateResponse(
        request,
        "lyrics_editor.html",
        {"library_json": _json(_library(request)), "doc_json": "null", "links_json": "[]", "read_only": False},
    )


@app.post("/lyrics/pdf")
async def lyrics_pdf_make(request: Request):
    """The lyrics sent along as an A4 PDF, for the phone page's PDF and Share
    buttons. Nothing is stored: a visitor's lyrics are only in their browser."""
    try:
        doc = lyrics.clean_for_pdf(await _read_json(request))
    except (ValueError, TypeError) as exc:
        return Response(content=str(exc), status_code=400)
    pdf = await run_in_threadpool(lyrics_pdf.build, [doc])
    return Response(content=pdf, media_type="application/pdf", headers={"Cache-Control": "no-store"})


@app.get("/lyrics/{lyrics_id}", response_class=HTMLResponse)
async def shared_lyrics_page(request: Request, lyrics_id: str):
    # The admin's lyrics, for a viewer to read. (The admin edits them at
    # /lyrics/edit#<id>.)
    if not can_view(request):
        raise HTTPException(status_code=404)
    try:
        doc = user_store.get_doc(ADMIN_USER, "lyrics", lyrics_id)
    except KeyError:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        request,
        "lyrics_editor.html",
        {
            "library_json": _json({"archive": [], "readOnly": True}),
            "doc_json": _json(doc),
            "links_json": _json(_practice_links(lyrics_id)),
            "read_only": True,
        },
    )


def _practice_links(lyrics_id: str) -> list[dict]:
    """The YouTube and Spotify links of the lead sheet of the lyrics' song,
    for the lyrics page's Links box. The same as Library.practiceLinks in
    static/library.js."""
    songs = user_store.list_docs(ADMIN_USER, "repertoire")
    ref = next((s.get("sheet") for s in songs if s.get("lyrics") == lyrics_id), None)
    sheet = _sheet_of(ref) if ref else None
    if not sheet:
        return []
    return [
        {"label": label, "url": sheet[field]}
        for field, label in (("youtube_url", "YouTube"), ("spotify_url", "Spotify"))
        if str(sheet.get(field) or "").lower().startswith(("http://", "https://"))
    ]


def _sheet_of(ref: dict) -> dict | None:
    """The sheet a repertoire song is connected to ({"id", "source"}), or
    None when it's gone."""
    try:
        if ref["source"] == "local":
            return user_store.get_doc(ADMIN_USER, "sheets", ref["id"])
        return sheets.get_leadsheet(ref["id"])
    except KeyError:
        return None


async def _read_json(request: Request) -> dict:
    body = await request.body()
    if len(body) > MAX_BODY:
        raise ValueError("The sheet is too large to save.")
    doc = json.loads(body)
    if not isinstance(doc, dict):
        raise ValueError("Malformed lead sheet document.")
    return doc


@app.post("/sheets")
async def sheets_create(request: Request):
    # A new sheet's first save. ?song=<id> connects it to the repertoire song
    # it was made for, unless that got one in the meantime.
    require_admin(request)
    try:
        sheet = sheets.add_leadsheet(await _read_json(request))
    except (ValueError, TypeError) as exc:
        return Response(content=str(exc), status_code=400)
    song = _song(request.query_params.get("song"))
    if song and not song.get("sheet"):
        song["sheet"] = {"id": sheet["id"], "source": "archive"}
        user_store.save_doc(ADMIN_USER, "repertoire", song["id"], song)
        # The files it had without a sheet.
        arrangements.move(song["id"], sheet["id"])
    return sheet


def _song(song_id: str | None) -> dict | None:
    try:
        return user_store.get_doc(ADMIN_USER, "repertoire", song_id)
    except KeyError:
        return None


# Where a sheet page's back link goes: the Lead Sheets tab, or -- for a
# chart opened from a setlist's gig page -- that gig.
_SHEETS_BACK = {"href": "/sheets", "label": "Lead Sheets"}


def _setlist_back(request: Request) -> dict:
    setlist_id = request.query_params.get("from", "")
    href = f"/setlist/view#{setlist_id}" if sheets.ID_RE.fullmatch(setlist_id) else "/setlist"
    return {"href": href, "label": "Setlist"}


@app.get("/sheets/new", response_class=HTMLResponse)
async def sheet_new_page(request: Request):
    # A new sheet of the admin's, stored by its first save; ?song=<id> makes
    # it that repertoire song's. (Everyone else makes theirs at /draft#new.)
    if not is_admin(request):
        raise HTTPException(status_code=404)
    song = _song(request.query_params.get("song")) or {}
    sheet = {
        "id": "",
        "title": song.get("title") or "Title",
        "artist": song.get("artist", "") if song else "Artist",
        "key": song.get("key", ""),
        "elements": [],
    }
    config = {
        "canEdit": True,
        "canCopy": True,
        "storage": "server",
        "createUrl": f"/sheets?song={quote(song['id'])}" if song else "/sheets",
        "afterDeleteUrl": "/sheets",
    }
    return templates.TemplateResponse(
        request,
        "sheet.html",
        {"sheet": sheet, "sheet_json": _json(sheet), "config_json": _json(config), "back": _SHEETS_BACK},
    )


@app.get("/sheets/{leadsheet_id}", response_class=HTMLResponse)
async def sheet_page(request: Request, leadsheet_id: str):
    return _sheet_page(request, leadsheet_id, _SHEETS_BACK)


def _sheet_page(request: Request, leadsheet_id: str, back: dict) -> Response:
    sheet = _archive_sheet(request, leadsheet_id)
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
    return templates.TemplateResponse(
        request,
        "sheet.html",
        {
            "sheet": sheet,
            "sheet_json": _json(sheet),
            "config_json": _json(config),
            "back": back,
        },
    )


@app.get("/sheets/{leadsheet_id}/json")
async def sheet_json(request: Request, leadsheet_id: str):
    # The whole sheet, for the setlist page to draw into its PDF.
    sheet = _archive_sheet(request, leadsheet_id)
    return JSONResponse(sheet, headers={"Cache-Control": "no-store"})


@app.post("/sheets/{leadsheet_id}")
async def sheet_save(leadsheet_id: str, request: Request):
    require_admin(request)
    try:
        sheets.update_leadsheet(leadsheet_id, await _read_json(request))
    except KeyError:
        raise HTTPException(status_code=404)
    except (ValueError, TypeError) as exc:
        return Response(content=str(exc), status_code=400)
    return Response(status_code=204)


@app.post("/sheets/{leadsheet_id}/delete")
async def sheet_delete(leadsheet_id: str, request: Request):
    require_admin(request)
    try:
        sheets.delete_leadsheet(leadsheet_id)
    except KeyError:
        raise HTTPException(status_code=404)
    arrangements.delete_sheet(leadsheet_id)
    return RedirectResponse("/sheets", status_code=303)


# The setlists are the user's own (static/user-store.js: in the browser, or
# on the server for the admin), so these pages draw them themselves: the
# setlist's id is in the URL's #fragment.

def _catalog(request: Request) -> list[dict]:
    """The archive, as the setlist pages pick from and look up songs."""
    if can_view(request):
        own_sheets.settle(ADMIN_USER)  # so that it has all of the admin's sheets
    return [
        {"id": s["id"], "title": s["title"], "artist": s.get("artist", ""), "key": s.get("key", "")}
        for s in _archive(request)
    ]


# What the editor draws off screen before the first sheet of a PDF or live mode.
_BLANK_SHEET = {"id": "", "title": "", "artist": "", "key": "", "elements": []}


@app.get("/setlist", response_class=HTMLResponse)
async def setlists_page(request: Request):
    # The setlists as gig cards, upcoming and past.
    return templates.TemplateResponse(request, "setlists.html", {})


@app.get("/setlist/edit", response_class=HTMLResponse)
async def setlist_edit_page(request: Request):
    # Gets the archive to pick from.
    return templates.TemplateResponse(request, "setlist.html", {"sheets_json": _json(_catalog(request))})


@app.get("/setlist/view", response_class=HTMLResponse)
async def setlist_view_page(request: Request):
    # The setlist's own page: its details, which save by themselves, and its
    # songs, each opening its lead sheet in the setlist's key.
    return templates.TemplateResponse(
        request,
        "setlist_view.html",
        {
            "sheets_json": _json(_catalog(request)),
            "sheet_json": _json(_BLANK_SHEET),
        },
    )


@app.get("/setlist/live", response_class=HTMLResponse)
async def setlist_live_page(request: Request):
    # The setlist on stage: its charts (or lyrics) one song at a time. A
    # viewer's setlist plays the admin's sheets, so it gets their lyrics too.
    library = _library(request)
    if library.get("readOnly"):
        library["lyrics"] = user_store.list_docs(ADMIN_USER, "lyrics")
    return templates.TemplateResponse(
        request,
        "setlist_live.html",
        {"library_json": _json(library), "sheet_json": _json(_BLANK_SHEET)},
    )


# A chart opened from a gig page: the sheet page as ever, but in the Setlist
# tab and with a link back to the gig (?from=<setlist id>).
@app.get("/setlist/sheets/{leadsheet_id}", response_class=HTMLResponse)
async def setlist_sheet_page(request: Request, leadsheet_id: str):
    return _sheet_page(request, leadsheet_id, _setlist_back(request))


@app.get("/setlist/draft", response_class=HTMLResponse)
async def setlist_draft_page(request: Request):
    return _draft_page(request, _setlist_back(request))


@app.get("/new")
async def new_page():
    # Create New used to be a page of its own. Sheets are now made for the
    # songs of the repertoire.
    return RedirectResponse("/repertoire")


@app.get("/draft", response_class=HTMLResponse)
async def draft_page(request: Request):
    return _draft_page(request, _SHEETS_BACK)


def _draft_page(request: Request, back: dict) -> Response:
    # The sheet itself lives in the browser (localStorage); the page loads it
    # from the id in the URL's #fragment.
    # (The admin's own are only versions: a version may replace its original.)
    config = {"canEdit": True, "canReplace": is_admin(request), "storage": "local", "afterDeleteUrl": "/sheets"}
    # The archive comes with the library, so versions whose original was
    # deleted from it (or, for everyone but the admin, all versions of archive
    # sheets) turn into sheets of their own.
    return templates.TemplateResponse(
        request,
        "draft.html",
        {"config_json": _json(config), "library_json": _json(_library(request)), "back": back},
    )


@app.get("/drafts/{draft_id}", response_class=HTMLResponse)
async def shared_draft_page(request: Request, draft_id: str):
    # One of the admin's versions, for a viewer: Practice mode only. (The
    # admin edits it at /draft#<id>.)
    if not can_view(request):
        raise HTTPException(status_code=404)
    try:
        sheet = user_store.get_doc(ADMIN_USER, "sheets", draft_id)
    except KeyError:
        raise HTTPException(status_code=404)
    sheet = dict(sheet, title=sheet.get("title") or "Untitled")
    config = {"canEdit": False, "canCopy": False, "storage": "server", "afterDeleteUrl": "/sheets"}
    return templates.TemplateResponse(
        request,
        "sheet.html",
        {"sheet": sheet, "sheet_json": _json(sheet), "config_json": _json(config), "back": _SHEETS_BACK},
    )


# ── Arrangements: sheet music for each of the admin's sheets ──────────
# The admin's and viewers' (read-only), like the archive: a 404 for everyone
# else. Every repertoire song has a card, and so has every sheet not
# connected to one; the files sit in named folders (arrangements.py).

def _versions() -> list[dict]:
    """The admin's own sheets, by title: the versions made with Customize
    (own_sheets.py)."""
    docs = user_store.list_docs(ADMIN_USER, "sheets")
    return sorted(docs, key=lambda d: (d.get("title") or "Untitled").casefold())


def _arrangement_sheet(request: Request, sheet_id: str, write: bool = False) -> None:
    """Only the admin's sheets and repertoire songs have arrangements. Viewers may open and download them; only the admin may
    change them."""
    if not can_view(request):
        raise HTTPException(status_code=404)
    if write:
        require_admin(request)
    if _sheet_of({"id": sheet_id, "source": "archive"}) or _sheet_of({"id": sheet_id, "source": "local"}):
        return
    # A repertoire song without a lead sheet keeps its own.
    try:
        user_store.get_doc(ADMIN_USER, "repertoire", sheet_id)
    except KeyError:
        raise HTTPException(status_code=404)


@app.get("/arrangements", response_class=HTMLResponse)
async def arrangements_page(request: Request):
    if not can_view(request):
        raise HTTPException(status_code=404)

    return templates.TemplateResponse(
        request,
        "arrangements.html",
        {
            "library_json": _json(_library(request)),
            "folders_json": _json(arrangements.list_all()),
            "max_mb": arrangements.MAX_FILE_BYTES // (1024 * 1024),
            "can_edit": is_admin(request),
        },
    )


def _arrangement_error(exc: Exception) -> Response:
    return Response(content=str(exc), status_code=400)


@app.post("/arrangements/{sheet_id}/folders")
async def arrangement_folder_add(sheet_id: str, request: Request):
    _arrangement_sheet(request, sheet_id, write=True)
    try:
        return arrangements.add_folder(sheet_id, (await _read_json(request)).get("name"))
    except (ValueError, TypeError) as exc:
        return _arrangement_error(exc)


@app.post("/arrangements/{sheet_id}/folders/{folder_id}")
async def arrangement_folder_rename(sheet_id: str, folder_id: str, request: Request):
    _arrangement_sheet(request, sheet_id, write=True)
    try:
        return arrangements.rename_folder(sheet_id, folder_id, (await _read_json(request)).get("name"))
    except KeyError:
        raise HTTPException(status_code=404)
    except (ValueError, TypeError) as exc:
        return _arrangement_error(exc)


@app.post("/arrangements/{sheet_id}/folders/{folder_id}/delete")
async def arrangement_folder_delete(sheet_id: str, folder_id: str, request: Request):
    _arrangement_sheet(request, sheet_id, write=True)
    try:
        arrangements.delete_folder(sheet_id, folder_id)
    except KeyError:
        raise HTTPException(status_code=404)
    return Response(status_code=204)


@app.post("/arrangements/{sheet_id}/folders/{folder_id}/files")
async def arrangement_file_add(sheet_id: str, folder_id: str, request: Request):
    # The file is the raw body; its name (with the extension) is ?name=.
    _arrangement_sheet(request, sheet_id, write=True)
    too_large = f"The file is too large (max {arrangements.MAX_FILE_BYTES // (1024 * 1024)} MB)."
    try:
        declared = int(request.headers.get("content-length", "0"))
    except ValueError:
        declared = 0
    if declared > arrangements.MAX_FILE_BYTES:
        return Response(content=too_large, status_code=413)
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > arrangements.MAX_FILE_BYTES:
            return Response(content=too_large, status_code=413)
    try:
        return arrangements.add_file(sheet_id, folder_id, request.query_params.get("name", ""), bytes(data))
    except KeyError:
        raise HTTPException(status_code=404)
    except ValueError as exc:
        return _arrangement_error(exc)


@app.get("/arrangements/{sheet_id}/files/{file_id}")
async def arrangement_file_get(sheet_id: str, file_id: str, request: Request):
    _arrangement_sheet(request, sheet_id)
    return _arrangement_file(request, sheet_id, file_id)


def _arrangement_file(request: Request, sheet_id: str, file_id: str) -> Response:
    try:
        record, path = arrangements.get_file(sheet_id, file_id)
    except KeyError:
        raise HTTPException(status_code=404)
    filename = f"{record['name']}.{record['ext']}"
    # PDFs open in the browser; MuseScore files (and ?download=1) are saved.
    inline = record["ext"] == "pdf" and request.query_params.get("download") != "1"
    fallback = filename.encode("ascii", "replace").decode().replace('"', "'").replace("?", "_")
    disposition = f"{'inline' if inline else 'attachment'}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"
    return FileResponse(
        path,
        media_type="application/pdf" if record["ext"] == "pdf" else "application/octet-stream",
        headers={"Content-Disposition": disposition, "Cache-Control": "no-store"},
    )


@app.post("/arrangements/{sheet_id}/files/{file_id}")
async def arrangement_file_rename(sheet_id: str, file_id: str, request: Request):
    _arrangement_sheet(request, sheet_id, write=True)
    try:
        return arrangements.rename_file(sheet_id, file_id, (await _read_json(request)).get("name"))
    except KeyError:
        raise HTTPException(status_code=404)
    except (ValueError, TypeError) as exc:
        return _arrangement_error(exc)


@app.post("/arrangements/{sheet_id}/files/{file_id}/delete")
async def arrangement_file_delete(sheet_id: str, file_id: str, request: Request):
    _arrangement_sheet(request, sheet_id, write=True)
    try:
        arrangements.delete_file(sheet_id, file_id)
    except KeyError:
        raise HTTPException(status_code=404)
    return Response(status_code=204)


# ── The admin's own versions, setlists, repertoire and lyrics ─────────
# Everyone else keeps theirs in the browser; the admin's are kept here, so they're
# the same on every device. static/user-store.js calls these.
ADMIN_USER = "admin"


@app.get("/me/shares")
async def me_shares(request: Request):
    # The setlists with a share link, for the Setlist tab's cards.
    require_admin(request)
    return JSONResponse(shares.shared_ids(), headers={"Cache-Control": "no-store"})


@app.get("/me/{kind}")
async def me_list(kind: str, request: Request):
    require_admin(request)
    try:
        docs = user_store.list_docs(ADMIN_USER, kind)
    except KeyError:
        raise HTTPException(status_code=404)
    return JSONResponse(docs, headers={"Cache-Control": "no-store"})


@app.get("/me/{kind}/{doc_id}")
async def me_get(kind: str, doc_id: str, request: Request):
    require_admin(request)
    try:
        doc = user_store.get_doc(ADMIN_USER, kind, doc_id)
    except KeyError:
        raise HTTPException(status_code=404)
    return JSONResponse(doc, headers={"Cache-Control": "no-store"})


@app.put("/me/{kind}/{doc_id}")
async def me_save(kind: str, doc_id: str, request: Request):
    require_admin(request)
    try:
        doc = await _read_json(request)
        stored = user_store.save_doc(
            ADMIN_USER, kind, doc_id, doc, keep_times=request.query_params.get("keep_times") == "1"
        )
        # A song that got a lead sheet hands its own arrangements over to it.
        # Only once the sheet is there: files under an id nobody ever saves
        # would be lost.
        if kind == "repertoire" and stored.get("sheet") and arrangements.has_any(doc_id):
            if _sheet_of(stored["sheet"]):
                arrangements.move(doc_id, stored["sheet"]["id"])
        return stored
    except KeyError:
        raise HTTPException(status_code=404)
    except (ValueError, TypeError) as exc:
        return Response(content=str(exc), status_code=400)


@app.post("/me/sheets/{doc_id}/replace-original")
async def version_replace_original(doc_id: str, request: Request):
    require_admin(request)
    try:
        return {"id": own_sheets.replace_original(ADMIN_USER, doc_id)}
    except KeyError:
        raise HTTPException(status_code=404)
    except (ValueError, TypeError) as exc:
        return Response(content=str(exc), status_code=400)


@app.delete("/me/{kind}/{doc_id}")
async def me_delete(kind: str, doc_id: str, request: Request):
    require_admin(request)
    try:
        user_store.delete_doc(ADMIN_USER, kind, doc_id)
    except KeyError:
        raise HTTPException(status_code=404)
    if kind in ("sheets", "repertoire"):
        arrangements.delete_sheet(doc_id)
    elif kind == "setlists":
        shares.revoke(doc_id)
    return Response(status_code=204)


# ── Share links: one of the admin's setlists for anyone with the link ──
# /gig/<token> (shares.py) shows the setlist's page read-only, and opens the
# lead sheets, Arrangements files and lyrics of its songs --
# nothing else: anything outside the setlist is a 404, as is an unknown token.

def _share_link(token: str) -> dict:
    # The path; the page adds its own origin (the proxy's, not the app's).
    return {"path": f"/gig/{token}"}


def _admin_setlist(setlist_id: str) -> dict:
    try:
        return user_store.get_doc(ADMIN_USER, "setlists", setlist_id)
    except KeyError:
        raise HTTPException(status_code=404)


@app.get("/me/setlists/{setlist_id}/share")
async def share_get(setlist_id: str, request: Request):
    require_admin(request)
    _admin_setlist(setlist_id)
    token = shares.token_for(setlist_id)
    if not token:
        raise HTTPException(status_code=404)
    return JSONResponse(_share_link(token), headers={"Cache-Control": "no-store"})


@app.post("/me/setlists/{setlist_id}/share")
async def share_create(setlist_id: str, request: Request):
    # A new link, replacing the old one (which stops working).
    require_admin(request)
    _admin_setlist(setlist_id)
    return _share_link(shares.create(setlist_id))


@app.delete("/me/setlists/{setlist_id}/share")
async def share_delete(setlist_id: str, request: Request):
    require_admin(request)
    shares.revoke(setlist_id)
    return Response(status_code=204)


def _shared_gig(token: str) -> dict:
    """The shared setlist and what it may show: its songs' sheets (whole,
    archive and the admin's versions by id) and whose Arrangements they have
    (a version has its original's)."""
    try:
        setlist = user_store.get_doc(ADMIN_USER, "setlists", shares.resolve(token))
    except KeyError:
        raise HTTPException(status_code=404)
    archive: dict[str, dict] = {}
    local: dict[str, dict] = {}
    for row in setlist.get("rows") or []:
        if not isinstance(row, dict) or row.get("type") != "song" or not isinstance(row.get("id"), str):
            continue
        try:
            if row.get("source") == "local":
                sheet = user_store.get_doc(ADMIN_USER, "sheets", row["id"])
                local[row["id"]] = dict(sheet, title=sheet.get("title") or "Untitled")
            else:
                archive[row["id"]] = sheets.get_leadsheet(row["id"])
        except KeyError:
            continue  # deleted since: the page drops it, as the editor does
    owners = set(archive) | set(local)
    for sheet in list(archive.values()) + list(local.values()):
        based_on = sheet.get("based_on")
        if isinstance(based_on, dict) and isinstance(based_on.get("id"), str):
            owners.add(based_on["id"])
    return {
        "token": token,
        "setlist": setlist,
        "archive": archive,
        "local": local,
        "owners": owners,
        "home": f"/gig/{token}",
    }


@app.get("/gig/{token}", response_class=HTMLResponse)
async def shared_gig_page(request: Request, token: str):
    gig = _shared_gig(token)
    folders = {k: v for k, v in arrangements.list_all().items() if k in gig["owners"]}
    shared = {
        "setlist": gig["setlist"],
        "archive": gig["archive"],
        "local": gig["local"],
        "base": gig["home"],
    }
    return templates.TemplateResponse(
        request,
        "setlist_view.html",
        {
            "sheets_json": _json([]),
            "sheet_json": _json(_BLANK_SHEET),
            "folders_json": _json(folders),
            "shared_json": _json(shared),
            "shared": {"home": gig["home"]},
        },
    )


def _shared_lyrics(gig: dict) -> dict[str, dict]:
    """The lyrics of a shared gig's songs that have any, by the sheet as the
    setlist's rows name it: "archive:<id>" or "local:<id>"."""
    songs = user_store.list_docs(ADMIN_USER, "repertoire")
    all_lyrics = user_store.list_docs(ADMIN_USER, "lyrics")
    found = {
        f"{source}:{sheet_id}": repertoire.lyrics_of_sheet(songs, all_lyrics, sheet, source)
        for source in ("archive", "local")
        for sheet_id, sheet in gig[source].items()
    }
    return {key: doc for key, doc in found.items() if doc}


@app.get("/gig/{token}/lyrics")
async def shared_lyrics_pdf(token: str):
    """The gig's lyrics as one PDF to download: its songs in order, each in
    the key it's played in, after a page listing those without lyrics."""
    gig = _shared_gig(token)
    song_lyrics = _shared_lyrics(gig)
    songs, missing = [], []
    for row in gig["setlist"].get("rows") or []:
        if not isinstance(row, dict) or row.get("type") != "song":
            continue
        source = "local" if row.get("source") == "local" else "archive"
        sheet = gig[source].get(row.get("id"))
        if not sheet:
            continue  # deleted since
        doc = song_lyrics.get(f"{source}:{row['id']}")
        if doc:
            songs.append(lyrics.as_played(doc, sheet.get("key"), row.get("key")))
        else:
            version = str(sheet.get("version_name") or "").strip()
            missing.append(f"{sheet.get('title')} ({version})" if version else str(sheet.get("title")))
    if not songs and not missing:
        raise HTTPException(status_code=404)
    pdf = await run_in_threadpool(lyrics_pdf.build, songs, missing)
    # Named like the page's lead sheet PDFs (static/setlist-pdf.js).
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "", str(gig["setlist"].get("name") or "")).strip() or "Setlist"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"lyrics.pdf\"; filename*=UTF-8''{quote(f'{name}, lyrics.pdf')}",
            "Cache-Control": "no-store",
        },
    )


@app.get("/gig/{token}/live", response_class=HTMLResponse)
async def shared_live_page(request: Request, token: str):
    gig = _shared_gig(token)
    shared = {
        "setlist": gig["setlist"],
        "archive": gig["archive"],
        "local": gig["local"],
        "lyrics": _shared_lyrics(gig),
        "base": gig["home"],
    }
    return templates.TemplateResponse(
        request,
        "setlist_live.html",
        {
            "library_json": _json({"archive": []}),
            "sheet_json": _json(_BLANK_SHEET),
            "shared_json": _json(shared),
            "shared": {"home": gig["home"]},
        },
    )


@app.get("/gig/{token}/sheets/{sheet_id}", response_class=HTMLResponse)
async def shared_sheet_page(request: Request, token: str, sheet_id: str):
    # A chart from the shared gig: Practice mode only, as for a viewer.
    gig = _shared_gig(token)
    sheet = gig["archive"].get(sheet_id) or gig["local"].get(sheet_id)
    if not sheet:
        raise HTTPException(status_code=404)
    config = {"canEdit": False, "canCopy": False, "storage": "server", "afterDeleteUrl": gig["home"]}
    name = str(gig["setlist"].get("name") or "").strip() or "Setlist"
    return templates.TemplateResponse(
        request,
        "sheet.html",
        {
            "sheet": sheet,
            "sheet_json": _json(sheet),
            "config_json": _json(config),
            "back": {"href": gig["home"], "label": name},
            "shared": {"home": gig["home"]},
        },
    )


@app.get("/gig/{token}/arrangements/{sheet_id}/files/{file_id}")
async def shared_arrangement_file(request: Request, token: str, sheet_id: str, file_id: str):
    if sheet_id not in _shared_gig(token)["owners"]:
        raise HTTPException(status_code=404)
    return _arrangement_file(request, sheet_id, file_id)


# ── Read API for other sites (e.g. the James Band intern app) ─────────
# Server-to-server only: a bearer token from API_TOKEN, no cookies, no CORS.

def _require_token(request: Request) -> None:
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if not token or not _matches(token, API_TOKENS):
        raise HTTPException(status_code=401, detail="Missing or wrong API token.")


@app.get("/api/sheets")
async def api_sheets(request: Request):
    _require_token(request)
    return JSONResponse(
        [
            {
                "id": s["id"],
                "title": s["title"],
                "artist": s.get("artist", ""),
                "key": s.get("key", ""),
                "updated_at": s.get("updated_at", ""),
            }
            for s in sheets.list_leadsheets()
        ],
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/sheets/{leadsheet_id}")
async def api_sheet(request: Request, leadsheet_id: str):
    _require_token(request)
    try:
        sheet = sheets.get_leadsheet(leadsheet_id)
    except KeyError:
        raise HTTPException(status_code=404)
    return JSONResponse(sheet, headers={"Cache-Control": "no-store"})
