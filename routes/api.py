"""The read API for other sites (the James Band intern app imports sheets
with it, so its shape can't change). Server to server only: a bearer token
from API_TOKEN, no cookies, no CORS."""

from fastapi import APIRouter, Depends, HTTPException, Request

import sheets
from web import env_list, fresh_json, matches

# One token per site that reads the archive.
API_TOKENS = env_list("API_TOKEN")


def _require_token(request: Request) -> None:
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if not token or not matches(token, API_TOKENS):
        raise HTTPException(status_code=401, detail="Missing or wrong API token.")


router = APIRouter(prefix="/api", dependencies=[Depends(_require_token)])


@router.get("/sheets")
async def sheets_list():
    return fresh_json([
        {
            "id": s["id"],
            "title": s["title"],
            "artist": s.get("artist", ""),
            "key": s.get("key", ""),
            "updated_at": s.get("updated_at", ""),
        }
        for s in sheets.list_leadsheets()
    ])


@router.get("/sheets/{leadsheet_id}")
async def sheet_get(leadsheet_id: str):
    return fresh_json(sheets.get_leadsheet(leadsheet_id))
