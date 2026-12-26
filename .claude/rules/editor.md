---
paths:
  - "static/leadsheet-editor.js"
  - "static/style.css"
  - "static/fonts/**"
  - "templates/_leadsheet_editor_body.html"
  - "templates/sheet.html"
  - "templates/draft.html"
---

# The editor (`static/leadsheet-editor.js`)

One IIFE (~6000 lines) that draws a sheet as SVG and edits it. Used by
`sheet.html` (an archive sheet, a new one of the admin's, a version for a
viewer, a share link's chart),
`draft.html` (the user's own sheets, `/draft#<id>`), off screen by the
setlist pages for PDFs, and **copied unchanged into MatRevy**
(`vendor/leadsheets/`) **and James Band** (`intern/static/vendor/leadsheets/`,
read-only sheets, live mode and gig PDFs), each with its own
`scripts/sync-leadsheets.sh`. README → "Embedding the editor" is that contract.
James Band takes only the part of `style.css` between the `>>> drawing` marks:
what's on a sheet is styled there and nowhere else.

- **Config** comes from `window.LEADSHEET_CONFIG`, merged over defaults at
  the top: `canEdit`, `canCopy` (Customize), `canReplace` (the
  admin's Replace original), `canDelete`, `storage`, `saveUrl`, `createUrl`
  (a new archive sheet: answers its first save with its id), `deleteUrl`,
  `afterDeleteUrl`, `fontBase`, `fontType`, `arrangementFiles` (for the delete
  question). The sheet itself is `initialSheet`, its id `leadsheetId`.
- **`storage`**: `'server'` POSTs the model to `saveUrl` (archive),
  `'local'` saves through `window.leadsheetStore` (user-store.js: browser,
  or server for the admin), `'host'` awaits `config.save(model)` →
  `{ok, message}` (MatRevy). Any new save path must work in all three, or be
  skipped when `storage === 'host'`.
- **Model**: `{id, title, artist, key, elements[], lyrics_url, youtube_url,
  spotify_url}`, plus `based_on {id, title, source}` and `version_name` on a
  user's version. The server keeps only these fields for the archive
  (`sheets._clean_doc`), so a new top-level field needs adding there too,
  or it's silently dropped on save.
- **Elements** (`buildElement`): `title`, `row` (bars, optional
  `chordsPerBar` + flat `chords[]`, `repeatStart/End`), `chordText`, `text`,
  `repeat`, `volta`, `hairpin`, `arrow`, `glyph`, `timesig`, `keysig`,
  `rhythmbar`, `notestaff`. Coordinates are page units on a fixed A4 page
  (`PAGE_W` 794 × `PAGE_H` 1123 at 96 dpi). Stored sheets depend on
  `PAGE_W`, `PAGE_MARGIN`, `BAR_UNIT` and `PAGE_TOP_PAD`: changing them moves
  every saved sheet, in all three sites.
- **Rendering is immediate-mode**: every change re-renders the whole SVG from
  `model`. No retained DOM state to keep in sync; UI-only state
  (`selectedIds`, `activeSlot`, `marquee`, `transposeState`) is never saved.
- **Glyph codepoints** (`NOTE_CODES`, `REST_CODES`, `CLEF_CODES`, …) and the
  notehead widths were checked against `fonts/MuseJazz.otf`. Don't swap in
  "standard" SMuFL codepoints without checking the font.
- **Chords are stored as written in the sheet's key.** Transposition is
  display-only (`transposeState`, `?key=E` on open); `storeChord()`
  transposes typed text back before storing. MuseScore's `t`/`^` shorthand
  becomes a plain `△` in storage (`chordTriangle`).
- **Shorthand in a chord box** (`readShorthand`): `-` rest, `r` repeat the
  bar, `-4` a rest of 4 bars drawn in one bar. A trailing `-` joins the bar
  with the next: `r-` `r` is one repeat sign across both, `--` `-` one long
  rest (`joinedBars`; only inside a row, and only when the bar holds nothing
  else). Stored as typed, so a new shorthand shows as plain text on
  James Band and MatRevy until their copy of the editor is synced.
- **Modes**: Practice (default; transpose, links, print, PDF) and Edit
  (`?mode=edit`, only with `canEdit`). Screens under 1200 px are always
  Practice; under 700 px get the phone layout.
- **A version's name is drawn above the title**, small and grey like the
  artist, in the page's top margin: the title and everything under it stay
  where the original has them. Lists and messages, which have one line,
  write "Song (MatRevy 26)" instead (`titleInText`, `displayTitle`).
- **Undo/redo**: whole-model snapshots (`pageHistory`, 30 steps), a step
  closes when edits pause. The staff editor has its own undo. Cmd+S saves.
- **PDF**: the SVG is cloned with computed styles inlined, rendered to a JPEG
  per page and wrapped by the editor's own `jpegsToPdf` (no PDF library).
  A setlist's pages are drawn one at a time on the one sheet, but up to
  `JPEGS_AT_ONCE` of them are turned into JPEGs at the same time
  (`jpegPages`), since outside Chromium each waits 150 ms for its fonts.
  `print` uses the print stylesheet instead.
- **The sheet is drawn again once the music fonts are in**, if they weren't
  at first: section boxes are measured from their text. Don't ask
  `document.fonts.check()`: Safari answers yes while they're still loading.
- **Bundle mode**: with `window.LEADSHEET_BUNDLE_PAGE` set (the setlist
  pages' `_setlist_pdf.html`, MatRevy's hidden iframe, James Band's gig PDF
  and live mode) the script only
  exposes `window.buildLeadSheetBundle(plan, onProgress)` →
  `{pages:[{sheet, semitones, flats}], sets, subtitle, filename}` → a PDF
  `File`. Pages that carry a `set` number get a "Set 1", "Set 2" page before
  each set. For James Band there's also `front` (canvases, put first) and a
  page's `singer` (top left). The others call it too, so keep the signature.
  Live mode uses
  `window.renderLeadSheetMarkup(page)` → one page as SVG markup, on the
  off-white paper of the screen; the PDFs are on white (`whitePaper`).
- **Messages**: `showMessage(text, detail)` is the confirm dialog with only
  OK. Never `alert()`, and never `UI.toast`, which MatRevy doesn't have.
- **Replace original** (admin, on a version of an archive sheet): saves the
  version, then `POST /me/sheets/<id>/replace-original`, where the server
  overwrites the original and repoints the setlists (`own_sheets.py`).
