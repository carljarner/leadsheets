# leadsheets.dk

A lead sheet editor and setlist tool at leadsheets.dk, split out of the
James Band intern app. The tool is public and works without a login; anyone can
make an account to have their things on every device (since 27 December 2026,
see `accounts.md`). The admin's archive of sheets is private. README.md
describes what each page does for a person; this file holds the internals.
Per-area detail is in `.claude/rules/`, which loads when you touch the matching
files. The shared context for all of Carl's repos (web-1, deploys, the repos
that depend on this one) is in `../CLAUDE.md`.

## Stack

- FastAPI + Jinja templates + plain JS, no build step, no bundler. Python
  3.12 (Dockerfile), dependencies pinned in `requirements.txt`. Starlette is
  pinned too, though FastAPI pulls it in, so a rebuild can't change it
  quietly. Check for known holes with `uvx pip-audit -r requirements.txt`;
  after an update, compare what the old and new versions answer, run
  `/verify`, and import/refresh a sheet from a local James Band.
- No linter, and tests only for the accounts: **`tests/run.sh`** (under a
  minute) checks that nobody gets at anybody else's things. Run it after any
  change to who may see or save what. The rest is checked by running the app and
  loading its pages in headless Chromium (`/verify`); console errors and
  `pageerror` events are the main regression signal.
- Runs on web-1 under Coolify from the `Dockerfile`, port 10000.

## Rules that always apply

- **Two other repos depend on this one. Check both before changing:**
  - **The read API** (`/api/sheets`, `/api/sheets/{id}`) is read by James
    Band's `intern/leadsheets_remote.py`. Don't change its shape.
  - **The editor files** (`static/leadsheet-editor.js`, `static/style.css`,
    `static/fonts/`, `templates/_leadsheet_editor_body.html`) are copied
    unchanged into MatRevy and James Band, each by its own
    `scripts/sync-leadsheets.sh`. README →
    "Embedding the editor" is the contract. Keep the editor host-agnostic:
    fonts via `config.fontBase`, saves via `config.storage`, nothing in
    `_leadsheet_editor_body.html` but plain HTML and Jinja `{# #}` comments.
    After a change there, both need their sync script run (a separate
    commit in each).
- **Ids are slugs (`sheets.ID_RE`), and that regex is the only path guard**
  for `leadsheets/`, `users/` and `arrangements/` on disk. Never relax it.
  Archive ids match James Band's, so never rename an existing sheet's id.
- **The archive is invisible to the public:** a visitor gets 404 (not 403)
  for any archive or arrangements URL, so nobody can tell what exists. Only
  writes to the archive and `/me` answer 403. All access is checked on the
  server (`require_view`, `require_admin`), never only in the page.
- **"Is the admin" and "has things on the server" are two questions**
  (`web.is_admin` and `web.owner`; `role` and `on_server` in templates;
  `store.hasArchive` and `store.onServer` in JS). A member has only the
  second. The archive and Arrangements
  are found by an id alone and are the admin's: never touch them for another
  owner, whose record may have the same id. Members' share links show their
  setlists to others, so `routes/gig.py` looks in the sharer's own folder only.
- **Data goes into a page as `{{ value|tojson }}`**, which is safe inside
  `<script>`. Never `|safe`. Never put user text through `innerHTML`; build
  with `createElement`/`textContent`. (`innerHTML` only ever holds fixed
  markup.)
- **Files in `static/` are linked as `{{ static('name.js') }}`**, which puts a
  hash of the file in the address. Those are cached for a year, and a deploy
  only makes browsers fetch what changed. Fonts have no hash and are cached
  just as long, so a changed font needs a new file name.
- UI text is English. No em or en dashes in anything the site shows (see
  `../CLAUDE.md`).
- Commit messages: `Lead Sheets: <what changed for the user>`.

## Where to look

