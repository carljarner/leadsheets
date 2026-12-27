---
paths:
  - "arrangements.py"
  - "routes/arrangements.py"
  - "static/arrangements.js"
  - "templates/arrangements.html"
---

# Arrangements (`arrangements.py`, `static/arrangements.js`)

Sheet music (PDF / MuseScore) for each repertoire song and each of the
admin's sheets, in named folders. Ported from MatRevy's Bandet → Arkiv tab, so the
two look alike on purpose. The admin's alone; a visitor gets 404.

- **Storage**: `DATA_DIR/arrangements/<sheet_id>/index.json` =
  `{folders: [{id, name, created_at, files: [{id, name, ext, size,
  uploaded_at}]}]}`, files at `<file_id>.<ext>`. Folder and file ids are 16
  hex chars (`HEX_ID_RE`); the shown name is metadata only. Every
  read-modify-write of an index holds `_lock`.
- **Files**: `.pdf`, `.mscz`, `.mscx` only, 15 MB (`MAX_FILE_BYTES`), sent as
  the raw request body with the name in `?name=`. The size is checked against
  `Content-Length` and again while streaming. PDFs open inline, MuseScore
  files (and `?download=1`) download.
- **The files belong to the lead sheet**. A repertoire song without one keeps
  them under its own id; `routes/me.py` moves them once the song is connected
  to a sheet.
- **No card is ever created**: every repertoire song has one (sorted into
  Repertoire and Missing by whether it has files), and so has every sheet not
  connected to a song. Versions get no card of their own. A card holds
  only folders.
- **Lifecycle**: deleting a sheet (or a song that has its own) deletes its
  folder (`delete_sheet`); a sheet moved into the archive takes its
  arrangements and its place in the repertoire along (`move`; a folder name
  clash gets " (2)"). Both run on the server, not from the page.
- **The page** gets the library (`library.md`) and every folder as JSON; each write answers
  with what changed, so nothing is fetched again. Built with
  `createElement`/`textContent` only.
- **Reused on the admin's share links** (a member's have none): `/gig/<token>` (`setlist_view.html`) sets
  `window.ARRANGEMENTS` and builds read-only cards with
  `window.ArrangementCards.card(entry)` (extra: `uid`, `keyLabel`, and
  `baseUrl` for the files), without `library.js`. Check it after changing
  the cards. The admin's own setlist pages don't show arrangements.
