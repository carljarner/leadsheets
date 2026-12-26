"""Song keys: the 24 fixed spellings, and making sense of a free-text key.
static/keys.js has the same helpers for the pages; keep the two in step.
"""

import re

from errors import Refused

# One spelling per pitch class (C = 0).
MAJOR_KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MINOR_KEYS = ["Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"]
KEYS = MAJOR_KEYS + MINOR_KEYS

_LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11, "H": 11}  # German H = B
_ACCIDENTALS = {"#": 1, "♯": 1, "b": -1, "♭": -1}
_LOOSE_KEY_RE = re.compile(r"^\s*([A-Ha-h])([#b♯♭]?)\s*(m(?!aj)|min|-)?", re.IGNORECASE)


def read_key(text) -> tuple[int, bool] | None:
    """(pitch class with C = 0, is_minor) of a key as people write it: "Bb",
    "F# minor", "Hm", or "Eb/Cm" (the first one counts). None when there's no
    key to read."""
    match = _LOOSE_KEY_RE.match(str(text or "").split("/")[0])
    if not match:
        return None
    letter, accidental, minor = match.groups()
    pc = _LETTER_PC[letter.upper()] + _ACCIDENTALS.get(accidental.lower(), 0)
    return pc % 12, bool(minor)


def key_name(pc: int, minor: bool) -> str:
    """The fixed spelling of the key on pitch class `pc` (C = 0)."""
    return (MINOR_KEYS if minor else MAJOR_KEYS)[pc % 12]


def semitones_between(from_key, to_key) -> int:
    """How far apart two free-text keys are, the shorter way round (-5..+6),
    compared by their relative major (Fm and Ab count as the same). 0 when
    either can't be read."""
    a, b = read_key(from_key), read_key(to_key)
    if not a or not b:
        return 0

    def major(key):
        pc, minor = key
        return pc + 3 if minor else pc

    up = (major(b) - major(a)) % 12
    return up - 12 if up > 6 else up


def clean_key(value) -> str:
    """"" or one of KEYS; raises Refused for anything else."""
    key = str(value or "").strip()
    if key and key not in KEYS:
        raise Refused(f"Unknown key '{key}'.")
    return key
