"""The Lyrics tab, the page lyrics are written on, and their PDF."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from starlette.concurrency import run_in_threadpool

import library
import lyrics
import lyrics_pdf
from web import page, pdf_download, read_json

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
    return page(
        request,
        "lyrics_editor.html",
        library=library.for_page(request),
        mine=library.mine(request, "repertoire", "sheets", "lyrics"),
    )


@router.post("/lyrics/pdf")
async def lyrics_pdf_make(request: Request):
    """The lyrics sent along as an A4 PDF, for the phone page's PDF and Share
    buttons. Nothing is stored: a visitor's lyrics are only in their browser."""
    doc = lyrics.clean_for_pdf(await read_json(request))
    return pdf_download(await run_in_threadpool(lyrics_pdf.build, [doc]))
