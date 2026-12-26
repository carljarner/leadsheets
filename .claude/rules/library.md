---
paths:
  - "repertoire.py"
  - "library.py"
  - "routes/repertoire.py"
  - "static/library.js"
  - "static/library.css"
  - "static/repertoire.js"
  - "static/ui.js"
  - "static/keys.js"
  - "templates/repertoire.html"
  - "templates/sheets.html"
  - "templates/lyrics.html"
  - "templates/_backup.html"
---

# The repertoire and what hangs on it (`static/library.js`, `repertoire.py`)

Ported from the James Band intern app, without its singer columns, "New
songs" sections and Google Doc import. Everyone has a repertoire: the admin's
on the server, a visitor's in their browser, and a viewer looks at the
admin's.

- **A song** is `{id 'song-…', title, artist, key, sheet, lyrics}`. Connections are **only on the song**, never on the sheet or the
  lyrics: the archive's sheets are read by James Band (`/api/sheets`), and
  that shape must not change.
- **The repertoire is the central thing** (Carl's decision). Songs are only
  added and removed there; Lyrics and Lead Sheets just mirror it, so they have
  no + and their pages no Song box (both were tried and taken out). Removing a
  song deletes everything connected to it.
- **`sheet` (`{id, source}`) and `lyrics` (an id)** are absent while the song
  has none. `autoLink()` then connects one with exactly the song's title:
  not a similar one, since nobody can change a connection by hand, and it is
  deleted with the song. A connection to something deleted since is dropped,
  but a sheet missing from the page's archive only on the page's first
  `load()`: later it may just be newer than the page.
- **New ones are made from a song's card under Missing** (`?song=<id>`), and
  `Library.connectNew` connects them after their first save, whatever their
  title is by then.
- **Removing a song** (`Library.removeSong`) deletes in this order: its
  sheet's versions (or they'd become sheets of their own), the sheet, the
  lyrics, and the song last, so a removal that fails halfway can be repeated.
  The server deletes arrangements along with the sheet and the song. The
  dialog asks twice, and says what the song has (`belongingsOf`).
- **`Library.load()`** gives `{songs, sheets, versions, lyrics}`, connects
  what's undecided and stores that with `saveQuietly` (not an edit, so no new
  timestamps). `sheets` are originals only; a version belongs to its
  original's song. The page sets `window.LIBRARY` first
  (`library.for_page`): the archive, and for a viewer the whole library with
  `readOnly`.
- **Sections** (Lyrics, Lead Sheets, Arrangements): Repertoire, Missing, and
  Not connected, which only shows when there is something in it.
- **The key** of a song with a lead sheet is the sheet's (`Library.keyOf`), so
  the table locks it. Nothing copies it onto the song.
- **The Repertoire table's icons** say what a song has. Arrangements count by
  the lead sheet's id or the song's own (`ARRANGEMENT_FILES`, null for a
  visitor, who gets no such column); `/arrangements#<id>` opens that card.
  James Band's cover and year columns were left out on purpose.
- **`library.css`** holds every style for the site's own pages, in sections
  by page. `style.css` goes to MatRevy, so nothing for them belongs there.
- **`ui.js`** (`window.UI`): `toast`, `toastNext` (shown by the next page,
  for a message right before a reload), `autosave`, `download`, `closeModal`. It
  closes every `.modal-overlay` on Escape, an outside click and
  `.modal-cancel`, except those with `data-manual-close`. The editor has
  its own modal handling, so sheet pages don't load it.
- `repertoire.lyrics_of_sheet` (share links) and `Library.lyricsOfSheet` say
  which lyrics a sheet has, a version's own included (`lyrics.md`). They must
  agree, as must `repertoire.fold` and `Library.fold`.