| Area | Files | Rule file |
| --- | --- | --- |
| Routes, roles, archive pages, read API, www | `app.py`, `web.py`, `library.py`, `errors.py`, `limits.py`, `routes/`, `sheets.py`, `own_sheets.py`, `data_store.py`, `templates/base.html`, `sheets.html`, `sheet.html`, `login.html`, `www.html`, `from_www.html` | `server.md` |
| The editor (drawing, editing, Practice mode, PDFs, bundle mode) | `static/leadsheet-editor.js`, `templates/_leadsheet_editor_body.html`, `sheet.html`, `draft.html`, `static/style.css` | `editor.md` |
| The user's own sheets, setlists, songs and lyrics (browser or server) | `static/user-store.js`, `user_store.py`, `routes/me.py` | `user-store.md` |
| Setlists, gig pages, live mode, share links, setlist PDF | `templates/setlists.html`, `setlist_view.html`, `setlist_edit.html`, `setlist_live.html`, `_setlist_pdf.html`, `_date_picker.html`, `static/setlists.js`, `setlist-view.js`, `setlist-edit.js`, `setlist-pdf.js`, `share-link.js`, `date-picker.js`, `live.js`, `routes/setlists.py`, `routes/gig.py`, `shares.py` | `setlists.md` |
| Repertoire, how songs, sheets and lyrics connect, the sectioned pages | `repertoire.py`, `static/library.js`, `library.css`, `repertoire.js`, `keys.js`, `ui.js`, `templates/repertoire.html`, `sheets.html`, `lyrics.html` | `library.md` |
| Lyrics editor and PDF | `lyrics.py`, `lyrics_pdf.py`, `static/lyrics-editor.js`, `lyrics-render.js`, `templates/lyrics_editor.html` | `lyrics.md` |
| Arrangements (sheet music per song) | `arrangements.py`, `static/arrangements.js`, `templates/arrangements.html` | `arrangements.md` |
| Members' accounts: login by mail, encryption, deleting, privacy, tests | `accounts.py`, `vault.py`, `mail.py`, `manage.py`, `routes/account.py`, `static/account.js`, `templates/account.html`, `_plain_page.html` and the pages that extend it, `privacy.html`, `scripts/backup-accounts`, `tests/` | `accounts.md` |
| How it works (what each tab does, the shortcuts) | `routes/help.py`, `templates/how_it_works.html` | `how-it-works.md` |
| Key helpers | `keys.py`, `static/keys.js` (the same helpers twice, keep them in step) | none |

## Hosting & data flow

- Coolify app from this repo's `Dockerfile` (uvicorn on port 10000 with
  proxy headers and no access log). Domains `leadsheets.dk` and
  `www.leadsheets.dk`, which only leads to the first (`routes/www.py`). Push
  to `main` deploys. README → "Going live" has the one-time setup.
- Data: `/srv/leadsheets/data` on web-1, mounted at `/data` (`DATA_DIR`).
  Everything is flat JSON written atomically by `data_store.py` (temp file +
  rename):
  - `leadsheets/<id>.json`: the archive, one sheet each.
  - `users/admin/{sheets,setlists,repertoire,lyrics}/<id>.json`: the admin's
    versions of sheets (made with Customize), setlists, songs and lyrics.
  - `arrangements/<sheet_id>/index.json` + `<file_id>.<ext>` (under the
    song's id while it has no lead sheet).
  - `shares.json`: the admin's share-link tokens (members' are in `accounts.db`).
  - `accounts/`: the members' (SQLite and sealed files, `accounts.md`), and
    `deleted-accounts.json`.
