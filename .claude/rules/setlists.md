---
paths:
  - "templates/setlists.html"
  - "templates/setlist_edit.html"
  - "templates/setlist_view.html"
  - "templates/_setlist_pdf.html"
  - "templates/_date_picker.html"
  - "templates/setlist_live.html"
  - "static/setlists.js"
  - "static/setlist-view.js"
  - "static/setlist-edit.js"
  - "static/setlist-pdf.js"
  - "static/share-link.js"
  - "static/date-picker.js"
  - "static/live.js"
  - "shares.py"
  - "routes/setlists.py"
  - "routes/gig.py"
---

# Setlists, gig pages and share links

- **Pages**: `/setlist` (`setlists.html`, gig cards upcoming/past),
  `/setlist/edit#<id>` (`setlist_edit.html`, the editor),
  `/setlist/view#<id>` (`setlist_view.html`, the setlist's page), both
  `#new` for a new one, which **+** opens on its page. The
  setlist's id is in the `#fragment`; the pages load it themselves from
  `window.leadsheetStore`, so the server never sees which setlist is open.
- **`setlists.js`** (`window.Setlists`) has what the pages share: which sheet
  a row plays and in which key, opening and saving a setlist, names and
  dates. `setlist-pdf.js`, the two pages' own scripts and `live.js` build on
  it; load it first.
- **Setlist** = `{id, name, date, notes, rows}`; rows are
  `{type: 'song', id, key, source?}` (`source: 'local'` for one of the
  user's own sheets, otherwise the archive) or `{type: 'break'}` (a pause
  between sets). The page adds a `uid` per row that is stripped before
  saving. A new setlist isn't stored until it has content.
  Rows whose sheet is gone are dropped on open.
- **Keys**: `keys.js` holds `readKey` (mirrors `keys.read_key`), the
  fixed spellings `MAJOR_KEYS`/`MINOR_KEYS` and the flats rule. MatRevy's
  band page has copies (`bandReadKey`, `BAND_MAJOR_KEYS`). Keep them in sync.
- **The setlist PDF** (`setlist-pdf.js`): a setlist page split into sets
  at the pauses, then every chart in order and key, drawn by the editor's
  bundle mode in an off-screen sheet page (`_setlist_pdf.html` sets
  `LEADSHEET_BUNDLE_PAGE`). Archive sheets come from `/sheets/{id}/json`.
- **The setlist's page** (`/setlist/view`, `/gig/<token>`) is laid out like
  James Band's gig page (`gig_form.html` there): Gig details (date, venue,
  notes), Share link / Live mode / Lead sheets under them (from a share link
  Lyrics / Live mode / Lead sheets, as there), and the songs with
  title, artist, key and transposed key only. **Venue is the setlist's
  `name`**; the editor only shows it. Its CSS is in `library.css`.
  A song opens its chart at `/setlist/sheets/{id}?from=<setlist>&key=…` (or
  `/setlist/draft`), with a back link to the page.
- **Two pages save the same record**: the setlist's page changes the details
  and the editor the `rows`. Both save with `Setlists.autosave`: one save at
  a time, each onto the record as it was last stored, and nothing until
  something is changed. Edit and View wait for the last save before following
  their link (`waitForSave`), and both pages reload when Back shows an old
  copy (`pageshow`).
- **Edit and View are in the same place** on their pages: same heading
  height, columns and box around the songs. Keep them lined up.
- **PDFs** (`setlist-pdf.js`) are made from the setlist's page only, with
  James Band's Lead sheets menu (`wireLeadSheets`: original, transposed,
  setlist, custom). `pdfMaker` builds them behind the progress modal; closing
  that stops it.
- **Live mode** (`/setlist/live#<id>`, `/gig/<token>/live`; `live.js`): the
  gig on stage, one song at a time, as charts or lyrics. Uses the same
  `playableRows()` and `pageFor()` as the gig page and the PDF. Loads every
  sheet and lyrics before showing the first song, so it survives losing the
  network. A chart is drawn off screen by the editor
  (`window.renderLeadSheetMarkup`) and its SVG copied onto the stage. Its
  small-screen breakpoint is in both `live.js` and `library.css`.
- **Share links** (`shares.py`), the admin's and since 27 December 2026 the
  members': a token (`secrets.token_urlsafe(16)`, `TOKEN_RE`) opens one owner's
  setlist, so always pass the owner along with the id. One token per setlist, a
  new one replaces the old. The admin's are in `DATA_DIR/shares.json`, a
  member's in the accounts' database (`accounts.md`). Visitors have none:
  their setlists aren't on the server. `/gig/<token>` renders
  `setlist_view.html` with `shared` and no tabs; `routes/gig.py` decides
  what it may serve: the setlist (its notes too), its sheets and the
  Arrangements of their `owners` (a version's original included), behind the
  Overview / Arrangements switch where the admin has Edit. The lyrics of
  those songs (`_lyrics_of`) are in its live mode and in the PDF at
  `/gig/<token>/lyrics`, made on the server (`lyrics_pdf.build`);
  `lyrics.as_played` gives them the same key as `live.js` does. A version in
  the setlist plays its own lyrics (`lyrics.md`). **Anything outside that is a
  404**, as is an unknown token.
- **A member's share link is written by someone we don't know, and opened by
  others, maybe the admin while logged in.** Their setlist can have any id in it,
  so `gig._sheet` looks only among their own sheets, never in the archive, and
  they have no Arrangements (Carl's decision; `folders` is None and the page has
  no switch). Their sheets are stored as they came, so `sheets.as_shared`
  passes on only the fields the page draws, and only http(s) links (the editor
  itself takes `javascript://`). A new field on a sheet that others should see goes
  there too. `lyrics.check_pdf_size` caps the PDF. Whose the setlist is never
  goes in the page. `tests/test_site.py` ("Members' share links") checks all of it. The middleware sends `noindex` and
  `Referrer-Policy: no-referrer` for `/gig/`, and `robots.txt` disallows it.
