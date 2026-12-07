---
paths:
  - "arrangements.py"
  - "static/arrangements.js"
  - "templates/arrangements.html"
---

# Arrangements (`arrangements.py`, `static/arrangements.js`)

Sheet music (PDF / MuseScore) for each of the admin's sheets, archive and
drafts, in named folders. Ported from MatRevy's Bandet → Arkiv tab, so the
two look alike on purpose. Admin writes; viewers read; a visitor gets 404.

- **Storage**: `DATA_DIR/arrangements/<sheet_id>/index.json` =
  `{folders: [{id, name, created_at, files: [{id, name, ext, size,
  uploaded_at}]}]}`, files at `<file_id>.<ext>`. Folder and file ids are 16
  hex chars (`HEX_ID_RE`); the shown name is metadata only. Every
  read-modify-write of an index holds `_lock`.
- **Files**: `.pdf`, `.mscz`, `.mscx` only, 15 MB (`MAX_FILE_BYTES`), sent as
  the raw request body with the name in `?name=`. The size is checked against
  `Content-Length` and again while streaming. PDFs open inline, MuseScore
  files (and `?download=1`) download.
- **No card is ever created**: every sheet has one. Versions get no card of
  their own; they are linked under their original's.
- **Lifecycle**: deleting a sheet deletes its folder (`delete_sheet`); a
  draft moved into the archive takes its arrangements along (`move`; a
  folder name clash gets " (2)"). Both run from `app.py`, not the page.
- **The page** gets the catalog and every folder as JSON; each write answers
  with what changed, so nothing is fetched again. Built with
  `createElement`/`textContent` only.
- **Reused on gig pages**: `setlist_view.html` sets `window.ARRANGEMENTS`
  without sheets and builds read-only cards with
  `window.ArrangementCards.card(entry)` (extra fields: `uid`, `foldersOf`,
  `charts`, `position`, `keyLabel`, and `baseUrl` on a share link). Check
  the gig page and `/gig/<token>` after changing the cards.