- Env vars (all in Coolify): `ADMIN_PASSWORD`, `SESSION_SECRET`, `API_TOKEN`
  (one per consumer; James Band holds one), `DATA_DIR=/data`,
  `SECURE_COOKIES=1`. Password and token vars are comma-separated lists. For
  accounts: `DATA_KEY`, `SIGNUPS=open`, `MAIL_API_KEY`, `MAIL_PROJECT_ID`
  (README has the table, also of those that aren't set). **`DATA_KEY` must
  never change:** without it everything the members have saved is lost.
- Mail: Scaleway sends the login mails from `login@mail.leadsheets.dk`, with a
  key that **runs out around 27 December 2027** (README, "A new mail key every
  year"). Forward Email passes mail to `kontakt@leadsheets.dk` on to Carl.
- Backups: `accounts/` has its own (`/usr/local/bin/backup-accounts` on web-1,
  from `scripts/`), and must stay out of the shared `backup-srv`. A change to
  the script here has to be copied to the server by hand.
- Local development (port 10001, so it can run beside James Band on 10000):
  ```bash
  # optional: real data, but never the members'
  rsync -a --exclude accounts web-1:/srv/leadsheets/data/ data/
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
  ADMIN_PASSWORD=a SESSION_SECRET=s API_TOKEN=t \
    .venv/bin/uvicorn app:app --reload --port 10001
  ```
  With accounts, add `DATA_KEY=<64 hex characters> SIGNUPS=open
  SITE_URL=http://127.0.0.1:10001`. The mails are then printed.

## Access

| Who | How | Sees | Writes |
| --- | --- | --- | --- |
| Visitor | nothing | the editor, their own repertoire, sheets, lyrics and setlists (in their browser) | only their browser |
| Member | a mailed link or code at `/login` | the same as a visitor, but their own things are on the server | only their own folder (`accounts.md`), and share links to their own setlists |
| Admin | `ADMIN_PASSWORD` at `/login/admin` | everything but what members have | the archive, versions, setlists, repertoire and lyrics on the server, Arrangements, share links |
| Share link | `/gig/<token>` | one setlist with its notes, its charts and their lyrics (in live mode and as a PDF), and for the admin's setlists their Arrangements files | nothing |
| Another site | `Authorization: Bearer <API_TOKEN>` | `/api/sheets`, `/api/sheets/{id}` | nothing |

`/login/admin` is linked from nowhere (while there are no accounts `/login`
shows it too) and sent with `noindex`. The admin's session lasts 90 days
(Starlette signed cookie, `request.session["role"]`), a member's 90 days from
the last visit (a cookie of its own, kept in the database so it can be ended).
Ten wrong passwords from an IP address close the admin's login to it for 15
minutes.

## Shared UI

- Design tokens are the `:root` variables at the top of `static/style.css`
  (dark: `--bg`, `--surface`, `--accent` red, `--accent-2` teal). Headings in
  Bebas Neue, body in Inter, both served from `static/fonts/` (the
  `@font-face` rules are in `library.css`). No page asks another site for
  anything. The sheet itself is always light "paper" and uses the MuseJazz
  fonts.
- Reuse `.btn-small`, the round drawn `+` buttons, `.page-tabs`, the modal
  and confirm styles already in `style.css` rather than adding new ones.
- **The same thing looks the same everywhere** (Carl's decisions): what is
  chosen is teal (`--accent-2`), a back link is `&larr; Name`, Delete is
  centred under the page it deletes, a song without a key says "No key", and
  paper is off-white (`#fbfaf6`) on screen and white in print and PDFs.
- **Messages are the site's own**, never `alert()`, `confirm()` or a form's
  `required`: `UI.toast` on the site's pages, `showMessage` in the editor.
  Only the question when leaving with unsaved changes is the browser's, since
  no page can replace that one.
- **Two stylesheets.** `style.css` is the base (tokens, buttons, fields,
  modals, topbar) and the editor: exactly what MatRevy's copy of the editor
  needs. Everything only this site's own pages use is in `library.css`, which
  every page loads after it. New rules for app pages go there.

## Adding a page or feature

1. Route in the matching file in `routes/` (a new file is added to the list
   in `app.py`), answered with `web.page()`, with its access check:
   `require_view` (404) for the archive's secrets, `require_admin` (403) for
   writes to it, `require_owner` (403) for a user's own folder on the server.
   Template extending `base.html`.
2. A tab goes in `base.html`'s `main-nav`.
3. Data in its own module through `data_store`, ids checked with `ID_RE` (or
   a stricter regex). It raises `errors.NotFound` / `errors.Refused`, which
   `app.py` turns into a 404 / a 400 with the message.
4. Add a rule file in `.claude/rules/` and a row to "Where to look", and
   describe it for people in README.md.

## Known issues

- Visitors' sheets are only in their browser; Safari drops them after 7 days
  without a visit. An account or a backup (Export / Import) is the answer.
- Last save wins everywhere; there is no conflict detection.
