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
