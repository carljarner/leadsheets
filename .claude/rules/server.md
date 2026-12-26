---
paths:
  - "app.py"
  - "web.py"
  - "library.py"
  - "errors.py"
  - "routes/**"
  - "sheets.py"
  - "own_sheets.py"
  - "data_store.py"
  - "keys.py"
  - "templates/base.html"
  - "templates/sheets.html"
  - "templates/login.html"
  - "Dockerfile"
  - "requirements.txt"
---

# Routes, roles and the archive (`app.py`, `routes/`, `sheets.py`)

- **Where things are**: `app.py` puts the app together (routers, static
  files, headers, error answers). `routes/` has one file per part of the
  site, `web.py` what they all use (roles, templates, reading and answering
  requests) and `library.py` the admin's library as the pages get it. The
  data modules (`sheets.py`, `lyrics.py`, ...) know nothing about requests.
- **Errors**: a data module raises `errors.NotFound` or
  `errors.Refused("message for a person")`; `app.py` answers with a 404 or a
  400. Routes needn't catch them. A plain `KeyError` is a bug, and a 500.
- **A 404 is a page for a person** (`not_found.html`, "Link is expired") and
  JSON for a script, told apart by `text/html` in `Accept` (`http_error`). It
  says the same whether a thing is gone, private or never existed, so it gives
  nothing away. Under `/gig/` it has no tabs.
- **Roles**: `web.role(request)` reads `request.session["role"]` (`admin` /
  `viewer` / none). Guards: `can_view` (admin or viewer: the archive, the
  admin's versions, Arrangements), `is_admin`, `require_admin` (403 for
  writes). `require_view` answers **404** to anyone who may not view, so the
  archive's contents can't be probed.
- Passwords and API tokens are compared with `secrets.compare_digest`
  (`web.matches`). The app refuses to start without `ADMIN_PASSWORD` and
  `SESSION_SECRET`.
- **The library** (`library.for_page`): the pages draw the repertoire, sheets
  and lyrics themselves, from the user's store. The server only sends the
  archive and, to a viewer, the admin's library read-only. With the page the
  admin also gets the lists it starts by reading (`library.mine`, see
  `user-store.md`), which saves a round trip.
- **Archive** (`sheets.py`): one file per sheet, `leadsheets/<id>.json`. A
  new sheet's id is its title as a slug (`_new_id`), made unique with `-2`, `-3`;
  `new` is reserved. Ids never change after that (James Band maps its songs
  onto them). `_clean_doc` keeps only `id, title, artist, key, updated_at,
  elements` and the http(s) practice links (`LINK_FIELDS`); title required,
  text fields cut to 200 chars. Request bodies are capped at 1 MB
  (`MAX_BODY`).
- **All the admin's sheets are in the archive** (Carl's decision: no drafts
  any more), so James Band can import any of them. A new one is made at
  `/sheets/new?song=<id>` and stored by its first save (`POST /sheets?song=`),
  which also connects it to the song. Only versions (`based_on`) stay in
  `users/admin/sheets`. `own_sheets.settle()`, called by `library.catalog()`, moves
  any other sheet that turns up there (an upload from a browser, a version
  whose original was deleted) and repoints its song, setlists, versions and
  arrangements. The addresses `/draft` and `/drafts/{id}` kept their names.
- **Responses**: pages go through `web.page()`; writes answer JSON, 204, or a
  4xx with a short plain-text message the page shows as is (so write it for a
  person). Data reads (`fresh_json`) and every page the admin or a viewer
  gets send `Cache-Control: no-store`: those pages have data in them, and
  Back must not show a kept copy from before a change.
- **Prefetching**: `base.html`'s speculation rules make Chrome and Edge fetch
  a tab, card or back link on hover. Every answer to a write sends
  `Clear-Site-Data: "prefetchCache"`, so nothing fetched before a change is
  shown after it.
- **Read API**: `/api/sheets` (list: `id, title, artist, key, updated_at`)
  and `/api/sheets/{id}` (the whole sheet). Bearer token from `API_TOKEN`,
  no CORS on purpose. James Band's `leadsheets_remote.py` depends on these
  exact shapes.
- **Static files**: `web.static_url` (`static()` in templates) adds a hash of
  that one file, computed at startup. `VersionedStaticFiles` caches a file
  for a year only when the hash is its own: during a deploy the old container
  may be asked for the new one's files. FastAPI's docs routes are off.
- **Templates**: every page extends `base.html` (topbar, tabs, fonts,
  `LEADSHEETS_SERVER_STORE` for the admin) and has `role`. Data goes in with
  `|tojson`. A page shown on a share link passes `shared` so `base.html`
  drops the tabs and login.
- `data_store.py`: `save_json` / `write_bytes` write atomically (temp file in
  the same folder + `os.replace`) under one lock. Use them for every write.
  Reads (`load_json`, `load_folder`) keep each file's parsed contents in
  memory until the file changes, and hand out a fresh copy every time.
- **Deploys**: the Dockerfile's `HEALTHCHECK` makes Coolify keep the old
  container answering until the new one is up.
