"""Flat-file JSON storage on the server's persistent disk.

DATA_DIR holds everything the app writes: the archive (leadsheets/<id>.json),
its arrangements (arrangements/<id>/) and the admin's own versions of sheets,
setlists, repertoire and lyrics (users/admin/<kind>/<id>.json).

Production: DATA_DIR=/data, bind-mounted from /srv/leadsheets/data on the
server, so it survives redeploys and is covered by the nightly backup.
Local dev: defaults to ./data next to this file (gitignored).
"""

import json
import marshal
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from errors import NotFound

HERE = Path(__file__).parent
DATA_DIR = Path(os.environ.get("DATA_DIR", HERE / "data")).resolve()

_write_lock = threading.Lock()

# Every page reads most of the data (each sheet, song and lyrics file, some
# of them several times), so what's parsed is kept in memory: {path: (the
# file's stamp, its content)}. The stamp is checked on every read, so a file
# changed on the disk by something else (a restore, an rsync) is still read
# again. The content is kept marshalled, because callers change what they
# get: each read has to be a copy of its own, and unmarshalling is the
# quickest way to make one.
_parsed: dict[Path, tuple[tuple, bytes]] = {}


def load_json(path: Path, default=None):
    """The file's content (the caller's own copy), or `default` when there's
    no such file."""
    try:
        st = path.stat()
    except FileNotFoundError:
        return default
    stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
    kept = _parsed.get(path)
    if kept is None or kept[0] != stamp:
        kept = (stamp, marshal.dumps(json.loads(path.read_text(encoding="utf-8"))))
        _parsed[path] = kept
    return marshal.loads(kept[1])


def load_folder(folder: Path) -> list:
    """What's in each of the folder's .json files, in no particular order;
    empty when there's no such folder."""
    return [doc for path in folder.glob("*.json") if (doc := load_json(path)) is not None]


def _atomic_write(path: Path, data: bytes) -> None:
    """Write to a temp file in the same folder, then rename over the target,
    so a crash mid-write never leaves a half-written file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with _write_lock:
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


def save_json(path: Path, data) -> None:
    _atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"))


def write_bytes(path: Path, data: bytes) -> None:
    _atomic_write(path, data)


def delete(path: Path) -> None:
    """Deletes the file; NotFound when there's no such file."""
    _parsed.pop(path, None)
    try:
        path.unlink()
    except FileNotFoundError:
        raise NotFound(path.stem) from None


def now() -> str:
    return datetime.now(timezone.utc).isoformat()
