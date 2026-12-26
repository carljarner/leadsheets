"""Song lyrics, written in the browser (static/lyrics-editor.js): typed
section headings ("Verse 1", "Chorus", ...) and lines of text, parts of
which can be highlighted blue or red. Ported from the James Band intern app.

Kept like a user's other things (user_store.py): one record each, on the
server for the admin and in the browser for everyone else. Which song they
belong to is on the song (repertoire.py).

"blocks" holds the text, top to bottom: [{"type": "section" | "line" |
"break", "runs": [{"text": str, "hl": "blue" | "red" | None}]}]. A blank
line is a line with no runs. A "break" (no runs, at most one) is where the
right column starts, typed with Cmd+Enter. Only that structure is stored --
never HTML.
"""

import chords
from sheets import MAX_TEXT as MAX_FIELD

BLOCK_TYPES = ("section", "line", "break")
HIGHLIGHTS = ("blue", "red")
MAX_BLOCKS = 2000
MAX_TEXT = 2000
# Anyone can ask for a PDF (/lyrics/pdf), so what it draws has a limit of
# its own: about ten times a long song.
MAX_PDF_TEXT = 30_000


def _clean_blocks(blocks) -> list[dict]:
    if not isinstance(blocks, list) or len(blocks) > MAX_BLOCKS:
        raise ValueError("Malformed lyrics.")
    cleaned = []
    for block in blocks:
        if not isinstance(block, dict) or block.get("type") not in BLOCK_TYPES:
            raise ValueError("Malformed lyrics.")
        if block["type"] == "break":
            # There are only two columns, so only the first break counts.
            if not any(b["type"] == "break" for b in cleaned):
                cleaned.append({"type": "break", "runs": []})
            continue
        runs = block.get("runs", [])
        if not isinstance(runs, list):
            raise ValueError("Malformed lyrics.")
        clean_runs = []
        for run in runs:
            if not isinstance(run, dict) or not isinstance(run.get("text"), str):
                raise ValueError("Malformed lyrics.")
            hl = run.get("hl")
            if hl is not None and hl not in HIGHLIGHTS:
                raise ValueError("Malformed lyrics.")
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
    Raises ValueError with a message for the page."""
    title = str(doc.get("title") or "").strip()[:MAX_FIELD]
    if not title:
        raise ValueError("Title can't be empty.")
    return {
        "title": title,
        "artist": str(doc.get("artist") or "").strip()[:MAX_FIELD],
        "key": chords.clean_key(doc.get("key")),
        "blocks": _clean_blocks(doc.get("blocks", [])),
    }


def as_played(doc: dict, sheet_key, row_key) -> dict:
    """The lyrics as a setlist plays them: in the row's key (or the lead
    sheet's own, when the row's no longer fits it), with how many semitones
    that is from the lyrics' own key, for the arrow. The same as loadSongs
    in static/live.js."""
    read = chords.read_key(sheet_key)
    if read:
        fits = row_key in chords.KEYS and chords.parse_key(row_key)[1] == read[1]
        key = row_key if fits else chords.key_name(*read)
    else:
        key = str(sheet_key or "").strip()
    if not key:
        return doc
    own, played = chords.read_key(doc.get("key")), chords.read_key(key)
    semitones = (chords.major_pc(*played) - chords.major_pc(*own)) % 12 if own and played else 0
    return dict(doc, key=key, semitones=semitones - 12 if semitones > 6 else semitones)


def clean_for_pdf(doc: dict) -> dict:
    cleaned = clean(doc)
    if sum(len(run["text"]) for block in cleaned["blocks"] for run in block["runs"]) > MAX_PDF_TEXT:
        raise ValueError("The lyrics are too long for a PDF.")
    return cleaned
