---
paths:
  - "templates/how_it_works.html"
  - "routes/help.py"
  - "static/leadsheet-editor.js"
---

# The How it works tab (`templates/how_it_works.html`)

- **Not for the admin** (Carl's decision): only visitors and members have the
  tab, since the two have the same tabs otherwise. The page says nothing of
  Arrangements or the archive, and of share links only where there are accounts. The address itself works for anyone.
- **Lead Sheets is last**, since it has the keyboard shortcuts under it.
- **The text is written by hand, so change it along with what it describes.**
  The shortcuts are the ones to forget. In `leadsheet-editor.js` they're in
  `STAFF_EDITOR_BINDINGS` (rhythms and note staffs, `staffOnly` for the last
  list), the `keydown` listener after `wireMarquee()` (the page),
  the chord boxes' own `keydown`, `chordInput`'s, and `readShorthand` /
  `chordTriangle` (what can be typed in a chord box).
- Keys are written as in the editor, `⌘` on a Mac and `Ctrl+` elsewhere: write
  `mod` in the template. The list has the look of the note staff editor's own
  (`.staff-editor-help-list` in `style.css`).
