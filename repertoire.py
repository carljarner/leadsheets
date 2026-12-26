"""The songs of a user's repertoire (static/repertoire.js), kept like their
other things (user_store.py): one record per song, on the server for the
admin and in the browser for everyone else.

A song is {id, title, artist, key, sheet, lyrics}. What it's connected to is
kept here, on the song, and never on the sheet or the lyrics: the archive's
sheets are read by other sites (/api/sheets), and one day by several users
with a repertoire each.

    sheet   {"id", "source": "archive" | "local"}, the song's lead sheet
    lyrics  the id of its lyrics

Absent means it has none, so static/library.js connects one with its title.
"""

import keys
from errors import Refused
from sheets import ID_RE, clean_text

SOURCES = ("archive", "local")


def _id(value) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise Refused("Malformed song.")
    return value


def clean(doc: dict) -> dict:
    """The song as stored: only the fields above, checked. Raises Refused."""
    title = clean_text(doc.get("title"))
    if not title:
        raise Refused("Song title can't be empty.")
    song = {
        "title": title,
        "artist": clean_text(doc.get("artist")),
        "key": keys.clean_key(doc.get("key")),
    }
    sheet = doc.get("sheet")
    if sheet is not None:
        if not isinstance(sheet, dict) or sheet.get("source") not in SOURCES:
            raise Refused("Malformed song.")
        song["sheet"] = {"id": _id(sheet.get("id")), "source": sheet["source"]}
    if doc.get("lyrics") is not None:
        song["lyrics"] = _id(doc["lyrics"])
    return song


def fold(title) -> str:
    """A title as titles are compared: trimmed, case folded."""
    return str(title or "").strip().casefold()


def song_of_sheet(songs: list[dict], sheet: dict, source: str) -> dict | None:
    """The song a sheet is connected to. A version counts as its original."""
    based_on = sheet.get("based_on")
    if isinstance(based_on, dict):
        ref = {"id": based_on.get("id"), "source": based_on.get("source") or "archive"}
    else:
        ref = {"id": sheet.get("id"), "source": source}
    return next((s for s in songs if s.get("sheet") == ref), None)


def lyrics_of_sheet(songs: list[dict], lyrics: list[dict], own: list[dict], sheet: dict, source: str) -> dict | None:
    """The lyrics a setlist's live mode shows for a sheet: its song's, or
    else the ones with the sheet's title. A version has its original's until
    they're changed for it: from then on it has its own, stored under the
    version's id. `own` is the user's own sheets, to tell those apart. The
    same as Library.lyricsOfSheet in static/library.js."""
    versions = {s["id"] for s in own if s.get("based_on")}
    if source == "local" and sheet["id"] in versions:
        changed = next((d for d in lyrics if d["id"] == sheet["id"]), None)
        if changed:
            return changed
    lyrics = [d for d in lyrics if d["id"] not in versions]
    by_id = {d["id"]: d for d in lyrics}
    song = song_of_sheet(songs, sheet, source)
    if song and song.get("lyrics") in by_id:
        return by_id[song["lyrics"]]
    folded = fold(sheet.get("title"))
    return next((d for d in lyrics if fold(d.get("title")) == folded), None)
