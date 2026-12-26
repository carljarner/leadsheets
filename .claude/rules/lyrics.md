---
paths:
  - "lyrics.py"
  - "routes/lyrics.py"
  - "lyrics_pdf.py"
  - "static/lyrics-editor.js"
  - "static/lyrics-render.js"
  - "templates/lyrics_editor.html"
---

# Lyrics (`lyrics.py`, `static/lyrics-editor.js`)

Ported from the James Band intern app. Records of kind `lyrics` in the user
store: `{id 'lyrics-…', title, artist, key, blocks}`. Which song they belong
to is on the song (`library.md`).

- **`blocks`**, never HTML: `[{type: 'section'|'line'|'break', runs: [{text,
  hl: 'blue'|'red'|null}]}]`, at most one `break` (where the right column
  starts). `serialize()` reads them from the page, `LyricsRender` draws them,
  `lyrics._clean_blocks` checks them on the server.
- **Pages**: `/lyrics/edit#<id>` (`#new`, `?song=<id>` for a song's first
  lyrics) loads from the store and saves by itself. `/lyrics/<id>` is the
  same template for a viewer, with the lyrics in the page (`doc`), read-only.
- **Lyrics have the versions their lead sheet has** (Carl's decision), and
  versions are only made, named and deleted on the lead sheet, so the lyrics
  page lists them but has no Customize. Until something is changed, a
  version's lyrics are the original's and nothing is stored, so they follow
  what is changed there. The first save stores them **under the version's own
  id** (`draft-…`): that id is the whole connection. `Library.load` keeps
  those apart (`versionLyrics`), or they'd show as "Not connected".
  - `/lyrics/edit#<version id>` opens them. **Reset to original** deletes
    what is stored. Deleting the original's lyrics deletes its versions' too,
    since there'd be no way to them.
  - They follow the version: deleted with it (`doc_delete`, `store.remove`),
    in the original's place with Replace original, and lyrics like any other
    when the original sheet is deleted (`own_sheets.py`,
    `forgetLostOriginals`).
  - The version's name is never stored with them, only drawn
    (`version_name` in `LyricsRender.sheet`, `lyrics_pdf` and `/lyrics/pdf`),
    where a lead sheet has it.
- The id is made before the first save, so a save sent while leaving can
  create the record. Nothing is stored until something is typed.
- **New lyrics start with the real text "Title" and "Artist"**, like a new
  lead sheet (or with the song's own). The title is selected, so typing
  replaces it.
- **The page is always a real A4 page wide**; phones (700px and down) only
  read it, scaled down. `LyricsRender.fit` needs it unscaled.
- **`POST /lyrics/pdf`** makes the phone's PDF from the lyrics sent along,
  since a visitor's are only in their browser. It is public, so
  `clean_for_pdf` caps the text and nothing is stored. A share link's Lyrics
  button gets all its songs' lyrics in one PDF (`setlists.md`). The PDF's body font is
  Liberation Sans (`fonts-liberation` in the Dockerfile).
