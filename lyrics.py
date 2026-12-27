"""Song lyrics, written in the browser (static/lyrics-editor.js): typed
section headings ("Verse 1", "Chorus", ...) and lines of text, parts of
which can be highlighted blue or red. Ported from the James Band intern app.

Kept like a user's other things (user_store.py): one record each, on the
server for the admin and in the browser for everyone else. Which song they
belong to is on the song (repertoire.py). The lyrics changed for a version of
a lead sheet have that version's id (repertoire.lyrics_of_sheet).

"blocks" holds the text, top to bottom: [{"type": "section" | "line" |
"break", "runs": [{"text": str, "hl": "blue" | "red" | None}]}]. A blank
line is a line with no runs. A "break" (no runs, at most one) is where the
right column starts, typed with Cmd+Enter. Only that structure is stored --
never HTML.
"""

import keys
from errors import Refused
from sheets import clean_text

BLOCK_TYPES = ("section", "line", "break")
HIGHLIGHTS = ("blue", "red")
MAX_BLOCKS = 2000
MAX_TEXT = 2000
# Anyone can ask for a PDF (/lyrics/pdf), so what it draws has a limit of
# its own: about ten times a long song.
MAX_PDF_TEXT = 30_000
# So has a shared setlist's (/gig/<token>/lyrics), which any member can make:
# about 800 ordinary songs, a couple of seconds' work.
MAX_SETLIST_PDF = 2_000_000


def _clean_blocks(blocks) -> list[dict]:
    if not isinstance(blocks, list) or len(blocks) > MAX_BLOCKS:
        raise Refused("Malformed lyrics.")
    cleaned = []
    for block in blocks:
        if not isinstance(block, dict) or block.get("type") not in BLOCK_TYPES:
            raise Refused("Malformed lyrics.")
        if block["type"] == "break":
            # There are only two columns, so only the first break counts.
            if not any(b["type"] == "break" for b in cleaned):
                cleaned.append({"type": "break", "runs": []})
            continue
        runs = block.get("runs", [])
        if not isinstance(runs, list):
            raise Refused("Malformed lyrics.")
        clean_runs = []
        for run in runs:
            if not isinstance(run, dict) or not isinstance(run.get("text"), str):
                raise Refused("Malformed lyrics.")
            hl = run.get("hl")
            if hl is not None and hl not in HIGHLIGHTS:
                raise Refused("Malformed lyrics.")
            text = run["text"].replace("\n", " ")[:MAX_TEXT]
            if not text:
                continue
            # Neighbouring runs with the same highlight become one.
            if clean_runs and clean_runs[-1]["hl"] == hl:
                clean_runs[-1]["text"] += text
            else:
                clean_runs.append({"text": text, "hl": hl})
        cleaned.append({"type": block["type"], "runs": clean_runs})
    return cleaned


def clean(doc: dict) -> dict:
    """The lyrics as stored: only the fields the editor owns, checked.
    Raises Refused."""
    title = clean_text(doc.get("title"))
    if not title:
        raise Refused("Title can't be empty.")
    return {
        "title": title,
        "artist": clean_text(doc.get("artist")),
        "key": keys.clean_key(doc.get("key")),
        "blocks": _clean_blocks(doc.get("blocks", [])),
    }


def as_played(doc: dict, sheet_key, row_key) -> dict:
    """The lyrics as a setlist plays them: in the row's key (or the lead
    sheet's own, when the row's no longer fits it), with how many semitones
    that is from the lyrics' own key, for the arrow. The same as loadSongs
    in static/live.js."""
    read = keys.read_key(sheet_key)
    if read:
        fits = row_key in keys.KEYS and keys.read_key(row_key)[1] == read[1]
        key = row_key if fits else keys.key_name(*read)
    else:
        key = str(sheet_key or "").strip()
    if not key:
        return doc
    return dict(doc, key=key, semitones=keys.semitones_between(doc.get("key"), key))


def check_pdf_size(songs: list[dict], missing: list[str]) -> None:
    """Raises Refused when a setlist's PDF would keep the server busy. Empty
    lines and songs take time to draw too, so they count as some text."""
    size = 200 * (len(songs) + len(missing))
    for song in songs:
        size += sum(20 + sum(len(run["text"]) for run in block["runs"]) for block in song["blocks"])
        if size > MAX_SETLIST_PDF:
            break  # counting them all could take as long
    if size > MAX_SETLIST_PDF:
        raise Refused("The setlist is too long for a PDF.")


def clean_for_pdf(doc: dict) -> dict:
    cleaned = clean(doc)
    if sum(len(run["text"]) for block in cleaned["blocks"] for run in block["runs"]) > MAX_PDF_TEXT:
        raise Refused("The lyrics are too long for a PDF.")
    # A version's name is its lead sheet's, so it's only sent along to draw.
    return dict(cleaned, version_name=clean_text(doc.get("version_name")))
