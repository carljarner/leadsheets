---
paths:
  - "app.py"
  - "sheets.py"
  - "own_sheets.py"
  - "data_store.py"
  - "chords.py"
  - "templates/base.html"
  - "templates/sheets.html"
  - "templates/login.html"
  - "Dockerfile"
  - "requirements.txt"
---

# Routes, roles and the archive (`app.py`, `sheets.py`)

- **Roles**: `role(request)` reads `request.session["role"]` (`admin` /
  `viewer` / none). Guards: `can_view` (admin or viewer: the archive, the
  admin's versions, Arrangements), `is_admin`, `require_admin` (403 for
  writes). `_archive_sheet()` and `_arrangement_sheet()` return **404** to
  anyone who may not view, so the archive's contents can't be probed.
- Passwords and API tokens are compared with `secrets.compare_digest`
  (`_matches`). The app refuses to start without `ADMIN_PASSWORD` and
  `SESSION_SECRET`.
- **The library** (`_library()`): the pages draw the repertoire, sheets and
  lyrics themselves, from the user's store. The server only sends the archive
  and, to a viewer, the admin's library read-only.
- **Archive** (`sheets.py`): one file per sheet, `leadsheets/<id>.json`. A
  new sheet's id is `chords.slugify(title)`, made unique with `-2`, `-3`;
  `new` is reserved. Ids never change after that (James Band maps its songs
  onto them). `_clean_doc` keeps only `id, title, artist, key, updated_at,
  elements` and the http(s) practice links (`LINK_FIELDS`); title required,
  text fields cut to 200 chars. Request bodies are capped at 1 MB
  (`MAX_BODY`).
- **All the admin's sheets are in the archive** (Carl's decision: no drafts
  any more), so James Band can import any of them. A new one is made at
  `/sheets/new?song=<id>` and stored by its first save (`POST /sheets?song=`),
  which also connects it to the song. Only versions (`based_on`) stay in
  `users/admin/sheets`. `own_sheets.settle()`, called by `_catalog()`, moves
  any other sheet that turns up there (an upload from a browser, a version
  whose original was deleted) and repoints its song, setlists, versions and
  arrangements. The addresses `/draft` and `/drafts/{id}` kept their names.
- **Responses**: pages render templates; writes answer JSON, 204, or a 4xx
  with a short plain-text message the page shows as is (so write it for a
  person). Data reads send `Cache-Control: no-store`.
- **Read API**: `/api/sheets` (list: `id, title, artist, key, updated_at`)
  and `/api/sheets/{id}` (the whole sheet). Bearer token from `API_TOKEN`,
  no CORS on purpose. James Band's `leadsheets_remote.py` depends on these
  exact shapes.
- **Static files**: `VersionedStaticFiles` caches `?v=` requests for a year;
  `static_version` is a hash of `static/`, computed at startup. FastAPI's
  docs routes are off.
- **Templates**: every page extends `base.html` (topbar, tabs, fonts,
  `LEADSHEETS_SERVER_STORE` for the admin). JSON goes in via `_json()` +
  `|safe`. A page shown on a share link passes `shared` so `base.html` drops
  the tabs and login.
- `data_store.py`: `save_json` / `write_bytes` write atomically (temp file in
  the same folder + `os.replace`) under one lock. Use them for every write.
