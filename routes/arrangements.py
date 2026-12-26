"""Arrangements: sheet music for each of the admin's sheets and songs, in
named folders (arrangements.py). A viewer may open and download it; for a
visitor it's a 404, like the archive."""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response

import arrangements
import library
from errors import NotFound
from web import disposition, is_admin, page, read_json, require_admin, require_view

router = APIRouter()

_MAX_MB = arrangements.MAX_FILE_BYTES // (1024 * 1024)


def _check(request: Request, sheet_id: str, write: bool = False) -> None:
    """Only what the admin has can have arrangements: a sheet, a version, or
    a repertoire song that has no lead sheet yet."""
    require_view(request)
    if write:
        require_admin(request)
    if not (
        library.sheet_of({"id": sheet_id, "source": "archive"})
        or library.sheet_of({"id": sheet_id, "source": "local"})
        or library.song(sheet_id)
    ):
        raise NotFound(sheet_id)


@router.get("/arrangements", response_class=HTMLResponse)
async def arrangements_page(request: Request):
    require_view(request)
    return page(
        request,
        "arrangements.html",
        library=library.for_page(request),
        mine=library.mine(request, "repertoire", "sheets", "lyrics"),
        folders=arrangements.list_all(),
        max_mb=_MAX_MB,
        can_edit=is_admin(request),
    )


@router.post("/arrangements/{sheet_id}/folders")
async def folder_add(sheet_id: str, request: Request):
    _check(request, sheet_id, write=True)
    return arrangements.add_folder(sheet_id, (await read_json(request)).get("name"))


@router.post("/arrangements/{sheet_id}/folders/{folder_id}")
async def folder_rename(sheet_id: str, folder_id: str, request: Request):
    _check(request, sheet_id, write=True)
    return arrangements.rename_folder(sheet_id, folder_id, (await read_json(request)).get("name"))


@router.post("/arrangements/{sheet_id}/folders/{folder_id}/delete")
async def folder_delete(sheet_id: str, folder_id: str, request: Request):
    _check(request, sheet_id, write=True)
    arrangements.delete_folder(sheet_id, folder_id)
    return Response(status_code=204)


@router.post("/arrangements/{sheet_id}/folders/{folder_id}/files")
async def file_add(sheet_id: str, folder_id: str, request: Request):
    # The file is the raw body; its name (with the extension) is ?name=.
    _check(request, sheet_id, write=True)
    too_large = PlainTextResponse(f"The file is too large (max {_MAX_MB} MB).", status_code=413)
    declared = request.headers.get("content-length", "")
    if declared.isdecimal() and int(declared) > arrangements.MAX_FILE_BYTES:
        return too_large
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > arrangements.MAX_FILE_BYTES:
            return too_large
    return arrangements.add_file(sheet_id, folder_id, request.query_params.get("name", ""), bytes(data))


@router.get("/arrangements/{sheet_id}/files/{file_id}")
async def file_get(sheet_id: str, file_id: str, request: Request):
    _check(request, sheet_id)
    return file_response(request, sheet_id, file_id)


def file_response(request: Request, sheet_id: str, file_id: str) -> Response:
    """Also for a share link's files (routes/gig.py), which has its own check."""
    record, path = arrangements.get_file(sheet_id, file_id)
    is_pdf = record["ext"] == "pdf"
    # PDFs open in the browser; MuseScore files (and ?download=1) are saved.
    inline = is_pdf and request.query_params.get("download") != "1"
    return FileResponse(
        path,
        media_type="application/pdf" if is_pdf else "application/octet-stream",
        headers={
            "Content-Disposition": disposition(f"{record['name']}.{record['ext']}", inline),
            "Cache-Control": "no-store",
        },
    )


@router.post("/arrangements/{sheet_id}/files/{file_id}")
async def file_rename(sheet_id: str, file_id: str, request: Request):
    _check(request, sheet_id, write=True)
    return arrangements.rename_file(sheet_id, file_id, (await read_json(request)).get("name"))


@router.post("/arrangements/{sheet_id}/files/{file_id}/delete")
async def file_delete(sheet_id: str, file_id: str, request: Request):
    _check(request, sheet_id, write=True)
    arrangements.delete_file(sheet_id, file_id)
    return Response(status_code=204)
