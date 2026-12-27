---
paths:
  - "app.py"
  - "web.py"
  - "library.py"
  - "errors.py"
  - "limits.py"
  - "routes/**"
  - "sheets.py"
  - "own_sheets.py"
  - "data_store.py"
  - "keys.py"
  - "templates/base.html"
  - "templates/sheets.html"
  - "templates/login.html"
  - "templates/www.html"
  - "templates/from_www.html"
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
- **Roles**: `web.role(request)` reads `request.session["role"]`: `admin` or
  none. (A read-only viewer role was removed in December 2026. Its old
  sessions count as none.) Guards: `is_admin`, `require_view` (the archive and
  Arrangements: **404** to anyone else, so what's there can't be probed) and
  `require_admin` (403, for writes to the archive).
- **Owner**: `web.owner(request)` says whose own things the request is about
  (`user_store.py`): `ADMIN`, a member's account id (`web.member`, see
  `accounts.md`), or None for a visitor. `/me` asks for that (`require_owner`), and touches
  arrangements and share links only when the owner is the admin (see
  `user-store.md`).
- **Limits** (`limits.py`): `Limit(most, seconds)` counts attempts per name,
  in memory only. The login has one of 10 wrong passwords in 15 minutes per
  `web.address(request)` (an IPv6 address counts as its /64). While it's
  reached the right password is refused too, or guessing could go on.
- Passwords and API tokens are compared with `secrets.compare_digest`
  (`web.matches`). The app refuses to start without `ADMIN_PASSWORD` and
  `SESSION_SECRET`.
- **The library** (`library.for_page`): the pages draw the repertoire, sheets
  and lyrics themselves, from the user's store. The server only sends the
  archive. With the page the admin also gets the lists it starts by reading
  (`library.mine`, see `user-store.md`), which saves a round trip.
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
  person). Data reads (`fresh_json`) and every page an owner
  gets send `Cache-Control: no-store`: those pages have data in them, and
  Back must not show a kept copy from before a change.
- **Refused at the door** (`app._refusal`): anything but reading that comes
  from another site (`Sec-Fetch-Site`), and too large bodies from anyone but
  the admin.
- **Headers** (`app.add_headers`): `nosniff`, HSTS over https, and
  `frame-ancestors 'self'`, so no other site can show a page in a frame.
  Only `/from-www` sets its own.
- **www** (`routes/www.py`): a page asked for at `www.` gets `www.html`,
  which copies what the browser has saved there to the site and goes on to
  the same page. Never make it a plain redirect, here or in Coolify: a
  visitor's sheets under www exist nowhere else. It hands them to
  `/from-www` (`from_www.html`) in a hidden frame, which shares the site's
  storage since the two are the same site to a browser, reads each record
  back, and answers `stored` or `failed`. `leadsheets:moved-from-www` is when
  that happened; only newer records are copied after it, so what was deleted
  on the site doesn't come back. Nothing is deleted at www. Everything but
  pages (the API, static files, saves) is answered at www as at the site.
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
  `LEADSHEETS_SERVER_STORE` for an owner) and has `role` (what of the admin's
  it may show) and `on_server` (whether the user's own things are there or in
  the browser: the Backup box, "isn't saved in this browser"). Data goes in
  with `|tojson`. A page shown on a share link passes `shared` so `base.html`
  drops the tabs and login.
- `data_store.py`: `save_json` / `write_bytes` write atomically (temp file in
  the same folder + `os.replace`) under one lock. Use them for every write.
  Reads (`load_json`, `load_folder`) keep each file's parsed contents in
  memory until the file changes, and hand out a fresh copy every time.
- **Deploys**: the Dockerfile's `HEALTHCHECK` makes Coolify keep the old
  container answering until the new one is up. uvicorn runs with
  `--no-access-log` on purpose: it would keep every visitor's IP address.
