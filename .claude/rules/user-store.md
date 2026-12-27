---
paths:
  - "static/user-store.js"
  - "user_store.py"
  - "routes/me.py"
---

# The user's own things (`static/user-store.js`, `user_store.py`)

`window.leadsheetStore`: one interface, two backends, every method returns a
Promise, so pages don't care which they get.

- **Browser backend** (everyone without a folder on the server): localStorage, one entry per
  record (`leadsheets:draft:<id>`, `leadsheets:setlist:<id>`,
  `leadsheets:song:<id>`, `leadsheets:lyric:<id>`) plus an index per kind
  (`leadsheets:drafts`, `leadsheets:setlists`, ...). The sheet keys are
  the old draft keys on purpose: **never rename a localStorage key**, or
  visitors lose their sheets (there's no other copy). Schema changes go
  through `migrate()` and `leadsheets:store-version`.
- **Server backend** (when `base.html` sets
  `window.LEADSHEETS_SERVER_STORE`, for whoever `web.owner` names):
  `/me/<kind>/<id>` (GET/PUT/DELETE) → `user_store.py` →
  `DATA_DIR/users/admin/<kind>/<id>.json`, or for a member a sealed file in
  `DATA_DIR/accounts/` (`accounts.md`, also for whose page it is and what
  happens when the login ends). The admin's first visit after
  logging in uploads what the browser held, once
  (`leadsheets:uploaded-to-server`).
- **`store.onServer` or `store.hasArchive`?** The first is where the user's own
  things are, the second whether they're the admin (new sheets go to the
  archive, the browser is uploaded unasked, there are Arrangements). Don't use
  one for the other.
- **`list(kind)` is for lists, `all(kind)` for whole records.** On the server
  a list leaves out the long fields (`user_store.summaries`: no `elements`,
  no `blocks`); `?whole=1` has them.
- **The page brings its first reads along**: `LEADSHEETS_SERVER_STORE` is
  `{kind: summaries}` for the kinds the route passes as `mine`. They answer
  the first `list()` of that kind, and later ones ask the server. They're
  ignored when this tab saved something within 10 seconds before the page
  (`leadsheets:changed-at`), since a save sent while leaving a page can reach
  the server after the next page was made.
- Kinds are `sheets` (own sheets, of the admin's only Customize versions, see
  `server.md`; a version has `based_on {id, title,
  source: 'archive'|'local'}`, `version_name`), `setlists`
  (`{name, date, notes, rows}`; see `setlists.md`), `repertoire` (`library.md`) and
  `lyrics` (`lyrics.md`). `user_store.CLEANERS` checks the last two.
- `save()` dispatches `leadsheets:saved` on `document` with `{kind, id}`.
  `saveQuietly()` keeps a record's timestamps, for changes that aren't edits.
- Records have a random id (`newId`) and `updated_at`/`created_at`, stamped
  by the store. Import merges by id, the newer `updated_at` winning
  (`mergeInto`); `?keep_times=1` keeps a record's own times when copying.
  This is also how a browser's things are moved to an account: keep it.
- **`forgetLostOriginals(archiveIds)`** turns a version whose original is
  gone into a sheet of its own (drops `based_on`). Always pass the whole
  archive the user can see: a partial list would cut real versions loose.
  For a visitor that list is empty on purpose.
- Deleting a setlist also revokes its owner's share link (`doc_delete` in
  `routes/me.py`). Deleting the admin's sheet or song also deletes its
  arrangements, **only for `user == ADMIN`**: those are found by the id alone, and
  another owner can save a record with any id, so without that check deleting it
  would delete the admin's.
- `store.shareLink(id, method)` gets, makes or removes a setlist's share link. It
  goes through the server backend for the `X-Leadsheets-User` header.
- What was saved in a browser at www.leadsheets.dk is copied to the site by
  `routes/www.py` (see `server.md`), with `importAll`, so by the same merge.
- Storage can be blocked or full: reads fall back to nothing, writes reject,
  and the editor shows "Couldn't save in this browser".
