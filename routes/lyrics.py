"""The Lyrics tab, the page lyrics are written on, and their PDF."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

import library
import lyrics
import lyrics_pdf
import user_store
from user_store import ADMIN
from web import page, pdf_download, read_json, require_view, role

router = APIRouter()


@router.get("/lyrics", response_class=HTMLResponse)
async def lyrics_page(request: Request):
    return page(
        request,
        "lyrics.html",
        library=library.for_page(request),
        mine=library.mine(request, "repertoire", "sheets", "lyrics"),
    )


@router.get("/lyrics/edit", response_class=HTMLResponse)
async def lyrics_edit_page(request: Request):
    # The lyrics are the user's own: the page loads them from the id in the
    # URL's #fragment (#new for new ones, ?song=<id> naming their song).
    if role(request) == "viewer":
        return RedirectResponse("/lyrics")
    return page(
        request,
        "lyrics_editor.html",
        library=library.for_page(request),
        mine=library.mine(request, "repertoire", "sheets", "lyrics"),
        doc=None,
        links=[],
    )


@router.post("/lyrics/pdf")
async def lyrics_pdf_make(request: Request):
    """The lyrics sent along as an A4 PDF, for the phone page's PDF and Share
    buttons. Nothing is stored: a visitor's lyrics are only in their browser."""
    doc = lyrics.clean_for_pdf(await read_json(request))
    return pdf_download(await run_in_threadpool(lyrics_pdf.build, [doc]))


@router.get("/lyrics/{lyrics_id}", response_class=HTMLResponse)
async def shared_lyrics_page(request: Request, lyrics_id: str):
    # The admin's lyrics, for a viewer to read. (The admin edits them at
    # /lyrics/edit#<id>.)
    require_view(request)
    return page(
        request,
        "lyrics_editor.html",
        library={"archive": [], "readOnly": True},
        doc=user_store.get_doc(ADMIN, "lyrics", lyrics_id),
        links=_practice_links(lyrics_id),
    )


def _practice_links(lyrics_id: str) -> list[dict]:
    """The YouTube and Spotify links of the lead sheet of the lyrics' song,
    for the lyrics page's Links box. The same as Library.practiceLinks in
    static/library.js."""
    songs = user_store.list_docs(ADMIN, "repertoire")
    ref = next((s.get("sheet") for s in songs if s.get("lyrics") == lyrics_id), None)
    sheet = library.sheet_of(ref) if ref else None
    if not sheet:
        return []
    return [
        {"label": label, "url": sheet[field]}
        for field, label in (("youtube_url", "YouTube"), ("spotify_url", "Spotify"))
        if str(sheet.get(field) or "").lower().startswith(("http://", "https://"))
    ]
