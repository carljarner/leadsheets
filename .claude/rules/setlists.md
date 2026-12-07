---
paths:
  - "templates/setlists.html"
  - "templates/setlist.html"
  - "templates/setlist_view.html"
  - "templates/_setlist_pdf.html"
  - "static/setlist-pdf.js"
  - "shares.py"
---

# Setlists, gig pages and share links

- **Pages**: `/setlist` (`setlists.html`, gig cards upcoming/past),
  `/setlist/edit#<id>` (`setlist.html`, the editor; `#new` for a new one),
  `/setlist/view#<id>` (`setlist_view.html`, the gig, read-only). The
  setlist's id is in the `#fragment`; the pages load it themselves from
  `window.leadsheetStore`, so the server never sees which setlist is open.
- **Setlist** = `{id, name, date, rows}`; rows are
  `{type: 'song', id, key, source?}` (`source: 'local'` for one of the
  user's own sheets, otherwise the archive) or `{type: 'break'}` (a pause
  between sets). The page adds a `uid` per row that is stripped before
  saving. A new setlist isn't stored until it has content (`stored: false`).
  Rows whose sheet is gone are dropped on open.
- **Keys**: `setlist-pdf.js` holds `readKey` (mirrors `chords.read_key`), the
  fixed spellings `MAJOR_KEYS`/`MINOR_KEYS` and the flats rule. MatRevy's
  band page has copies (`bandReadKey`, `BAND_MAJOR_KEYS`). Keep them in sync.
- **The setlist PDF** (`window.SetlistPdf`): a setlist page split into sets
  at the pauses, then every chart in order and key, drawn by the editor's
  bundle mode in an off-screen sheet page (`_setlist_pdf.html` sets
  `LEADSHEET_BUNDLE_PAGE`). Archive sheets come from `/sheets/{id}/json`.
- **Gig pages** show each song as an Arrangements card
  (`window.ArrangementCards.card`, see `arrangements.md`). A chart opens at
  `/setlist/sheets/{id}?from=<setlist>&key=…` (or `/setlist/draft`), with a
  back link to the gig.
- **Share links** (admin only, `shares.py`): `DATA_DIR/shares.json` maps a
  token (`secrets.token_urlsafe(16)`, `TOKEN_RE`) to a setlist id; one token
  per setlist, a new one replaces the old. `/gig/<token>` renders
  `setlist_view.html` with `shared_json` and no tabs; `_shared_gig()` decides
  what it may serve: the setlist's sheets and the Arrangements of their
  `owners` (a version's original included). **Anything outside that is a
  404**, as is an unknown token. The middleware sends `noindex` and
  `Referrer-Policy: no-referrer` for `/gig/`, and `robots.txt` disallows it.
