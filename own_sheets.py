"""Keeps all the admin's lead sheets in one place: the archive (sheets.py),
which other sites read too. Only versions made with Customize stay among the
user's own records (user_store.py), under the sheet they're based on.

A sheet that isn't a version can still turn up there: one made before there
was only one place, one uploaded from a browser, or a version whose original
was deleted. settle() moves those, and everything that points at them: their
arrangements, their song, the setlists that play them and their versions.

A version's own lyrics, once it has any, are stored under the version's id
(repertoire.lyrics_of_sheet), so they need a place when that is gone.
"""

import arrangements
import repertoire
import sheets
import user_store
from errors import NotFound, Refused


def settle(user: str) -> None:
    """Moves every sheet of the user's own that isn't a version (any more)
    into the archive. Quick when there's nothing to do, so the pages that
    list the sheets just call it first."""
    # Sheets before versions: a version of a moved sheet is by then a version
    # of the archive's.
    for doc in user_store.list_docs(user, "sheets"):
        if not doc.get("based_on"):
            _add(user, doc)
    for doc in user_store.list_docs(user, "sheets"):
        if not _original_exists(user, doc["based_on"]):
            _add(user, doc)


def replace_original(user: str, version_id: str) -> str:
    """The version takes its original's place in the archive, without its
    version name, and so do the lyrics changed for it. Returns the original's
    id; NotFound when either is gone."""
    doc = user_store.get_doc(user, "sheets", version_id)
    based_on = doc.get("based_on") or {}
    if based_on.get("source") == "local":
        raise NotFound(based_on.get("id"))
    sheet = sheets.update_leadsheet(based_on.get("id"), doc)
    _replace_lyrics(user, sheet, version_id)
    _follow(user, version_id, sheet)
    return sheet["id"]


def _own_lyrics(user: str, version_id: str) -> dict | None:
    try:
        return user_store.get_doc(user, "lyrics", version_id)
    except NotFound:
        return None


def delete_lyrics(user: str, version_id: str) -> None:
    """Deletes the lyrics changed for a version, if there are any."""
    if _own_lyrics(user, version_id):
        user_store.delete_doc(user, "lyrics", version_id)


def _replace_lyrics(user: str, sheet: dict, version_id: str) -> None:
    """The lyrics changed for a version become the original's."""
    changed = _own_lyrics(user, version_id)
    if not changed:
        return
    songs = user_store.list_docs(user, "repertoire")
    old = repertoire.lyrics_of_sheet(
        songs, user_store.list_docs(user, "lyrics"), user_store.list_docs(user, "sheets"), sheet, "archive"
    )
    if old:
        user_store.save_doc(user, "lyrics", old["id"], changed)
        user_store.delete_doc(user, "lyrics", version_id)
        return
    # Without lyrics of its own to replace, the song just gets these.
    song = repertoire.song_of_sheet(songs, sheet, "archive")
    if song:
        user_store.save_doc(user, "repertoire", song["id"], dict(song, lyrics=version_id), keep_times=True)


def _original_exists(user: str, based_on: dict) -> bool:
    try:
        if based_on.get("source") == "local":
            user_store.get_doc(user, "sheets", based_on.get("id"))
        else:
            sheets.get_leadsheet(based_on.get("id"))
    except NotFound:
        return False
    return True


def _add(user: str, doc: dict) -> None:
    title = str(doc.get("title") or "").strip() or "Untitled"
    # What used to be a version keeps its name only where the title alone
    # would be mistaken for another sheet.
    name = str(doc.get("version_name") or "").strip()
    if name and any(repertoire.fold(s["title"]) == repertoire.fold(title) for s in sheets.list_leadsheets()):
        title = f"{title} ({name})"
    try:
        sheet = sheets.add_leadsheet(dict(doc, title=title))
    except Refused:
        return  # not a proper sheet: it stays where it is
    _keep_lyrics(user, doc, sheet)
    _follow(user, doc["id"], sheet)


def _keep_lyrics(user: str, doc: dict, sheet: dict) -> None:
    """What a version's own lyrics are when it's no version any more: lyrics
    like any other, under its new title, with its name when others have that
    title. The same as forgetLostOriginals in static/user-store.js."""
    changed = _own_lyrics(user, doc["id"])
    if not changed:
        return
    title = sheet["title"]
    name = str(doc.get("version_name") or "").strip()
    others = [d for d in user_store.list_docs(user, "lyrics") if d["id"] != doc["id"]]
    if name and any(repertoire.fold(d["title"]) == repertoire.fold(title) for d in others):
        title = f"{title} ({name})"
    user_store.save_doc(user, "lyrics", doc["id"], dict(changed, title=title), keep_times=True)


def _follow(user: str, old_id: str, sheet: dict) -> None:
    """Points everything at `sheet` in the archive instead of the user's own
    `old_id`, which is deleted last. None of it is an edit, so the records
    keep their timestamps."""
    arrangements.move(old_id, sheet["id"])
    for song in user_store.list_docs(user, "repertoire"):
        if song.get("sheet") == {"id": old_id, "source": "local"}:
            song["sheet"] = {"id": sheet["id"], "source": "archive"}
            user_store.save_doc(user, "repertoire", song["id"], song, keep_times=True)
    for setlist in user_store.list_docs(user, "setlists"):
        rows = [r for r in setlist.get("rows") or [] if isinstance(r, dict)]
        played = [r for r in rows if r.get("source") == "local" and r.get("id") == old_id]
        for row in played:
            row["id"] = sheet["id"]
            del row["source"]
        if played:
            user_store.save_doc(user, "setlists", setlist["id"], setlist, keep_times=True)
    for version in user_store.list_docs(user, "sheets"):
        based_on = version.get("based_on") or {}
        if based_on.get("source") == "local" and based_on.get("id") == old_id:
            version["based_on"] = {"id": sheet["id"], "title": sheet["title"], "source": "archive"}
            user_store.save_doc(user, "sheets", version["id"], version, keep_times=True)
    user_store.delete_doc(user, "sheets", old_id)
