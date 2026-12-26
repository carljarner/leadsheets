"""The admin's library as the pages get it: the lead sheets, and the songs,
versions and lyrics that go with them. The pages draw it themselves
(static/library.js); everyone but the admin and the viewers keeps a library
of their own in the browser."""

from fastapi import Request

import own_sheets
import sheets
import user_store
from errors import NotFound
from user_store import ADMIN
from web import can_view, is_admin, role


def catalog(request: Request) -> list[dict]:
    """The lead sheets, as the pages list them and look them up. None for a
    visitor, who may not see them."""
    if not can_view(request):
        return []
    own_sheets.settle(ADMIN)  # so that it has all of the admin's sheets
    return [
        {"id": s["id"], "title": s["title"], "artist": s.get("artist", ""), "key": s.get("key", "")}
        for s in sheets.list_leadsheets()
    ]


def for_page(request: Request) -> dict:
    """window.LIBRARY: the lead sheets, and for a viewer the rest of the
    admin's library too, to look at."""
    found: dict = {"archive": catalog(request)}
    if role(request) == "viewer":
        found.update(
            readOnly=True,
            songs=user_store.summaries(ADMIN, "repertoire"),
            sheets=user_store.summaries(ADMIN, "sheets"),
            lyrics=user_store.summaries(ADMIN, "lyrics"),
        )
    return found


def mine(request: Request, *kinds: str) -> dict:
    """The admin's own documents that the page starts by reading, to send
    along with it instead of having it ask (static/user-store.js takes them
    from there). Call it after for_page or catalog, which may move some
    (own_sheets.settle). Nobody else has any on the server."""
    return {kind: user_store.summaries(ADMIN, kind) for kind in kinds} if is_admin(request) else {}


def sheet_of(ref: dict) -> dict | None:
    """The sheet a song is connected to ({"id", "source"}), or None when it's
    gone."""
    try:
        if ref["source"] == "local":
            return user_store.get_doc(ADMIN, "sheets", ref["id"])
        return sheets.get_leadsheet(ref["id"])
    except NotFound:
        return None


def song(song_id: str | None) -> dict | None:
    try:
        return user_store.get_doc(ADMIN, "repertoire", song_id)
    except NotFound:
        return None
