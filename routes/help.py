"""The How it works tab: what each tab does, and the editor's shortcuts."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from web import page

router = APIRouter()


@router.get("/how-it-works", response_class=HTMLResponse)
async def how_it_works(request: Request):
    return page(request, "how_it_works.html")
